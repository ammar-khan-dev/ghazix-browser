"""Native-only vault. One dialog per session, closed on lock."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import ctypes
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton,
    QSpinBox, QStackedWidget, QVBoxLayout, QWidget, QMessageBox)
from core import ROOT
from core.vault import Entry, LEVELS, Vault, generate, health, strength
from ui.library import actions, confirm

pool = ThreadPoolExecutor(max_workers=2)
TIMEOUTS = [30, 60, 300, 600, 900]


class Clipboard(QObject):
    """Track the Windows clipboard change number, never retain the copied text."""
    def __init__(self, parent, board=None, sequence=None):
        super().__init__(parent)
        self.board = board or QApplication.clipboard()
        self.sequence = sequence or ctypes.windll.user32.GetClipboardSequenceNumber
        self.token = None
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.clear)
        QApplication.instance().aboutToQuit.connect(self.clear)

    def put(self, text, seconds):
        self.board.setText(text)
        self.token = self.sequence() if self.board.text() == text else None
        self.timer.start(seconds*1000)

    def clear(self):
        self.timer.stop()
        if self.token and self.sequence() == self.token:
            self.board.clear()
        self.token = None


def secret():
    field = QLineEdit()
    field.setEchoMode(QLineEdit.Password)
    field.setContextMenuPolicy(Qt.NoContextMenu)
    field.setDragEnabled(False)
    return field


def label(text):
    widget = QLabel(text)
    widget.setWordWrap(True)
    widget.setTextFormat(Qt.PlainText)
    return widget


class VaultDialog(QDialog):
    def __init__(self, window, path):
        if window.private:
            raise PermissionError
        super().__init__(window)
        self.setObjectName("vault")
        self.setWindowTitle("Ghazi Vault")
        self.resize(920, 640)
        self.prefs = window.prefs
        self.store = Vault(path)
        self.clip = Clipboard(self)
        self.future = None
        self.closed = False
        self.last = monotonic()
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.complete)
        self.idle = QTimer(self)
        self.idle.timeout.connect(self.check)
        self.idle.start(500)
        QApplication.instance().installEventFilter(self)
        self.finished.connect(self.lock)
        QApplication.instance().aboutToQuit.connect(self.lock)
        root = QVBoxLayout(self)
        root.setContentsMargins(24,20,24,18)
        top = QHBoxLayout()
        root.addLayout(top)
        icon = QLabel()
        icon.setPixmap(QIcon(str(ROOT/"assets/icons/vault.svg")).pixmap(36,36))
        top.addWidget(icon)
        title = QLabel("Ghazi Vault")
        title.setStyleSheet("font-size:25px;font-weight:600")
        top.addWidget(title)
        top.addStretch()
        self.lock_button = QPushButton("Lock now")
        self.lock_button.clicked.connect(self.reject)
        self.lock_button.hide()
        top.addWidget(self.lock_button)
        self.pages = QStackedWidget()
        root.addWidget(self.pages,1)
        self.status = label("")
        self.status.setStyleSheet("color:#ff8991;padding:5px")
        root.addWidget(self.status)
        auth = QWidget()
        self.pages.addWidget(auth)
        auth_layout = QVBoxLayout(auth)
        auth_layout.addStretch()
        self.setup = not self.store.path.exists()
        self.master = secret()
        self.repeat = secret()
        self.feedback = label("")
        auth_layout.addWidget(label("Create a master password • 12+ characters, Strong or better. No recovery is available."
                                    if self.setup else "Enter your master password to unlock this local vault."))
        auth_layout.addWidget(self.master)
        if self.setup:
            self.repeat.setPlaceholderText("Confirm master password")
            auth_layout.addWidget(self.repeat)
            auth_layout.addWidget(self.feedback)
        show = QCheckBox("Show for 8 seconds")
        show.clicked.connect(lambda checked:self.reveal([self.master,self.repeat],checked,show))
        auth_layout.addWidget(show)
        submit = QPushButton("Create vault" if self.setup else "Unlock")
        submit.setObjectName("primary")
        submit.clicked.connect(self.authenticate)
        submit.setDefault(True)
        auth_layout.addWidget(submit)
        auth_layout.addStretch()
        self.submit = submit
        self.build()
        self.estimate = QTimer(self, singleShot=True)
        self.estimate.timeout.connect(self.rate)
        for field in (self.master,self.password,self.new):
            field.textChanged.connect(lambda:self.estimate.start(300))
        self.master.setFocus()
        self.master.returnPressed.connect(self.authenticate)
        self.repeat.returnPressed.connect(self.authenticate)

    def build(self):
        body = QWidget()
        self.pages.addWidget(body)
        layout = QHBoxLayout(body)
        left = QVBoxLayout()
        layout.addLayout(left)
        self.nav = QListWidget()
        self.nav.setFixedWidth(180)
        self.nav.addItems(["All items","Logins","Favorites","Secure notes","Password generator",
                           "Password health","Vault settings"])
        left.addWidget(self.nav)
        self.nav.setCurrentRow(0)
        self.nav.currentRowChanged.connect(self.section)
        self.content = QStackedWidget()
        layout.addWidget(self.content,1)
        def page():
            widget = QWidget()
            widget.setObjectName("card")
            self.content.addWidget(widget)
            return QVBoxLayout(widget)
        listing = page()
        self.search = QLineEdit(placeholderText="Search titles, categories, usernames and notes")
        self.search.textChanged.connect(self.refresh)
        listing.addWidget(self.search)
        self.items = QListWidget()
        self.items.itemDoubleClicked.connect(lambda *_:self.edit())
        listing.addWidget(self.items)
        actions(listing,[("New login",lambda:self.editor(False)),("New note",lambda:self.editor(True)),
                         ("Edit",self.edit),("Delete",self.delete)])
        actions(listing,[("Copy username",lambda:self.copy_value("username")),
                         ("Copy password",lambda:self.copy_value("password"))])
        edit = page()
        self.form = QFormLayout()
        edit.addLayout(self.form)
        self.fields = {}
        for key,name in [("title","Title"),("category","Category"),("url","Website"),
                         ("username","Username"),("password","Password")]:
            self.fields[key] = secret() if key=="password" else QLineEdit()
            self.form.addRow(name,self.fields[key])
        self.password = self.fields["password"]
        self.rating = label("")
        self.form.addRow(self.rating)
        self.show_pass = QCheckBox("Reveal for 8 seconds")
        self.show_pass.clicked.connect(lambda checked:self.reveal([self.password],checked,self.show_pass))
        self.form.addRow(self.show_pass)
        self.notes = QPlainTextEdit(placeholderText="Secure notes")
        edit.addWidget(self.notes,1)
        self.favorite = QCheckBox("Favorite")
        edit.addWidget(self.favorite)
        self.dates = label("")
        edit.addWidget(self.dates)
        actions(edit,[("Cancel",self.back),("Save item",self.save)])
        gen = page()
        gen.addWidget(label("Password generator"))
        self.length = QSpinBox()
        self.length.setRange(12,128)
        self.length.setValue(24)
        gen.addWidget(self.length)
        self.flags = []
        for text in ("Uppercase","Lowercase","Numbers","Symbols","Exclude ambiguous characters"):
            box = QCheckBox(text)
            box.setChecked(True)
            gen.addWidget(box)
            self.flags.append(box)
        self.generated = secret()
        self.generated.setReadOnly(True)
        gen.addWidget(self.generated)
        actions(gen,[("Regenerate",self.randomize),("Reveal",lambda:self.reveal([self.generated])),
                     ("Copy",lambda:self.put(self.generated.text())),("Use in login",self.use)])
        gen.addStretch()
        report = page()
        self.summary = label("")
        report.addWidget(self.summary)
        self.findings = QListWidget()
        report.addWidget(self.findings)
        report.addWidget(label("Use a unique generated password for each login. Estimates use the first 72 characters and cannot guarantee security."))
        settings = page()
        self.timeout = QComboBox()
        self.timeout.addItems(["30 seconds","1 minute","5 minutes","10 minutes","15 minutes"])
        self.timeout.setCurrentIndex(TIMEOUTS.index(self.prefs.get("vaultTimeout")) if self.prefs.get("vaultTimeout") in TIMEOUTS else 2)
        self.timeout.currentIndexChanged.connect(lambda i:self.prefs.update({"vaultTimeout":TIMEOUTS[i]}))
        settings.addWidget(label("Lock after inactivity"))
        settings.addWidget(self.timeout)
        self.seconds = QComboBox()
        self.seconds.addItems(["15","30","60"])
        self.seconds.setCurrentText(str(self.prefs.get("clipTimeout")))
        self.seconds.currentTextChanged.connect(lambda v:self.prefs.update({"clipTimeout":int(v)}))
        settings.addWidget(label("Clear vault button copies after this many seconds. Clipboard history, sync and manual selection copies are outside this control."))
        settings.addWidget(self.seconds)
        self.old,self.new,self.again = secret(),secret(),secret()
        for field,text in zip((self.old,self.new,self.again),("Current password","New master • 12+ characters","Confirm new password")):
            field.setPlaceholderText(text)
            settings.addWidget(field)
        self.change_rating = label("")
        settings.addWidget(self.change_rating)
        actions(settings,[("Change master password",self.rotate)])
        actions(settings,[("Encrypted vault backup",self.backup),("Restore vault",self.restore)])
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def eventFilter(self,obj,event):
        if event.type() in (QEvent.KeyPress,QEvent.MouseButtonPress,QEvent.Wheel,QEvent.MouseMove):
            if isinstance(obj,QWidget) and (obj is self or self.isAncestorOf(obj)):
                self.last = monotonic()
        return False

    def check(self):
        if monotonic()-self.last >= TIMEOUTS[self.timeout.currentIndex()]:
            self.reject()

    def lock(self,*_):
        if self.closed:
            return
        self.closed = True
        QApplication.instance().removeEventFilter(self)
        for timer in (self.idle,self.poll,self.estimate):
            timer.stop()
        if self.future:
            self.future.cancel()
        self.future = self.callback = None
        self.store.lock()
        self.clip.clear()
        for child in self.findChildren(QDialog):
            child.reject()
        for field in self.findChildren(QLineEdit):
            field.setText("")
        self.estimate.stop()
        self.notes.setPlainText("")
        self.items.clear()
        self.findings.clear()
        self.indices = []

    def run(self, fn, callback):
        if self.closed or self.future:
            return
        self.pages.setEnabled(False)
        self.status.setText("Working locally…")
        self.callback = callback
        self.future = pool.submit(fn)
        self.poll.start(40)

    def complete(self):
        if not self.future or not self.future.done():
            return
        self.poll.stop()
        future,callback = self.future,self.callback
        self.future = self.callback = None
        self.pages.setEnabled(True)
        self.status.clear()
        try:
            result = future.result()
        except Exception:
            self.status.setText("Could not complete operation. Check password, file integrity and write access.")
            return
        callback(result)

    def authenticate(self):
        password = self.master.text()
        if not password or (self.setup and password!=self.repeat.text()):
            self.status.setText("Enter matching passwords.")
            return
        self.master.setText("")
        self.repeat.setText("")
        candidate = Vault(self.store.path)
        def work():
            (candidate.setup if self.setup else candidate.unlock)(password)
            return candidate
        self.run(work,self.opened)

    def opened(self,store):
        self.store = store
        self.submit.setDefault(False)
        self.submit.setEnabled(False)
        self.pages.setCurrentIndex(1)
        self.lock_button.show()
        self.back()

    def rate(self):
        if self.closed:
            return
        if self.pages.currentIndex()==0:
            if not self.setup:
                return
            field,out = self.master,self.feedback
        elif self.content.currentIndex()==1:
            field,out = self.password,self.rating
        else:
            field,out = self.new,self.change_rating
        value = field.text()
        if not value:
            out.clear()
            return
        score = strength(value)
        out.setText(LEVELS[score]+" estimate • "+("Try unrelated words or generate a longer password." if score<3 else "Use only once."))

    def reveal(self,fields,visible=True,box=None):
        for field in fields:
            field.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)
        if visible:
            QTimer.singleShot(8000,self,lambda:self.reveal(fields,False,box))
        elif box:
            box.setChecked(False)

    def section(self,i):
        self.clear_editor()
        self.generated.setText("")
        for field in (self.new,self.again,self.old):
            field.setText("")
        self.status.clear()
        self.content.setCurrentIndex(0 if i<4 else i-2)
        if i<4:
            self.refresh()
        elif i==4:
            self.randomize()
        elif i==5:
            entries = self.store.entries
            self.run(lambda:health(entries),self.report)

    def back(self):
        self.search.clear()
        self.nav.setCurrentRow(0)
        self.section(0)

    def refresh(self):
        self.items.clear()
        self.indices = []
        i = self.nav.currentRow()
        for n,e in enumerate(self.store.entries):
            if i==1 and e.note or i==2 and not e.favorite or i==3 and not e.note:
                continue
            if self.search.text().casefold() not in " ".join((e.title,e.category,e.username,e.notes,e.url)).casefold():
                continue
            self.indices.append(n)
            self.items.addItem("   •   ".join(filter(None,[e.title,"Note" if e.note else "Login",e.category,
                                                            "Favorite" if e.favorite else ""])))
        self.items.setCurrentRow(0)

    def chosen(self):
        i = self.items.currentRow()
        return self.indices[i] if i>=0 else None

    def clear_editor(self):
        for field in self.fields.values():
            field.setText("")
        self.notes.setPlainText("")
        self.reveal([self.password],False,self.show_pass)
        self.favorite.setChecked(False)
        self.dates.clear()
        self.rating.clear()

    def edit(self):
        index = self.chosen()
        if index is not None:
            self.editor(self.store.entries[index].note,index)

    def editor(self,note,index=None):
        self.clear_editor()
        self.index,self.note = index,note
        self.content.setCurrentIndex(1)
        for field in (self.fields["url"],self.fields["username"],self.password,self.show_pass,self.rating):
            self.form.setRowVisible(field,not note)
        if index is not None:
            entry = self.store.entries[index]
            for key,field in self.fields.items():
                field.setText(getattr(entry,key))
            self.notes.setPlainText(entry.notes)
            self.favorite.setChecked(entry.favorite)
            self.dates.setText(f"Created {entry.created}    Updated {entry.modified}")
        self.fields["title"].setFocus()

    def save(self):
        rows = list(self.store.entries)
        previous = rows[self.index] if self.index is not None else None
        try:
            entry = Entry.edited(previous,**{k:v.text() for k,v in self.fields.items()},
                                 favorite=self.favorite.isChecked(),note=self.note,notes=self.notes.toPlainText())
        except ValueError:
            self.status.setText("Enter a title and a password for logins.")
            return
        if previous:
            rows[self.index] = entry
        else:
            rows.append(entry)
        self.write(rows)

    def write(self,rows):
        candidate = copy(self.store)
        def work():
            candidate.save(rows)
            return candidate
        self.run(work,self.opened)

    def delete(self):
        i = self.chosen()
        if i is not None and confirm(self,"Permanently delete the selected item?") and not self.closed:
            rows = list(self.store.entries)
            rows.pop(i)
            self.write(rows)

    def put(self,value):
        if value:
            self.clip.put(value,int(self.seconds.currentText()))
            self.status.setText("Copied. Clipboard history and sync may retain copies.")

    def copy_value(self,key):
        if (i:=self.chosen()) is not None:
            self.put(getattr(self.store.entries[i],key))

    def randomize(self):
        flags = [box.isChecked() for box in self.flags]
        self.generated.setEchoMode(QLineEdit.Password)
        self.generated.setText("")
        try:
            self.generated.setText(generate(self.length.value(),flags[:4],flags[4]))
            self.status.clear()
        except ValueError:
            self.status.setText("Select at least one character group.")

    def use(self):
        value = self.generated.text()
        if value:
            self.back()
            self.editor(False)
            self.password.setText(value)

    def report(self,rows):
        self.findings.clear()
        self.summary.setText(f"{len(rows)} logins    •    {sum(r[1] for r in rows)} weak    •    {sum(r[2] for r in rows)} using repeated passwords")
        for title,weak,reused in rows:
            if weak or reused:
                self.findings.addItem(title+"    "+("Weak  " if weak else "")+("Reused" if reused else ""))

    def rotate(self):
        old,new = self.old.text(),self.new.text()
        if not old or not new or new!=self.again.text():
            self.status.setText("Check the current password and confirmation.")
            return
        for field in (self.old,self.new,self.again):
            field.setText("")
        candidate = copy(self.store)
        def work():
            candidate.setup(new,old)
            return candidate
        self.run(work,self.opened)

    def backup(self):
        path,_ = QFileDialog.getSaveFileName(self,"Choose a NEW file","Vault.gxv","Vault (*.gxv)",options=QFileDialog.DontUseNativeDialog)
        if path and not self.closed:
            candidate = copy(self.store)
            self.run(lambda:candidate.backup(path),lambda _:self.status.setText("Encrypted copy saved. Keep its current master password."))

    def restore(self):
        path,_ = QFileDialog.getOpenFileName(self,"Encrypted vault","","Vault (*.gxv)",options=QFileDialog.DontUseNativeDialog)
        if not path or self.closed:
            return
        prompt = QDialog(self)
        layout = QVBoxLayout(prompt)
        layout.addWidget(label("Enter the backup’s master password"))
        field = secret()
        layout.addWidget(field)
        actions(layout,[("Cancel",prompt.reject),("Preview",prompt.accept)])
        accepted = prompt.exec()
        password = field.text()
        field.setText("")
        prompt.deleteLater()
        if accepted and not self.closed:
            self.run(lambda:Vault.preview(Path(path),password),self.preview)

    def preview(self,rows):
        notes = sum(e.note for e in rows)
        if confirm(self,f"Replace all {len(self.store.entries)} items with {len(rows)-notes} logins and {notes} notes? Your current master password will stay in use.") and not self.closed:
            self.write(rows)

