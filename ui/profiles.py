"""Profile windows and account controls. Guest browsing uses a fresh private profile."""
from pathlib import Path
import base64
from PySide6.QtCore import Qt,QSettings,QSize,QTimer
from PySide6.QtGui import QIcon,QPixmap,QColor
from PySide6.QtWidgets import (QApplication,QPushButton,QMenu,QDialog,QLabel,QVBoxLayout,
    QHBoxLayout,QLineEdit,QComboBox,QCheckBox,QMessageBox,QFormLayout)
from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEngineProfileBuilder
from core.profiles import ProfileRepository,ACCENTS,AVATARS
from core.google_auth import AccountManager
from database.database_manager import DatabaseManager
from ui.library import confirm


class ProfileManager:
    def __init__(self,app,directory,temporary):
        self.app = app
        self.repo = ProfileRepository(directory)
        self.temporary = temporary
        last,preferred = self.repo.startup()
        self.initial = preferred or last
        self.windows = {}
        self.accounts = {}

    def settings(self,key):
        folder = self.repo.directory(key)
        folder.mkdir(parents=True,exist_ok=True)
        if key=="default" and not self.temporary:
            return QSettings()
        return QSettings(str(folder/"config.ini"),QSettings.IniFormat)

    def create(self,key,settings):
        from ui.main_window import BrowserWindow
        folder = self.repo.directory(key)
        if key=="default" and not self.temporary:
            profile = QWebEngineProfile("Default",self.app)
        else:
            builder = QWebEngineProfileBuilder()
            builder.setPersistentStoragePath(str(folder/"storage"))
            builder.setCachePath(str(folder/"cache"))
            profile = builder.createProfile("StartupTest" if key=="default" else "GX"+key,self.app)
        if profile is None:
            raise RuntimeError("Profile unavailable")
        try:
            account = AccountManager(self.app,folder,self.repo.root/"google-desktop.json")
            window = BrowserWindow(profile,DatabaseManager(folder/"links.sqlite"),settings,profile_key=key)
        except Exception:
            profile.deleteLater()
            raise
        self.accounts[key] = account
        self.windows[key] = window
        window.destroyed.connect(lambda:self.release(key,profile))
        account.changed.connect(window.profiles.refresh)
        window.profiles.refresh()
        return window

    def release(self,key,profile):
        self.windows.pop(key,None)
        account = self.accounts.pop(key,None)
        if account:
            account.blockSignals(True)
            account.cancel()
            account.deleteLater()
        profile.deleteLater()

    def switch(self,key):
        window = self.windows.get(key)
        if window is None:
            window = self.create(key,self.settings(key))
        self.repo.select(key)
        if window.isMinimized() or not window.isVisible():
            window.showMaximized()
        window.raise_()
        window.activateWindow()
        return window


class ProfileButton(QPushButton):
    def __init__(self,w):
        super().__init__(w)
        self.w = w
        self.key = w.profile_key
        self.manager = QApplication.instance().profiles
        self.setFixedSize(32,32)
        self.setAccessibleName("Profiles & Accounts")
        self.clicked.connect(self.popup)
        self.update_account = None

    @property
    def account(self):
        return self.manager.accounts[self.key]

    def refresh(self):
        person = self.manager.repo.all()[self.key]
        identity = self.account.identity
        picture = QPixmap()
        if identity and identity["photo"]:
            picture.loadFromData(base64.b64decode(identity["photo"]))
        self.setIcon(QIcon(picture))
        self.setIconSize(QSize(24,24))
        self.setText(person.symbol if picture.isNull() else "")
        self.setToolTip(person.name+" • "+(identity["email"] if identity else "Local profile"))
        self.setStyleSheet("QPushButton{background:"+person.color+";border-radius:16px;padding:0;color:white;font:600 16px 'Segoe UI'}")
        if self.update_account:
            self.update_account()

    def build_menu(self):
        m = QMenu(self)
        person = self.manager.repo.all()[self.key]
        account = self.account
        identity = account.identity
        m.setStyleSheet("QMenu{background:#101013;border:1px solid #40212a;padding:7px;min-width:242px} QMenu::item{padding:8px 18px;border-radius:6px} QMenu::item:selected{background:#481021}")
        m.addAction(self.icon(),person.symbol+"   "+person.name.replace("&","&&")).setEnabled(False)
        if identity:
            m.addAction("Signed in • "+identity["name"].replace("&","&&")).setEnabled(False)
            m.addAction(identity["email"].replace("&","&&")).setEnabled(False)
            m.addAction("Sign out",account.sign_out)
            m.addAction("Disconnect account",self.disconnect_google)
        else:
            m.addAction("Sign in with Google",self.login)
        if account.cancelled:
            m.addAction("Cancel request",account.cancel)
        if account.message:
            m.addAction(account.message).setEnabled(False)
        m.addSeparator()
        m.addAction("Manage profile",lambda:self.edit(self.key))
        m.addAction("Add profile",lambda:self.edit(None))
        switch = m.addMenu("Switch profile")
        for key,item in self.manager.repo.all().items():
            switch.addAction(item.symbol+"   "+item.name.replace("&","&&"),lambda checked=False,k=key:self.open_profile(k))
        m.addAction("Browse as Guest",self.guest)
        m.addSeparator()
        m.addAction("Profile settings",lambda:self.w.tools.settings("Profiles & Accounts"))
        return m

    def popup(self):
        menu = self.build_menu()
        menu.exec(self.mapToGlobal(self.rect().bottomLeft()))
        menu.deleteLater()

    def open_profile(self,key):
        try:
            self.manager.switch(key)
        except Exception:
            QMessageBox.warning(self,"Profile","Could not open profile. Check its storage permissions.")

    def guest(self):
        window = self.w.tools.ghost()
        window.setWindowTitle("Guest • Temporary browsing")
        return window

    def editor(self,key):
        person = self.manager.repo.all().get(key)
        d = QDialog(self.w)
        d.setWindowTitle("Manage profile" if person else "Add profile")
        d.setMinimumWidth(360)
        layout = QFormLayout(d)
        layout.setContentsMargins(24,24,24,24)
        layout.setVerticalSpacing(16)
        d.name = QLineEdit(person.name if person else "")
        d.name.setMaxLength(40)
        d.avatar = QComboBox()
        d.avatar.addItems(AVATARS)
        d.color = QComboBox()
        for color,title in zip(ACCENTS,["Crimson","Amber","Teal","Violet","Ocean"]):
            sample = QPixmap(16,16)
            sample.fill(QColor(color))
            d.color.addItem(QIcon(sample),title,color)
        if person:
            d.avatar.setCurrentText(person.avatar)
            d.color.setCurrentIndex(ACCENTS.index(person.color))
        layout.addRow("Display name",d.name)
        layout.addRow("Avatar",d.avatar)
        layout.addRow("Accent",d.color)
        save = QPushButton("Save profile")
        save.setEnabled(bool(d.name.text().strip()))
        d.name.textChanged.connect(lambda text:save.setEnabled(bool(text.strip())))
        save.clicked.connect(d.accept)
        layout.addRow(save)
        return d

    def edit(self,key):
        d = self.editor(key)
        if d.exec():
            try:
                saved = self.manager.repo.save(d.name.text(),d.avatar.currentText(),d.color.currentData(),key)
                if key is None:
                    self.open_profile(saved)
                for window in list(self.manager.windows.values()):
                    window.profiles.refresh()
            except Exception:
                QMessageBox.warning(self,"Profiles","Check the name and folder permissions.")
        d.deleteLater()

    def remove(self,key):
        if not confirm(self,"Remove this local profile from the picker? Its data will be retained on disk."):
            return
        try:
            self.manager.repo.remove(key,self.manager.windows,confirmed=True)
            self.refresh()
        except ValueError:
            QMessageBox.information(self,"Profiles","Close this profile's windows first. Default cannot be removed.")

    def google_entry(self):
        box = QMessageBox(self.w)
        box.setWindowTitle("Sign in with Google")
        box.setTextFormat(Qt.PlainText)
        if self.account.provider.client():
            box.setText("Continue in your system browser? Google shares your name, email and profile picture. No Chrome Sync or automatic website sign-in.")
            box.setStandardButtons(QMessageBox.Ok|QMessageBox.Cancel)
        else:
            box.setText("Google sign-in requires setup.\n\nPlace a Google Desktop OAuth client JSON at\n"+str(self.account.provider.file)+"\n\nSee GOOGLE_LOGIN_SETUP.md. Local browsing works without an account.")
        return box

    def login(self):
        box = self.google_entry()
        configured = self.account.provider.client()
        if box.exec()==QMessageBox.Ok and configured:
            self.w.tools.settings("Profiles & Accounts")
            self.account.start(self.w.prefs.get("rememberGoogle"))
        box.deleteLater()

    def disconnect_google(self):
        if confirm(self,"Revoke GhaziX access at Google and remove the local sign-in?"):
            self.w.tools.settings("Profiles & Accounts")
            self.account.start(disconnect=True)

    def settings(self,form):
        from shiboken6 import isValid
        status = QLabel()
        status.setTextFormat(Qt.PlainText)
        status.setWordWrap(True)
        form.addRow(status)
        def button(title,fn):
            b = QPushButton(title)
            b.clicked.connect(lambda checked=False:fn())
            form.addRow(b)
            return b
        sign = button("Sign in with Google",self.login)
        cancel = button("Cancel login or disconnect request",self.account.cancel)
        leave = button("Sign out",self.account.sign_out)
        unlink = button("Disconnect account",self.disconnect_google)
        remember = QCheckBox("Remember Google session until expiry on this Windows account")
        remember.setChecked(self.w.prefs.get("rememberGoogle"))
        def toggle(value):
            self.w.prefs.update({"rememberGoogle":value})
            self.account.save_session = value
            try:
                self.account.remember(value)
            except Exception:
                QMessageBox.warning(self,"Google","Could not change saved session.")
        remember.toggled.connect(toggle)
        form.addRow(remember)
        button("Manage current profile",lambda:self.edit(self.key))
        button("Add profile",lambda:self.edit(None))
        picker = QComboBox()
        startup = QComboBox()
        form.addRow("Local profiles",picker)
        button("Switch profile",lambda:self.open_profile(picker.currentData()))
        button("Remove closed profile",lambda:self.remove(picker.currentData()))
        button("Browse as Guest",self.guest)
        form.addRow("On launch",startup)
        startup.activated.connect(lambda _:self.manager.repo.select(startup.currentData(),preferred=True))
        note = QLabel("Account and profile changes apply immediately. Each profile has separate local data. No cloud sync or Google website login. Guest uses temporary storage. Removing a profile retains its files.")
        note.setWordWrap(True)
        form.addRow(note)
        def update():
            if not isValid(status):
                return
            account = self.account
            identity = account.identity
            people = self.manager.repo.all()
            status.setText(people[self.key].name+"  •  "+("Signed in as "+identity["name"]+"\n"+identity["email"] if identity else "Local only")+"\n"+account.message)
            sign.setVisible(not identity and not account.cancelled)
            cancel.setVisible(bool(account.cancelled))
            for b in (leave,unlink):
                b.setVisible(bool(identity))
            picker.clear()
            startup.clear()
            startup.addItem("Last active profile","")
            for key,item in people.items():
                for combo in (picker,startup):
                    combo.addItem(item.name,key)
            startup.setCurrentIndex(startup.findData(self.manager.repo.startup()[1]))
            picker.setCurrentIndex(picker.findData(self.key))
        self.update_account = update
        update()
