"""Per-window command routing, never shared with another profile."""
import json
from time import monotonic
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QShortcut,QKeySequence,QColor
from PySide6.QtWidgets import (QListWidget,QListWidgetItem,QWidget,QVBoxLayout,QHBoxLayout,
    QLineEdit,QSplitter,QPushButton,QInputDialog,QMessageBox)
from ui.performance import CommandCenter,MemorySettings,BrowserTaskManager,button
from ui.organizer import CommandPalette,WorkspaceManager,Sessions,ShortcutSettings
from core.sessions import SessionManager
from ui.library import confirm


class Desktop:
    defaults = {"Command palette":"Ctrl+Shift+P","Task manager":"Shift+Esc",
                "Find tabs":"Ctrl+Shift+A","Split view":"Ctrl+Shift+S",
                "Command Center":"Ctrl+Shift+K","Reading mode":"Ctrl+Shift+R"}

    def __init__(self,w,nav):
        self.w = w
        self.space = "Main"
        self.spaces = {"Main"}
        self.collapsed = set()
        self.focus = QTimer(w,singleShot=True)
        self.focus.timeout.connect(self.end_focus)
        self.focusButton = QPushButton("End focus")
        self.focusButton.clicked.connect(self.end_focus)
        self.focusButton.hide()
        nav.addWidget(self.focusButton)
        self.sessions = SessionManager(w)
        self.vertical = QListWidget()
        self.vertical.setFixedWidth(210)
        self.vertical.setStyleSheet("QListWidget::item {padding:8px} QListWidget::item:selected {background:#53202b;color:white;border-left:3px solid #ff4058}")
        self.vertical.hide()
        w.content.insertWidget(1,self.vertical)
        self.vertical.itemActivated.connect(self.pick)
        self.vertical.itemClicked.connect(self.pick)
        self.vertical.setDragDropMode(QListWidget.InternalMove)
        self.vertical.model().rowsMoved.connect(self.move)
        self.split = QSplitter()
        w.content.replaceWidget(w.stack,self.split)
        w.content.setStretchFactor(self.split,1)
        self.split.addWidget(w.stack)
        self.second = None
        self.pane_key = QShortcut("F6",w,activated=self.switch_pane)
        self.bindings = {}
        self.keys = self.defaults.copy()
        try:
            data = json.loads(w.prefs.get("customKeys"))
            if isinstance(data,dict):
                for name in self.keys:
                    if name in data and isinstance(data[name],str):
                        self.keys[name] = data[name]
        except ValueError:
            pass
        tools = w.tools
        self.commands = {
            "Command palette":lambda:self.open(CommandPalette),
            "Command Center":lambda:self.open(CommandCenter),
            "Performance monitor":lambda:self.open(CommandCenter,"Performance monitor"),
            "Task manager":lambda:self.open(BrowserTaskManager),
            "Memory saver":lambda:self.open(MemorySettings),
            "Gaming mode":lambda:w.memory.select("Gaming"),
            "Balanced mode":lambda:w.memory.select("Balanced"),
            "Battery saver":lambda:w.memory.select("Battery"),
            "Freeze inactive home tabs":self.sleep,
            "Protect / unprotect current tab":self.pin,
            "Never sleep website / remove exception":self.exception,
            "Focus mode":self.start_focus,
            "Find tabs":lambda:self.open(CommandPalette,True),
            "Split view":self.toggle_split,
            "Vertical / horizontal tabs":self.toggle_vertical,
            "Groups and workspaces":lambda:self.open(WorkspaceManager),
            "Keyboard shortcuts":lambda:self.open(ShortcutSettings),
            "Reading mode":self.reader,
            "Website QR":self.qr,
            "Screenshot":self.capture,
            "Settings":tools.settings,"New tab":w.new_tab,"Bookmarks":tools.bookmarks,
            "History":tools.history,"Downloads":tools.downloads.show,
            "Privacy dashboard":lambda:tools.settings("Ghazi Shield")}
        if not w.private:
            self.commands.update({"CyberLab":tools.cyberlab,"Ghazi AI":tools.ai_tab,
                                  "Saved sessions":lambda:self.open(Sessions)})
        self.bind(False)
        w.tabs.tabMoved.connect(lambda *_:QTimer.singleShot(0,w,self.refresh_vertical))
        qr = w.address.addAction(tools.icon("panel"),QLineEdit.TrailingPosition)
        qr.setToolTip("Website QR • review address")
        qr.triggered.connect(self.qr)

    def bind(self,save=True):
        for name,key in self.keys.items():
            if name not in self.bindings:
                self.bindings[name] = QShortcut(key,self.w,activated=self.commands[name])
            self.bindings[name].setKey(QKeySequence(key))
        if save:
            self.w.prefs.update({"customKeys":json.dumps(self.keys)})

    def menu(self,menu):
        for name in ["Command palette","Command Center","Find tabs","Task manager"]:
            menu.addAction(name+"\t"+self.keys[name],self.commands[name])
        extra = menu.addMenu("Workspace and tools")
        for name,fn in self.commands.items():
            if name not in ("Command palette","Command Center","Find tabs","Task manager"):
                extra.addAction(name+"\t"+self.keys.get(name,""),fn)
        menu.addSeparator()

    def open(self,kind,*args):
        dialog = kind(self.w,*args)
        dialog.show()
        dialog.raise_()
        return dialog

    def ordered(self):
        return [self.w.tabs.tabData(i) for i in range(self.w.tabs.count())]

    def index(self,t):
        return self.ordered().index(t)

    def activate(self,t):
        if t in self.w.views():
            self.space = t.space
            self.collapsed.discard((t.space,t.group))
            i = self.index(t)
            self.w.tabs.setTabVisible(i,True)
            self.w.tabs.setCurrentIndex(i)
            self.sync()

    def close(self,t):
        if t in self.w.views():
            self.w.close_tab(self.index(t))

    def switch_space(self,name):
        self.space = name
        for t in self.ordered():
            if t.space==name:
                self.activate(t)
                return
        self.w.new_tab()
        self.sync()

    def sync(self):
        w = self.w
        seen = set()
        for i,t in enumerate(self.ordered()):
            key = t.space,t.group
            visible = t.space==self.space and (key not in self.collapsed or key not in seen)
            if key in self.collapsed and w.current() and (w.current().space,w.current().group)==key:
                visible = t is w.current()
            seen.add(key)
            w.tabs.setTabTextColor(i,QColor(t.color))
            w.tabs.setTabVisible(i,visible)
            if t.url().scheme() in ("http","https","file"):
                w.describe(t)
        self.refresh_vertical()

    def refresh_vertical(self):
        if self.vertical.isHidden():
            return
        self.vertical.clear()
        for i,t in enumerate(self.ordered()):
            if self.w.tabs.isTabVisible(i):
                item = QListWidgetItem(self.w.tabs.tabIcon(i),self.w.tabs.tabText(i),self.vertical)
                item.setData(Qt.UserRole,t)
                item.setForeground(QColor(t.color))
                if t is self.w.current():
                    self.vertical.setCurrentItem(item)

    def pick(self,item):
        target = item.data(Qt.UserRole)
        QTimer.singleShot(0,self.w,lambda:self.activate(target))

    def move(self,*args):
        order = [self.vertical.item(i).data(Qt.UserRole) for i in range(self.vertical.count())]
        if len(order)==self.w.tabs.count():
            for i,t in enumerate(order):
                self.w.tabs.moveTab(self.index(t),i)
        QTimer.singleShot(0,self.w,self.refresh_vertical)

    def toggle_vertical(self):
        enabled = self.vertical.isHidden()
        self.vertical.setVisible(enabled)
        self.w.tabs.setVisible(not enabled)
        self.w.vertical_close.setVisible(enabled)
        self.refresh_vertical()

    def sleep(self):
        n = self.w.memory.tabs.sleep_all()
        QMessageBox.information(self.w,"Memory saver",f"Checking {n} background home tabs. Task manager shows confirmed states.")

    def pin(self):
        t = self.w.current()
        t.pinned = not t.pinned
        if not self.w.internal():
            self.w.describe(t)

    def exception(self):
        host = self.w.current().url().host()
        if host and self.w.current().url().scheme() in ("http","https"):
            sites = set(self.w.prefs.get("awakeHosts").splitlines())
            if confirm(self.w,("Remove protection for " if host in sites else "Keep awake and save hostname ")+host+"?"):
                sites.symmetric_difference_update({host})
                self.w.prefs.update({"awakeHosts":"\n".join(sorted(sites))})
        else:
            QMessageBox.information(self.w,"Memory saver","Open a website first.")

    def start_focus(self):
        if self.focus.isActive():
            self.end_focus()
            return
        minutes,ok = QInputDialog.getInt(self.w,"Focus","Minutes",25,1,240)
        if ok:
            self.layout = [not x.isHidden() for x in (self.w.side,self.w.panel,self.vertical)]
            for x in (self.w.side,self.w.panel,self.vertical):
                x.hide()
            self.focus.start(minutes*60000)
            self.focusButton.setText(f"End focus • {minutes} min")
            self.focusButton.show()

    def end_focus(self):
        self.focus.stop()
        self.focusButton.hide()
        for x,visible in zip((self.w.side,self.w.panel,self.vertical),self.layout):
            x.setVisible(visible and not self.w.isFullScreen() and (x is not self.w.panel or not self.w.internal()))

    def toggle_split(self):
        if self.second:
            self.close_split()
            return
        if self.w.internal():
            self.w.new_tab()
        from ui.browser_tab import BrowserTab
        from core.address import destination
        container = QWidget()
        box = QVBoxLayout(container)
        box.setContentsMargins(2,0,0,0)
        nav = QHBoxLayout()
        box.addLayout(nav)
        other = BrowserTab(self.w)
        self.w.tools.configure(other)
        self.second = other
        self.container = container
        address = QLineEdit(placeholderText="Second address")
        def visit():
            try:
                other.setUrl(destination(address.text(),engine=self.w.prefs.get("engine")))
            except ValueError:
                address.setText("Invalid address")
        address.returnPressed.connect(visit)
        other.urlChanged.connect(lambda url:address.setText(url.toDisplayString()))
        button(nav,"‹",other.back)
        button(nav,"›",other.forward)
        nav.addWidget(address,1)
        button(nav,"Swap",lambda:self.split.insertWidget(1-self.split.indexOf(container),container))
        button(nav,"×",self.close_split)
        box.addWidget(other)
        self.split.addWidget(container)
        self.split.setSizes([500,500])
        other.setUrl(self.w.current().url() if self.w.current().url().scheme() in ("http","https") and
                     confirm(self.w,"Open the current website again in the second pane?") else self.w.prefs.homepage())
        address.setFocus()

    def switch_pane(self):
        if self.second and self.second.isVisible() and not self.second.hasFocus():
            self.second.setFocus()
        else:
            self.w.current().setFocus()

    def close_split(self):
        if self.second:
            self.second.closing = True
            self.second.stop()
            self.container.hide()
            self.container.deleteLater()
            self.second = self.container = None

    def reader(self):
        from ui.reading import read
        read(self.w)

    def qr(self):
        from ui.reading import website_qr
        website_qr(self.w)

    def capture(self):
        from ui.reading import capture
        capture(self.w)

