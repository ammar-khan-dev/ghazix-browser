"""Profile-isolated rehearsal without Ollama discovery or requests to an external service."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QSettings,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtTextToSpeech import QTextToSpeech
from core import ROOT
from ui.main_window import BrowserWindow
from ui.reading import Reader
from tests.site import site
from tests.smoke import until
from database.database_manager import DatabaseManager
import shiboken6


def unavailable(provider,operation,payload,receive,finish):
    assert operation=="tags"
    finish("Local service unavailable.")


def check(w,url):
    w.show()
    until(lambda:w.current().loaded,30)
    tab = w.current()
    tab.setUrl(QUrl(url))
    until(lambda:tab.loaded and tab.title()=="First page",30)
    panel = w.tools.show_ai()
    until(lambda:"Setup required" in w.ai.status)
    assert not w.ai.connected and not w.ai.send("Synthetic offline message")
    assert tab.loaded and panel.isVisible()
    w.tools.cyberlab()
    assert w.lab and w.lab.isVisible()
    w.close_tab(w.tabs.currentIndex())
    assert w.current() is tab
    print("Absent runtime fallback, local navigation and CyberLab passed",flush=True)
    reader = w.desk.open(Reader,"Testing local Windows text to speech. "*15)
    reader.speech()
    engine = reader.engine
    if engine and engine.availableVoices():
        # Per-engine muted playback. No recording, system setting or input device.
        engine.setVolume(0)
        assert engine.volume()==0
        engine.say(reader.text)
        until(lambda:engine.state()==QTextToSpeech.Speaking)
        engine.pause()
        until(lambda:engine.state()==QTextToSpeech.Paused)
        engine.resume()
        until(lambda:engine.state()==QTextToSpeech.Speaking)
        engine.stop()
        until(lambda:engine.state()==QTextToSpeech.Ready)
        print("SAPI muted speaking, pause, resume, stop passed",flush=True)
    else:
        print("SAPI voices unavailable",flush=True)
    reader.close()


if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder,site() as url,patch(
        "ghazi_ai.manager.installed",return_value=False),patch("ghazi_ai.provider.OllamaProvider.request",unavailable):
        profile = QWebEngineProfile(app)
        w = BrowserWindow(profile,DatabaseManager(Path(folder)/"test.sqlite"),QSettings(folder+"/test.ini",QSettings.IniFormat))
        try:
            check(w,url)
        finally:
            w.close()
            until(lambda:not shiboken6.isValid(w))
            profile.deleteLater()
            QTest.qWait(400)

