"""Local reader, speech and user-initiated image previews."""
import html
from math import ceil
import shiboken6
from PySide6.QtCore import Qt,QRect
from PySide6.QtGui import QImage,QPixmap
from PySide6.QtWidgets import (QLabel,QTextBrowser,QSpinBox,QComboBox,QMessageBox,
    QFileDialog,QApplication,QInputDialog,QRubberBand)
from core.sessions import approved
from ghazi_ai.tasks import EXTRACT,sensitive
from ui.performance import Surface,line,button,caption
from ui.library import confirm


def read(w,selection=""):
    tab = w.current()
    before = tab.url()
    if w.internal() or sensitive(before):
        QMessageBox.information(w,"Reader","Open an ordinary article first.")
        return
    def done(text):
        if not shiboken6.isValid(w) or w.current() is not tab or tab.url()!=before:
            return
        if text and text.strip():
            w.desk.open(Reader,text[:16000])
        else:
            QMessageBox.information(w,"Reader","No readable article or a protected form was found.")
    if selection:
        done(selection)
    else:
        tab.page().runJavaScript(EXTRACT.replace("return chunks.join(' ')","return chunks.join('\\n')"),1,done)


class Reader(Surface):
    def __init__(self,w,text):
        super().__init__(w,f"Reader    /    {ceil(len(text.split())/210)} min at 210 words per minute",920,625)
        self.text = text
        self.engine = None
        self.article = QTextBrowser()
        self.article.setOpenExternalLinks(False)
        self.article.setStyleSheet("background:#121219;border:0;padding:18px;color:#eeeef3")
        row = line(self.box)
        self.fields = []
        for title,start,low,high in [("Font px",19,12,40),("Line %",155,100,220),("Width",720,340,1400)]:
            caption(row,title)
            value = QSpinBox()
            value.setRange(low,high)
            value.setValue(start)
            value.valueChanged.connect(self.render)
            row.addWidget(value)
            self.fields.append(value)
        button(row,"Exit",self.close)
        body = line(self.box)
        body.addStretch()
        body.addWidget(self.article,1)
        body.addStretch()
        self.box.setStretchFactor(body,1)
        self.render()
        self.voicebar = line(self.box)
        self.start = button(self.voicebar,"Local speech options",self.speech)
        caption(self.box,"Up to 16,000 characters • Select text here to read an excerpt.")
        self.finished.connect(self.stop)

    def render(self):
        size,height,width = [x.value() for x in self.fields]
        self.article.setMaximumWidth(width)
        data = html.escape(self.text).replace("\n","<br>")
        self.article.setHtml(f'<p style="font-size:{size}px;line-height:{height}%">{data}</p>')

    def speech(self):
        from PySide6.QtTextToSpeech import QTextToSpeech
        if "sapi" not in QTextToSpeech.availableEngines():
            self.start.setText("Windows SAPI unavailable")
            return
        if self.engine is not None:
            self.engine.stop()
            self.engine.deleteLater()
        self.engine = QTextToSpeech("sapi",self)
        self.speech_status = caption(self.box,"Local Windows speech ready") if not hasattr(self,"speech_status") else self.speech_status
        self.engine.stateChanged.connect(self.speech_changed)
        voices = self.engine.availableVoices()
        if not voices:
            self.start.setText("No installed SAPI voices for this locale")
            return
        self.start.hide()
        picker = QComboBox()
        picker.addItems([v.name() for v in voices])
        self.voicebar.addWidget(picker)
        rate = QSpinBox()
        rate.setRange(-100,100)
        rate.setSuffix("% rate")
        self.voicebar.addWidget(rate)
        def speak():
            self.engine.stop()
            self.engine.setVoice(voices[picker.currentIndex()])
            self.engine.setRate(rate.value()/100)
            self.engine.say(self.article.textCursor().selectedText() or self.text)
        button(self.voicebar,"Read",speak)
        button(self.voicebar,"Pause",self.engine.pause)
        button(self.voicebar,"Resume",self.engine.resume)
        button(self.voicebar,"Stop",self.engine.stop)

    def speech_changed(self,state):
        self.speech_status.setText("Windows speech unavailable" if state.name=="Error" else "Windows speech • "+state.name)

    def stop(self,*args):
        if self.engine:
            self.engine.stop()


class Crop(QLabel):
    def __init__(self,pixmap):
        super().__init__()
        self.original = pixmap
        self.setPixmap(pixmap.scaled(800,410,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.setFixedSize(self.pixmap().deviceIndependentSize().toSize())
        self.band = QRubberBand(QRubberBand.Rectangle,self)
        self.anchor = None

    def mousePressEvent(self,event):
        self.anchor = event.position().toPoint()
        self.band.setGeometry(QRect(self.anchor,self.anchor))
        self.band.show()

    def mouseMoveEvent(self,event):
        if self.anchor is not None:
            self.band.setGeometry(QRect(self.anchor,event.position().toPoint()).normalized().intersected(self.rect()))

    def result(self):
        if not self.band.isVisible():
            return self.original
        area = self.band.geometry()
        x,y = self.original.width()/self.width(),self.original.height()/self.height()
        return self.original.copy(round(area.x()*x),round(area.y()*y),max(1,round(area.width()*x)),max(1,round(area.height()*y)))


class Preview(Surface):
    def __init__(self,w,pixmap,title,region=False):
        super().__init__(w,title,850,555)
        self.preview = Crop(pixmap)
        self.box.addWidget(self.preview,0,Qt.AlignCenter)
        if region:
            caption(self.box,"Drag on the preview for a region. Without a selection the full image is used.")
        else:
            self.preview.setAttribute(Qt.WA_TransparentForMouseEvents)
        row = line(self.box)
        button(row,"Save PNG",self.save)
        button(row,"Copy image",lambda:QApplication.clipboard().setPixmap(self.preview.result()))
        button(row,"Cancel",self.close)

    def save(self):
        path,_ = QFileDialog.getSaveFileName(self,"Save image","GhaziX.png","PNG (*.png)")
        if path and not self.preview.result().save(path,"PNG"):
            QMessageBox.warning(self,"Save","Could not write the image.")


def qr_image(url):
    import zxingcpp
    if not approved(url) or len(url.toString())>1200:
        raise ValueError
    code = zxingcpp.create_barcode(url.toString(),zxingcpp.BarcodeFormat.QRCode)
    data = memoryview(code.to_image(scale=6))
    h,w = data.shape
    return QImage(data.tobytes(),w,h,w,QImage.Format_Grayscale8).copy()


def website_qr(w):
    url = w.current().url()
    if w.internal() or not approved(url):
        QMessageBox.information(w,"QR","Use a public HTTP(S) address without private paths, queries or fragments. Query parameters can contain secrets.")
        return
    if confirm(w,"Generate QR only if this address contains no private data or authentication links?\n"+url.toString()):
        try:
            w.desk.open(Preview,QPixmap.fromImage(qr_image(url)),"Website QR")
        except (ValueError,RuntimeError,OverflowError):
            QMessageBox.warning(w,"QR","This address cannot be encoded.")


def permitted(w,whole):
    return (not w.private and not w.internal() and not w.desk.second and w.current().loaded
            and not sensitive(w.current().url()) and not QApplication.activeModalWidget()
            and (not whole or (not w.panel.isVisible() and not w.tools.find.isVisible())))


def capture(w):
    choice,ok = QInputDialog.getItem(w,"Capture visible content","Review for private data before capturing.",
            ["Website or region","Browser or region • hide side panel first"],0,False)
    if not ok:
        return
    whole = choice.startswith("Browser")
    tab = w.current()
    url = tab.url()
    def done(safe):
        if not shiboken6.isValid(w):
            return
        if not safe or w.current() is not tab or tab.url()!=url or not permitted(w,whole):
            QMessageBox.information(w,"Screenshot","Protected surface. Use a normal public page without password fields, frames or split view.")
            return
        w.desk.open(Preview,(w if whole else tab).grab(),"Screenshot preview",True)
    if permitted(w,whole):
        tab.page().runJavaScript("!document.querySelector('input[type=password],iframe,object,embed')",1,done)
    else:
        done(False)

