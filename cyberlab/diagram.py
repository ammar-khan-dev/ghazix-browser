from math import cos,sin,pi
from PySide6.QtCore import Qt,QPointF,QRectF,QTimer,Signal
from PySide6.QtGui import QPainter,QPen,QColor,QRadialGradient,QFont
from PySide6.QtWidgets import QWidget


class Diagram(QWidget):
    advanced = Signal(int)

    def __init__(self,rows,motion):
        super().__init__()
        self.setMinimumHeight(182)
        self.routes = [row[0].split(">") for row in rows]
        self.nodes = list(dict.fromkeys(x for route in self.routes for x in route))
        self.step = 0
        self.phase = 0
        self.rate = 1
        self.motion = motion
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.advance)

    def advance(self):
        self.phase += self.rate/65
        if self.phase>=1:
            self.phase = 0
            if self.step+1==len(self.routes):
                self.clock.stop()
                self.phase = 1
            else:
                self.step += 1
            self.advanced.emit(self.step)
        if self.motion:
            self.update()

    def hideEvent(self,event):
        self.clock.stop()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y = self.height()/2
        p.fillRect(self.rect(),QColor("#101017"))
        p.setPen(QColor("#302631"))
        for x in range(12,self.width(),20):
            for j in range(10,self.height(),20):
                p.drawPoint(x,j)
        points = {n:QPointF((i+.5)*self.width()/len(self.nodes),y) for i,n in enumerate(self.nodes)}
        a,b = [points[k] for k in self.routes[self.step]]
        p.setPen(QPen(QColor("#ff3354"),2,Qt.DashLine))
        p.drawLine(a,b)
        for name,pos in points.items():
            selected = pos in (a,b)
            p.save()
            p.translate(pos)
            glow = QRadialGradient(0,0,68)
            glow.setColorAt(0,QColor("#aa133a" if selected else "#40394e"))
            glow.setColorAt(1,Qt.transparent)
            p.fillRect(QRectF(-70,-70,140,140),glow)
            p.setBrush(QColor("#22131d" if selected else "#171720"))
            p.setPen(QPen(QColor("#ff415e" if selected else "#595566"),1.6))
            p.drawRoundedRect(QRectF(-50,-32,100,64),12,12)
            if name in ("Browser","Client"):
                p.drawRoundedRect(QRectF(-12,-23,24,17),3,3)
                p.drawLine(-12,-17,12,-17)
                p.drawPoint(-8,-20)
            elif name=="Router":
                p.drawLine(-13,-13,13,-13)
                p.drawLine(13,-13,7,-19)
                p.drawLine(-13,-13,-7,-7)
                p.drawLine(0,-23,0,-3)
            elif name in ("DNS","Resolver","Root","TLD"):
                p.drawEllipse(QPointF(0,-14),10,10)
                p.drawEllipse(QPointF(0,-14),5,10)
                p.drawLine(-10,-14,10,-14)
            else:
                for v in (-20,-12):
                    p.drawRoundedRect(QRectF(-12,v,24,6),2,2)
                    p.drawPoint(7,v+3)
            p.setPen(Qt.white)
            p.drawText(QRectF(-50,0,100,26),Qt.AlignCenter,name)
            p.restore()
        p.setBrush(QColor("#ff4a68"))
        p.setPen(Qt.white)
        p.drawEllipse(a+(b-a)*(self.phase if self.motion else .5),6,6)
        p.drawText(QRectF(0,4,self.width(),30),Qt.AlignCenter,"   →   ".join(self.routes[self.step]))


class Emblem(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(220,158)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(110,79)
        for ring in range(3):
            last = None
            for j in range(7):
                t = pi*j/3+pi/6
                v = QPointF(cos(t),sin(t))*(43+15*ring)
                p.setPen(QPen(QColor(["#ff526b","#b82c4b","#882340"][ring]),2))
                if last is not None:
                    p.drawLine(last,v)
                last = v
                p.drawEllipse(v,3,3)
        p.setPen(Qt.white)
        p.setFont(QFont("Consolas",22,QFont.Bold))
        p.drawText(QRectF(-43,-30,86,60),Qt.AlignCenter,">_")

