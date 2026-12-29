import ctypes
import json
from PySide6.QtCore import Qt,QUrl,QBuffer,QIODevice
from PySide6.QtGui import QIcon,QImageReader,QShortcut,QCursor
from PySide6.QtWidgets import (QApplication,QLineEdit,QHBoxLayout,QWidget,QLabel,QMenu,
    QFileDialog,QMessageBox,QPushButton)
from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEngineSettings,QWebEnginePage
from core import ROOT
from core.address import ENGINES,destination
from core.browser_engine import START
from ui.library import Library,BookmarkDialog
from ui.downloads import DownloadManager
from ui.sidebar import button, IconButton


class FindBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QHBoxLayout(self)
        self.text = QLineEdit(placeholderText="Find in page")
        self.count = QLabel()
        layout.addStretch()
        layout.addWidget(self.text)
        layout.addWidget(self.count)
        layout.addWidget(button("back","Previous",lambda:self.find(True)))
        layout.addWidget(button("forward","Next",self.find))
        layout.addWidget(button("close","Close",self.dismiss))
        self.text.textChanged.connect(lambda:self.find())
        self.text.returnPressed.connect(self.find)
        self.hide()

    def start(self):
        self.show()
        self.text.setFocus()
        self.text.selectAll()

    def find(self, previous=False):
        flag = QWebEnginePage.FindFlag.FindBackward if previous else QWebEnginePage.FindFlag(0)
        self.window.current().findText(self.text.text(),flag)

    def dismiss(self):
        self.window.current().findText("")
        self.hide()
        self.window.current().setFocus()


class BrowserTools:
    def __init__(self,w,layout,nav):
        self.w = w
        self._icons = {}
        self.downloads = DownloadManager(w)
        self.find = FindBar(w)
        layout.addWidget(self.find)
        self.zoom = QPushButton("100%")
        self.zoom.clicked.connect(lambda:w.zoom(0))
        nav.addWidget(self.zoom)
        w.profiles = None
        if w.profile_key and not w.private:
            from ui.profiles import ProfileButton
            w.profiles = ProfileButton(w)
            nav.addWidget(w.profiles)
        nav.addWidget(button("menu","Browser menu",self.menu))
        self.star = w.address.addAction(self.icon("star"), QLineEdit.TrailingPosition)
        self.star.triggered.connect(self.bookmark)
        self.security = w.address.addAction(self.icon("ai"),QLineEdit.LeadingPosition)
        self.security.triggered.connect(self.connection)
        self.image = ""
        if w.private:
            w.setWindowTitle("Ghost Mode • Private browsing")
            w.setWindowIcon(self.icon("ghost"))
            w.header.setStyleSheet("background:#300509")
            info = QLabel("  Ghost Mode   •   Your IP remains visible. Anonymity is not guaranteed. Downloaded files stay on disk.")
            info.setWordWrap(True)
            info.setStyleSheet("background:#24080b;color:#ffdadd;padding:7px 12px;border-top:1px solid #72101c")
            layout.addWidget(info)
            nav.insertWidget(0,button("ghost","Ghost Mode • Private window",self.ghost))
        keys = {"Ctrl+Shift+N":self.ghost,"Ctrl+F":self.find.start,"Ctrl+P":self.print_page,
                "Ctrl+J":self.downloads.show,"Ctrl+Shift+T":self.restore,
                "Ctrl+D":self.bookmark,"Ctrl+Shift+O":self.bookmarks,"Ctrl+H":self.history}
        for key,fn in keys.items():
            QShortcut(key,w,activated=fn)
        self.apply()

    def icon(self,name):
        if name not in self._icons:
            self._icons[name] = QIcon(str(ROOT/"assets/icons"/(name+".svg")))
        return self._icons[name]

    def apply(self):
        w = self.w
        get = w.prefs.get
        w.side.setVisible(get("sidebar") and not w.isFullScreen())
        w.panel.setVisible(get("panel") and not w.isFullScreen())
        for item in w.findChildren(IconButton):
            item.motion.setDuration(125 if get("effects") and get("animations") and not get("reduced") else 0)
        w.size_panel()
        if w.ai:
            if not get("aiEnabled"):
                w.ai.stop()
            w.ai.changed.emit()
        w.panel.dashboard.refresh()
        w.panel.dashboard.radar.motion()
        if hasattr(w,"memory"):
            w.memory.check()
        self.image = ""
        if get("wallpaper"):
            reader = QImageReader(get("wallpaper"))
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(size.scaled(2560,1440,Qt.KeepAspectRatio))
                image = reader.read()
                buffer = QBuffer()
                buffer.open(QIODevice.WriteOnly)
                if image.save(buffer,"JPEG",90):
                    self.image = "data:image/jpeg;base64,"+bytes(buffer.data().toBase64()).decode()
        for view in w.views():
            self.configure(view)
            if view.url()==START:
                view.populate()

    def configure(self,view):
        view.settings().setFontSize(QWebEngineSettings.DefaultFontSize,self.w.prefs.get("font"))
        view.page().setBackgroundColor(Qt.black)

    def homepage(self):
        prefs = self.w.prefs
        data = {k:prefs.get(k) for k in ("animations","particles","birds","falcon","effects","reduced")}
        data.update(minimized=self.w.isMinimized(),private=self.w.private,engine=ENGINES[prefs.get("engine")],image=self.image)
        return json.dumps(data)

    def vault(self):
        if self.w.private or self.w.db._path is None:
            return
        from pathlib import Path
        from ui.vault import VaultDialog
        self.dialog(VaultDialog(self.w,Path(self.w.db._path).with_name("vault.gxv")))

    def checkup(self):
        from ui.checkup import Checkup
        self.dialog(Checkup(self.w))

    def menu(self):
        menu = QMenu(self.w)
        self.w.desk.menu(menu)
        for title,fn in [("New Ghost window",self.ghost),("Bookmarks",self.bookmarks),
                         ("History",self.history),("Downloads",self.downloads.show),
                         ("Find in page",self.find.start),("Print",self.print_page),
                         ("Save as PDF",self.pdf),("Settings",self.settings)]:
            menu.addAction(title,fn)
        if not self.w.private:
            menu.addAction("Ghazi AI",self.ai_tab)
            menu.addAction("Ghazi Vault",self.vault)
            menu.addAction("Ghazi CyberLab",self.cyberlab)
        menu.addAction("Security checkup",self.checkup)
        recent = menu.addMenu("Recently closed")
        recent.setEnabled(bool(self.w.session.closed))
        for url in self.w.session.closed:
            recent.addAction(url[:70],lambda checked=False,u=url:self.restore(u))
        menu.exec(QCursor.pos())
        menu.deleteLater()

    def navigate(self,url,new=False):
        target = destination(url,False)
        tab = self.w.new_tab(blank=True) if new or self.w.internal() else self.w.current()
        tab.setUrl(target)

    def restore(self,url=None):
        stack = self.w.session.closed
        if stack:
            url = url or stack[0]
            stack.remove(url)
            self.navigate(url,True)

    def ghost(self):
        from ui.main_window import BrowserWindow
        app = QApplication.instance()
        profile = QWebEngineProfile(app)
        window = BrowserWindow(profile,None,None,private=True)
        if not hasattr(app,"ghosts"):
            app.ghosts = {}
        token = id(window)
        app.ghosts[token] = window
        window.destroyed.connect(lambda: app.ghosts.pop(token,None))
        window.destroyed.connect(profile.deleteLater)
        window.showMaximized()
        return window

    def toggle_ai(self):
        w = self.w
        if w.private:
            return
        if w.internal():
            self.ai_tab()
        elif w.panel.isVisible() and w.panel.currentIndex()==1:
            w.panel.setCurrentIndex(0)
        else:
            self.show_ai()

    def show_ai(self,full=False):
        w = self.w
        if w.private:
            return
        if full or w.internal():
            self.ai_tab()
            return w.chat
        if not w.panel.isVisible():
            w.toggle_panel()
        w.panel.setCurrentIndex(1)
        w.panel.chat.input.setFocus()
        return w.panel.chat

    def ai_tab(self):
        w = self.w
        if w.private:
            return
        if w.chat is None:
            from ghazi_ai.panel import Chat
            pane = Chat(w,True)
            pane.tab = w.new_tab(blank=True,native=True)
            w.chat = pane
            w.content.insertWidget(2,pane,1)
            w.tabs.setTabText(w.tabs.currentIndex(),"Ghazi AI")
            w.tabs.setTabIcon(w.tabs.currentIndex(),self.icon("assistant"))
        for i in range(w.tabs.count()):
            if w.tabs.tabData(i) is w.chat.tab:
                w.tabs.setCurrentIndex(i)
                w.switch(i)
                w.chat.input.setFocus()
                return

    def tutor(self,text,urdu):
        chat = self.show_ai(True)
        chat.preview(text,"CyberLab tutor","Bundled learning material only.","Roman Urdu" if urdu else "English")

    def cyberlab(self):
        from pathlib import Path
        import sqlite3
        from cyberlab.model import Progress
        from cyberlab.view import CyberLab
        w = self.w
        if w.private:
            return
        if w.lab is None:
            try:
                path = Path(w.db._path).with_name("learning.sqlite") if w.db._path else None
                store = Progress(path)
                pane = CyberLab(store,w.prefs.get("animations") and not w.prefs.get("reduced"))
            except (OSError,sqlite3.Error,ValueError,KeyError,IndexError):
                QMessageBox.warning(w,"CyberLab","Check the learning files and local storage.")
                return
            pane.tutoring.connect(self.tutor)
            pane.destroyed.connect(store.db.close)
            pane.tab = w.new_tab(blank=True,native=True)
            w.lab = pane
            w.content.insertWidget(2,pane,1)
            w.tabs.setTabText(w.tabs.currentIndex(),"CyberLab")
            w.tabs.setTabIcon(w.tabs.currentIndex(),self.icon("lab"))
        for i in range(w.tabs.count()):
            if w.tabs.tabData(i) is w.lab.tab:
                w.tabs.setCurrentIndex(i)
                w.switch(i)
                return

    def settings(self,category="General"):
        w = self.w
        if w.options is None:
            from ui.settings import SettingsDialog
            pane = SettingsDialog(w)
            tab = w.new_tab(blank=True,native=True)
            w.options = pane
            pane.tab = tab
            pane.setParent(w.centralWidget(),Qt.Widget)
            w.content.insertWidget(2,pane,1)
            w.tabs.setTabText(w.tabs.currentIndex(),"Settings")
            w.tabs.setTabIcon(w.tabs.currentIndex(),self.icon("settings"))
            pane.finished.connect(self.finish_settings)
        pane = w.options
        pane.query.clear()
        for i in range(w.tabs.count()):
            if w.tabs.tabData(i) is pane.tab:
                w.tabs.setCurrentIndex(i)
                w.switch(i)
                break
        matches = pane.categories.findItems(str(category),Qt.MatchExactly)
        if matches:
            pane.categories.setCurrentItem(matches[0])
        pane.query.setFocus()

    def finish_settings(self,result):
        w = self.w
        if w.options is None:
            return
        for i in range(w.tabs.count()):
            if w.tabs.tabData(i) is w.options.tab:
                w.close_tab(i)
                break
        if result:
            self.apply()

    def dialog(self,widget):
        result = widget.exec()
        widget.deleteLater()
        return result

    def bookmarks(self):
        self.dialog(Library(self.w))
        self.update()

    def history(self):
        if self.w.private:
            QMessageBox.information(self.w,"Ghost Mode","No visits are saved in Ghost Mode.")
        else:
            self.dialog(Library(self.w,True))

    def bookmark(self):
        if self.star.isEnabled():
            self.dialog(BookmarkDialog(self.w))
            self.update()

    def update(self):
        tab = self.w.current()
        if not tab:
            return
        url = tab.url()
        self.zoom.setText(f"{tab.zoomFactor():.0%}")
        enabled = url.scheme() in ("http","https") and not url.userInfo()
        self.star.setEnabled(enabled)
        saved = enabled and self.w.db.has_bookmark(url.toString())
        self.star.setIcon(self.icon("saved" if saved else "star"))
        self.star.setToolTip("Edit bookmark" if saved else "Add bookmark")
        secure = url.scheme()=="https" and tab.loaded and not tab.failed
        self.security.setIcon(self.icon("lock" if secure else "info"))
        self.security.setToolTip("Loaded via HTTPS" if secure else "Page information")

    def connection(self):
        tab = self.w.current()
        message = self.security.toolTip()
        if tab.url().scheme()=="http":
            message = "HTTP • Connection is unencrypted"
        elif tab.url()==START:
            message = "Local GhaziX homepage"
        elif message=="Page information":
            message = "No confirmed HTTPS load"
        from ui.privacy import origin
        extra = tab.policy.errors.get(origin(tab.url())) if tab.failed else None
        site = origin(tab.url())
        if site:
            shield = self.w.shield
            host = tab.url().host().lower()
            count = sum(d.lstrip(".").lower()==host for d,_,_ in shield.cookies)
            decisions = [k[len(site)+1:]+" • "+v for k,v in shield.displayed().items() if k.startswith(site+" ")]
            status = "Filtering exception" if host in shield.exceptions else "Default filtering policy"
            message += f"\n{status} • {count} observed exact-domain cookies"
            message += "\nSaved decisions • "+(", ".join(decisions) or "None")
        message += "\n"+(origin(tab.url()) or "Internal page")
        message += "\n"+(extra or "Certificate issuer and validity unavailable for this load.")
        QMessageBox.information(self.w,"Connection",message+"\nEncryption does not establish site legitimacy.")

    def print_page(self):
        tab = self.w.current()
        if getattr(tab,"printer",None):
            return
        from PySide6.QtPrintSupport import QPrinter,QPrintDialog
        printer = QPrinter()
        dialog = QPrintDialog(printer,self.w)
        try:
            if dialog.exec():
                tab.printer = printer
                tab.print(printer)
        finally:
            dialog.deleteLater()

    def pdf(self):
        name,_ = QFileDialog.getSaveFileName(self.w,"Save page as PDF","page.pdf","PDF (*.pdf)")
        if name:
            self.w.current().page().printToPdf(name)


def dark_caption(window):
    try:
        handle = ctypes.c_void_p(int(window.winId()))
        for code,color in ((35,0x080808),(36,0xFFFFFF)):
            rgb = ctypes.c_int(color)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle,code,ctypes.byref(rgb),4)
        value = ctypes.c_int(1)
        for code in (20,19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(window.winId())),
                    code,ctypes.byref(value),ctypes.sizeof(value))==0:
                break
    except (AttributeError,OSError):
        pass
