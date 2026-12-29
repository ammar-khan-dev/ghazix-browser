"""Synthetic native workstation checks and optional churn run."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import sys,time,weakref,json
import shiboken6
import psutil
from PySide6.QtCore import Qt,QUrl,QSettings,QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from core import ROOT
from core.sessions import SessionManager
from ui.main_window import BrowserWindow
from ui.performance import CommandCenter,BrowserTaskManager,MemorySettings
from ui.organizer import WorkspaceManager,CommandPalette,ShortcutSettings
from ui.reading import Reader,permitted,qr_image
from tests.site import site
from tests.smoke import until
from tests.test_ai import Fake
from database.database_manager import DatabaseManager

out = ROOT/"docs/day9a" if "--day9a" in sys.argv else ROOT/"docs/day8e" if "--day8e" in sys.argv else ROOT/"docs/day8d" if "--day8d" in sys.argv else ROOT/"docs/day8c" if "--day8c" in sys.argv else ROOT/("docs/day8a" if "--day8a" in sys.argv else "docs/day7")


def snap(item,name):
    QTest.qWait(350)
    assert item.isVisible() and item.grab().save(str(out/(name+".png")))


def test(w,url):
    d = w.desk
    first = w.current()
    snap(w,"homepage")
    second = w.new_tab()
    until(lambda:second.loaded)
    assert not w.memory.tabs.freeze(second)
    first.pinned = True
    assert not w.memory.tabs.freeze(first)
    first.pinned = False
    QTest.qWait(1200)
    print("Home recommendation",first.page().recommendedState(),flush=True)
    assert w.memory.tabs.freeze(first)
    until(lambda:w.memory.tabs.frozen(first))
    d.activate(first)
    assert not w.memory.tabs.frozen(first)
    from tests.day2_smoke import js
    assert js(first,"document.querySelector('input').value='unsaved'; true")
    d.activate(second)
    QTest.qWait(1000)
    w.memory.tabs.freeze(first)
    QTest.qWait(700)
    assert not w.memory.tabs.frozen(first)
    d.activate(first)
    assert js(first,"document.querySelector('input').value")=="unsaved"
    first.setUrl(QUrl(url))
    until(lambda:first.loaded and first.title()=="First page")
    assert permitted(w,False)
    assert not qr_image(first.url()).isNull()
    from ui.reading import Preview
    assert not permitted(w,True)
    with patch("ui.reading.QInputDialog.getItem",return_value=("Website or region",True)):
        d.capture()
    until(lambda:w.findChildren(Preview))
    preview = w.findChildren(Preview)[0]
    assert not preview.preview.result().isNull()
    preview.close()
    assert js(first,"document.body.insertAdjacentHTML('beforeend','<form><input><video></video></form>'); true")
    second.setUrl(QUrl(url+"second"))
    until(lambda:second.title()=="Second page" and second.loaded)
    d.activate(second)
    assert not w.memory.tabs.eligible(second)
    QTest.qWait(750)
    w.memory.tabs.freeze(first,True)
    QTest.qWait(600)
    assert not w.memory.tabs.frozen(first)
    search = d.open(CommandPalette,True)
    search.query.setText("First page")
    search.run()
    assert w.current() is first
    QTest.qWait(150)
    assert d.sessions.save("Fixture")
    assert SessionManager(w).saved==d.sessions.saved
    d.sessions.restore("Fixture")
    assert len(w.views())==4
    for t in w.views()[2:]:
        d.close(t)
    d.activate(first)
    for width,height in [(1600,900),(1920,1080),(2560,1440),(1366,768)]:
        w.resize(width,height)
        QTest.qWait(120)
        assert w.stack.width()>350
    with patch("ui.desktop.confirm",return_value=True):
        d.toggle_split()
    until(lambda:d.second.loaded)
    assert d.second.page().profile()==first.page().profile() and not permitted(w,False)
    snap(w,"split")
    d.close_split()
    first.group = "Research"
    first.color = "#ff8899"
    second.group = "Research"
    d.sync()
    d.toggle_vertical()
    snap(w,"vertical")
    d.toggle_vertical()
    for cls,name in [(WorkspaceManager,"groups"),(CommandPalette,"palette"),(ShortcutSettings,"shortcuts"),
                     (MemorySettings,"memory"),(BrowserTaskManager,"tasks")]:
        dialog = d.open(cls)
        if cls is WorkspaceManager:
            dialog.fold()
            assert not w.tabs.isTabVisible(d.index(second))
            dialog.fold()
            dialog.spaces.addItem("Study")
            d.spaces.add("Study")
            snap(dialog,"workspaces")
        if cls is CommandPalette:
            dialog.query.setText("mode")
            assert dialog.items.currentRow()>=0
        if cls is ShortcutSettings:
            from PySide6.QtGui import QKeySequence
            dialog.query.setText("Command Center")
            dialog.editor.setKeySequence(QKeySequence("Ctrl+T"))
            with patch("ui.organizer.QMessageBox.warning") as warning:
                dialog.apply()
                assert warning.called
            dialog.editor.setKeySequence(QKeySequence("Ctrl+Alt+K"))
            dialog.apply()
            assert d.keys["Command Center"]=="Ctrl+Alt+K"
            dialog.reset()
            dialog.query.clear()
        snap(dialog,name)
        dialog.close()
        QTest.qWait(100)
    center = d.open(CommandCenter)
    for i in range(6):
        QTest.qWait(300)
        center.refresh()
    snap(center,"center")
    center.select("Gaming")
    assert w.memory.mode.quiet
    snap(center,"gaming")
    with patch("ui.performance.confirm",return_value=True):
        center.optimize()
    until(lambda:"Browser tree before" in center.warning.text())
    assert w.memory.name=="Battery"
    center.select("Balanced")
    center.close()
    monitor = d.open(CommandCenter,"Performance monitor")
    snap(monitor,"performance")
    monitor.close()
    article = "A local browser session\n\nA browser keeps separate pages in tabs. Some pages share a renderer. A process identifier alone cannot tell us the exact memory used by a single page.\n\nWhen a background page is frozen, script activity pauses until the page becomes active again."
    reader = d.open(Reader,article)
    reader.speech()
    snap(reader,"reader")
    reader.close()
    d.switch_space("Study")
    assert w.current().space=="Study"
    d.switch_space("Main")
    assert w.current().space=="Main"
    with patch("ui.desktop.QInputDialog.getInt",return_value=(1,True)):
        d.start_focus()
    assert w.side.isHidden()
    w.escape()
    assert not d.focus.isActive()
    for _ in range(3):
        ghost = w.tools.ghost()
        QTest.qWait(150)
        assert not ghost.desk.sessions.save("Ghost") and not permitted(ghost,False)
        assert ghost.profile!=w.profile and not ghost.ai
        ghost.close()
        QTest.qWait(300)
    w.ai.provider = Fake()
    w.ai.available.add(w.ai.model)
    for _ in range(10):
        assert w.ai.send("Synthetic cancellation test")
        w.ai.stop()
        assert not w.ai.busy
    print("Day 7 desktop checks passed",flush=True)


def endurance(w):
    beats = [time.monotonic()]
    timer = QTimer(w)
    timer.timeout.connect(lambda:beats.append(time.monotonic()))
    timer.start(100)
    refs = []
    psutil.cpu_percent()
    samples = []
    for i in range(151):
        if i:
            if i<=100:
                t = w.new_tab(blank=True)
                t.setUrl(QUrl("about:blank"))
            else:
                w.tools.cyberlab()
                t = w.current()
                refs.append(weakref.ref(w.lab))
                w.lab.lesson(1)
                w.lab.chart.clock.start(30)
            refs.extend([weakref.ref(t),weakref.ref(t.page())])
            QTest.qWait(120)
            w.close_tab(w.tabs.currentIndex())
            QTest.qWait(250)
            assert not shiboken6.isValid(t)
            if i%10==0:
                dlg = w.desk.open(CommandCenter)
                dlg.select(["Gaming","Battery","Balanced"][i//10%3])
                QTest.qWait(150)
                dlg.close()
                QTest.qWait(150)
                assert not shiboken6.isValid(dlg)
        if i%25==0:
            rows = w.memory.monitor.processes()
            sample = dict(iteration=i,main=round(rows[0][3],1),children=round(sum(p[3] for p in rows[1:]),1),
                cpu=psutil.cpu_percent(),timers=sum(t.isActive() for t in w.findChildren(QTimer)),
                views=len(w.findChildren(QWebEngineView)),wrappers=sum(r() is not None for r in refs),
                max_gap=round(max([b-a for a,b in zip(beats,beats[1:])] or [0]),3))
            print(sample,flush=True)
            samples.append(sample)
            (out/"churn.json").write_text(json.dumps(samples,indent=2))
    assert samples[-1]["views"]==1


if __name__=="__main__":
    start = time.monotonic()
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder,site() as url:
        profile = QWebEngineProfile(app)
        w = BrowserWindow(profile,DatabaseManager(Path(folder)/"links.sqlite"),QSettings(folder+"/prefs.ini",QSettings.IniFormat))
        try:
            w.resize(1366,768)
            w.show()
            until(lambda:w.current().loaded)
            print("Window ready",round(time.monotonic()-start,2),flush=True)
            if "--endurance" in sys.argv:
                endurance(w)
            else:
                test(w,url)
        finally:
            start = time.monotonic()
            w.close()
            until(lambda:not shiboken6.isValid(w))
            print("Window released",round(time.monotonic()-start,2),flush=True)
            profile.deleteLater()
            QTest.qWait(500)

