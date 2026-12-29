"""Native, silent rendering of the supplied clean footage, excluding baked-in type."""
from enum import Enum, auto
from math import sin,cos,pi
from time import monotonic
from PySide6.QtCore import Qt,QTimer,QUrl,QRectF,QEvent,QPointF
from PySide6.QtGui import QImage,QPainter,QColor,QLinearGradient,QRadialGradient
from PySide6.QtWidgets import QWidget
from core import ROOT

MEDIA = ROOT/"Refrences/Ghazi-AI-Source"


class State(Enum):
    IDLE = auto()
    LISTENING = auto()
    THINKING = auto()
    RESPONDING = auto()
    PAUSED = auto()


class FalconAnimationController(QWidget):
    still = None

    def __init__(self,chat):
        super().__init__(chat)
        self.chat = chat
        self.state = State.PAUSED
        self.compact = False
        self.player = self.sink = None
        self.frame = QImage()
        self.clock = QTimer(self,interval=60)
        self.clock.timeout.connect(self.tick)
        self.epoch = monotonic()
        self.last_reply = 0
        self.failed = False
        self.motion = False
        self.blend = 0
        self.setMinimumHeight(50)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        chat.w.installEventFilter(self)

    def eventFilter(self,obj,event):
        if event.type()==QEvent.WindowStateChange:
            QTimer.singleShot(0,self,self.sync)
        return False

    def showEvent(self,event):
        if FalconAnimationController.still is None:
            FalconAnimationController.still = QImage(str(MEDIA/"falcon.webp"))
        self.sync()

    def hideEvent(self,event):
        self.stop()

    def stop(self):
        self.state = State.PAUSED
        self.clock.stop()
        self.release()
        self.frame = QImage()
        self.blend = 0

    def release(self):
        if self.player:
            self.player.stop()
            self.player.setVideoSink(None)
            self.player.deleteLater()
            self.player = self.sink = None

    def sync(self):
        if not self.isVisible() or self.chat.w.isMinimized():
            self.stop()
            return
        ai = self.chat.ai
        motion = ai.prefs.get("aiFalcon") and not (ai.prefs.get("aiReduced") or ai.prefs.get("reduced"))
        if ai.busy=="chat":
            state = State.RESPONDING if ai.turns and ai.turns[-1]["output"] else State.THINKING
            self.last_reply = monotonic()
        elif self.chat.input.toPlainText().strip():
            state = State.LISTENING
        elif ai.turns and self.last_reply and monotonic()-self.last_reply<8:
            state = State.RESPONDING
        else:
            state = State.IDLE
        if self.state==state and self.motion==motion:
            return
        self.state,self.motion = state,motion
        self.epoch = monotonic()
        self.release()
        if not motion:
            self.blend = 0
            self.frame = QImage()
        if motion or state==State.RESPONDING:
            # No painting is needed during the static response hold.
            self.clock.start(500 if not motion else 60)
        else:
            self.clock.stop()
        self.update()

    def play(self):
        try:
            from PySide6.QtMultimedia import QMediaPlayer,QVideoSink
            self.player = QMediaPlayer(self)
            self.sink = QVideoSink(self.player)
            self.sink.videoFrameChanged.connect(self.receive)
            self.player.setVideoSink(self.sink)
            self.player.errorOccurred.connect(self.failure)
            self.player.setPlaybackRate(.5)
            self.player.setSource(QUrl.fromLocalFile(str(MEDIA/"falcon.mp4")))
            if self.player:
                self.player.play()
        except Exception:
            self.failure()

    def failure(self,*_):
        self.failed = True
        self.release()
        self.blend = 0
        self.update()

    def receive(self,frame):
        if self.sender()==self.sink and frame.isValid() and self.state==State.IDLE:
            self.frame = frame.toImage()
            self.blend = 1
            self.update()

    def tick(self):
        t = monotonic()-self.epoch
        if self.state==State.RESPONDING and not self.chat.ai.busy and monotonic()-self.last_reply>=8:
            self.sync()
        if self.state==State.RESPONDING and not self.blend and self.compact:
            if self.clock.interval()!=500:
                self.clock.start(500)
            return
        if self.state==State.IDLE and self.motion:
            if 5<=t<25 and not self.player and not self.failed:
                self.play()
            if t>=25:
                self.release()
                self.blend = max(0,self.blend-.2)
            if t>=30:
                self.epoch = monotonic()
        else:
            self.blend = max(0,self.blend-.25)
            if not self.blend and self.state==State.LISTENING:
                self.clock.stop()
        if not self.blend:
            self.frame = QImage()
        self.update()

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),Qt.black)
        if self.still is None:
            return
        p.setRenderHints(QPainter.SmoothPixmapTransform|QPainter.Antialiasing)
        width,height = self.width(),self.height()
        scale = min(height/508,width/(730 if width<550 else 1190))
        target = QRectF((width-1280*scale)/2,height-508*scale,1280*scale,508*scale)
        source = QRectF(0,60,1280,508)
        if self.compact:
            scale = min(height/220,width/425)
            target = QRectF((width-1280*scale)/2,0,1280*scale,height)
            source = QRectF(0,104,1280,height/scale)
        if self.blend<1:
            p.drawImage(target,self.still,source)
        if self.blend and not self.frame.isNull():
            p.setOpacity(self.blend)
            p.drawImage(target,self.frame,source)
            p.setOpacity(1)
        t = monotonic()-self.epoch
        if self.motion and self.state==State.THINKING:
            for x in (619,673):
                eye = QPointF(target.x()+x*scale,target.y()+(182-source.y())*scale)
                glow = QRadialGradient(eye,22*scale)
                glow.setColorAt(0,QColor(255,12,28,int(130+65*sin(t*3))))
                glow.setColorAt(1,Qt.transparent)
                p.setPen(Qt.NoPen)
                p.setBrush(glow)
                p.drawEllipse(eye,22*scale,22*scale)
        if self.motion and not self.compact:
            p.setPen(Qt.NoPen)
            for i in range(20):
                x = (i*.618)%1
                if .36<x<.64:
                    continue
                y = (i*.353-t*.026)%1
                p.setBrush(QColor(245,39,58,int(105+70*sin(i+t))))
                p.drawEllipse(QPointF(width*x+5*cos(i+t),height*y),1.2,1.2)
        for line in [(target.left(),0,target.right(),0),(0,target.top(),0,target.bottom())]:
            fade = QLinearGradient(*line)
            fade.setColorAt(0,Qt.black)
            fade.setColorAt(.12,Qt.transparent)
            fade.setColorAt(.88,Qt.transparent)
            fade.setColorAt(1,Qt.black)
            p.fillRect(self.rect(),fade)
        p.end()
