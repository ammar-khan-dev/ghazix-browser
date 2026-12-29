"""Synthetic control dispatch and state assertions. No system clipboard or model traffic."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtTest import QTest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QPushButton
from core.application import GhaziXApplication
from core.local_fixture import site
from core.browser_engine import START
from tests.smoke import until
from tests.day2_smoke import js
from tests.test_ai import Fake
from ui.checkup import Checkup
from ui.organizer import CommandPalette
from ui.performance import CommandCenter


def check(w):
    v = w.current()
    until(lambda:v.loaded,30)
    assert js(v,"!!document.querySelector('time').textContent && !!document.querySelector('#date').textContent")
    dash = w.panel.dashboard
    for name in ("ads","trackers"):
        dash.switches[name].click()
    assert dash.status.text()=="Filtering off"
    report = Checkup(w)
    report.refresh()
    assert report.table.topLevelItem(0).text(1)=="Off"
    for name in ("ads","trackers"):
        dash.switches[name].click()
    report.refresh()
    assert report.table.topLevelItem(0).text(1)=="Active"
    report.deleteLater()
    next(b for b in dash.findChildren(QPushButton) if b.text()=="Site controls").click()
    assert w.options.categories.currentItem().text()=="Website Permissions"
    w.options.reject()
    QTest.qWait(350)
    print("Clock, filter switches, checkup and site controls passed", flush=True)
    with site() as url:
        progress = []
        v.loadProgress.connect(progress.append)
        v.setUrl(QUrl(url))
        until(lambda:v.loaded and v.title()=="First page",30)
        until(lambda:100 in progress)
        with patch("ui.tools.QMessageBox.information") as info:
            w.tools.connection()
            msg = info.call_args.args[2]
            assert "unencrypted" in msg and "observed exact-domain cookies" in msg
        other = w.new_tab()
        until(lambda:other.loaded,30)
        picker = CommandPalette(w,True)
        picker.query.setText("First page")
        picker.run()
        assert w.current() is v
        picker.deleteLater()
        w.home()
        until(lambda:v.url()==START and v.loaded,30)
    palette = CommandPalette(w)
    palette.query.setText("Gaming mode")
    palette.run()
    assert w.memory.name=="Gaming"
    palette.deleteLater()
    cc = CommandCenter(w)
    with patch("ui.performance.confirm",return_value=True):
        cc.optimize()
    assert w.memory.name=="Battery"
    QTest.qWait(1800)
    assert "snapshot" in cc.warning.text()
    cc.close()
    cc.deleteLater()
    print("Progress, HTTP status, tab search, Home, palette and optimizer passed",flush=True)
    ai = w.ai
    ai.provider = fake = Fake()
    ai.available.add(ai.model)
    for task in ("Short summary","Coding tutor","Explain code","Short notes","Translate","Correct grammar","CyberLab tutor","Privacy advice"):
        ai.new()
        assert ai.send("Explain HTTP cookies",task,"English")
        assert "HTTP cookies" in fake.payload["messages"][-1]["content"]
        fake.receive({"message":{"content":"Synthetic example"},"done":True})
        fake.finish("")
        assert ai.turns[-1]["complete"] and ai.turns[-1]["tool"]==task
    print("Eight synthetic AI task dispatches passed")


if __name__=="__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = GhaziXApplication(test_directory=Path(tmp))
        app.settings.setValue("startupAnimation",False)
        app.start()
        until(lambda:app.window is not None,30)
        try:
            check(app.window)
        finally:
            app.window.close()
            QTest.qWait(800)

