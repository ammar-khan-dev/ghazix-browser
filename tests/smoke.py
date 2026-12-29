"""Run with python -m tests.smoke in a desktop session."""
import sys
import time
from tempfile import TemporaryDirectory
from pathlib import Path
from PySide6.QtCore import QPoint, QSettings, Qt, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEngineProfile
from tests.site import site
from core import ROOT
from core.browser_engine import START
from database.database_manager import DatabaseManager
from ui.main_window import BrowserWindow


def until(check, seconds=12):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        QTest.qWait(60)
        if check():
            return
    raise AssertionError(check)


def js(code):
    result = []
    window.current().page().runJavaScript(code, 0, result.append)
    until(lambda: result)
    return result[0]


def key(code, mod=Qt.NoModifier):
    # Windows can move focus elsewhere during the 41-second animation.
    if not window.isActiveWindow():
        print("Reactivating test window before keyboard input", flush=True)
        window.raise_()
        window.activateWindow()
        QApplication.setActiveWindow(window)
        until(window.isActiveWindow)
    QTest.keyClick(app.focusWidget() or window, code, mod)
    QTest.qWait(120)


def smoke():
    window.show()
    window.activateWindow()
    first = window.current()
    until(lambda: first.url() == START and first.progress == 100 and first.title()=="New Tab")
    QTest.qWait(500)
    print("Home",js("document.body.innerText"),flush=True)
    assert js("document.links.length") == 6
    assert js("Array.from(document.images).every(i=>i.naturalWidth>0)")
    assert js("document.querySelector('time').textContent.length") > 0
    for width,height in [(1366,768),(1600,900),(1920,1080),(2560,1440),(1366,720)]:
        window.resize(width,height)
        QTest.qWait(300)
        assert js("document.body.scrollWidth<=innerWidth && document.body.scrollHeight<=innerHeight")
        until(lambda: js("Math.abs(anchor.x-(wordmark.getBoundingClientRect().right-16*anchor.scale))<1"))
        assert js("Math.abs(anchor.x-(wordmark.getBoundingClientRect().right-16*anchor.scale))<1")
    print("Layout OK",flush=True)
    if js("animationsEnabled") and "--quick" not in sys.argv:
        until(lambda: js("elapsed")>7, 14)
        window.grab().save(str(ROOT / "docs/verification/day3-smoke.png"))
        if "--cycle" in sys.argv:
            until(lambda: js("elapsed")>21, 25)
            until(lambda: js("elapsed")<4, 30)
            print("Cycle OK",flush=True)
    elif "--quick" not in sys.argv:
        window.grab().save(str(ROOT / "docs/verification/day3-smoke.png"))
    from unittest.mock import patch
    assert js("Array.from(document.links).slice(0,5).map(a=>a.hostname).join(',')")=="www.youtube.com,github.com,mail.google.com,chatgpt.com,drive.google.com"
    with patch("ui.browser_tab.QInputDialog.getText",side_effect=[("Example",True),("example.com",True)]):
        js("document.links[5].click()")
        until(lambda: js("document.links.length")==7)
        assert js("document.links[5].hostname")=="example.com"
    print("Custom shortcut OK",flush=True)
    key(Qt.Key_T, Qt.ControlModifier)
    assert window.tabs.count()==2
    second = window.current()
    until(lambda: second.title()=="New Tab")
    paused = js("elapsed")
    until(lambda: js("document.links.length")==7)
    window.tabs.moveTab(1,0)
    assert window.current() is second
    key(Qt.Key_Tab, Qt.ControlModifier)
    assert window.current() is first
    key(Qt.Key_W, Qt.ControlModifier)
    assert window.current() is second
    key(Qt.Key_L, Qt.ControlModifier)
    assert window.address.hasFocus()
    key(Qt.Key_Equal, Qt.ControlModifier)
    assert second.zoomFactor()>1
    key(Qt.Key_0, Qt.ControlModifier)
    assert second.zoomFactor()==1
    key(Qt.Key_F11)
    assert window.isFullScreen()
    key(Qt.Key_Escape)
    assert not window.isFullScreen()
    print("Tabs and keys OK",flush=True)
    with site() as url:

        window.address.setText(url)
        window.go()
        until(lambda: second.title()=="First page" and second.progress==100)
        until(lambda: not second.icon().isNull())
        assert window.tabs.tabText(0)=="First page"
        QTest.mouseClick(second.focusProxy(),Qt.LeftButton,Qt.NoModifier,QPoint(19,16))
        until(lambda: second.title()=="Second page" and second.progress==100)
        assert window.address.text().endswith("/second")
        assert second.history().canGoBack() and window.back.isEnabled()
        QTest.mouseClick(second.focusProxy(),Qt.LeftButton,Qt.NoModifier,QPoint(60,16))
        until(lambda: window.tabs.count()==2 and window.current().title()=="First page")
        assert second.title()=="Second page"
        window.close_tab(window.tabs.currentIndex())
        until(lambda: window.current() is second)
        print("New window link and independent pages OK",flush=True)
        window.back.click()
        until(lambda: second.title()=="First page")
        window.forward.click()
        until(lambda: second.title()=="Second page")
        key(Qt.Key_F5)
        until(lambda: second.progress==100)
        window.home()
        until(lambda: second.url()==START and second.title()=="New Tab")
        print("Local HTTP, JavaScript, favicon and navigation OK",flush=True)
    if "--online" in sys.argv:
        window.address.setText("https://example.com")
        window.go()
        until(lambda: second.title()=="Example Domain" or second.failed, 35)
        print("Example Domain",second.title()=="Example Domain",flush=True)
        assert second.title()=="Example Domain"
        if not second.failed:
            window.back.click()
            until(lambda: second.url()==START)
            window.forward.click()
            until(lambda: second.title()=="Example Domain")
            print("History OK",flush=True)
            window.home()
            until(lambda: second.url()==START and second.title()=="New Tab" and second.progress==100)
            js("document.querySelector('input').value='python oop programming';document.forms[0].requestSubmit()")
            until(lambda: "google.com" in second.url().host() or second.failed,25)
            print("Google navigation",second.url().host(),flush=True)
            assert "google.com" in second.url().host()
    second.setUrl(QUrl("http://127.0.0.1:1/"))
    until(lambda: second.failed and window.notice.isVisible())
    window.close_tab(0)
    until(lambda: window.tabs.count()==1 and window.current().title()=="New Tab")
    print("Failure and last tab OK",flush=True)


if __name__ == "__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory() as folder:
        path = Path(folder)
        profile = QWebEngineProfile(app)
        window = BrowserWindow(profile, DatabaseManager(path/"test.db"),
                               QSettings(str(path/"test.ini"),QSettings.IniFormat))
        try:
            smoke()
        finally:
            window.close()
            QTest.qWait(400)

