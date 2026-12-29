"""Native desktop QA with synthetic fixtures. No personal login or cloud requests."""
from tempfile import TemporaryDirectory
from pathlib import Path
import time,json,psutil
from PySide6.QtCore import Qt,QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from core import ROOT
from core.application import GhaziXApplication
from tests.test_ai import Fake
from tests.smoke import until
from tests.day2_smoke import js
from tests.site import site
from ghazi_ai.falcon import State
from ghazi_ai.provider import MODELS

import sys
out = ROOT/("docs/day9a/chat" if "--day9a" in sys.argv else "docs/day8e/chat" if "--day8e" in sys.argv else "docs/day8d")
out.mkdir(exist_ok=True)


def snap(widget,name):
    QTest.qWait(260)
    assert widget.isVisible() and widget.grab().save(str(out/(name+".png")))


def exercise(app,w):
    w.showNormal()
    w.resize(1366,768)
    until(lambda:w.current().loaded)
    ai = w.ai
    ai.provider = fake = Fake()
    ai.status = "Local Ollama • "+MODELS[0]
    ai.available = {MODELS[0]}
    ai.connected = True
    side = w.tools.show_ai()
    snap(w,"sidebar-d")
    side.switch_view()
    chat = w.chat
    falcon = chat.falcon
    assert chat.isVisible() and not side.isVisible()
    for width,height in [(1366,768),(1600,900),(1920,1080)]:
        w.resize(width,height)
        QTest.qWait(350)
        assert chat.prompt.width()<=chat.width() and chat.input.isVisible()
        snap(w,"welcome-"+str(width))
    w.resize(1366,768)
    assert falcon.state==State.IDLE
    proc=psutil.Process()
    def measure():
        cpu=sum(proc.cpu_times()[:2])
        start=time.monotonic()
        QTest.qWait(2000)
        return [round((sum(proc.cpu_times()[:2])-cpu)*100/(time.monotonic()-start)/psutil.cpu_count(),2),
                round(proc.memory_info().rss/2**20,1)]
    until(lambda:falcon.player and falcon.player.position()>2200,22)
    print("Video running",flush=True)
    snap(w,"wings")
    samples={"video":measure()}
    QTest.keyClicks(chat.input,"Explain encapsulation")
    QTest.qWait(450)
    assert falcon.state==State.LISTENING and not falcon.player and falcon.frame.isNull()
    snap(w,"listening")
    samples["listening"]=measure()
    QTest.keyClick(chat.input,Qt.Key_Return,Qt.ShiftModifier)
    assert chat.input.blockCount()==2
    QTest.keyClick(chat.input,Qt.Key_Return)
    assert ai.busy=="chat" and falcon.state==State.THINKING
    assert ai.model in fake.payload["messages"][0]["content"]
    fake.receive({"message":{"content":"**Encapsulation** keeps data and the methods that use it together."}})
    QTest.qWait(200)
    assert falcon.state==State.RESPONDING
    fake.receive({"message":{"content":"\n\nFor example, a bank account can expose a deposit method and validate each amount."},"done":True})
    fake.finish("")
    snap(w,"conversation")
    assert "Encapsulation" in chat.last.text()
    if "--day9b" in sys.argv:
        from unittest.mock import patch
        from PySide6.QtWidgets import QPushButton
        def click(label):
            next(b for b in chat.findChildren(QPushButton) if b.isVisible() and b.text()==label).click()
        with patch("ghazi_ai.panel.QApplication") as qt:
            click("Copy")
            qt.clipboard.return_value.setText.assert_called_once_with(ai.turns[-1]["output"])
        with patch("ghazi_ai.panel.confirm", return_value=True):
            click("Save note")
        assert list(ai.storage.notes())
    chat.regenerate()
    chat.submit_or_stop()
    assert fake.cancelled and not ai.busy
    chat.new_chat()
    menu = chat.build_menu()
    menu.popup(chat.more.mapToGlobal(chat.more.rect().bottomLeft()))
    snap(menu,"three-dots")
    next(a for a in menu.actions() if a.text()=="Reduced Motion").trigger()
    menu.close()
    assert ai.prefs.get("aiReduced") and not falcon.clock.isActive()
    chat.motion("aiReduced",False)
    w.showMinimized()
    QTest.qWait(350)
    assert not falcon.player and falcon.state==State.PAUSED
    w.showNormal()
    QTest.qWait(400)
    assert falcon.state==State.IDLE
    chat.switch_view()
    assert side.isVisible() and not falcon.player
    ai.check()
    fake.finish("unavailable")
    assert not ai.connected
    snap(w,"connection-failure")
    w.panel.hide()
    assert not side.falcon.clock.isActive() and not falcon.clock.isActive()
    samples["hidden"] = measure()
    (out/"falcon-performance.json").write_text(json.dumps(samples,indent=2))
    print(samples,flush=True)
    btn = w.profiles
    assert btn and not btn.account.provider.client()
    menu = btn.build_menu()
    menu.popup(btn.mapToGlobal(btn.rect().bottomLeft()))
    assert menu.grab().save(str(out/"profile-popup.png"))
    menu.close()
    editor = btn.editor("default")
    editor.show()
    snap(editor,"manage-profile")
    editor.reject()
    google = btn.google_entry()
    google.show()
    snap(google,"google-entry")
    google.reject()
    w.tools.settings("Profiles & Accounts")
    snap(w,"accounts-settings")
    w.options.reject()
    guest = btn.guest()
    assert guest.private and guest.profile.isOffTheRecord() and not guest.ai and not guest.profiles
    ghost = w.tools.ghost()
    assert ghost.profile!=guest.profile and not ghost.profiles and not ghost.ai
    guest.close()
    ghost.close()
    QTest.qWait(500)
    manager = app.profiles
    key = manager.repo.save("Research")
    w.prefs.update({"engine":"Bing"})
    w.db.bookmark("Sample","https://example.org/")
    w.ai.storage.save_note("Example note")
    with site() as url:
        w.current().setUrl(QUrl(url))
        until(lambda:w.current().title()=="First page")
        js(w.current(),"document.cookie='test=one';localStorage.setItem('a','first');true")
        other = manager.switch(key)
        until(lambda:other.current().loaded)
        assert other.profile!=w.profile and other.profile.cachePath()!=w.profile.cachePath()
        assert other.profile.persistentStoragePath()!=w.profile.persistentStoragePath()
        assert not other.db.bookmarks() and other.prefs.get("engine")=="Google"
        assert not list(other.ai.storage.notes())
        other.current().setUrl(QUrl(url))
        until(lambda:other.current().title()=="First page")
        assert js(other.current(),"document.cookie")=="" and js(other.current(),"localStorage.getItem('a')===null")
        assert manager.switch("default") is w
        other.close()
        until(lambda:key not in manager.windows)
    manager.repo.remove(key,manager.windows,True)
    print("Isolation, animation, profile switching and chat passed",flush=True)


if __name__=="__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as path:
        app = GhaziXApplication(test_directory=Path(path))
        app.settings.setValue("startupAnimation",False)
        app.start()
        until(lambda:app.window is not None)
        try:
            exercise(app,app.window)
        finally:
            for window in list(app.profiles.windows.values())+list(getattr(app,"ghosts",{}).values()):
                window.close()
            QTest.qWait(800)
