"""Sequential disposable checks for release rehearsal. No physical capture devices."""
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import psutil
import shiboken6
from PySide6.QtCore import QSettings,QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from core import ROOT
from database.database_manager import DatabaseManager
from ui.main_window import BrowserWindow
from ui.performance import CommandCenter
from ui.sites import SiteManager
from tests.smoke import until
from tests.day2_smoke import js
from tests.site import site
from tests.test_ai import Fake

out = ROOT/"docs/day9a" if "--day9a" in sys.argv else ROOT/"docs/day8e" if "--day8e" in sys.argv else ROOT/"docs/day8d" if "--day8d" in sys.argv else ROOT/"docs/day8c" if "--day8c" in sys.argv else ROOT/"docs/day8a"


def save(name,data):
    (out/(name+".json")).write_text(json.dumps(data,indent=2))


def public(w):
    rows = []
    retry = "--retry-public" in sys.argv
    domains = ["www.google.com","www.youtube.com","github.com","www.wikipedia.org",
               "chatgpt.com","drive.google.com","mail.google.com"]
    if retry:
        failed = {r["site"] for r in json.loads((out/"public.json").read_text()) if not r["loaded"]}
        domains = [domain for domain in domains if domain in failed]
    for domain in domains:
        tab = w.new_tab(blank=True)
        done = []
        tab.loadFinished.connect(done.append)
        tab.setUrl(QUrl("https://"+domain+"/"))
        result = {"site":domain,"loaded":False}
        try:
            until(lambda:done,50 if retry else 25)
            result["loaded"] = bool(done[-1] and tab.url().scheme()=="https" and not tab.failed)
            if result["loaded"]:
                result["landing_host"] = tab.url().host()
                result["dom"] = js(tab,"!!document.body && document.body.innerText.length>0")
                result["images_loaded"] = js(tab,"Array.from(document.images).filter(x=>x.complete && x.naturalWidth>0).length")
        except AssertionError:
            result["timeout"] = True
            result["progress"] = tab.progress
            result["landing_host"] = tab.url().host()
            try:
                result["partial_dom"] = js(tab,"!!document.body && document.body.innerText.length>0")
            except AssertionError:
                result["partial_dom"] = None
        print(result,flush=True)
        rows.append(result)
        save("public_retry" if retry else "public",rows)
        w.desk.close(tab)
        QTest.qWait(400)


def cancel_live(w):
    ai = w.ai
    ai.check()
    until(lambda:not ai.busy,25)
    assert ai.model=="qwen3:1.7b" and ai.model in ai.available
    with site() as url:
        for i in range(3):
            ai.new()
            assert ai.send("Explain object composition in a detailed educational example using a book and a library.")
            t = w.new_tab(blank=True)
            t.setUrl(QUrl(url))
            until(lambda:t.loaded and t.title()=="First page",30)
            until(lambda:"first" in ai.stats or not ai.busy,100)
            assert ai.busy and ai.turns[-1]["output"]
            ai.stop()
            partial = ai.turns[-1]["output"]
            QTest.qWait(450)
            assert not ai.busy and not ai.turns[-1]["complete"] and partial==ai.turns[-1]["output"]
            w.desk.close(t)
            print("Cancelled after first text and loopback navigation",i+1,flush=True)
        ai.new()
        assert ai.send("Write a detailed explanation of polymorphism for students.")
        until(lambda:"first" in ai.stats,100)
        assert ai.busy
        print("Closing with active local stream",flush=True)


def exercise(w):
    tab = w.current()
    beats = [time.monotonic()]
    timer = QTimer(w)
    timer.timeout.connect(lambda:beats.append(time.monotonic()))
    timer.start(100)
    samples = []
    def sample(label):
        rows = w.memory.monitor.processes()
        samples.append(dict(stage=label,main=round(rows[0][3],1),tree=round(sum(r[3] for r in rows),1),
            views=len(w.findChildren(QWebEngineView)),timers=sum(t.isActive() for t in w.findChildren(QTimer)),
            widgets=len(app.allWidgets()),cpu=psutil.cpu_percent(),
            maxgap=round(max([b-a for a,b in zip(beats,beats[1:])] or [0]),3)))
        save("extended",samples)
        print(samples[-1],flush=True)
    def snap(item,name):
        QTest.qWait(400)
        assert item.grab().save(str(out/(name+".png")))
    sample("start")
    snap(w,"home")
    for size in [(1366,768),(1600,900),(1920,1080),(2560,1440)]:
        w.resize(*size)
        QTest.qWait(150)
        assert w.address.width()>100 and w.stack.width()>350
    w.showMaximized()
    QTest.qWait(250)
    assert w.isMaximized()
    w.showNormal()
    w.resize(1366,768)
    with site() as url:
        tab.setUrl(QUrl(url))
        until(lambda:tab.loaded and tab.title()=="First page")
        assert js(tab,"localStorage.test='sample';sessionStorage.test='sample';true")
        w.tools.settings("Website Permissions")
        sites = SiteManager(w,2)
        sites.show()
        sites.storage(False)
        until(lambda:"Local keys 1" in sites.status.text())
        snap(sites,"storage")
        with patch("ui.sites.confirm",return_value=False):
            sites.storage(True)
        assert js(tab,"localStorage.test")=="sample"
        with patch("ui.sites.confirm",return_value=True):
            sites.storage(True)
        until(lambda:"Local keys 0" in sites.status.text())
        assert js(tab,"localStorage.length+sessionStorage.length")==0
        sites.close()
        sites.deleteLater()
        w.options.reject()
        QTest.qWait(300)
    w.home()
    until(lambda:tab.loaded and tab.title()=="New Tab")
    for i in range(30):
        w.tools.settings("Ghazi AI")
        pane = w.options
        QTest.qWait(100)
        if not i:
            snap(w,"settings")
        pane.reject()
        until(lambda:not shiboken6.isValid(pane))
        dlg = w.desk.open(CommandCenter)
        dlg.select(("Gaming","Battery","Balanced")[i%3])
        QTest.qWait(140)
        if i==2:
            snap(dlg,"center")
        dlg.close()
        until(lambda:not shiboken6.isValid(dlg))
        if i%5==4:
            sample(f"settings + center {i+1}")
    for i in range(20):
        g = w.tools.ghost()
        until(lambda:g.current().loaded,30)
        profile = g.profile
        assert profile.isOffTheRecord() and g.ai is None and g.prefs.store is None
        assert not g.desk.sessions.save("Fixture") and not g.db.visits() and not g.desk.sessions.saved
        assert g.current().group=="" and g.desk.spaces=={"Main"}
        g.current().group = "Transient"
        g.desk.spaces.add("Temporary")
        g.tools.cyberlab()
        assert g.lab is None
        if not i:
            snap(g,"ghost")
        g.close()
        until(lambda:not shiboken6.isValid(profile))
        if i%5==4:
            sample(f"ghost {i+1}")
    for i in range(6):
        w.desk.toggle_split()
        other = w.desk.second
        until(lambda:other.loaded,25)
        w.desk.close_split()
        until(lambda:not shiboken6.isValid(other))
        background = w.new_tab()
        until(lambda:background.loaded,25)
        w.desk.activate(tab)
        until(lambda:w.memory.tabs.eligible(background))
        w.memory.tabs.freeze(background)
        until(lambda:w.memory.tabs.frozen(background))
        w.desk.activate(background)
        assert not w.memory.tabs.frozen(background)
        w.desk.close(background)
        QTest.qWait(180)
    sample("split and wake")
    w.ai.provider = Fake()
    w.ai.available.add(w.ai.model)
    for i in range(12):
        assert w.ai.send("Synthetic cancellation")
        w.ai.stop()
        assert not w.ai.busy
    assert w.ai.send("Pending at shutdown")
    assert len(w.findChildren(QWebEngineView))==1


if __name__=="__main__":
    start = time.monotonic()
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        profile = QWebEngineProfile(app)
        w = BrowserWindow(profile,DatabaseManager(Path(folder)/"links.sqlite"),QSettings(folder+"/prefs.ini",QSettings.IniFormat))
        try:
            w.resize(1366,768)
            w.show()
            until(lambda:w.current().loaded,30)
            print("Ready",round(time.monotonic()-start,2),flush=True)
            if "--cancel-live" in sys.argv:
                cancel_live(w)
            elif "--public" in sys.argv or "--retry-public" in sys.argv:
                public(w)
            else:
                exercise(w)
        finally:
            start = time.monotonic()
            w.close()
            until(lambda:not shiboken6.isValid(w))
            print("Released",round(time.monotonic()-start,2),flush=True)
            profile.deleteLater()
            QTest.qWait(550)

