from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter,QColor,QPen
from PySide6.QtCore import Qt,QRectF


class Score(QWidget):
    def __init__(self,rows,ring=False):
        super().__init__()
        self.rows,self.ring = rows,ring
        self.setFixedHeight(104 if ring else 78)

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.ring:
            s,n = self.rows[0]
            rect = QRectF((self.width()-84)/2,10,84,84)
            p.setPen(QPen(QColor("#4c3342"),9))
            p.drawEllipse(rect)
            p.setPen(QPen(QColor("#ff3259"),9))
            p.drawArc(rect,1440,-round(5760*s/n))
            p.setPen(Qt.white)
            p.drawText(rect,Qt.AlignCenter,f"{s/n:.0%}")
        else:
            width = self.width()/len(self.rows)
            for i,(s,n) in enumerate(self.rows):
                h = 53*s/n
                p.fillRect(QRectF(i*width+4,75-h,width-8,h),QColor("#d51b42"))
                p.setPen(Qt.white)
                p.drawText(QRectF(i*width,54-h,width,22),Qt.AlignCenter,f"{s/n:.0%}")

