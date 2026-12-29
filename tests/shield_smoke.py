"""The only additional filter rules here point to disposable loopback servers."""
from collections import Counter
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
import shiboken6
from PySide6.QtCore import QSettings,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEngineProfile
from core import ROOT
from ui.main_window import BrowserWindow
from ui.dashboard import Timeline
from ui.sites import SiteManager
from ui.downloads import transfer_state
from tests.smoke import until
from tests.day2_smoke import js
from database.database_manager import DatabaseManager


hits = Counter()
urls = {}


class Local(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        hits[self.path] += 1
        data = b"ok"
        if self.path=="/embed":
            data = f'<iframe src="{urls[4]}/probe"></iframe>'.encode()
        if self.path=="/probe":
            data = b"""<script>let result;try{localStorage.setItem('x','1');result=localStorage.getItem('x')==='1'}catch(e){result=false}parent.postMessage(result,'*')</script>"""
        if self.path.startswith("/page"):
            data = (f'<title>Local test</title><img src="{urls[2]}/ad">'
                    f'<img src="{urls[3]}/tracker"><img src="{urls[4]}/legit">').encode()
        if self.path=="/check" and "login=ok" in self.headers.get("Cookie",""):
            hits["signed_in"] += 1
        self.send_response(200)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Type","text/html")
        if self.path=="/login":
            self.send_header("Set-Cookie","login=ok; Path=/; HttpOnly")
        if self.path=="/broken":
            self.send_header("Content-Disposition","attachment; filename=test.txt")
        size = 15000 if self.path=="/broken" and not hits["retry"] else len(data)
        self.send_header("Content-Length",str(size))
        self.end_headers()
        self.wfile.write(data)


def load(w,path):
    target = QUrl(urls[1]+path)
    tab = w.current()
    finished = []
    callback = finished.append
    tab.loadFinished.connect(callback)
    try:
        tab.setUrl(target)
        until(lambda:finished and finished[-1] and w.current() is tab and tab.url()==target and tab.loaded)
    finally:
        tab.loadFinished.disconnect(callback)
    QTest.qWait(350)


def filtering(w):
    engine = w.shield
    assert engine.ready and not engine.activity.counts
    radar = w.panel.dashboard.radar
    radar.repaint()
    assert not radar.dots and not any(engine.activity.graph(60))
    engine.rules["ads"] |= {"127.0.0.2","127.0.0.3"}
    engine.rules["trackers"] |= {"127.0.0.3"}
    engine.apply()
    hits.clear()
    load(w,"/page")
    print("Server and interceptor",hits,engine.activity.counts,flush=True)
    assert hits["/legit"]==1 and hits["/ad"]==hits["/tracker"]==0
    assert engine.activity.counts=={"Ad":1,"Tracker":1}
    radar.repaint()
    assert len(radar.dots)==2
    engine.exception("127.0.0.1",True)
    load(w,"/page2")
    assert hits["/ad"]==hits["/tracker"]==1
    engine.exception("127.0.0.1",False)
    engine.change({"ads":False})
    load(w,"/page3")
    assert hits["/ad"]==2 and hits["/tracker"]==1
    engine.change({"ads":True})
    assert sum(engine.activity.graph(60))==3
    load(w,"/login")
    load(w,"/check")
    assert hits["signed_in"]==1
    manager = SiteManager(w,2)
    manager.refresh()
    assert manager.keys[2]==["127.0.0.1"],manager.keys[2]
    manager.lists[2].setCurrentRow(0)
    with patch("ui.sites.confirm",return_value=True):
        manager.delete()
    until(lambda:not engine.cookies)
    load(w,"/check")
    assert hits["signed_in"]==1
    def embedded():
        js(w.current(),"""window.probe=null;window.onmessage=e=>window.probe=e.data;
            const child=document.createElement('iframe');child.src='"""+urls[4]+"""/probe';
            document.body.append(child);true""")
        until(lambda:js(w.current(),"typeof window.probe==='boolean'"))
        return js(w.current(),"window.probe")
    assert not embedded()
    engine.change({"cookies":"Block all"})
    load(w,"/login")
    load(w,"/check")
    assert hits["signed_in"]==1
    engine.change({"cookies":"Allow"})
    load(w,"/login")
    load(w,"/check")
    assert hits["signed_in"]==2
    assert embedded()
    print("Restricted and allowed cross-site frame storage OK",flush=True)
    print("Exact exception, switch, login, selected cookie deletion and block all OK",flush=True)
    origin = urls[1]
    engine.remember(origin,"MediaVideoCapture","Block")
    assert not w.current().policy.decide(QUrl(origin),"MediaVideoCapture")
    engine.remember(origin,"MediaVideoCapture","Ask")
    assert not engine.decisions()
    with patch("core.shield.monotonic",return_value=100):
        engine.remember(origin,"Geolocation","10 minutes")
        assert engine.decisions()[origin+" Geolocation"]=="Allow"
        assert not engine.persistent()
    with patch("core.shield.monotonic",return_value=700):
        assert not engine.decisions()
    engine.remember(origin,"Notifications","Block")
    js(w.current(),"""window.noticeResult='pending';
        Notification.requestPermission().then(x=>window.noticeResult=x);true""")
    until(lambda:js(w.current(),"window.noticeResult")=="denied")
    assert any(event[1]=="Denied" and event[3]=="Notifications"
               for event in engine.activity.events)
    engine.remember(origin,"Notifications","Ask")
    print("WebEngine notification denial OK",flush=True)
    engine.remember(origin,"Popup","Block")
    js(w.current(),"window.open('/popup');true")
    QTest.qWait(300)
    assert w.tabs.count()==1 and not hits["/popup"]


def check(w,root):
    w.show()
    until(lambda:w.current().loaded)
    filtering(w)
    w.home()
    until(lambda:w.current().loaded and w.current().title()=="New Tab")
    QTest.qWait(500)
    w.grab().save(str(ROOT/"docs/verification/shield.png"))
    timeline = Timeline(w)
    timeline.show()
    QTest.qWait(400)
    timeline.grab().save(str(ROOT/"docs/verification/radar.png"))
    timeline.close()
    w.tools.settings("Ghazi Shield")
    QTest.qWait(500)
    assert w.in_settings() and w.options.isVisible()
    w.grab().save(str(ROOT/"docs/verification/day3-settings.png"))
    w.fullscreen(True)
    QTest.qWait(200)
    w.fullscreen(False)
    QTest.qWait(200)
    assert w.in_settings() and not w.nav.isVisible() and not w.panel.isVisible()
    w.options.preset.setCurrentText("Strict")
    w.options.save()
    QTest.qWait(200)
    assert w.options is None and w.prefs.get("https") and w.current().isVisible()
    w.shield.change({"cookies":"Allow","https":False,"ask":False,"directory":str(root)})
    ghost = w.tools.ghost()
    until(lambda:ghost.current().loaded)
    assert not ghost.shield.decisions()
    filtering(ghost)
    assert w.shield.activity.counts=={"Ad":1,"Tracker":2}
    profile = ghost.profile
    ghost.close()
    until(lambda:not shiboken6.isValid(profile))
    print("Settings tab and Ghost isolation OK",flush=True)
    retry(w,root)
    w.db.save("Local",urls[1])
    w.db.bookmark("Local",urls[1])
    w.db.visit(urls[1],"Local")
    database = w.db
    cache_done = []
    w.profile.clearHttpCacheCompleted.connect(lambda:cache_done.append(True))
    w.prefs.update({"exitCache":True,"exitHistory":True,"exitCookies":True})
    w.close()
    until(lambda:cache_done)
    assert not database.visits() and database.shortcuts() and database.bookmarks()
    assert (root/"test (1).txt").exists() or (root/"test.txt").exists()
    print("Exit cleanup preserved local links and downloaded file",flush=True)


def retry(w,root):
    print("Starting interruption",flush=True)
    w.shield.change({"ask":False,"directory":str(root)})
    load(w,"/check")
    manager = w.tools.downloads
    with patch("ui.downloads.confirm",return_value=True):
        w.current().page().download(QUrl(urls[1]+"/broken"),"test.txt")
        until(lambda:manager.jobs)
        request = manager.selected()[0]
        print("Request created",transfer_state(request),flush=True)
        request.stateChanged.connect(lambda state:print("State",state,flush=True))
        until(lambda:transfer_state(request)=="Interrupted",35)
        print("Interrupted",hits,flush=True)
        manager.refresh()
        assert manager.buttons["Retry"].isEnabled() and not manager.buttons["Resume"].isEnabled()
        hits["retry"] = 1
        print("Retrying",flush=True)
        manager.act("Retry")
        until(lambda:len(manager.jobs)==2)
        second,path,*_ = manager.selected()
        print("retry request",second.id(),request.id(),transfer_state(second),hits,flush=True)
        second.stateChanged.connect(lambda state:print("Retry state",state,flush=True))
        until(lambda:second.isFinished(),25)
        assert transfer_state(second)=="Completed" and path.read_bytes()==b"ok"
        print("Interrupted request and fresh retry OK",flush=True)


if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with ExitStack() as stack:
        root = Path(stack.enter_context(TemporaryDirectory(ignore_cleanup_errors=True)))
        for number in range(1,5):
            server = stack.enter_context(ThreadingHTTPServer((f"127.0.0.{number}",0),Local))
            Thread(target=server.serve_forever,daemon=True).start()
            stack.callback(server.shutdown)
            urls[number] = "http://%s:%d"%server.server_address
        profile = QWebEngineProfile("ShieldTest",app)
        profile.setPersistentStoragePath(str(root/"profile"))
        profile.setCachePath(str(root/"cache"))
        w = BrowserWindow(profile,DatabaseManager(root/"test.sqlite"),QSettings(str(root/"test.ini"),QSettings.IniFormat))
        try:
            import sys
            if "--retry" in sys.argv:
                w.show()
                until(lambda:w.current().loaded)
                retry(w,root)
            else:
                check(w,root)
        finally:
            with patch("ui.downloads.confirm",return_value=True):
                for g in list(getattr(app,"ghosts",{}).values()):
                    g.close()
                if shiboken6.isValid(w):
                    w.close()
                QTest.qWait(500)
                profile.deleteLater()
                QTest.qWait(400)
