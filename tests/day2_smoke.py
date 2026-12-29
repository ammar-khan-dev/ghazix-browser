"""Desktop integration with disposable profile, settings, database and files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import shiboken6
from PySide6.QtCore import QSettings,QUrl,QStandardPaths
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineProfile
from core import ROOT
from core.browser_engine import START
from database.database_manager import DatabaseManager
from tests.site import site
from tests.smoke import until
from ui.main_window import BrowserWindow
from ui.settings import SettingsDialog
from ui.library import BookmarkDialog,Library
from ui.downloads import transfer_state


def js(tab,code):
    data = []
    tab.page().runJavaScript(code,0,data.append)
    until(lambda:data)
    return data[0]


def visit(tab,url):
    tab.setUrl(QUrl(url))
    until(lambda:tab.loaded and tab.title()=="First page")


def check(w,root,url):
    w.show()
    tab = w.current()
    until(lambda:tab.loaded and tab.url()==START)
    dlg = SettingsDialog(w)
    dlg.fields["engine"].setCurrentText("DuckDuckGo")
    dlg.fields["history"].setChecked(True)
    dlg.fields["ask"].setChecked(False)
    dlg.fields["directory"].setText(str(root))
    dlg.show()
    QTest.qWait(400)
    dlg.grab().save(str(ROOT/"docs/verification/day3-preferences.png"))
    dlg.save()
    w.tools.apply()
    assert js(tab,"document.forms[0].action")=="https://duckduckgo.com/"
    js(tab,"document.getElementById('ghost').click()")
    app = QApplication.instance()
    until(lambda:getattr(app,"ghosts",{}))
    ghost = next(iter(app.ghosts.values()))
    profile = ghost.profile
    assert profile.isOffTheRecord() and not w.profile.isOffTheRecord()
    print(profile.persistentStoragePath(),profile.cachePath(),profile.httpCacheType(),profile.persistentCookiesPolicy(),flush=True)
    assert profile.persistentStoragePath()!=w.profile.persistentStoragePath()
    assert profile.httpCacheType()==QWebEngineProfile.MemoryHttpCache
    assert profile.persistentCookiesPolicy()==QWebEngineProfile.NoPersistentCookies
    until(lambda:ghost.current().loaded)
    ghost.showNormal()
    ghost.resize(1180,740)
    QTest.qWait(700)
    ghost.grab().save(str(ROOT/"docs/verification/day3-ghost.png"))
    visit(tab,url)
    js(tab,"document.cookie='sample=normal';localStorage.setItem('a','normal')")
    assert js(tab,"document.cookie")=="sample=normal"
    visit(ghost.current(),url)
    assert js(ghost.current(),"document.cookie")=="" and js(ghost.current(),"localStorage.getItem('a')===null")
    js(ghost.current(),"document.cookie='sample=private';localStorage.setItem('a','private')")
    assert js(tab,"document.cookie")=="sample=normal" and js(tab,"localStorage.a")=="normal"
    assert not ghost.db.visits() and len(w.db.visits())==1
    ghost.close()
    until(lambda:not shiboken6.isValid(profile))
    again = w.tools.ghost()
    until(lambda:again.current().loaded)
    visit(again.current(),url)
    assert js(again.current(),"document.cookie")=="" and js(again.current(),"localStorage.getItem('a')===null")
    again.close()
    print("Ghost toggle, storage isolation, destruction OK",flush=True)
    editor = BookmarkDialog(w)
    editor.save()
    assert w.db.bookmarks()[0][2]==url
    for history in [False,True]:
        dlg = Library(w,history)
        dlg.show()
        dlg.search.setText("First")
        QTest.qWait(200)
        assert dlg.tree.topLevelItem(0).childCount()==1
        dlg.close()
    w.tools.find.start()
    w.tools.find.text.setText("Next")
    until(lambda:"1 / 1" in w.tools.find.count.text())
    w.tools.find.dismiss()
    pdf = root/"page.pdf"
    with patch("ui.tools.QFileDialog.getSaveFileName",return_value=(str(pdf),"")):
        w.tools.pdf()
    until(lambda:pdf.exists() and pdf.stat().st_size>0)
    assert pdf.read_bytes().startswith(b"%PDF")
    print("Settings, library, find, PDF OK",flush=True)
    manager = w.tools.downloads
    with patch("ui.downloads.confirm",return_value=True):
        tab.page().download(QUrl(url+"favicon.ico"),"image.png")
        until(lambda:manager.jobs)
        request,path,*_ = next(iter(manager.jobs.values()))
        until(lambda:request.isFinished())
        assert transfer_state(request)=="Completed" and path.read_bytes()==(ROOT/"assets/logos/gx.png").read_bytes()
        manager.refresh()
        manager.act("Remove")
        assert not manager.jobs and path.exists()
        tab.page().download(QUrl(url+"slow"),"test.bin")
        until(lambda:manager.jobs)
        request,path,*_ = next(iter(manager.jobs.values()))
        until(lambda:request.receivedBytes()>0)
        manager.act("Pause")
        until(request.isPaused)
        manager.act("Resume")
        until(lambda:not request.isPaused())
        manager.act("Cancel")
        until(lambda:transfer_state(request)=="Cancelled")
        print("Pause, resume and cancel OK",flush=True)
        manager.hide()
    w.close_tab(0)
    w.tools.restore()
    until(lambda:w.current().title()=="First page")
    dead = []
    for _ in range(20):
        dead.append(w.new_tab(blank=True))
        w.close_tab(w.tabs.currentIndex())
        QTest.qWait(30)
    until(lambda:all(not shiboken6.isValid(t) for t in dead))
    print("Download bytes, removal, restore, 20 tab destructions OK",flush=True)


if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp, site() as url:
        root = Path(tmp)
        profile = QWebEngineProfile("GhaziXTest",app)
        profile.setPersistentStoragePath(str(root/"profile"))
        profile.setCachePath(str(root/"cache"))
        window = BrowserWindow(profile,DatabaseManager(root/"links.sqlite"),
                               QSettings(str(root/"prefs.ini"),QSettings.IniFormat))
        try:
            check(window,root,url)
        finally:
            if shiboken6.isValid(window):
                window.close()
            for ghost in list(getattr(app,"ghosts",{}).values()):
                ghost.close()
            QTest.qWait(500)
            profile.deleteLater()
            QTest.qWait(300)
