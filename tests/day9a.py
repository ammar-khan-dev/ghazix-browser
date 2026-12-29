"""Source comparison. Run from the project root with -m tests.day9a LABEL."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic as now

out=Path("docs/day9b/performance" if os.getenv("GX_LONG_BENCH") else "docs/day9a")
out.mkdir(parents=True,exist_ok=True)


def run(label):
    for i in range(3):
        for mode in ("intro","work"):
            name=f"{label}-{mode}-{i}"
            start=now()
            subprocess.run([sys.executable,"-m","tests.day9a","child",name,mode,str(start)],check=True,timeout=400)
            end=now()
            p=out/(name+".json")
            data=json.loads(p.read_text())
            data["shutdown"]=end-data.pop("closing")
            p.write_text(json.dumps(data,indent=2))
            print(name,data,flush=True)


def child(name,mode,start):
    import psutil
    import shiboken6
    from PySide6.QtCore import QEvent,QObject,QTimer,QUrl
    from PySide6.QtTest import QTest
    from core.application import GhaziXApplication
    from core.local_fixture import site
    from tests.day2_smoke import js
    from tests.smoke import until
    result={}
    class Watch(QObject):
        def eventFilter(self,obj,event):
            if event.type()==QEvent.Show and type(obj).__name__ in ("StartupAnimation","BrowserWindow"):
                result.setdefault("show",now()-start)
            return False
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app=GhaziXApplication(test_directory=Path(folder))
        watch=Watch(app)
        app.installEventFilter(watch)
        app.settings.setValue("startupAnimation",mode=="intro")
        ready=[]
        app.revealed.connect(lambda:ready.append(True))
        app.start()
        splash=app.intro
        until(lambda:ready,35)
        w=app.window
        tab=w.current()
        until(lambda:tab.loaded and tab.title()=="New Tab",25)
        assert js(tab,"!!document.querySelector('input') && document.links.length>=6")
        result["usable"]=now()-start
        if splash:
            assert app.startup_result["reason"]=="ended"
            result["frame"]=splash._first-start
            result["intro_ms"]=app.startup_result["playback_ms"]
        else:
            process=psutil.Process()
            beats=[]
            timer=QTimer(w,interval=50)
            timer.timeout.connect(lambda:beats.append(now()))
            timer.start()
            def tree():
                for p in [process,*process.children(recursive=True)]:
                    try:
                        yield p.pid,p.memory_info().rss,sum(p.cpu_times()[:2])
                    except psutil.Error:
                        continue
            def rss():
                return sum(r for _,r,_ in tree())/1048576
            def cpu(key,ms=2000):
                QTest.qWait(450)
                base={pid:c for pid,r,c in tree()}
                begin=now()
                QTest.qWait(20000 if os.getenv("GX_LONG_BENCH") else ms)
                result[key]=sum(c-base.get(pid,c) for pid,r,c in tree())*100/(now()-begin)/psutil.cpu_count()
            w.activateWindow()
            QTest.qWait(700)
            assert js(tab,"!document.hidden && frameId>0")
            js(tab,"window.qa={frames:[],fn:draw};draw=t=>{qa.frames.push(performance.now());qa.fn(t)};true")
            cpu("homeCPU",6000)
            stamps=json.loads(js(tab,"JSON.stringify(qa.frames)"))
            assert len(stamps)>2
            result["FPS"]=1000*(len(stamps)-1)/(stamps[-1]-stamps[0])
            result["p95gap"]=statistics.quantiles([b-a for a,b in zip(stamps,stamps[1:])],n=20)[18]
            result["one"]=rss()
            w.showMinimized()
            cpu("minCPU")
            w.showMaximized()
            QTest.qWait(700)
            with site() as url:
                views=[]
                creates=[]
                for count in range(2,21):
                    begin=now()
                    v=w.new_tab(blank=True)
                    creates.append((now()-begin)*1000)
                    views.append(v)
                    v.setUrl(QUrl(url))
                    until(lambda:v.loaded and v.title()=="First page",35)
                    if count==2:
                        cpu("backgroundCPU")
                        w.toggle_panel()
                        cpu("idleCPU")
                        w.toggle_panel()
                    if count in (5,10,20):
                        QTest.qWait(350)
                        result[str(count)]=rss()
                result["create"]=statistics.median(creates)
                switches=[]
                for i in range(100):
                    j=1+i%19
                    begin=now()
                    w.tabs.setCurrentIndex(j)
                    assert w.current() is views[j-1]
                    switches.append((now()-begin)*1000)
                    QTest.qWait(30)
                result["switch"]=statistics.median(switches)
                while w.tabs.count()>1:
                    w.close_tab(w.tabs.count()-1)
                    QTest.qWait(50)
                until(lambda:all(not shiboken6.isValid(v) for v in views),20)
                QTest.qWait(1400)
                result["recovered"]=rss()
            begin=now()
            chat=w.tools.show_ai()
            until(lambda:chat.isVisible())
            result["panel"]=(now()-begin)*1000
            until(lambda:not w.ai.busy,20)
            result["maxgap"]=max(b-a for a,b in zip(beats,beats[1:]))*1000
        result["closing"]=now()
        w.close()
        until(lambda:not shiboken6.isValid(w),15)
        (out/(name+".json")).write_text(json.dumps(result))


if __name__=="__main__":
    if sys.argv[1]=="child":
        child(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:
        run(sys.argv[1])
