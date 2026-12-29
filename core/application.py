import logging
from logging.handlers import RotatingFileHandler
import sys
from pathlib import Path
from PySide6.QtCore import QStandardPaths, QSettings, QLockFile, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineProfileBuilder
from core import ROOT
from ui.profiles import ProfileManager
from time import monotonic


class GhaziXApplication(QApplication):
    revealed = Signal()

    def __init__(self, *, test_directory=None):
        super().__init__(sys.argv)
        self.setOrganizationName("GhaziX")
        self.setApplicationName("GhaziX")
        self.setApplicationVersion("1.0.0")
        directory = test_directory or Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
        directory.mkdir(parents=True, exist_ok=True)
        self.profile_lock = QLockFile(str(directory/"browser.lock"))
        self.profile_lock.setStaleLockTime(0)
        if not self.profile_lock.tryLock(0):
            QMessageBox.warning(None,"GhaziX","Profile unavailable. Close other GhaziX windows or check folder permissions.")
            raise SystemExit(1)
        logging.basicConfig(handlers=[RotatingFileHandler(directory / "startup.log", maxBytes=262144, backupCount=2)], level=logging.INFO)
        self.setStyleSheet((ROOT / "styles/dark_theme.qss").read_text())
        self._directory = directory
        self._temporary = bool(test_directory)
        self.profiles = ProfileManager(self,directory,self._temporary)
        self.settings = self.profiles.settings(self.profiles.initial)
        self.focusWindowChanged.connect(self._activated)
        self.window = self.intro = None
        self.startup_result = {}
        self._started = False

    def start(self):
        if self._started:
            return
        self._started = True
        self._clock = monotonic()
        path = ROOT/"Refrences/GhaziX-Raven-5s.mp4"
        self._reason = "disabled"
        if self.settings.value("startupAnimation",True,type=bool):
            self._reason = "missing"
            try:
                if path.is_file():
                    from ui.startup import StartupAnimation
                    self.intro = StartupAnimation(path)
                    self.intro.finished.connect(self._reveal)
                    self.intro.destroyed.connect(self._released)
                    self._reason = None
                    self.intro.start()
            except Exception:
                self._reason = "unavailable"
                if self.intro:
                    self.intro.deleteLater()
        QTimer.singleShot(0,self,self._prepare)

    def _released(self):
        self.intro = None

    def _prepare(self):
        try:
            self._create_window()
        except Exception as error:
            if self.intro:
                self.intro.hide()
            logging.error("Browser initialization failed (%s)",type(error).__name__)
            QMessageBox.critical(None,"GhaziX","Browser initialization failed. Check your profile and installation.")
            self.exit(1)
            return
        self.startup_result["constructed_ms"] = round((monotonic()-self._clock)*1000)
        if self._reason is not None:
            self._reveal(self._reason)
        else:
            self.window.setScreen(self.intro.screen())
            self.window.setAttribute(Qt.WA_ShowWithoutActivating)
            self.window.showMaximized()
            self.intro.raise_()
            self.intro.activateWindow()

    def _reveal(self,reason):
        self._reason = reason
        if self.intro:
            self.startup_result.update(self.intro.metrics)
        if self.window is None:
            return
        self.window.setAttribute(Qt.WA_ShowWithoutActivating,False)
        self.window.showMaximized()
        self.window.activateWindow()
        self.startup_result.update(reason=reason,reveal_ms=round((monotonic()-self._clock)*1000))
        self.revealed.emit()

    def _create_window(self):
        self.window = self.profiles.create(self.profiles.initial,self.settings)
        self.profile = self.window.profile
        logging.info("Browser initialized")

    def _activated(self,handle):
        if handle:
            for key,window in list(self.profiles.windows.items()):
                if window.windowHandle()==handle:
                    try:
                        if self.profiles.repo.startup()[0]!=key:
                            self.profiles.repo.select(key)
                    except Exception:
                        logging.warning("Could not remember profile selection")
                    break
