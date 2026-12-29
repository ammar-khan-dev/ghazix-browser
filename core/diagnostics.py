"""Explicit local acceptance run. Only invoked with a fresh temporary profile."""
import json
import secrets
import tempfile
import time
import traceback
from pathlib import Path
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox, QInputDialog, QApplication
from core import ROOT


def until(predicate):
    deadline = time.monotonic()+20
    while not predicate():
        if time.monotonic()>deadline:
            raise TimeoutError
        QTest.qWait(50)


def verify(app, root, full):
    out = Path(tempfile.mkdtemp(prefix="GX-check-"))
    w = None
    results = {}

    def check(name, value):
        import shiboken6
        if not shiboken6.isValid(w.profile):
            raise RuntimeError(name)
        results[name] = bool(value)
        if not value:
            results.setdefault("failed",[]).append(name)

    def snap(name, widget=None):
        widget = widget or w
        QTest.qWait(450)
        if not widget.grab().save(str(out/(name+".png"))):
            raise OSError

    def exercise():
        try:
            tab = w.current()
            until(lambda:tab.loaded and tab.title()=="New Tab")
            def js(code):
                values = []
                tab.page().runJavaScript(code,values.append)
                until(lambda:values)
                return values[0]
            check("homepage", js("!!document.querySelector('input') && [...document.images].every(i=>i.naturalWidth>0)"))
            (out/"ready").write_text(str(time.time()))
            check("maximized",w.isMaximized())
            check("released",app.intro is None)
            QTest.qWait(4500)
            snap("homepage")
            if full:
                run_suite(w, tab, js, root, check, snap)
        except Exception as error:
            if __import__("sys").stderr:
                traceback.print_exc()
            results["error"] = [type(error).__name__,[x.lineno for x in traceback.extract_tb(error.__traceback__)]]
        finally:
            (out/"result.json").write_text(json.dumps(results,indent=2))
            for ghost in list(getattr(app,"ghosts",{}).values()):
                ghost.close()
            w.close()

    def ready():
        nonlocal w
        w = app.window
        results["startup"] = app.startup_result
        QTimer.singleShot(300,exercise)
    app.revealed.connect(ready)
    app.start()
    code = app.exec()
    return code or int("error" in results or "failed" in results or not results)


def run_suite(w, tab, js, root, check, snap):
    import hashlib
    from core.vault import Vault
    from core.address import ENGINES,destination
    from ui.reading import qr_image,Preview
    from ui.performance import CommandCenter,BrowserTaskManager,MemorySettings
    from ui.organizer import CommandPalette
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtCore import Qt
    import win32crypt
    d = w.desk

    def key(seq):
        w.activateWindow()
        QTest.qWait(120)
        QTest.keySequence(w,QKeySequence(seq))
        QTest.qWait(300)

    def accept():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog,QMessageBox):
            dialog.button(QMessageBox.Yes).click()
        elif isinstance(dialog,QInputDialog):
            dialog.accept()

    check("falcon",hashlib.sha256((ROOT/"homepage/animation.js").read_bytes()).hexdigest().upper()=="4D0EE15EDA099F0A757842E4C0B27438113B507A05A65C234717BB49ED59533C")
    check("flocks",js("typeof flock==='function' && flock.name==='flock' && getComputedStyle(cv).pointerEvents==='none'"))
    check("anchor",js("Math.abs(anchor.x-wordmark.getBoundingClientRect().right+16*anchor.scale)<1"))
    w.showNormal()
    QTest.qWait(600)
    for width,height in ((1600,900),(1920,1080),(2560,1440),(1366,768)):
        w.resize(width,height)
        QTest.qWait(500)
        if w.width()!=width:
            w.resize(width,height)
            QTest.qWait(600)
        check(f"{width} ({w.width()}x{w.height()})",w.width()==width and w.height()==height and js("document.querySelector('#word').getBoundingClientRect().right<=innerWidth"))
        snap(str(width))

    key("F11")
    check("F11",w.isFullScreen())
    key("Escape")
    check("Escape",not w.isFullScreen())
    w.showMaximized()
    key("Ctrl+T")
    check("Ctrl+T",len(w.views())==2)
    key("Ctrl+W")
    check("Ctrl+W",len(w.views())==1)
    key("Ctrl+Shift+S")
    until(lambda:d.second and d.second.loaded)
    check("Ctrl+Shift+S",d.second.owner is w and d.second.loaded)
    w.address.setFocus()
    key("F6")
    check("F6",d.second.hasFocus())
    d.close_split()
    for seq,kind in [("Ctrl+Shift+P",CommandPalette),("Ctrl+Shift+A",CommandPalette),
                     ("Shift+Esc",BrowserTaskManager),("Ctrl+Shift+K",CommandCenter)]:
        key(seq)
        dialog = next((x for x in w.findChildren(kind) if x.isVisible()),None)
        check(seq,dialog is not None)
        if kind is CommandCenter:
            snap("center",dialog)
            for mode in ("Gaming","Battery","Balanced"):
                dialog.select(mode)
                check(mode,w.memory.name==mode)
        dialog.close()
        QTest.qWait(250)
    memory = d.open(MemorySettings)
    check("memory settings",memory.isVisible())
    memory.close()
    QTimer.singleShot(250,accept)
    d.start_focus()
    check("focus",d.focus.isActive())
    w.escape()
    d.toggle_vertical()
    tab.group = "Class"
    d.sync()
    check("vertical groups",d.vertical.isVisible() and tab.group=="Class")
    d.toggle_vertical()
    d.spaces.add("Study")
    d.switch_space("Study")
    check("workspace",w.current().space=="Study")
    d.switch_space("Main")
    d.activate(tab)
    if not w.panel.isVisible():
        w.toggle_panel()
    w.panel.setCurrentIndex(0)
    check("shield",w.shield.interceptor.policy.match("ads.doubleclick.net","example.org")=="Ad")
    check("dashboard",w.panel.dashboard.isVisible())
    snap("shield")
    w.tools.show_ai()
    w.ai.check()
    until(lambda:not w.ai.busy)
    check("AI tags response",w.ai.connected or "Ollama" in w.ai.status)
    check("AI panel",w.panel.chat.isVisible())
    snap("ai")
    w.toggle_panel()
    for i in range(3):
        w.tools.cyberlab()
        w.lab.lesson(1)
        if not i:
            snap("cyberlab")
        check(f"lab {i}",w.lab.isVisible())
        d.close(w.current())
        w.tools.settings()
        check(f"settings {i}",w.options.isVisible())
        d.close(w.current())
        d.open(CommandCenter).close()
        ghost = w.tools.ghost()
        until(lambda:ghost.current().loaded)
        check(f"ghost {i}",ghost.profile.isOffTheRecord() and ghost.profile!=w.profile and not ghost.ai)
        if not i:
            snap("ghost",ghost)
        ghost.close()
        QTest.qWait(600)
    vault = Vault(root/"sample.gxv")
    password = secrets.token_urlsafe(24)
    vault.setup(password)
    vault.lock()
    vault.unlock(password)
    check("vault",vault.box is not None)
    vault.lock()
    blob = win32crypt.CryptProtectData(b"sample",None,None,None,None,0)
    check("DPAPI",win32crypt.CryptUnprotectData(blob,None,None,None,0)[1]==b"sample")
    check("search",all(destination("sample text",engine=k).toString().startswith(v) for k,v in ENGINES.items()))
    d.activate(tab)
    from core.local_fixture import site
    with site() as url:
        w.prefs.update({"history":True})
        key("Ctrl+L")
        check("Ctrl+L",w.address.hasFocus())
        w.address.setText(url)
        QTest.keyClick(w.address,Qt.Key_Return)
        until(lambda:tab.title()=="First page" and tab.loaded)
        check("navigation",tab.url().toString()==url)
        w.db.bookmark("Sample",url)
        check("bookmark",w.db.bookmarks(url))
        check("history",w.db.visits())
        check("QR",not qr_image(tab.url()).isNull())
        QTimer.singleShot(250,accept)
        d.capture()
        until(lambda:w.findChildren(Preview))
        preview = w.findChildren(Preview)[0]
        check("preview",not preview.preview.result().isNull())
        preview.close()
        tab.setUrl(QUrl(url+"second"))
        until(lambda:tab.title()=="Second page")
        tab.back()
        until(lambda:tab.title()=="First page")
        tab.forward()
        until(lambda:tab.title()=="Second page")
        done = []
        tab.loadFinished.connect(done.append)
        tab.reload()
        until(lambda:done)
        check("back forward reload",done[-1])
        pdf = root/"sample.pdf"
        tab.page().printToPdf(str(pdf))
        until(lambda:pdf.exists() and pdf.stat().st_size>0)
        doc = QPdfDocument(w)
        doc.load(str(pdf))
        check("pdf",doc.pageCount()>0)
        doc.close()
        w.shield.change({"ask":False,"directory":str(root)})
        prompt = QTimer(w)
        def confirm_sample():
            box = QApplication.activeModalWidget()
            if isinstance(box,QMessageBox) and str(root) in box.text() and "127.0.0.1" in box.text():
                prompt.stop()
                accept()
        prompt.timeout.connect(confirm_sample)
        prompt.start(100)
        tab.page().download(QUrl(url+"favicon.ico"),"sample.png")
        until(lambda:w.tools.downloads.jobs)
        request,path,*_ = next(iter(w.tools.downloads.jobs.values()))
        until(lambda:request.isFinished() and path.exists())
        check("download",path.read_bytes()==(ROOT/"assets/logos/gx.png").read_bytes())
        w.tools.downloads.hide()
        other = w.new_tab(blank=True)
        other.setUrl(QUrl(url))
        until(lambda:other.loaded and other.title()=="First page")
        d.close(other)
        key("Ctrl+Shift+T")
        until(lambda:w.current().title()=="First page")
        check("Ctrl+Shift+T",w.current()!=tab)
        d.close(w.current())
        count = len(w.views())
        for _ in range(50):
            view = w.new_tab(blank=True)
            view.setUrl(QUrl(url))
            until(lambda:view.loaded and view.title()=="First page")
            d.close(view)
            QTest.qWait(75)
        check("50 tabs",len(w.views())==count)
