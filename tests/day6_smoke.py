"""Disposable native chat tests. No captured inference is synthesized."""
from tempfile import TemporaryDirectory
from pathlib import Path
import sys,time,json
import psutil
from PySide6.QtCore import QSettings,QTimer,QThreadPool,QUrl
from PySide6.QtGui import QTextDocument,QPdfWriter
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtTest import QTest
from ui.main_window import BrowserWindow
from tests.smoke import until
from tests.test_ai import Fake
from core import ROOT
from database.database_manager import DatabaseManager
from ghazi_ai.documents import PDFReader
from ghazi_ai.tasks import EXTRACT,redact

out = ROOT/("docs/day7" if "--day7" in sys.argv else "docs/verification" if "--verify" in sys.argv else "docs/day6")
if "--day9a" in sys.argv:
    out = ROOT/"docs/day9a/inference"
    out.mkdir(exist_ok=True)
if "--day8a" in sys.argv:
    out = ROOT/"docs/day8a"/("run"+str(int(sys.argv[-1])))
    out.mkdir(exist_ok=True)
if "--integrated" in sys.argv:
    out = ROOT/"docs/day7/integrated"
    out.mkdir(exist_ok=True)
example = "A class describes the attributes and methods of objects. A Book stores its title. A Library holds many Book objects. Encapsulation groups state with behavior."
def snap(name):
    QTest.qWait(550)
    assert w.grab().save(str(out/(name+".png")))


def test(w,folder):
    w.resize(1366,768)
    if "--real" in sys.argv:
        w.resize(1440,960)
    w.show()
    until(lambda:w.current().loaded)
    ai = w.ai
    panel = w.tools.show_ai()
    until(lambda:not ai.busy)
    assert panel.isVisible()
    print("Detected",ai.connected,sorted(ai.available),flush=True)
    snap("sidebar")
    w.tools.ai_tab()
    QTest.qWait(400)
    assert w.chat.ai is ai and w.chat.isVisible()
    until(lambda:not ai.busy)
    snap("chat")
    w.tools.settings("Ghazi AI")
    snap("settings")
    w.options.reject()
    w.tools.cyberlab()
    snap("cyberlab")
    w.lab.lesson(2)
    assert w.lab.module==2
    w.lab.begin(w.lab.data.quiz)
    for i in range(10):
        q = w.lab.game.current
        next(b for b in w.lab.choices if b.text()==(q.answer if i<8 else next(v for v in q.choices if v!=q.answer))).click()
        if i<9:
            w.lab.ask()
    w.lab.results()
    snap("scores")
    w.lab.dashboard()
    snap("cyberlab")
    w.lab.badges()
    snap("badges")
    w.close_tab(w.tabs.currentIndex())
    w.close_tab(w.tabs.currentIndex())
    ghost = w.tools.ghost()
    assert ghost.ai is None and ghost.panel.count()==1
    ghost.close()
    tab = w.current()
    from tests.site import site
    with site() as url:
        tab.setUrl(QUrl(url))
        until(lambda:tab.loaded and tab.title()=="First page")
        ready = []
        html = "<article><p>"+example+"</p><form>Excluded<input value='private'></form><div hidden>Hidden</div><textarea>Typed</textarea></article>"
        tab.page().runJavaScript("document.body.innerHTML="+json.dumps(html),0,ready.append)
        until(lambda:ready)
    result = []
    tab.page().runJavaScript(EXTRACT,1,result.append)
    until(lambda:result)
    assert result[0]==example,result[0]
    pdf = folder/"sample.pdf"
    writer = QPdfWriter(str(pdf))
    doc = QTextDocument()
    doc.setPlainText(example)
    doc.print_(writer)
    del writer
    job = PDFReader(str(pdf),1,1)
    data = []
    job.signals.result.connect(lambda value,error:data.append(value))
    QThreadPool.globalInstance().start(job)
    until(lambda:data)
    assert "Book" in data[0]
    print("Extraction, PDF, Ghost and tabs passed",flush=True)
    if "--real" in sys.argv:
        assert ai.model in ai.available
        w.tools.ai_tab()
        bench(ai,result[0],data[0])
    else:
        until(lambda:not ai.busy)
        fake = Fake()
        ai.provider = fake
        ai.available.add(ai.model)
        assert ai.send("Synthetic interface test")
        fake.receive({"message":{"content":"<b>plain</b>"}})
        QTest.qWait(120)
        assert panel.last.text()=="<b>plain</b>"
        ai.stop()
        assert fake.cancelled
        fake.cancelled = False
        ai.send("Shutdown test")
        w.close()
        assert fake.cancelled
        print("Mock cancellation and shutdown passed")


def bench(ai,page,pdf):
    rows = []
    for name,tool,language,value in [
        ("english","Chat","English","Explain a Python class in two sentences."),
        ("urdu","Chat","Roman Urdu","Encapsulation kia hoti hai? Explain briefly."),
        ("summary","Short summary","English",page),
        ("coding","Coding tutor","English","Give a short Python OOP example using Book."),
        ("study","Short notes","English",page),
        ("quiz","Quiz 5","English",page),
        ("pdf","Short summary","English",pdf),
        ("tutor","CyberLab tutor","English","Explain DNS resolution briefly.")]:
        ai.new()
        w.chat.tool.setCurrentText(tool)
        ai.change(aiLanguage=language,aiLength="2048" if name=="quiz" else "256",aiContext="4096" if name=="quiz" or "--day8a" in sys.argv else "2048")
        start = time.monotonic()
        beat = []
        timer = QTimer()
        timer.timeout.connect(lambda:beat.append(time.monotonic()))
        timer.start(100)
        psutil.cpu_percent()
        assert ai.send(value,tool,language)
        until(lambda:not ai.busy,300)
        timer.stop()
        end = time.monotonic()
        procs = [psutil.Process(),*psutil.Process().children(recursive=True)]
        def rss(processes):
            total = 0
            for p in processes:
                try:
                    total += p.memory_info().rss
                except psutil.Error:
                    continue
            return round(total/1048576,1)
        runtime = {}
        for proc in psutil.process_iter(["name"]):
            if "ollama" in (proc.info["name"] or "").lower():
                runtime[proc.pid] = proc
                try:
                    for child in proc.children(recursive=True):
                        runtime[child.pid] = child
                except psutil.Error:
                    continue
        times = [start,*beat,end]
        stats = dict(ai.stats,case=name,elapsed=end-start,cpu=psutil.cpu_percent(),
            gap=max(b-a for a,b in zip(times,times[1:])),browser=rss(procs),
            ollama=rss(runtime.values()),
            complete=ai.turns[-1]["complete"])
        rows.append(stats)
        print(stats,flush=True)
        (out/"metrics.json").write_text(json.dumps(rows,indent=2))
        snap(name)
        if name=="quiz" and ai.turns[-1]["complete"]:
            from PySide6.QtWidgets import QDialog
            def show_question():
                d = app.activeModalWidget()
                if isinstance(d,QDialog):
                    d.grab().save(str(out/"generated-quiz.png"))
                    d.reject()
            QTimer.singleShot(600,show_question)
            w.chat.quiz(ai.turns[-1])
    ai.unload()
    until(lambda:not ai.busy,30)


if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    profile = QWebEngineProfile(app)
    with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        w = BrowserWindow(profile,DatabaseManager(folder/"links.sqlite"),QSettings(tmp+"/prefs.ini",QSettings.IniFormat))
        try:
            test(w,folder)
        finally:
            import shiboken6
            if shiboken6.isValid(w):
                w.close()
            QTest.qWait(500)
            profile.deleteLater()
            QTest.qWait(200)

