from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QIcon, QPixmap, QShortcut
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QTabBar, QLineEdit, QLabel, QProgressBar)
from core import ROOT
from core.shield import GhaziShield
from core.preferences import Preferences, Session
from database.database_manager import DatabaseManager
from ui.tools import BrowserTools, dark_caption
from core.address import destination
from core.browser_engine import START, BrowserPage
from ui.browser_tab import BrowserTab
from ui.sidebar import button, Sidebar, SecurityPanel


def row(parent):
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    parent.addWidget(widget)
    return widget, layout


class BrowserWindow(QMainWindow):
    def __init__(self, profile, db, settings, private=False, profile_key=None):
        super().__init__()
        self.profile_key = profile_key
        self.private = private
        if private and not profile.isOffTheRecord():
            raise ValueError("Ghost Mode requires an off-the-record profile")
        self.profile = profile
        self.db = DatabaseManager(None) if private else db
        self.prefs = Preferences(None if private else settings)
        self.ai = self.chat = None
        if not private:
            from ghazi_ai.manager import AIManager
            self.ai = AIManager(self)
        self.shield = GhaziShield(self)
        self.session = Session(self.db,self.prefs,private)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("GhaziX • Your Privacy. Your Power.")
        self.logo = QIcon(str(ROOT / "assets/logos/falcon.png"))
        self.setWindowIcon(QIcon(str(ROOT / "assets/icons/GhaziX.ico")))
        self.resize(1180, 750)
        self.media = False
        self.setCentralWidget(QWidget())
        layout = QVBoxLayout(self.centralWidget())
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.header, header = row(layout)
        brand = QLabel()
        brand.setPixmap(QPixmap(str(ROOT / "assets/logos/gx.png")))
        brand.setFixedWidth(52)
        brand.setAlignment(Qt.AlignCenter)
        header.addWidget(brand)
        self.tabs = QTabBar()
        self.tabs.setTabsClosable(True)
        close_icon = (ROOT / "assets/icons/close.svg").as_posix()
        self.tabs.setStyleSheet(f'QTabBar::close-button {{image:url("{close_icon}");width:15px;height:15px}} QTabBar::close-button:hover {{background:#800000}}')
        self.tabs.setMovable(True)
        self.tabs.setExpanding(False)
        self.tabs.setElideMode(Qt.ElideRight)
        self.tabs.setUsesScrollButtons(True)
        header.addWidget(self.tabs)
        header.addWidget(button("plus", "New tab", self.new_tab))
        from PySide6.QtWidgets import QPushButton
        self.vertical_close = QPushButton("Close tab")
        self.vertical_close.clicked.connect(lambda:self.close_tab(self.tabs.currentIndex()))
        self.vertical_close.hide()
        header.addWidget(self.vertical_close)
        header.addStretch()
        self.nav, nav = row(layout)
        nav.setContentsMargins(8, 4, 8, 4)
        self.back = button("back", "Back", lambda: self.current().back())
        self.forward = button("forward", "Forward", lambda: self.current().forward())
        self.refresh = button("reload", "Refresh", self.reload_stop)
        self.address = QLineEdit()
        self.address.setPlaceholderText("Search or enter address")
        self.address.returnPressed.connect(self.go)
        for item in [self.back, self.forward, self.refresh, button("home", "Home", self.home),
                     self.address, button("panel", "Toggle side panel", self.toggle_panel)]:
            nav.addWidget(item)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(2)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.notice = QLabel()
        self.notice.setStyleSheet("color:#ff7878;padding:5px")
        layout.addWidget(self.notice)
        body, content = row(layout)
        layout.setStretchFactor(body, 1)
        self.side = Sidebar(self)
        self.stack = QStackedWidget()
        self.panel = SecurityPanel(self)
        content.addWidget(self.side)
        self.content = content
        self.options = None
        self.lab = None
        content.addWidget(self.stack, 1)
        content.addWidget(self.panel)
        self.tools = BrowserTools(self,layout,nav)
        layout.insertWidget(2,self.tools.find)
        dark_caption(self)
        self.tabs.currentChanged.connect(self.switch)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.install_keys()
        from core.performance import MemoryManager
        from ui.desktop import Desktop
        self.memory = MemoryManager(self)
        self.desk = Desktop(self,nav)
        mode = self.prefs.get("startup")
        tab = self.new_tab(blank=mode!="New tab")
        if mode=="Home page":
            self.home()
        elif mode=="Blank page":
            self.focus_address()

        if not private and self.prefs.get("startSession"):
            self.desk.sessions.restore(self.prefs.get("startSession"))

    def showEvent(self,event):
        super().showEvent(event)
        dark_caption(self)

    def closeEvent(self,event):
        if self.tools.downloads.can_close():
            if getattr(self,"shutting_down",False):
                event.ignore()
                return
            self.shutting_down = True
            self.desk.close_split()
            if self.ai:
                self.ai.stop()
            if not self.private:
                if any(self.prefs.get(key) for key in ("exitCache","exitHistory","exitCookies")):
                    for view in self.views():
                        view.stop()
                        view.closing = True
                if self.prefs.get("exitHistory"):
                    self.db.clear(0)
                    self.profile.clearAllVisitedLinks()
                if self.prefs.get("exitCookies"):
                    from PySide6.QtCore import QEventLoop,QTimer
                    store = self.profile.cookieStore()
                    pending = set(self.shield.cookies)
                    loop = QEventLoop()
                    def removed(cookie):
                        pending.discard((cookie.domain(),cookie.path(),bytes(cookie.name())))
                        if not pending:
                            loop.quit()
                    store.cookieRemoved.connect(removed)
                    store.deleteAllCookies()
                    if pending:
                        QTimer.singleShot(1500,loop,loop.quit)
                        loop.exec(QEventLoop.ExcludeUserInputEvents)
                    store.cookieRemoved.disconnect(removed)
                    self.prefs.update({"cleanupPending":bool(pending)})
                if self.prefs.get("exitCache"):
                    from PySide6.QtCore import QEventLoop,QTimer
                    loop = QEventLoop()
                    completed = False
                    def cleared():
                        nonlocal completed
                        completed = True
                        loop.quit()
                    self.profile.clearHttpCacheCompleted.connect(cleared)
                    try:
                        self.profile.clearHttpCache()
                        if not completed:
                            QTimer.singleShot(3000,loop,loop.quit)
                            loop.exec(QEventLoop.ExcludeUserInputEvents)
                    finally:
                        self.profile.clearHttpCacheCompleted.disconnect(cleared)
                        self.prefs.update({"cachePending":not completed})
            self.profile.setUrlRequestInterceptor(None)
            super().closeEvent(event)
        else:
            event.ignore()

    def current(self):
        return self.stack.currentWidget()

    def views(self):
        return [self.stack.widget(i) for i in range(self.stack.count())]

    def new_tab(self, checked=False, *, blank=False, native=False):
        tab = BrowserTab(self)
        tab.space,tab.group,tab.color = self.desk.space,"","#e6e6ed"
        tab.pinned = False
        self.tools.configure(tab)
        self.stack.addWidget(tab)
        i = self.tabs.addTab(self.logo, "New Tab")
        self.tabs.setTabData(i, tab)
        if native:
            # Register the native pane before switching so a blank renderer never flashes.
            from PySide6.QtCore import QSignalBlocker
            with QSignalBlocker(self.tabs):
                self.tabs.setCurrentIndex(i)
        else:
            if self.tabs.currentIndex()==i:
                self.switch(i)
            else:
                self.tabs.setCurrentIndex(i)
        tab.titleChanged.connect(lambda: self.describe(tab))
        tab.iconChanged.connect(lambda: self.describe(tab))
        tab.urlChanged.connect(lambda: self.changed(tab))
        if not blank:
            tab.setUrl(START)
            self.focus_address()
        return tab

    def describe(self, tab):
        for i in range(self.tabs.count()):
            if self.tabs.tabData(i) is tab:
                title = "New Tab" if tab.url() == START else tab.title() or tab.url().host()
                prefix = ("Ⅱ " if self.memory.tabs.frozen(tab) else "◆ " if tab.pinned else "")
                if tab.group:
                    prefix += "["+tab.group+"] "
                self.tabs.setTabText(i,(prefix+title[:48]).replace("&","&&"))
                self.tabs.setTabIcon(i, self.logo if tab.url() == START else tab.icon())
                self.desk.refresh_vertical()
                break

    def changed(self, tab):
        self.describe(tab)
        if tab is self.current():
            self.update_address()
            self.sync()

    def update_address(self):
        url = self.current().url()
        self.address.setText("" if url == START else url.toDisplayString())
        self.address.setCursorPosition(0)
        self.tools.update()
        if self.panel.dashboard.isVisible():
            self.panel.dashboard.refresh()

    def in_settings(self):
        return self.options is not None and self.current() is self.options.tab

    def internal(self):
        return self.in_settings() or any(p is not None and self.current() is p.tab for p in (self.lab,self.chat))

    def switch(self, i):
        if i >= 0 and (tab := self.tabs.tabData(i)):
            if self.current() and self.current() is not tab:
                from time import monotonic
                self.current().used = monotonic()
            self.memory.tabs.wake(tab)
            if tab.space!=self.desk.space:
                self.desk.space = tab.space
            if self.tools.find.isVisible():
                self.tools.find.dismiss()
            if any(p is not None and tab is p.tab for p in (self.lab,self.options,self.chat)):
                self.stack.hide()
            self.stack.setCurrentWidget(tab)
            internal = self.internal()
            if self.options:
                self.options.setVisible(self.in_settings())
            if self.chat:
                self.chat.setVisible(tab is self.chat.tab)
            if self.lab:
                self.lab.setVisible(tab is self.lab.tab)
            self.desk.split.setVisible(not internal)
            self.stack.setVisible(not internal)
            self.desk.refresh_vertical()
            self.nav.setVisible(not internal and not self.isFullScreen())
            self.panel.setVisible(not self.desk.focus.isActive() and not internal and self.prefs.get("panel") and not self.isFullScreen())
            self.update_address()
            self.sync()

    def close_tab(self, i):
        tab = self.tabs.tabData(i)
        if self.chat and tab is self.chat.tab:
            pane,self.chat = self.chat,None
            pane.hide()
            pane.deleteLater()
        if self.lab and tab is self.lab.tab:
            pane,self.lab = self.lab,None
            pane.hide()
            pane.deleteLater()
        if self.options and tab is self.options.tab:
            pane,self.options = self.options,None
            pane.hide()
            pane.deleteLater()
        self.session.remember(tab.url())
        self.tabs.removeTab(i)
        self.stack.removeWidget(tab)
        tab.closing = True
        tab.stop()
        tab.deleteLater()
        if not self.tabs.count() or not any(self.tabs.isTabVisible(j) for j in range(self.tabs.count())):
            self.new_tab()
        if self.desk.collapsed or len(self.desk.spaces)>1:
            self.desk.sync()
        else:
            self.desk.refresh_vertical()

    def sync(self):
        tab = self.current()
        if not tab:
            return
        loading = tab.progress < 100
        self.progress.setValue(tab.progress if loading else 0)
        self.back.setEnabled(tab.history().canGoBack())
        self.forward.setEnabled(tab.history().canGoForward())
        if getattr(self, "_showing_stop", None) != loading:
            self._showing_stop = loading
            self.refresh.setIcon(self.tools.icon("close" if loading else "reload"))
            self.refresh.setToolTip("Stop" if loading else "Refresh")
        self.notice.setVisible(tab.failed)
        self.notice.setText("Page unavailable. Check the address or connection and press F5 to retry.")

    def reload_stop(self):
        tab = self.current()
        tab.stop() if tab.progress < 100 else tab.reload()

    def go(self):
        try:
            url = destination(self.address.text(),engine=self.prefs.get("engine"))
        except ValueError:
            self.notice.setText("Enter a valid HTTP or HTTPS address or search phrase.")
            self.notice.show()
            return
        self.current().setFocus()
        self.current().setUrl(url)

    def home(self):
        if self.internal():
            self.new_tab(blank=True)
        self.current().setUrl(self.prefs.homepage())

    def focus_address(self):
        if self.internal():
            self.new_tab(blank=True)
        self.address.setFocus()
        self.address.selectAll()

    def changeEvent(self,event):
        super().changeEvent(event)
        if (event.type()==QEvent.WindowStateChange and hasattr(self,"panel")
                and bool(event.oldState() & Qt.WindowMinimized)!=self.isMinimized()):
            self.panel.dashboard.radar.motion()
            self.panel.dashboard.graph.advance()
            # Preserve the focused search field and shortcuts during minimization.
            for tab in self.findChildren(BrowserTab):
                if tab.url()==START and not getattr(tab,"closing",False):
                    tab.home_visibility(self.isMinimized())

    def toggle_panel(self):
        if self.internal():
            self.tools.settings("Ghazi Shield")
            return
        visible = not self.panel.isVisible()
        self.prefs.update({"panel":visible})
        self.panel.setVisible(visible)

    def size_panel(self):
        choice = self.prefs.get("panelWidth")
        width = int(choice) if choice in ("280","340","400","460") else min(410,int(self.width()*.233))
        self.panel.setFixedWidth(max(275,min(width,self.width()-430)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self,"panel"):
            self.size_panel()
            if self.options:
                self.options.categories.setFixedWidth(165 if self.width()<850 else 208)

    def fullscreen(self, enabled, media=False):
        if enabled and not self.isFullScreen():
            self.was_max = self.isMaximized()
        self.media = media
        for widget in [self.header, self.nav, self.side, self.progress]:
            widget.setVisible(not enabled)
        self.nav.setVisible(not enabled and not self.internal())
        self.panel.setVisible(not enabled and not self.internal() and self.prefs.get("panel"))
        self.side.setVisible(not enabled and self.prefs.get("sidebar"))
        if enabled:
            self.showFullScreen()
        elif getattr(self, "was_max", False):
            self.showMaximized()
        else:
            self.showNormal()

    def escape(self):
        if self.desk.focus.isActive():
            self.desk.end_focus()
        elif self.ai and self.ai.busy:
            self.ai.stop()
        elif self.tools.find.isVisible():
            self.tools.find.dismiss()
        elif self.media:
            self.current().triggerPageAction(BrowserPage.ExitFullScreen)
        elif self.isFullScreen():
            self.fullscreen(False)
        else:
            self.current().stop()

    def zoom(self, delta):
        tab = self.current()
        tab.setZoomFactor(max(.25, min(5, tab.zoomFactor() + delta)) if delta else 1)

        self.tools.update()

    def install_keys(self):
        def cycle(step):
            for offset in range(1,self.tabs.count()+1):
                i = (self.tabs.currentIndex()+offset*step)%self.tabs.count()
                if self.tabs.isTabVisible(i):
                    self.tabs.setCurrentIndex(i)
                    break

        def focus():
            if self.isFullScreen():
                self.escape()
            self.focus_address()

        keys = {
            "Ctrl+T": self.new_tab, "Ctrl+W": lambda: self.close_tab(self.tabs.currentIndex()),
            "Ctrl+L": focus, "Ctrl+R": lambda: self.current().reload(),
            "Ctrl+Tab": lambda: cycle(1), "Ctrl+Shift+Tab": lambda: cycle(-1),
            "Alt+Left": lambda: self.current().back(), "Alt+Right": lambda: self.current().forward(),
            "Alt+Home": self.home, "F5": lambda: self.current().reload(),
            "F11": lambda: self.escape() if self.isFullScreen() else self.fullscreen(True),
            "Escape": self.escape, "Ctrl++": lambda: self.zoom(.1), "Ctrl+=": lambda: self.zoom(.1),
            "Ctrl+-": lambda: self.zoom(-.1), "Ctrl+0": lambda: self.zoom(0)}
        if self.ai:
            keys["Ctrl+Shift+G"] = self.tools.toggle_ai
        for key, callback in keys.items():
            QShortcut(key, self, activated=callback)
