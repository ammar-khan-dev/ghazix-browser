from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QTabWidget,QWidget,
    QComboBox,QLabel,QProgressBar,QFileDialog,QLineEdit,QPlainTextEdit,QPushButton,QMessageBox,QTreeWidget,QTreeWidgetItem)
from core.inspection import digest, compare, decode_qr
from core.shield import warning, host
from ui.library import actions,confirm
from ui.sites import SiteManager

workers = ThreadPoolExecutor(max_workers=2)


class Checkup(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.w = w
        self.setWindowTitle("GhaziX   •   Security checkup")
        self.resize(870,655)
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        def page(name):
            pane = QWidget()
            self.tabs.addTab(pane,name)
            return QVBoxLayout(pane)
        overview = page("Privacy health")
        self.title = QLabel()
        self.title.setStyleSheet("font-size:21px;font-weight:600;padding:10px")
        overview.addWidget(self.title)
        self.table = QTreeWidget()
        self.table.setHeaderLabels(["Control","Observed state"])
        self.table.setColumnWidth(0,210)
        self.table.setRootIsDecorated(False)
        self.table.setWordWrap(True)
        overview.addWidget(self.table)
        self.tips = QLabel()
        self.tips.setWordWrap(True)
        overview.addWidget(self.tips)
        actions(overview,[("Review permissions",lambda:w.tools.dialog(SiteManager(w,1))),
                          ("Exceptions",lambda:w.tools.dialog(SiteManager(w)))])
        run = QPushButton("Run security checkup")
        run.setObjectName("primary")
        run.clicked.connect(self.refresh)
        overview.addWidget(run)
        rules = page("Filter lists")
        self.rule_info = QLabel()
        self.rule_info.setTextFormat(Qt.PlainText)
        self.rule_info.setWordWrap(True)
        rules.addWidget(self.rule_info)
        rules.addStretch()
        actions(rules,[("Import local JSON",self.import_file),("Restore previous",self.rollback)])
        files = page("File integrity")
        self.algorithm = QComboBox()
        self.algorithm.addItems(["SHA256","SHA512"])
        files.addWidget(self.algorithm)
        self.expected = QLineEdit(placeholderText="Paste a trusted expected checksum")
        files.addWidget(self.expected)
        self.value = QPlainTextEdit()
        self.value.setReadOnly(True)
        files.addWidget(self.value)
        self.value.setAcceptDrops(False)
        self.expected.setAcceptDrops(False)
        self.bar = QProgressBar()
        files.addWidget(self.bar)
        self.result = QLabel("Drop a local file here. A match only confirms consistency with the supplied checksum.")
        self.result.setWordWrap(True)
        files.addWidget(self.result)
        self.expected.textChanged.connect(self.match)
        self.algorithm.currentIndexChanged.connect(self.reset)
        actions(files,[("Choose file",self.file),("Cancel",lambda:self.stop.set()),
                       ("Copy checksum",self.copy)])
        qr = page("Inspect QR")
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        qr.addWidget(self.text)
        self.reason = QLabel("Local PNG, JPEG or BMP. Inspect the content before opening a link.")
        self.reason.setTextFormat(Qt.PlainText)
        self.reason.setWordWrap(True)
        qr.addWidget(self.reason)
        actions(qr,[("Select QR image",self.qr),("Review and open",self.navigate)])
        self.target = None
        self.stop = Event()
        self.job = None
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.finish)
        self.finished.connect(lambda *_:self.stop.set())
        self.setAcceptDrops(True)
        self.refresh()

    def import_file(self):
        path,_ = QFileDialog.getOpenFileName(self,"Trusted CC0 rule file","","JSON (*.json)")
        if path:
            from core.rule_update import MAX_BYTES
            try:
                with open(path,"rb") as source:
                    self.install(source.read(MAX_BYTES+1).decode())
            except (OSError,UnicodeError):
                QMessageBox.warning(self,"Rules","Unable to read file.")

    def rollback(self):
        self.install(self.w.prefs.get("previousRules"))

    def install(self,text):
        from core.rule_update import apply_update,validate
        try:
            rules = validate(text)
            if confirm(self,f"Replace both lists with version {rules['version']} from a source you trust? Verify the CC0 license independently. Reload affected tabs."):
                apply_update(self.w.shield,text)
                self.refresh()
        except (TypeError,ValueError,RecursionError):
            QMessageBox.warning(self,"Rules","Invalid or unavailable list. No update applied.")

    def refresh(self):
        w = self.w
        e = w.shield
        get = w.prefs.get
        tab = w.current()
        url = tab.url()
        counts = e.activity.counts
        self.title.setText(("Ghost" if w.private else "Local")+" checkup    •    "+datetime.now().strftime("%Y-%m-%d   %H:%M:%S"))
        self.table.clear()
        def row(name,value):
            item = QTreeWidgetItem(self.table,[name,value])
            item.setToolTip(1,value)
        policy = e.interceptor.policy
        active = bool(policy.ads or policy.trackers)
        row("Ghazi Shield",("Active" if active else "Off") if e.ready else "Rules unavailable")
        row("Enabled filters","  •  ".join(k for k in ("ads","trackers") if getattr(policy,k)) or "None")
        row("Rule sources",getattr(e,"source","Bundled CC0")+"  •  "+str(len(set().union(*e.rules.values())))+" unique hosts")
        self.rule_info.setText(getattr(e,"source","Unavailable")+"\nLast import request   "+(get("ruleTime") or "None")+
            "\nOnly import trusted CC0 files following core/rules.json. Source claims are unverified. Incorrect hostnames can break websites. Ghost changes are temporary.")
        row("Cookies",get("cookies"))
        row("HTTPS-only / URL cleaner"," / ".join("On" if get(k) else "Off" for k in ("https","clean")))
        row("History / pop-ups",("Saved" if get("history") and not w.private else "Off")+"  /  "+get("popups"))
        row("Decisions / exceptions",f"{len(e.decisions())} decisions  •  {len(e.exceptions)} host exceptions")
        row("Blocked this session",f"{counts['Ad']} ads  •  {counts['Tracker']} trackers")
        row("Ghazi Vault","Unavailable in Ghost" if w.private else
            ("Locked" if w.db._path and Path(w.db._path).with_name("vault.gxv").exists() else "Not configured"))
        if url.scheme() in ("http","https"):
            row("Current site",host(url.host()))
            row("Connection",url.scheme().upper() if tab.loaded and not tab.failed else "Unconfirmed")
            row("URL indicators",warning(url) or "No local pattern matched")
            row("Site evidence","Certificate chain, site tracker totals and request history unknown")
        tips = []
        if not active or not e.ready:
            tips.append("Review filter settings.")
        if not get("https"):
            tips.append("Consider HTTPS-only.")
        if get("cookies")=="Allow":
            tips.append("Consider restricting third-party cookies.")
        if e.decisions() or e.exceptions:
            tips.append("Review grants and exceptions.")
        self.tips.setText(" ".join(tips)+"  These observations cannot establish site safety.")

    def reset(self):
        self.value.clear()
        self.result.clear()
        self.bar.setValue(0)

    def copy(self):
        if self.value.toPlainText():
            QApplication.clipboard().setText(self.value.toPlainText())

    def match(self):
        value = self.value.toPlainText()
        if value:
            self.result.setText(("Match" if compare(value,self.expected.text()) else "Mismatch")
                                if self.expected.text().strip() else "Provide an expected checksum to compare.")

    def dragEnterEvent(self,event):
        urls = event.mimeData().urls()
        if len(urls)==1 and urls[0].isLocalFile() and not self.job:
            event.acceptProposedAction()

    def dropEvent(self,event):
        self.tabs.setCurrentIndex(2)
        self.start(Path(event.mimeData().urls()[0].toLocalFile()),False)

    def file(self):
        path,_ = QFileDialog.getOpenFileName(self,"Local file")
        if path:
            self.start(Path(path),False)

    def qr(self):
        path,_ = QFileDialog.getOpenFileName(self,"QR image","","Images (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.start(Path(path),True)

    def start(self,path,qr):
        if self.job:
            return
        self.is_qr = qr
        self.stop = Event()
        self.percent = 0
        self.algorithm.setEnabled(False)
        if qr:
            self.target = None
            self.text.clear()
            self.reason.setText("Reading image…")
            self.job = workers.submit(decode_qr,path)
        else:
            self.reset()
            self.result.setText("Reading file…")
            self.job = workers.submit(digest,path,self.algorithm.currentText().lower(),
                                      self.stop,lambda value:setattr(self,"percent",value))
        self.poll.start(70)

    def finish(self):
        self.bar.setValue(self.percent)
        if not self.job.done():
            return
        self.poll.stop()
        self.algorithm.setEnabled(True)
        job,self.job = self.job,None
        try:
            value = job.result()
        except Exception:
            (self.reason if self.is_qr else self.result).setText("Unable to read this file or format.")
            return
        if self.is_qr:
            self.text.setPlainText(value)
            url = QUrl(value,QUrl.StrictMode)
            if url.isValid() and url.scheme() in ("https","http") and url.host() and not url.userInfo():
                self.target = url
                self.reason.setText(host(url.host())+"  •  "+(warning(url) or "Verify this destination yourself."))
            else:
                self.reason.setText("Preview only. A plain HTTP(S) address without credentials is required.")
        elif value is None:
            self.result.setText("Cancelled")
        else:
            self.value.setPlainText(value)
            self.match()

    def navigate(self):
        if self.target and confirm(self,"Open the displayed link on "+host(self.target.host())+" in a new tab?"):
            self.accept()
            self.w.new_tab(blank=True).setUrl(self.target)

