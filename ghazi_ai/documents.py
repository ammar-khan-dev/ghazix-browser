from PySide6.QtCore import QObject,Signal,QRunnable,QThreadPool
from PySide6.QtPdf import QPdfDocument
from threading import Event


class PDFSignals(QObject):
    progress = Signal(int)
    result = Signal(str,str)


class PDFReader(QRunnable):
    def __init__(self,path,start,end):
        super().__init__()
        self.path,self.start,self.end = path,start,end
        self.cancelled = Event()
        self.signals = PDFSignals()

    def run(self):
        doc = QPdfDocument(None)
        try:
            if doc.load(self.path)!=QPdfDocument.Error.None_:
                self.signals.result.emit("","Cannot read this PDF. Check encryption or file format.")
                return
            last = min(self.end,doc.pageCount())
            if self.start>last:
                self.signals.result.emit("","Page range outside this PDF.")
                return
            value = ""
            for i in range(self.start-1,last):
                if self.cancelled.is_set():
                    return
                value += doc.getAllText(i).text()+"\n"
                self.signals.progress.emit(int(100*(i-self.start+2)/(last-self.start+1)))
                if len(value)>16000:
                    break
            if not self.cancelled.is_set():
                self.signals.result.emit(value[:16000],"Text truncated at 16,000 characters." if len(value)>16000 else
                                         ("" if value.strip() else "No extractable text. OCR unavailable."))
        except Exception:
            self.signals.result.emit("","PDF extraction failed.")
        finally:
            doc.close()

