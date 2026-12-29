"""Disposable native UI and process-tree checks. Never touches the system clipboard."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import Mock
import psutil
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox
from PySide6.QtCore import QTimer,QUrl
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtTest import QTest
from core import ROOT
from core.vault import generate
from database.database_manager import DatabaseManager
from tests.smoke import until
from tests.day2_smoke import js
from ui.main_window import BrowserWindow
from ui.vault import VaultDialog, Clipboard
from ui.checkup import Checkup

import sys
out = ROOT/("docs/verification" if "--day7" in sys.argv else "docs/day4")
out.mkdir(exist_ok=True)
start = monotonic()


def sample(label):
    me = psutil.Process()
    main = me.memory_info().rss
    total = main
    renderer = 0
    cpu = sum(me.cpu_times()[:2])
    for p in me.children(recursive=True):
        try:
            rss = p.memory_info().rss
            total += rss
            cpu += sum(p.cpu_times()[:2])
            if "--type=renderer" in p.cmdline():
                renderer += rss
        except psutil.Error:
            continue
    print(label,*(round(x/1048576,1) for x in (main,renderer,total)),
          "live CPU",round(cpu,1),"elapsed",round(monotonic()-start,1),flush=True)


def exercise(w,folder):
    w.show()
    until(lambda:w.current().loaded)
    first = w.current()
    sample("home")
    v = VaultDialog(w,folder/"vault.gxv")
    v.show()
    key = generate(26,[True]*4)
    v.master.setText(key)
    v.repeat.setText(key)
    v.authenticate()
    until(lambda:v.future is None)
    assert v.pages.currentIndex()==1,v.status.text()
    for i,title in enumerate(["Design studio","Research archive","Workshop notes","Course portal"]):
        v.editor(i==2)
        v.fields["title"].setText(title)
        v.fields["category"].setText("University" if i else "Projects")
        if i!=2:
            v.password.setText(generate(24,[True]*4))
        else:
            v.notes.setPlainText("Disposable note")
        v.favorite.setChecked(i==1)
        v.save()
        until(lambda:v.future is None)
        assert len(v.store.entries)==i+1,v.status.text()
    QTest.qWait(400)
    assert v.grab().save(str(out/"vault.png"))
    v.nav.setCurrentRow(5)
    until(lambda:v.future is None)
    assert "3 logins" in v.summary.text()
    v.nav.setCurrentRow(3)
    assert v.items.count()==1
    v.edit()
    assert v.notes.toPlainText()=="Disposable note"
    board = Mock()
    board.text.return_value = "dummy"
    sequence = [1]
    clip = Clipboard(w,board,lambda:sequence[0])
    clip.put("dummy",15)
    assert clip.timer.interval()==15000
    sequence[0]+=1
    clip.timer.timeout.emit()
    board.clear.assert_not_called()
    clip.put("dummy",30)
    clip.timer.timeout.emit()
    board.clear.assert_called_once()
    v.timeout.setCurrentIndex(0)
    v.last = monotonic()-31
    v.check()
    assert v.closed and not v.notes.toPlainText() and not v.store.entries and v.store.box is None
    print("Vault, health, note, clipboard ownership and idle lock OK",flush=True)
    reopened = VaultDialog(w,folder/"vault.gxv")
    reopened.show()
    reopened.master.setText(key)
    reopened.authenticate()
    until(lambda:reopened.future is None)
    assert reopened.items.count()==4
    reopened.search.setText("Workshop")
    assert reopened.items.count()==1
    reopened.edit()
    reopened.notes.setPlainText("Updated dummy")
    reopened.save()
    until(lambda:reopened.future is None)
    assert reopened.store.entries[2].notes=="Updated dummy"
    reopened.lock_button.click()
    assert reopened.closed and not reopened.store.entries
    def choose_duration():
        box = app.activeModalWidget()
        if isinstance(box,QMessageBox):
            choice = box.findChild(QComboBox)
            if choice and choice.isVisible():
                choice.setCurrentText("Session")
                for button in box.buttons():
                    if box.buttonRole(button)==QMessageBox.AcceptRole:
                        button.click()
                        return
            box.reject()
    QTimer.singleShot(300,choose_duration)
    QTimer.singleShot(3000,lambda:app.activeModalWidget().reject() if app.activeModalWidget() else None)
    assert first.policy.decide(QUrl("https://example.invalid"),"Geolocation")
    assert w.shield.displayed()["https://example.invalid Geolocation"]=="Allow • Session"
    w.shield.remember("https://example.invalid","Geolocation","Ask")
    print("Native unlock, search, edit, manual lock and permission duration OK",flush=True)
    check = Checkup(w)
    check.show()
    QTest.qWait(350)
    assert check.grab().save(str(out/"checkup.png"))
    check.close()
    w.tools.settings("Appearance")
    QTest.qWait(350)
    assert w.grab().save(str(out/"settings.png"))
    w.options.reject()
    tab = w.new_tab()
    until(lambda:tab.loaded)
    QTest.qWait(500)
    elapsed = js(first,"elapsed")
    QTest.qWait(1200)
    assert js(first,"document.hidden") and js(first,"elapsed")==elapsed
    ghost = w.tools.ghost()
    until(lambda:ghost.current().loaded)
    sample("two windows")
    try:
        VaultDialog(ghost,folder/"vault.gxv")
    except PermissionError:
        pass
    else:
        raise AssertionError
    ghost.close()
    for i in range(20):
        w.new_tab(blank=True)
        w.close_tab(w.tabs.currentIndex())
        QTest.qWait(120)
    QTest.qWait(1500)
    sample("after churn")
    print("Ghost refusal, inactive animation and captures OK",flush=True)


if __name__=="__main__":
    app = QApplication([])
    app.setStyleSheet((ROOT/"styles/dark_theme.qss").read_text())
    with TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder = Path(name)
        profile = QWebEngineProfile(app)
        w = BrowserWindow(profile,DatabaseManager(folder/"test.db"),QSettings(str(folder/"prefs.ini"),QSettings.IniFormat))
        try:
            exercise(w,folder)
        finally:
            w.close()
            QTest.qWait(500)
            profile.deleteLater()
            QTest.qWait(250)

