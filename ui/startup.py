"""One-shot silent, local-only startup video with bounded fallback."""
from time import monotonic
from PySide6.QtCore import Qt, QEvent, QTimer, QUrl, Signal, Slot, QPropertyAnimation
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout


class StartupAnimation(QWidget):
    finished = Signal(str)

    def __init__(self, path):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.setStyleSheet("background-color:black; border:none")
        self.setCursor(Qt.BlankCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self._path = path
        self._done = False
        self._player = None
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(lambda:self.finish("timeout"))

        self.metrics = {"frames":0}
        self._first = None

    def start(self):
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        QApplication.instance().installEventFilter(self)
        self.showFullScreen()
        self.activateWindow()
        self._timer.start(5000)
        QTimer.singleShot(0,self,self._load)

    @Slot()
    def _load(self):
        if self._done:
            return
        try:
            from PySide6.QtMultimedia import QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
            view = QVideoWidget(self)
            view.setAspectRatioMode(Qt.KeepAspectRatio)
            view.setFocusPolicy(Qt.NoFocus)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0,0,0,0)
            layout.addWidget(view)
            view.show()
            self._player = player = QMediaPlayer(self)
            player.setVideoOutput(view)
            player.setLoops(1)
            # No audio output is attached, even if a replacement file has audio.
            player.errorOccurred.connect(lambda *_:self.finish("error"))
            player.mediaStatusChanged.connect(self._status)
            view.videoSink().videoFrameChanged.connect(self._frame)
            player.setSource(QUrl.fromLocalFile(str(self._path)))
            if not self._done:
                self._timer.start(5000)
                player.play()
        except Exception:
            self.finish("unavailable")

    def _frame(self, frame):
        if self._done or not frame.isValid():
            return
        if self._first is None:
            self._first = monotonic()
            self.metrics["size"] = [frame.width(),frame.height()]
            self._timer.start(5300)
        self.metrics["frames"] += 1

    def _status(self,status):
        from PySide6.QtMultimedia import QMediaPlayer
        if status==QMediaPlayer.InvalidMedia:
            self.finish("invalid")
        elif status==QMediaPlayer.EndOfMedia:
            self.finish("ended")

    def eventFilter(self, watched, event):
        if event.type()==QEvent.KeyPress and event.key()==Qt.Key_Escape:
            self.finish("skipped")
            return True
        if event.type()==QEvent.ShortcutOverride and event.key()==Qt.Key_Escape:
            event.accept()
            return True
        return False

    def finish(self,reason):
        if self._done:
            return
        self._done = True
        QApplication.instance().removeEventFilter(self)
        self._timer.stop()
        if self._first is not None:
            self.metrics["playback_ms"] = round((monotonic()-self._first)*1000)
        if self._player:
            self.metrics["duration_ms"] = self._player.duration()
        self.finished.emit(reason)
        if reason=="ended" and self._first is not None:
            self._fade = QPropertyAnimation(self,b"windowOpacity",self)
            self._fade.setDuration(180)
            self._fade.setEndValue(0.)
            self._fade.finished.connect(self._dispose)
            self._fade.start()
        else:
            self._dispose()

    @Slot()
    def _dispose(self):
        self.hide()
        if self._player:
            self._player.stop()
            self._player.setVideoOutput(None)
        self.deleteLater()

    def closeEvent(self,event):
        self.finish("skipped")
        event.accept()
