import json
from ui.privacy import PagePolicy
import sqlite3
from PySide6.QtGui import QColor
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWidgets import QInputDialog, QMessageBox, QMenu
from core.address import destination
from core.browser_engine import BrowserPage, START


class BrowserTab(QWebEngineView):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.loaded = False
        self.progress = 100
        self.failed = False
        page = BrowserPage(owner.profile, self)
        self.setPage(page)
        page.addRequested.connect(self.add_link)
        page.ghostRequested.connect(owner.tools.ghost)
        page.zoomFactorChanged.connect(owner.tools.update)
        page.findTextFinished.connect(self.found)
        self.printFinished.connect(self.print_done)
        page.pdfPrintingFinished.connect(lambda path,ok:self.print_done(ok))
        self.printRequested.connect(lambda:owner.tools.print_page() if self is owner.current() else None)
        page.setBackgroundColor(QColor("#101010"))
        self.policy = PagePolicy(self)
        page.settings().setAttribute(QWebEngineSettings.JavascriptCanOpenWindows, True)
        page.settings().setAttribute(QWebEngineSettings.FullScreenSupportEnabled, True)
        page.fullScreenRequested.connect(self.fullscreen)
        self.loadStarted.connect(self.started)
        self.loadProgress.connect(self.loading)
        self.loadFinished.connect(self.finished)
        page.loadingChanged.connect(self.status_changed)

    def fullscreen(self, request):
        if self is self.owner.current():
            request.accept()
            self.owner.fullscreen(request.toggleOn(), media=request.toggleOn())
        else:
            request.reject()


    def found(self,result):
        if self.owner.current() is self:
            self.owner.tools.find.count.setText(f"{result.activeMatch()} / {result.numberOfMatches()}")

    def print_done(self,ok):
        self.printer = None
        if not ok:
            QMessageBox.warning(self,"Print","Could not print or save the page.")

    def contextMenuEvent(self,event):
        # Build from page actions. A native context request may be absent.
        menu = QMenu(self)
        for name in ("Back","Forward","Reload","Cut","Copy","Paste","SelectAll",
                     "OpenLinkInNewTab","CopyLinkToClipboard","DownloadImageToDisk"):
            action = self.pageAction(getattr(BrowserPage.WebAction,name))
            if action.isEnabled():
                menu.addAction(action)
        if not self.owner.private:
            from ghazi_ai.tasks import sensitive,redact
            request = self.lastContextMenuRequest()
            if request and not request.isContentEditable() and not sensitive(self.url()) and self.selectedText():
                selected = redact(self.selectedText()[:16000])
                group = menu.addMenu("Ask Ghazi AI")
                for title,tool,lang in [("Explain this","Explain",None),("Simplify this","Simplify",None),
                   ("Translate this","Translate",None),("Summarize this","Short summary",None),
                   ("Explain in Roman Urdu","Explain","Roman Urdu"),("Create study notes","Detailed notes",None),
                   ("Explain code","Explain code",None)]:
                    group.addAction(title,lambda checked=False,t=tool,l=lang:self.owner.tools.show_ai().preview(
                        selected,t,"Selection only • first 16,000 characters.",l))
        if self is self.owner.current() and self.selectedText() and self.lastContextMenuRequest() and not self.lastContextMenuRequest().isContentEditable():
            from ui.reading import read
            text = self.selectedText()
            menu.addAction("Read selection",lambda:read(self.owner,text))
        menu.addSeparator()
        menu.addAction("Print",self.owner.tools.print_page)
        menu.addAction("Save as PDF",self.owner.tools.pdf)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def started(self):
        self.loaded = False
        if self is self.owner.current():
            self.owner.tools.update()
        self.failed = False
        self.loading(0)

    def loading(self, value):
        self.progress = value
        if self is self.owner.current():
            self.owner.sync()

    def status_changed(self, info):
        self.failed = info.status() == info.LoadStatus.LoadFailedStatus
        if self is self.owner.current():
            self.owner.sync()

    def finished(self, ok):
        self.loaded = ok
        self.loading(100)
        if self is self.owner.current():
            self.owner.tools.update()
        if ok and not getattr(self,"closing",False):
            self.owner.session.record(self.url(),self.title())
        if ok and self.url() == START:
            self.populate()

    def home_visibility(self, minimized):
        origin = json.dumps(bytes(START.toEncoded()).decode())
        flag = json.dumps(minimized)
        self.page().runJavaScript(f"if(location.href==={origin}) window.homeVisibility?.({flag})")

    def populate(self):
        try:
            data = json.dumps(self.owner.db.shortcuts())
            origin = json.dumps(bytes(START.toEncoded()).decode())
            self.page().runJavaScript(f"if(location.href==={origin}) {{window.renderLinks?.({data}); window.applyPreferences?.({self.owner.tools.homepage()})}}")
        except sqlite3.Error:
            QMessageBox.warning(self, "Shortcuts", "Cannot read saved shortcuts.")

    def add_link(self):
        name, ok = QInputDialog.getText(self, "Add shortcut", "Name (reuse to replace)")
        if not ok or not name.strip():
            return
        value, ok = QInputDialog.getText(self, "Add shortcut", "Website address")
        if ok:
            try:
                url = destination(value, False)
                self.owner.db.save(name.strip()[:40], url.toString())
                for tab in self.owner.views():
                    if tab.url() == START:
                        tab.populate()
            except (ValueError, sqlite3.Error):
                QMessageBox.warning(self, "Shortcut", "Could not save. Check the website address and disk access.")


