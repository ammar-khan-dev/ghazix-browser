from datetime import datetime
from math import sin,cos
from time import monotonic
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer
from PySide6.QtGui import QPainter,QColor,QPen,QIcon,QConicalGradient,QPainterPath,QLinearGradient,QRadialGradient
from PySide6.QtWidgets import (QWidget,QDialog,QLabel,QPushButton,QVBoxLayout,QHBoxLayout,
    QComboBox,QTreeWidget,QTreeWidgetItem,QToolTip,QCheckBox,QScrollArea)
from core import ROOT
from core.shield import host
from ui.library import confirm


class Switch(QCheckBox):
    def __init__(self,text):
        super().__init__(text)
        self.setMinimumHeight(34)
        self.setStyleSheet("QCheckBox::indicator{width:0;height:0} QCheckBox{padding-right:48px;spacing:0}")
        self.setCursor(Qt.PointingHandCursor)

    def hitButton(self,point):
        return self.rect().contains(point)

    def paintEvent(self,event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x,y = self.width()-41,(self.height()-21)/2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#e91828" if self.isChecked() else "#424247"))
        p.drawRoundedRect(QRectF(x,y,39,21),11,11)
        p.setBrush(Qt.white)
        p.drawEllipse(QPointF(x+(28 if self.isChecked() else 11),y+10.5),8,8)


class Radar(QWidget):
    def __init__(self,w):
        super().__init__()
        self.w = w
        self.setMinimumHeight(92)
        self.setMouseTracking(True)
        self.shield = QIcon(str(ROOT/"assets/icons/shield.svg"))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.dots = []
        self._points_key = None
        self.moving = False
        w.shield.activity.changed.connect(self.invalidate)

    def invalidate(self):
        self._points_key = None
        self.dots.clear()
        self.update()

    def showEvent(self,event):
        self.motion()

    def tick(self):
        if not self.visibleRegion().isEmpty() and not self.window().isMinimized():
            self.update()

    def motion(self):
        get = self.w.prefs.get
        self.moving = (not hasattr(self.w,"memory") or not self.w.memory.mode.quiet) and get("animations") and not get("reduced") and get("effects")
        self.timer.stop()
        if self.moving and self.isVisible() and not self.w.isMinimized():
            self.timer.start(34)
        self.update()

    def hideEvent(self,event):
        self.timer.stop()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        height = self.height()-21
        center = QPointF(self.width()/2,height/2)
        radius = min(self.width(),height)/2-4
        glow = QRadialGradient(center,radius*1.3)
        glow.setColorAt(0,QColor("#650817"))
        glow.setColorAt(1,Qt.transparent)
        p.fillRect(self.rect(),glow)
        angle = monotonic()*1.1 if self.moving else -1
        p.setBrush(QColor("#19090c"))
        p.setPen(QPen(QColor("#69121a"),1))
        for factor in (1,.75,.5):
            p.drawEllipse(center,radius*factor,radius*factor)
        beam = QConicalGradient(center,-angle*57.296)
        beam.setColorAt(0,QColor(255,0,24,125))
        beam.setColorAt(.23,Qt.transparent)
        beam.setColorAt(1,Qt.transparent)
        p.setBrush(beam)
        p.setPen(Qt.NoPen)
        p.drawEllipse(center,radius,radius)
        p.setPen(QPen(QColor("#ff313b"),1.4))
        p.drawLine(center,center+QPointF(cos(angle),sin(angle))*radius)
        p.setBrush(QColor("#120608"))
        p.drawEllipse(center,radius*.34,radius*.34)
        size = int(radius*(.46+.024*sin(angle*3)))
        self.shield.paint(p,int(center.x()-size/2),int(center.y()-size/2),size,size)
        key = (self.width(),self.height())
        if self._points_key != key:
            self._points_key = key
            self.dots.clear()
            for i,(stamp,kind,domain,_) in enumerate(self.w.shield.activity.events):
                if kind not in ("Ad","Tracker"):
                    continue
                theta = stamp*1.7+i*2.4
                point = center+QPointF(cos(theta),sin(theta))*(radius*(.46+.48*(i%11)/10))
                self.dots.append((point,f"{kind} • {domain} • {datetime.fromtimestamp(stamp):%H:%M:%S}"))
                if len(self.dots)>=60:
                    break
        for point,label in self.dots:
            p.setBrush(QColor("#ff3643" if label.startswith("Ad ") else "#fff1e9"))
            p.drawEllipse(point,3,3)
        if not self.dots:
            p.setPen(QColor("#baa9aa"))
            p.drawText(self.rect(),Qt.AlignBottom|Qt.AlignHCenter,"No events")

    def mouseMoveEvent(self,event):
        for point,label in self.dots:
            if (point-event.position()).manhattanLength()<9:
                QToolTip.showText(event.globalPosition().toPoint(),label,self)
                return
        QToolTip.hideText()


class Graph(QWidget):
    def __init__(self,activity,selector):
        super().__init__()
        self.activity,self.selector = activity,selector
        self.setFixedHeight(90)
        self.setMouseTracking(True)
        self.series = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        selector.currentIndexChanged.connect(self.advance)
        self.coalesce = QTimer(self,singleShot=True)
        self.coalesce.timeout.connect(self.advance)
        activity.changed.connect(self.schedule)

    def schedule(self):
        if self.isVisible() and not self.window().isMinimized() and not self.coalesce.isActive():
            self.coalesce.start(150)

    def advance(self):
        if not self.isVisible() or self.window().isMinimized():
            self.timer.stop()
            self.coalesce.stop()
            return
        seconds = self.selector.currentData()
        values = [self.activity.graph(seconds,kind=k) for k in ("Ad","Tracker")]
        if values!=self.series:
            self.series = values
            self.update()
        if any(map(any,values)):
            if not self.timer.isActive():
                self.timer.start(1000)
        else:
            self.timer.stop()

    def showEvent(self,event):
        self.advance()

    def hideEvent(self,event):
        self.timer.stop()
        self.coalesce.stop()

    def paintEvent(self,event):
        seconds = self.selector.currentData()
        if not self.series:
            self.series = [[0]*48,[0]*48]
        peak = max(map(max,self.series))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        width = self.width()-36
        p.setPen(QColor("#aaaaaa"))
        p.drawText(0,16,str(peak))
        p.drawText(0,64,"0")
        p.drawText(32,84,{60:"−60 s",600:"−10 min",0:"Start"}[seconds])
        p.drawText(self.width()-36,84,"Now")
        p.setPen(QColor("#493337"))
        p.drawLine(32,61,self.width(),61)
        if not peak:
            p.setPen(QColor("#bbbaba"))
            p.drawText(self.rect(),Qt.AlignCenter,"No blocked requests")
            return
        for values,tint in zip(self.series,("#ff263b","#ffb375")):
            path = QPainterPath()
            path.moveTo(32,61)
            for i,value in enumerate(values):
                path.lineTo(32+i*width/47,61-48*value/peak)
            fill = QLinearGradient(0,12,0,61)
            fill.setColorAt(0,QColor("#80"+tint[1:]))
            fill.setColorAt(1,Qt.transparent)
            area = QPainterPath(path)
            area.lineTo(width+32,61)
            p.fillPath(area,fill)
            p.setPen(QPen(QColor(tint),1.7))
            p.drawPath(path)

    def mouseMoveEvent(self,event):
        if self.series:
            i = min(47,max(0,round((event.position().x()-32)*47/max(1,self.width()-36))))
            QToolTip.showText(event.globalPosition().toPoint(),
                f"Interval {i+1}/48 • Ads (red) {self.series[0][i]} • Trackers (gold) {self.series[1][i]}",self)


class Timeline(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.setWindowTitle("Ghazi Shield • Session activity")
        self.resize(800,520)
        self.activity = w.shield.activity
        layout = QHBoxLayout(self)
        self.radar = Radar(w)
        self.radar.setMinimumWidth(250)
        layout.addWidget(self.radar)
        column = QVBoxLayout()
        layout.addLayout(column,1)
        column.addWidget(QLabel("Activity   /   Most recent 500 events"))
        self.log = QTreeWidget()
        self.log.setHeaderLabels(["Time","Event","Host","Reason"])
        column.addWidget(self.log)
        clear = QPushButton("Clear activity and counters")
        clear.clicked.connect(lambda:confirm(self,"Clear this window's activity and counts?") and self.activity.clear())
        column.addWidget(clear)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.activity.changed.connect(self.schedule)
        self.refresh()

    def showEvent(self,event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def schedule(self):
        if self.isVisible() and not self.timer.isActive():
            self.timer.start(200)

    def refresh(self):
        self.log.clear()
        for stamp,kind,domain,reason in self.activity.events:
            item = QTreeWidgetItem(self.log,[datetime.fromtimestamp(stamp).strftime("%H:%M:%S"),kind,domain,reason])
            item.setToolTip(3,reason)
        if not self.activity.events:
            QTreeWidgetItem(self.log,["","No activity"])


class Dashboard(QScrollArea):
    def __init__(self,w):
        super().__init__()
        self.w = w
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        page = QWidget()
        self.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12,4,12,6)
        layout.setSpacing(3)
        self.radar = Radar(w)
        layout.addWidget(self.radar,1)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setStyleSheet("font-size:18px;font-weight:600")
        layout.addWidget(self.status)
        self.site = QLabel()
        self.site.setAlignment(Qt.AlignCenter)
        self.site.setStyleSheet("color:#bababa")
        layout.addWidget(self.site)
        line = QHBoxLayout()
        layout.addLayout(line)
        self.stats = {}
        for kind in ("Ad","Tracker"):
            card = QLabel()
            card.setAlignment(Qt.AlignCenter)
            card.setStyleSheet("background:#1b1516;border:1px solid #392428;border-radius:10px;padding:6px")
            self.stats[kind] = card
            line.addWidget(card)
        selector = QComboBox()
        for label,seconds in [("Last 60 seconds",60),("Last 10 minutes",600),("This session",0)]:
            selector.addItem(label,seconds)
        layout.addWidget(selector)
        self.graph = Graph(w.shield.activity,selector)
        layout.addWidget(self.graph)
        self.switches = {}
        for key,label in [("ads","Block ads"),("trackers","Block trackers"),("site","Filter this host")]:
            toggle = Switch(label)
            toggle.clicked.connect(lambda checked,k=key:self.toggle(k,checked))
            self.switches[key] = toggle
            layout.addWidget(toggle)
        for name,fn in [("Site controls",lambda:w.tools.settings("Website Permissions")),
                        ("Privacy dashboard",lambda:w.tools.dialog(Timeline(w)))]:
            btn = QPushButton(name)
            btn.setStyleSheet("QPushButton{border:1px solid #a51722;background:#27090c;padding:8px} QPushButton:hover{background:#541016}")
            btn.clicked.connect(fn)
            layout.addWidget(btn)
        self.pending = QTimer(self)
        self.pending.setSingleShot(True)
        self.pending.timeout.connect(self.refresh)
        w.shield.activity.changed.connect(self.schedule)
        self.refresh()

    def schedule(self):
        if self.isVisible() and not self.pending.isActive():
            self.pending.start(100)

    def showEvent(self,event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self,event):
        self.pending.stop()
        super().hideEvent(event)

    def toggle(self,key,value):
        if key=="site":
            self.w.shield.exception(self.name,not value)
        else:
            self.w.shield.change({key:value})
        self.refresh()
        if self.name and confirm(self,"Reload this page to apply filtering to already loaded resources?"):
            self.w.current().reload()

    def refresh(self):
        engine = self.w.shield
        policy = engine.interceptor.policy
        self.name = host(self.w.current().url().host()) if self.w.current() else ""
        excluded = self.name in engine.exceptions
        active = bool(policy.ads or policy.trackers)
        state = "Filtering active" if active else "Filtering off"
        self.status.setText(state if engine.ready else "Rules unavailable")
        self.site.setText(self.site.fontMetrics().elidedText(self.name or "Internal page",Qt.ElideMiddle,215))
        self.site.setToolTip(self.name)
        for kind,card in self.stats.items():
            card.setText(f"<b style='font-size:18px'>{engine.activity.counts[kind]}</b><br>{kind}s blocked")
        for key,toggle in self.switches.items():
            toggle.setEnabled(engine.ready and (key!="site" or bool(self.name and active)))
            toggle.setChecked((bool(self.name) and not excluded and active) if key=="site" else bool(getattr(policy,key)))
        if engine.ready and active and excluded:
            self.status.setText("Host excepted")
