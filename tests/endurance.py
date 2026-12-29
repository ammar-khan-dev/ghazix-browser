"""Visible Windows test. Capture only the GhaziX HWND including its non-client frame."""
import ctypes as c
from ctypes import wintypes as wt
from time import monotonic,process_time
from tempfile import TemporaryDirectory
from pathlib import Path
import shiboken6
from PySide6.QtCore import QSettings,Qt,QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEngineProfile
from core import ROOT
from ui.main_window import BrowserWindow
from database.database_manager import DatabaseManager


def frame(window):
    user,gdi = c.windll.user32,c.windll.gdi32
    handle = wt.HWND(int(window.winId()))
    rect = wt.RECT()
    user.GetWindowRect(handle,c.byref(rect))
    width,height = rect.right-rect.left,rect.bottom-rect.top
    user.GetWindowDC.restype = gdi.CreateCompatibleDC.restype = wt.HDC
    gdi.CreateCompatibleBitmap.restype = gdi.SelectObject.restype = wt.HANDLE
    dc = wt.HDC(user.GetWindowDC(handle))
    copy = wt.HDC(gdi.CreateCompatibleDC(dc))
    bitmap = wt.HANDLE(gdi.CreateCompatibleBitmap(dc,width,height))
    old = wt.HANDLE(gdi.SelectObject(copy,bitmap))
    try:
        assert user.PrintWindow(handle,copy,2)
        gdi.SelectObject(copy,old)
        data = c.create_string_buffer(width*height*4)
        info = (c.c_int*10)(40,width,-height,1+(32<<16))
        assert gdi.GetDIBits(copy,bitmap,0,height,data,info,0)
        image = QImage(data.raw,width,height,QImage.Format_RGB32)
        image.save(str(ROOT/"docs/verification/windows-frame.png"))
        image.scaledToWidth(820).save(str(ROOT/".venv/frame-preview.png"))
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(copy)
        user.ReleaseDC(handle,dc)


def memory():
    stats = (c.c_size_t*10)()
    stats[0] = c.sizeof(stats)
    assert c.windll.psapi.GetProcessMemoryInfo(wt.HANDLE(-1),stats,c.sizeof(stats))
    return round(stats[2]/1048576,1)


class ObservedWindow(BrowserWindow):
    def closeEvent(self,event):
        print("close event, spontaneous =",event.spontaneous(),flush=True)
        super().closeEvent(event)


if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    folder = TemporaryDirectory(ignore_cleanup_errors=True)
    w = ObservedWindow(QWebEngineProfile(app),DatabaseManager(None),
                       QSettings(str(Path(folder.name)/"temp.ini"),QSettings.IniFormat))
    w.resize(min(1170,app.primaryScreen().availableGeometry().width()-30),
             min(730,app.primaryScreen().availableGeometry().height()-60))
    w.show()
    tab = w.current()
    start,cpu = monotonic(),process_time()
    closed = []
    batch = QTimer(w)
    def churn():
        closed.append(w.new_tab(blank=True))
        w.close_tab(w.tabs.currentIndex())
        if len(closed)%10==0:
            print("tabs",len(closed),"MiB",memory(),flush=True)
        if len(closed)==50:
            batch.stop()
            QTimer.singleShot(3500,w,w.close)
    batch.timeout.connect(churn)
    wraps = []
    previous = 0
    captured = False

    def observe(t):
        global previous,captured
        if not isinstance(t,(int,float)):
            return
        if previous>38 and t<3:
            wraps.append(monotonic()-start)
            print("wrap",wraps[-1],"working set MiB",memory(),flush=True)
        previous = t
        if not captured and t>7:
            captured = True
            frame(w)
            w.grab().save(str(ROOT/"docs/verification/day3-home.png"))
        if len(wraps)==2 and not closed:
            if not batch.isActive():
                batch.start(110)

    def poll():
        if tab.loaded:
            tab.page().runJavaScript("elapsed",0,observe)

    print("Starting working set MiB",memory(),flush=True)
    timer = QTimer(w)
    timer.timeout.connect(poll)
    timer.start(400)
    QTimer.singleShot(120000,w,w.close)
    app.exec()
    print("Cycles",len(wraps),"destroyed",sum(not shiboken6.isValid(t) for t in closed),
          "CPU seconds",round(process_time()-cpu,1),"elapsed",round(monotonic()-start,1),"MiB",memory(),flush=True)
    assert captured and len(wraps)>=2 and len(closed)==50 and all(not shiboken6.isValid(t) for t in closed)
