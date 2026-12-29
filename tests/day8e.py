"""Visible RC4 home test. Only test pages and disposable settings."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import psutil
from PySide6.QtCore import QSettings, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

from core import ROOT
from database.database_manager import DatabaseManager
from ui.main_window import BrowserWindow
from ui.settings import SettingsDialog
from tests.day2_smoke import js
from tests.smoke import until
from tests.site import site

out = ROOT/("docs/day9a/home" if "--day9a" in sys.argv else "docs/day8e")
out.mkdir(exist_ok=True)
poses = {"flocks":2, "approach":4.4, "landed":6.85, "beak":7.88,
         "wings":12.19, "takeoff":17.2}
geometry = """(()=>{
 const r=wordmark.getBoundingClientRect()
 return [innerWidth,innerHeight,anchor.x,anchor.y,
 Math.abs(anchor.x-r.right+16*r.width/304)<.1 && Math.abs(anchor.y-r.top-r.width/304)<.1 &&
 getComputedStyle(cv).pointerEvents==='none' && !document.querySelector('#tools') &&
 ['form','nav','header'].every(q=>getComputedStyle(document.querySelector(q)).zIndex==='1')]
})()"""
# Record the exact vector instructions, including individual feathers, at fixed phases.
trace = """(()=>{
 cancelAnimationFrame(frameId)
 const paths=[], original=path
 path=(...args)=>{const m=c.getTransform()
 paths.push([...args,m.a,m.b,m.c,m.d,m.e,m.f,c.globalAlpha]);original(...args)}
 try{draw(TIME)}finally{path=original}
 return JSON.stringify(paths)
})()"""


def sample():
    parent=psutil.Process()
    rss=cpu=0
    for p in [parent,*parent.children(recursive=True)]:
        try:
            rss+=p.memory_info().rss
            cpu+=sum(p.cpu_times()[:2])
        except psutil.Error:
            pass
    return monotonic(),cpu,rss/1048576


def measure(tab):
    assert js(tab,"!document.hidden && animationsEnabled")
    js(tab,"""window.qa={start:null,frames:0,wraps:[],last:0,render:draw};
    draw=t=>{
      if(qa.start===null)qa.start=performance.now()
      if(t<qa.last)qa.wraps.push([performance.now()-qa.start,qa.frames])
      qa.last=t;qa.frames++;qa.render(t)
    };elapsed=0;previous=null;true""")
    start,cpu,initial=sample()
    memory=[initial]
    wraps=[]
    while len(wraps)<2 and monotonic()-start<112:
        QTest.qWait(1000)
        memory.append(sample()[2])
        wraps=json.loads(js(tab,"JSON.stringify(qa.wraps)"))
        if len(memory)%10==0:
            print("Cycle sample",js(tab,"JSON.stringify([qa.frames,elapsed,document.hidden])"),flush=True)
    end,used,_=sample()
    assert len(wraps)>=2,wraps
    js(tab,"draw=qa.render;true")
    result=dict(wraps_ms_frames=wraps,fps=wraps[1][1]*1000/wraps[1][0],
                tree_cpu_pct=(used-cpu)*100/(end-start)/psutil.cpu_count(),
                rss_mib=[initial,sum(memory)/len(memory),max(memory),memory[-1]],
                seconds=end-start)
    (out/"motion.json").write_text(json.dumps(result,indent=2))
    print(result,flush=True)


def compare(w,tab):
    observed={}
    for label,t in poses.items():
        observed[label]=js(tab,trace.replace("TIME",str(t)))
        assert observed[label] and len(observed[label])>500
        QTest.qWait(500)
        assert w.grab().save(str(out/(label+".png")))
    assert observed["landed"]!=observed["beak"] and observed["beak"]!=observed["wings"]
    preview=QWebEngineView(w.profile)
    preview.resize(tab.size())
    preview.setZoomFactor(tab.zoomFactor())
    preview.show()
    ready=[]
    preview.loadFinished.connect(ready.append)
    preview.setUrl(QUrl.fromLocalFile(str(ROOT/"Refrences/GhaziX-Falcon-Preview.html")))
    until(lambda:ready,35)
    assert ready[0]
    for label,t in poses.items():
        assert js(preview,trace.replace("TIME",str(t)))==observed[label],label
    preview.close()
    preview.deleteLater()
    print("All six preview paths matched",flush=True)


def exercise(w,folder):
    w.showMaximized()
    w.raise_()
    w.activateWindow()
    tab=w.current()
    until(lambda:tab.loaded,35)
    QTest.qWait(500)
    print(js(tab,"JSON.stringify([typeof anchor,typeof draw,document.hidden,document.title])"),flush=True)
    sizes={}
    def check(name):
        QTest.qWait(650)
        values=json.loads(js(tab,"JSON.stringify("+geometry+")"))
        print(name,values,flush=True)
        assert values and values[-1]
        sizes[name]=values
    check("maximized")
    if "--captures" in sys.argv:
        compare(w,tab)
        return
    if "--poses-only" not in sys.argv:
        measure(tab)
    w.showNormal()
    QTest.qWait(850)
    for width,height in [(1366,768),(1600,900),(1920,1080)]:
        w.resize(width,height)
        check(str(width))
        print("window",w.width(),w.height(),flush=True)
        assert w.width()==width and w.height()==height
        js(tab,"cancelAnimationFrame(frameId);draw(6.85);true")
        QTest.qWait(450)
        assert w.grab().save(str(out/f"anchor-{width}.png"))
    w.resize(1366,768)
    w.toggle_panel()
    check("panel toggled")
    w.toggle_panel()
    check("panel restored")
    w.fullscreen(True)
    until(w.isFullScreen)
    check("fullscreen")
    w.fullscreen(False)
    check("normal")
    (out/"anchor.json").write_text(json.dumps(sizes,indent=2))
    assert js(tab,"document.links.length>=6 && !!document.querySelector('input[name=q]')")
    compare(w,tab)
    w.activateWindow()
    dialog=SettingsDialog(w)
    assert dialog.fields["birds"].isChecked()
    dialog.fields["directory"].setText(str(folder))
    dialog.fields["birds"].setChecked(False)
    dialog.save()
    w.tools.apply()
    assert not QSettings(str(folder/"prefs.ini"),QSettings.IniFormat).value("birds",True,type=bool)
    assert js(tab,"flock.name==='skip' && bird.name==='bird'")
    def apply(**changes):
        w.prefs.update(changes)
        w.tools.apply()
        QTest.qWait(300)
    def paused():
        QTest.qWait(450)
        a=js(tab,"elapsed")
        QTest.qWait(800)
        assert isinstance(a,(float,int)) and js(tab,"elapsed")==a
    def running():
        until(lambda:js(tab,"frameId>0 && !document.hidden"),15)
        a=js(tab,"elapsed")
        until(lambda:js(tab,"elapsed")!=a,10)
    apply(birds=True,particles=False,effects=False,falcon=False)
    assert js(tab,"bird.name==='skip' && flock.name==='flock' && glow.name==='skip'")
    running()
    apply(birds=False)
    paused()
    apply(birds=True,particles=True,effects=True,falcon=True,reduced=True)
    paused()
    apply(reduced=False,animations=False)
    paused()
    apply(animations=True)
    running()
    w.showMinimized()
    until(w.isMinimized)
    paused()
    w.showMaximized()
    running()
    with site() as url:
        other=w.new_tab(blank=True)
        other.setUrl(QUrl(url))
        until(lambda:other.title()=="First page",35)
        assert js(tab,"document.hidden")
        paused()
        w.close_tab(w.tabs.currentIndex())
        running()
    print("Motion, settings, minimize, hidden tab and resume passed",flush=True)


if __name__=="__main__":
    app=QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder=Path(tmp)
        profile=QWebEngineProfile(app)
        w=BrowserWindow(profile,DatabaseManager(folder/"links.sqlite"),
                        QSettings(str(folder/"prefs.ini"),QSettings.IniFormat))
        try:
            exercise(w,folder)
        finally:
            w.close()
            QTest.qWait(600)
            profile.deleteLater()
            QTest.qWait(300)
