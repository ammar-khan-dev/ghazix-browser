"""Capture local classroom examples in an actual temporary browser window."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QUrl
from PySide6.QtTest import QTest
from core import ROOT
from core.application import GhaziXApplication
from core.local_fixture import site
from tests.day2_smoke import js
from tests.smoke import until


def snap(w,name):
    QTest.qWait(750)
    assert w.grab().save(str(ROOT/"docs/day9b/ui"/(name+".png")))


def exercise(w,folder):
    w.showMaximized()
    with site() as url:
        for i,title in enumerate(["The night sky","Observation log","Moon phases","Field guide"]):
            v = w.new_tab(blank=True)
            v.setUrl(QUrl(url+str(i)))
            until(lambda:v.loaded and v.title()=="Second page",35)
            script = """document.title='TITLE';
document.body.innerHTML=`
<style>
body{margin:0;background:#f4f0e7;color:#1c3544;font:18px Georgia}
header{display:flex;justify-content:space-between;align-items:center;padding:25px 6%;font:bold 15px Arial;letter-spacing:2px}
article{padding:6%;background:#112539;color:#fff;display:flex;align-items:center;justify-content:space-between}
small{font:13px Arial;letter-spacing:2px;color:#d9bb78}
h1{font-size:clamp(34px,5vw,82px);font-weight:400;margin:22px 0}
p{max-width:34em;line-height:1.55}
aside{width:22vw;height:22vw;border-radius:50%;background:radial-gradient(circle at 30% 25%,#fbebc7,#c4a873 60%,#645039);box-shadow:0 0 90px #dec28922;flex-shrink:0}
footer{padding:2% 6%}h2{font-size:30px;font-weight:400}a{color:#26667d}
</style>
<header>ASTRONOMY CLUB <span>STUDENT JOURNAL</span></header>
<article><section><small>FIELD NOTES &nbsp; / &nbsp; 04</small><h1>TITLE</h1>
<p>Observe the Moon at the same time each evening. Sketch the bright portion and record how its shape changes over a month.</p></section><aside></aside></article>
<footer><h2>What to record</h2><p>Note the date, time, cloud cover and position of the Moon relative to a familiar landmark.</p><a href="/next">Next observation →</a></footer>`;true"""
            assert js(v,script.replace("TITLE",title))
            until(lambda:v.title()==title)
            if not i:
                snap(w,"browsing")
        snap(w,"tabs")
        w.shield.change({"ask":False,"directory":str(folder)})
        manager = w.tools.downloads
        with patch("ui.downloads.confirm",return_value=True):
            v.page().download(QUrl(url+"favicon.ico"),"classroom-icon.png")
            until(lambda:bool(manager.jobs),20)
            request,path,item,_ = next(iter(manager.jobs.values()))
            until(lambda:request.isFinished() and path.exists(),25)
            assert path.read_bytes()==(ROOT/"assets/logos/gx.png").read_bytes()
        manager.show()
        manager.tree.clearSelection()
        manager.tree.setCurrentItem(None)
        manager.refresh()
        snap(manager,"downloads")
        manager.hide()


if __name__=="__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = GhaziXApplication(test_directory=Path(tmp))
        app.settings.setValue("startupAnimation",False)
        app.start()
        until(lambda:app.window is not None,30)
        try:
            exercise(app.window,Path(tmp))
        finally:
            app.window.close()
            QTest.qWait(600)

