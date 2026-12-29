"""Controlled desktop layout, resource ownership and local tab stress."""
import base64
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, time

import psutil
import shiboken6
from PySide6.QtCore import QUrl,QTimer
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtTest import QTest
from core.application import GhaziXApplication
from core import ROOT
from core.local_fixture import site
from tests.smoke import until
from tests.day2_smoke import js

def layout(w):
    scale=round(w.devicePixelRatioF()*100)
    folder=ROOT/"docs/day9a"/str(scale)
    folder.mkdir(exist_ok=True)
    assert scale==int(sys.argv[1])
    def capture(name,item=w):
        QTest.qWait(450)
        assert item.isVisible() and item.grab().save(str(folder/(name+".png")))
    w.showMaximized()
    until(lambda:w.current().loaded,30)
    assert not w.panel.chat.falcon.clock.isActive() and w.ai.provider.net is None
    assert w.panel.dashboard.isVisible()
    capture("dashboard")
    for _ in range(3):
        w.toggle_panel()
        assert not w.panel.dashboard.radar.timer.isActive()
        w.toggle_panel()
        w.fullscreen(True)
        until(w.isFullScreen)
        w.fullscreen(False)
        until(lambda:not w.isFullScreen())
    w.showMaximized()
    QTest.qWait(400)
    account=w.profiles.account
    assert not account.provider.client()
    account.identity=dict(name="Synthetic test",email="fixture@example.invalid",photo=base64.b64encode(
        (ROOT/"assets/logos/gx.png").read_bytes()).decode(),access="fixture",exp=time()+120)
    account.remember(True)
    account.identity=None
    account.activate(json.loads(__import__("win32crypt").CryptUnprotectData(
        account.file.read_bytes(),None,None,None,1)[1]))
    account.changed.emit()
    assert not w.profiles.icon().isNull() and w.profiles.iconSize().width()<w.profiles.width()
    menu=w.profiles.build_menu()
    menu.popup(w.profiles.mapToGlobal(w.profiles.rect().bottomLeft()))
    assert menu.grab().save(str(folder/"synthetic-menu.png"))
    menu.close()
    menu.deleteLater()
    account.expired()
    assert not account.file.exists()
    w.tools.settings("Profiles & Accounts")
    capture("settings")
    w.options.reject()
    QTest.qWait(300)
    chat=w.tools.show_ai()
    assert chat.isVisible() and chat.input.isVisible()
    capture("sidebar")
    chat.switch_view()
    assert not chat.falcon.clock.isActive()
    capture("chat")
    w.desk.close(w.current())
    w.tools.cyberlab()
    capture("lab")
    w.desk.close(w.current())
    QTest.qWait(500)
    for width,height in [(1366,768),(1600,900),(1920,1080)]:
        w.showNormal()
        QTest.qWait(300)
        w.resize(width,height)
        QTest.qWait(250)
        print("requested",width,height,"actual",w.width(),w.height(),flush=True)
        assert w.address.width()>100 and w.stack.width()>350
    w.showMaximized()
    QTest.qWait(400)
    view=w.current()
    assert js(view,"document.links.length>=6")
    js(view,"document.querySelector('input').value='draft';true")
    second=w.new_tab()
    until(lambda:second.loaded,30)
    assert js(view,"document.hidden && frameId===0")
    w.desk.pin()
    assert second.pinned
    w.desk.pin()
    w.desk.close(second)
    until(lambda:w.current() is view)
    assert js(view,"document.querySelector('input').value==='draft'")
    w.showMinimized()
    QTest.qWait(500)
    assert not w.panel.dashboard.radar.timer.isActive()
    w.showMaximized()
    QTest.qWait(550)
    assert js(view,"document.querySelector('input').value==='draft' && frameId>0")
    print("Layout checks passed",scale,flush=True)


def stress(w):
    with site() as url:
        parent=psutil.Process()
        def sample():
            total=0
            for proc in [parent,*parent.children(recursive=True)]:
                try:
                    total+=proc.memory_info().rss
                except psutil.Error:
                    pass
            return round(total/1048576,2)
        beats=[monotonic()]
        timer=QTimer(w,interval=100)
        timer.timeout.connect(lambda:beats.append(monotonic()))
        timer.start()
        samples={}
        for i in range(201):
            if i:
                assert shiboken6.isValid(w.profile)
                v=w.new_tab(blank=True)
                v.setUrl(QUrl(url))
                until(lambda:v.loaded and v.title()=="First page",35)
                page=v.page()
                assert v is w.current() and v.owner is w and page.parent() is v
                assert w.profile.parent() is app and w.profile.storageName()=="StartupTest"
                w.close_tab(w.tabs.currentIndex())
                until(lambda:not shiboken6.isValid(v) and not shiboken6.isValid(page))
            if i%50==0:
                QTest.qWait(400)
                assert len(w.findChildren(QWebEngineView))==1 and len(w.views())==1
                samples[i]=sample()
                print(i,samples[i],flush=True)
        result={"rssMiB":samples,"maxHeartbeatGap":max(b-a for a,b in zip(beats,beats[1:]))}
        (ROOT/"docs/day9a/stress.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app=GhaziXApplication(test_directory=Path(folder))
        app.settings.setValue("startupAnimation",False)
        app.start()
        until(lambda:app.window is not None,30)
        try:
            layout(app.window)
            if "--stress" in sys.argv:
                stress(app.window)
        finally:
            app.window.close()
            QTest.qWait(750)

