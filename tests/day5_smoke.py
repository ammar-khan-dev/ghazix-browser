"""Windows native lab with synthetic answers in a disposable learning database."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import shiboken6
import psutil
from PySide6.QtWidgets import QApplication,QPushButton,QListWidget,QCheckBox,QComboBox,QTreeWidget,QLineEdit
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest
from core import ROOT
from database.database_manager import DatabaseManager
from ui.main_window import BrowserWindow
from tests.smoke import until
from tests.day2_smoke import js


def memory(stage):
    me = psutil.Process()
    main = me.memory_info().rss
    total = main
    for p in me.children(recursive=True):
        try:
            total += p.memory_info().rss
        except psutil.Error:
            pass
    print(stage,round(main/1048576,1),round(total/1048576,1),flush=True)


def run(w):
    w.resize(1366,768)
    w.show()
    first = w.current()
    until(lambda:first.loaded)
    memory("Home")
    shield = w.shield
    next(b for b in w.side.findChildren(QPushButton) if b.accessibleName()=="Ghazi CyberLab").click()
    lab = w.lab
    QTest.qWait(500)
    assert lab and lab.isVisible() and w.tabs.count()==2
    w.tools.cyberlab()
    assert lab is w.lab and w.tabs.count()==2
    assert js(first,"document.hidden")
    memory("Lab")
    for width,height in [(1600,900),(1920,1080),(2560,1440),(1366,768)]:
        w.resize(width,height)
        QTest.qWait(350)
        print("Size",w.width(),w.height(),"overflow",lab.area.horizontalScrollBar().maximum(),flush=True)
        assert w.width()==width and w.height()==height
        assert lab.area.horizontalScrollBar().maximum()==0

    memory("After resizing")

    def capture(name):
        QTest.qWait(600)
        assert lab.area.horizontalScrollBar().maximum()==0
        assert w.grab().save(str(ROOT/("docs/verification" if "--day7" in sys.argv else "docs/day5")/(name+".png")))

    def click(value):
        next(b for b in lab.choices if b.text()==value).click()

    lab.lesson(1)
    chart = lab.chart
    chart.rate = 2
    chart.clock.start(30)
    QTest.qWait(450)
    capture("network")
    until(lambda:not chart.clock.isActive(),13)
    assert lab.finish_button.isEnabled()
    lab.finish_button.click()
    lab.lesson(2)
    lab.chart.step = 3
    lab.chart.advanced.emit(3)
    capture("dns")
    lab.language.setCurrentIndex(1)
    lab.lesson(0)
    capture("urdu")
    lab.language.setCurrentIndex(0)
    def press(name):
        next(b for b in lab.area.widget().findChildren(QPushButton) if b.text()==name).click()
    for i in range(10):
        lab.lesson(i)
        QTest.qWait(100)
        pane = lab.area.widget()
        if i in (0,4,5,7):
            items = pane.findChild(QListWidget)
            for n in range(items.count()):
                items.setCurrentRow(n)
            if i==5:
                pane.findChild(QCheckBox).click()
            assert lab.finish_button.isEnabled()
        elif i in (1,2,3):
            press("Next →")
            assert lab.chart.step==1
            press("Restart")
            press("Play")
            QTest.qWait(100)
            press("Pause")
            assert lab.chart.phase>0 and not lab.chart.clock.isActive()
        elif i==6:
            click(lab.data.scenarios[0].answer)
            assert "S:0" in lab.store.tasks()
        elif i==8:
            press("Consistent copy")
            pane.findChild(QComboBox).setCurrentIndex(1)
            press("Different content")
            assert lab.finish_button.isEnabled()
        elif i==9:
            tree = pane.findChild(QTreeWidget)
            pane.findChild(QLineEdit).setText("Review")
            assert tree.topLevelItemCount()==2
            for n in range(2):
                tree.setCurrentItem(tree.topLevelItem(n))
            assert lab.finish_button.isEnabled()
            pane.findChild(QCheckBox).click()
            assert tree.topLevelItemCount()==1
        assert lab.area.horizontalScrollBar().maximum()==0
    lab.puzzle(7)
    capture("challenge")
    click(lab.data.challenges[7].answer)
    assert "C:7" in lab.store.tasks()
    lab.begin(lab.data.quiz)
    capture("quiz")
    for i in range(10):
        q = lab.game.current
        click(q.answer if i%4 else next(x for x in q.choices if x!=q.answer))
        if i<9:
            lab.ask()
    lab.results()
    assert lab.store.history()[0][:2]==(7,10)
    capture("results")
    lab.badges()
    capture("badges")
    lab.progress()
    capture("progress")
    lab.dashboard()
    capture("dashboard")
    lab.glossary()
    lab.labs()
    lab.challenges()
    lab.quiz()
    lab.begin(lab.data.quiz,True)
    lab.end = 0
    lab.countdown()
    assert lab.game.answers==[False]
    w.tools.settings()
    assert not lab.isVisible() and w.in_settings()
    w.tools.cyberlab()
    assert lab.isVisible() and not w.options.isVisible()
    w.close_tab(w.tabs.currentIndex())
    QTest.qWait(400)
    assert not shiboken6.isValid(lab)
    w.options.reject()
    until(lambda:w.current() is first and first.isVisible())
    t = js(first,"elapsed")
    until(lambda:js(first,"elapsed")!=t)
    memory("Before churn")
    for i in range(10):
        w.tools.cyberlab()
        assert w.lab.store.history()[0][:2]==(7,10)
        w.close_tab(w.tabs.currentIndex())
        QTest.qWait(120)
        if i in (4,9):
            memory(f"Churn {i+1}")
    assert w.shield is shield and not shield.activity.counts
    assert not (Path(w.db._path).parent/"vault.gxv").exists()
    ghost = w.tools.ghost()
    ghost.tools.cyberlab()
    assert ghost.lab is None
    ghost.close()
    QTest.qWait(900)
    memory("After 11 closes")
    import gc
    gc.collect()
    QTest.qWait(1000)
    memory("After garbage collection")
    w.tools.cyberlab()
    from unittest.mock import patch
    from PySide6.QtWidgets import QMessageBox
    with patch.object(QMessageBox,"question",return_value=QMessageBox.No):
        w.lab.reset()
        assert w.lab.store.tasks()
    with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        w.lab.reset()
        assert not w.lab.store.tasks() and not w.lab.store.history()
    print("CyberLab OK",flush=True)


if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    profile = QWebEngineProfile(app)
    with TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder = Path(name)
        w = BrowserWindow(profile,DatabaseManager(folder/"links.sqlite"),QSettings(str(folder/"p.ini"),QSettings.IniFormat))
        try:
            run(w)
        finally:
            w.close()
            QTest.qWait(400)
            profile.deleteLater()
            QTest.qWait(250)

