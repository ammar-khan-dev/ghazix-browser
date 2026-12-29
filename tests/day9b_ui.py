"""UI exercise with temporary storage and synthetic data only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, time
from PySide6.QtCore import QUrl, Qt
from PySide6.QtTest import QTest
from core import ROOT
from core.application import GhaziXApplication
from core.local_fixture import site
from tests.smoke import until
from ui.library import Library, BookmarkDialog
from PySide6.QtWidgets import QApplication, QLabel
from ui.dashboard import Timeline

out = ROOT / "docs/day9b/ui"
out.mkdir(parents=True, exist_ok=True)


def capture(widget, name):
    QTest.qWait(400)
    assert widget.isVisible()
    assert widget.grab().save(str(out / (name+".png")))


def run(w):
    results = {}
    w.showMaximized()
    until(lambda:w.current().loaded, 30)
    dash = w.panel.dashboard
    w.shield.activity.blocked("Ad", "example.invalid", time())
    until(dash.graph.timer.isActive)
    w.showMinimized()
    QTest.qWait(300)
    assert not dash.radar.timer.isActive() and not dash.graph.timer.isActive()
    w.showMaximized()
    until(dash.graph.timer.isActive)
    print("Chart suspension and restore passed", flush=True)
    capture(w,"radar")
    timeline = Timeline(w)
    timeline.show()
    capture(timeline,"timeline")
    timeline.close()
    timeline.deleteLater()
    w.prefs.update({"history":True, "exitCache":True})
    with site() as url:
        v = w.new_tab(blank=True)
        v.setUrl(QUrl(url))
        until(lambda:v.loaded and v.title()=="First page", 30)
        assert w.tools.star.isEnabled()
        dialog = BookmarkDialog(w)
        dialog.name.setText("Example lesson")
        dialog.save()
        dialog.deleteLater()
        w.tools.update()
        assert w.tools.star.toolTip()=="Edit bookmark"
        dialog = BookmarkDialog(w, w.db.bookmarks()[0])
        dialog.name.setText("Updated lesson")
        dialog.save()
        dialog.deleteLater()
        assert w.db.bookmarks()[0][1]=="Updated lesson"
        w.zoom(.1)
        assert v.zoomFactor()>1
        w.zoom(0)
        assert v.zoomFactor()==1
        index=w.tabs.currentIndex()
        w.tabs.moveTab(index,0)
        assert w.current() is v
        w.tabs.moveTab(0,index)
        until(lambda:bool(w.db.visits()))
        capture(w,"browsing")
        for history in (False,True):
            dlg = Library(w, history)
            dlg.show()
            capture(dlg, "history" if history else "bookmarks")
            def matches():
                return sum(dlg.tree.topLevelItem(i).childCount() for i in range(dlg.tree.topLevelItemCount()))
            dlg.search.setText("does-not-exist-in-fixture")
            assert matches()==0
            dlg.search.setText("127.0.0.1")
            assert matches()>0
            dlg.close()
            dlg.deleteLater()
        w.tools.downloads.show()
        capture(w.tools.downloads, "downloads")
        w.tools.downloads.hide()
        for name in ["Appearance", "Website Permissions", "About GhaziX", "Profiles & Accounts"]:
            start = monotonic()
            w.tools.settings(name)
            assert w.options.categories.currentItem().text()==name
            results[name] = round(1000*(monotonic()-start))
            capture(w,name)
        options = w.options
        options.query.setText("Appearance")
        QTest.qWait(300)
        assert not options.categories.item(1).isHidden()
        options.query.clear()
        options.reject()
        QTest.qWait(350)
        w.prefs.update({"cachePending":True})
        w.tools.settings("Advanced")
        assert any("Last HTTP cache cleanup" in l.text() for l in w.options.findChildren(QLabel))
        w.options.reject()
        QTest.qWait(300)
        from ui.performance import CommandCenter
        for i in range(3):
            start = monotonic()
            center = w.desk.open(CommandCenter)
            results["Center "+str(i)] = round(1000*(monotonic()-start))
            QTest.qWait(300)
            center.close()
            QTest.qWait(250)
            start = monotonic()
            w.tools.cyberlab()
            results["Lab "+str(i)] = round(1000*(monotonic()-start))
            QTest.qWait(300)
            w.close_tab(w.tabs.currentIndex())
            QTest.qWait(300)
        start = monotonic()
        guest = w.profiles.guest()
        results["Guest"] = round(1000*(monotonic()-start))
        until(lambda:guest.current().loaded,30)
        assert guest.profile.isOffTheRecord() and guest.profile!=w.profile
        capture(guest,"guest")
        guest.close()
        QTest.qWait(600)
        w.raise_()
        w.activateWindow()
        QApplication.setActiveWindow(w)
        until(w.isActiveWindow)
        QTest.keyClick(QApplication.focusWidget() or w, Qt.Key_L, Qt.ControlModifier)
        until(w.address.hasFocus)
        capture(w,"tabs")
        w.tools.cyberlab()
        lab = w.lab
        lab.dashboard()
        capture(w,"classroom")
        lab.badges()
        capture(w,"badges")
        lab.lesson(1)
        lab.chart.step = 2
        lab.chart.advanced.emit(2)
        capture(w,"simulation")
        lab.begin(lab.data.quiz)
        capture(w,"quiz")
    (out/"dispatch.json").write_text(json.dumps(results, indent=2))
    print(results,flush=True)


if __name__ == "__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = GhaziXApplication(test_directory=Path(tmp))
        app.settings.setValue("startupAnimation",False)
        app.start()
        until(lambda:app.window is not None,30)
        try:
            run(app.window)
        finally:
            app.window.close()
            QTest.qWait(700)
        assert not app.settings.value("cachePending",False,type=bool)
        print("UI and cache completion passed")

