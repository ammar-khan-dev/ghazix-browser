"""Synthetic controls. Replace OS handoffs with doubles and use no network beyond localhost."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import Mock, patch
from PySide6.QtCore import Qt, QUrl, QPoint, QTimer
from PySide6.QtWidgets import QApplication, QTreeWidgetItem, QListWidget, QTableWidget
from PySide6.QtTest import QTest
from core.application import GhaziXApplication
from core.local_fixture import site
from core.shield import warning
from tests.smoke import until
from tests.test_ai import Fake
from tests.day2_smoke import js
from ui.reading import Reader
from ghazi_ai.organize import organize


def transfer(w,folder):
    dm = w.tools.downloads
    req = Mock()
    req.id.return_value = 17
    req.state.return_value.name = "DownloadInProgress"
    req.isPaused.return_value = False
    req.isFinished.return_value = False
    req.receivedBytes.return_value = 512
    req.totalBytes.return_value = 1024
    req.url.return_value = QUrl("https://example.invalid/lesson.txt")
    item = QTreeWidgetItem(dm.tree,["lesson.txt"])
    item.setData(0,Qt.UserRole,17)
    path = folder/"lesson.txt"
    path.write_bytes(b"x"*1024)
    dm.jobs[17] = (req,path,item,monotonic()-2)
    dm.tree.setCurrentItem(item)
    dm.refresh()
    assert "50%" in item.text(2) and "KiB/s" in item.text(3) and "KiB/s" in item.text(4)
    assert not dm.buttons["Open"].isEnabled()
    req.state.return_value.name = "DownloadCompleted"
    req.receivedBytes.return_value = 1024
    req.isFinished.return_value = True
    with patch("ui.downloads.QDesktopServices") as os_api, patch("ui.downloads.confirm",side_effect=[False,True]):
        dm.act("Open")
        os_api.openUrl.assert_not_called()
        dm.act("Open")
        os_api.openUrl.assert_called_once_with(QUrl.fromLocalFile(str(path)))
    dm.act("Remove")
    assert path.exists()
    print("Transfer progress, speed and OS handoff boundary passed",flush=True)


def check(w,url):
    tab = w.current()
    until(lambda:tab.loaded and tab.title()=="First page",35)
    assert w.prefs.get("startup")=="Home page"
    assert not tab.policy.decide(tab.url(),"Popup",False)
    assert tab.policy.decide(tab.url(),"Popup",True)
    assert warning(QUrl("https://a.b.c.d.e.example.invalid/"))
    assert not warning(QUrl("https://example.invalid/"))
    error = Mock()
    error.url.return_value = QUrl("https://example.invalid")
    error.description.return_value = "Synthetic invalid certificate"
    error.certificateChain.return_value = []
    tab.policy.certificate(error)
    error.rejectCertificate.assert_called_once()
    assert "Synthetic invalid certificate" in tab.policy.errors.values()
    reader = Reader(w,"Synthetic <text>")
    reader.fields[0].setValue(26)
    assert reader.article.toPlainText()=="Synthetic <text>"
    reader.close()
    print("Configured startup, popup, warning and Reader passed",flush=True)
    ai = w.ai
    ai.provider = fake = Fake()
    ai.available.add(ai.model)
    chat = w.tools.show_ai()
    if ai.busy:
        ai.stop()
    with patch.object(chat,"preview") as preview:
        chat.summarize()
        until(lambda:preview.called)
        assert "Next" in preview.call_args.args[0]
        preview.reset_mock()
        req = Mock()
        req.isContentEditable.return_value = False
        def choose():
            menu = QApplication.activePopupWidget()
            if menu is None:
                return
            menu.close()
            group = next(a.menu() for a in menu.actions() if a.text()=="Ask Ghazi AI")
            next(a for a in group.actions() if a.text()=="Explain this").trigger()
        with patch.object(tab,"lastContextMenuRequest",return_value=req), patch.object(tab,"selectedText",return_value="Class example"):
            QTimer.singleShot(300,choose)
            event = Mock()
            event.globalPos.return_value = QPoint(30,30)
            tab.contextMenuEvent(event)
        until(lambda:preview.called)
        assert preview.call_args.args[:2]==("Class example","Explain")
    print("Summary extraction and selected-text review dispatch passed",flush=True)
    ai.available.add(ai.model)
    other = w.new_tab(blank=True)
    other.setUrl(QUrl(url+"second"))
    until(lambda:other.loaded and other.title()=="Second page",30)
    def accept(dialog):
        items = dialog.findChild(QListWidget)
        if items is not None:
            items.selectAll()
        else:
            assert dialog.findChild(QTableWidget).rowCount()==2
        return 1
    with patch("ghazi_ai.organize.QDialog.exec",accept):
        organize(chat)
        assert ai.busy
        fake.receive({"message":{"content":'{"groups":["Other","Education"]}'},"done":True})
        fake.finish("")
        assert w.tabs.tabData(0) is other
    print("Title selection and reviewed grouping passed")
    home = w.new_tab()
    until(lambda:home.loaded and home.title()=="New Tab",35)
    assert js(home,"""(()=>{
      const f=document.forms[0], input=f.querySelector('input')
      input.value='classroom'
      let query=null
      f.addEventListener('submit',e=>{e.preventDefault();query=new FormData(f).get('q')},{once:true})
      f.requestSubmit()
      return query==='classroom' && f.action.startsWith('https://')
    })()""")
    print("Synthetic certificate rejection and homepage form submission passed")


if __name__=="__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp, site() as url:
        app = GhaziXApplication(test_directory=Path(tmp))
        app.settings.setValue("startupAnimation",False)
        app.settings.setValue("startup","Home page")
        app.settings.setValue("home",url)
        app.start()
        until(lambda:app.window is not None,35)
        try:
            transfer(app.window,Path(tmp))
            check(app.window,url)
        finally:
            app.window.close()
            QTest.qWait(750)

