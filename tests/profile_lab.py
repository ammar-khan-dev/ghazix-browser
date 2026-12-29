"""Measure lab ownership in a fixed-size disposable window, without forced GC."""
from tempfile import TemporaryDirectory
from pathlib import Path
from PySide6.QtCore import QSettings,QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
import shiboken6
from tests.day5_smoke import memory
from tests.smoke import until
from ui.main_window import BrowserWindow
from database.database_manager import DatabaseManager
from core import ROOT

if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory(ignore_cleanup_errors=True) as path:
        profile = QWebEngineProfile(app)
        w = BrowserWindow(profile,DatabaseManager(Path(path)/"links.sqlite"),QSettings(path+"/test.ini",QSettings.IniFormat))
        w.show()
        until(lambda:w.current().loaded)
        for i in range(21):
            if i:
                w.tools.cyberlab()
                lab,view = w.lab,w.current()
                lab.lesson(1)
                lab.chart.clock.start(30)
                QTest.qWait(120)
                w.close_tab(w.tabs.currentIndex())
                QTest.qWait(250)
                assert not shiboken6.isValid(lab) and not shiboken6.isValid(view)
            if i%5==0:
                memory((i,len(w.findChildren(QWebEngineView)),len(w.findChildren(QTimer)),sum(t.isActive() for t in w.findChildren(QTimer))))
        w.close()
        QTest.qWait(500)

