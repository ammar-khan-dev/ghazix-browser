from PySide6.QtWidgets import (QDialog,QVBoxLayout,QTabWidget,QWidget,QFormLayout,QCheckBox,
    QLineEdit,QComboBox,QPushButton,QFileDialog,QLabel,QMessageBox,QSpinBox)
from PySide6.QtGui import QImageReader
from PySide6.QtWidgets import QScroller,QStackedWidget,QHBoxLayout,QListWidget,QListWidgetItem,QScrollArea
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QIcon
from core import ROOT
from core.shield import PRESETS,host
from ui.sites import SiteManager
from ui.dashboard import Switch,Timeline
from pathlib import Path
from core.address import ENGINES,destination
from ui.library import actions,confirm


class SettingsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.source_tab = window.current()
        self.setWindowTitle("GhaziX settings")
        self.resize(760,470)
        layout = QVBoxLayout(self)
        self.setObjectName("options")
        self.query = QLineEdit(placeholderText="Search settings")
        layout.addWidget(self.query)
        body = QHBoxLayout()
        layout.addLayout(body,1)
        self.categories = QListWidget()
        self.categories.setFixedWidth(208)
        self.categories.setIconSize(QSize(19,19))
        body.addWidget(self.categories)
        self.pages = QStackedWidget()
        body.addWidget(self.pages,1)
        self.categories.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.query.textChanged.connect(self.filter)
        self.fields = {}
        self.readers = {}
        self.scope = host(window.current().url().host())
        icons = iter(["home","star","search","lock","shield","panel","downloads","history","settings","assistant","info","saved"])
        descriptions = iter([
            "Choose what opens on launch and when you press Home.",
            "Customize the new tab and website text.",
            "Applies to both the address bar and homepage.",
            "Cookie restrictions may break sign-in and embedded site storage.",
            "Standard restricts cross-site cookies. Strict blocks all cookies and enables HTTPS and link cleaning. Neither conceals your IP.",
            "Timed grants apply to future requests at one origin until expiry or window close. Blocking either camera or microphone also blocks combined capture. Reset affects future requests.",
            "Downloads always require confirmation. Saved files remain on disk.",
            "Reduce motion and effects on this device.",
            "Optional cleanup runs on normal window close. Download records are always temporary. Files, bookmarks and shortcuts are preserved.",
            "Ghazi AI uses Qwen via local Ollama. GhaziX did not train Qwen. Apply preferences before testing. History uses Windows account protection.",
            "Desktop browser built with Python and Qt WebEngine.",
            "Manage local identities and optional Google access."
        ])
        def section(name):
            item = QListWidgetItem(QIcon(str(ROOT/"assets/icons"/(next(icons)+".svg"))),name)
            self.categories.addItem(item)
            area = QScrollArea()
            area.setWidgetResizable(True)
            QScroller.grabGesture(area.viewport(),QScroller.TouchGesture)
            area.setFrameShape(QScrollArea.NoFrame)
            self.pages.addWidget(area)
            page = QWidget()
            area.setWidget(page)
            column = QVBoxLayout(page)
            heading = QLabel(name)
            heading.setStyleSheet("font-size:24px;font-weight:600;padding:6px")
            column.addWidget(heading)
            note = QLabel(next(descriptions))
            note.setWordWrap(True)
            note.setStyleSheet("color:#b0adb1;padding:6px")
            column.addWidget(note)
            card = QWidget()
            card.setObjectName("card")
            column.addWidget(card)
            column.addStretch()
            form = QFormLayout(card)
            form.setSpacing(12)
            form.setContentsMargins(16,16,16,16)
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            return form
        def field(key,label,options=None):
            value = window.prefs.get(key)
            if options:
                widget = QComboBox()
                widget.addItems(list(options))
                widget.setCurrentText(value)
                read = widget.currentText
            elif isinstance(value,bool):
                widget = Switch(label)
                widget.setChecked(value)
                label = ""
                read = widget.isChecked
            elif isinstance(value,int):
                widget = QSpinBox()
                widget.setRange(10,30)
                widget.setValue(value)
                read = widget.value
            else:
                widget = QLineEdit(value)
                read = widget.text
            if label:
                form.addRow(label,widget)
            else:
                form.addRow(widget)
            self.fields[key],self.readers[key] = widget,read
        def action(text,callback):
            button = QPushButton(text)
            button.clicked.connect(callback)
            form.addRow(button)
        form = section("General")
        if not window.private:
            field("startup","On startup",["New tab","Home page","Blank page"])
        field("home","Home button URL")
        self.fields["home"].setPlaceholderText("Leave empty for the GhaziX homepage")
        field("panel","Show security panel")
        form = section("Appearance")
        if not window.private:
            field("startupAnimation","Show startup animation")
        field("animations","Enable animations")
        field("falcon","Shadow Falcon")
        field("birds","Background Flying Birds")
        field("particles","Background particles")
        field("sidebar","Show left sidebar")
        field("panelWidth","Shield sidebar width",["Auto","280","340","400","460"])
        field("font","Default website font size")
        field("wallpaper","Wallpaper")
        self.fields["wallpaper"].setReadOnly(True)
        action("Choose image",self.image)
        action("Restore default mountains",self.fields["wallpaper"].clear)
        form = section("Search Engine")
        field("engine","Address bar and homepage",ENGINES)
        form = section("Privacy")
        if not window.private:
            field("history","Save visits locally")
            action("Clear all saved visits",self.clear)
        else:
            form.addRow(QLabel("Ghost Mode • Preferences and bookmarks last only in this window."))
        action("Clear cookies",lambda:self.purge(True))
        action("Clear HTTP cache",lambda:self.purge(False))
        action("Open Ghost Mode",window.tools.ghost)
        field("cookies","Cookies",["Allow","Restrict third-party","Block all"])
        action("Manage cookie domains",lambda:self.sites(2))
        form = section("Ghazi Shield")
        self.preset = QComboBox()
        self.preset.addItems(["Standard","Strict","Custom"])
        form.addRow("Privacy preset",self.preset)
        field("ads","Block known ad hosts")
        field("trackers","Block known tracking hosts")
        field("https","Require HTTPS outside loopback")
        field("clean","Strip UTM tags from simple links")
        self.preset.currentTextChanged.connect(self.choose)
        for key in PRESETS["Standard"]:
            item = self.fields[key]
            signal = item.toggled if isinstance(item,QCheckBox) else item.currentTextChanged
            signal.connect(self.detect)
        self.detect()
        action("Manage host exceptions",lambda:self.sites(0))
        action("Activity and radar",lambda:window.tools.dialog(Timeline(window)))
        form = section("Website Permissions")
        note = QLabel("Camera and microphone unavailable on this device. Capture requests are denied even with a saved allowance.")
        note.setWordWrap(True)
        form.addRow(note)
        field("popups","Automatic pop-ups",["Block","Ask"])
        action("Manage all remembered decisions",lambda:self.sites(1))
        if self.scope:
            action("Review "+self.scope,lambda:self.sites(1,self.scope))
        form = section("Downloads")
        field("directory","Folder")
        action("Choose folder",self.directory)
        field("ask","Ask where to save each file")
        form = section("Performance")
        action("Memory saver and budgets",window.desk.commands["Memory saver"])
        action("Keyboard shortcuts",window.desk.commands["Keyboard shortcuts"])
        field("reduced","Reduce motion by pausing homepage animations")
        field("effects","Enable decorative glows and hover transitions")
        form = section("Advanced")
        if window.prefs.get("cachePending"):
            form.addRow(QLabel("Last HTTP cache cleanup was not confirmed."))
        if window.prefs.get("cleanupPending"):
            form.addRow(QLabel("Last exit • some observed cookie removals were unconfirmed."))
        if window.private:
            form.addRow(QLabel("Ghost browsing data is temporary."))
        else:
            action("Back up links for this Windows account",lambda:self.links(False))
            action("Merge a link backup…",lambda:self.links(True))
            field("exitHistory","Clear saved visits on exit")
            field("exitCookies","Request cookie removal on exit")
            field("exitCache","Clear HTTP cache on exit")
        if not window.private:
            from ghazi_ai.provider import installed,MODELS,LANGUAGES
            ai = window.ai
            form = section("Ghazi AI")
            field("aiEnabled","Enable Ghazi AI")
            state = QLabel()
            state.setWordWrap(True)
            self.ai_status = state
            self.cli = "CLI detected • " if installed() else "CLI not found • "
            ai.changed.connect(self.update_status)
            self.update_status()
            form.addRow(state)
            action("Test connection / retry",ai.check)
            field("aiModel","Target model",MODELS)
            field("aiLanguage","Language",LANGUAGES)
            field("aiPreset","Performance",["Lightweight","Balanced","Quality"])
            field("aiContext","Context tokens",["2048","4096","8192"])
            field("aiIdle","Unload after idle",["30s","1m","5m","0s"])
            field("aiThreads","CPU threads",["2","3","4"])
            field("aiLength","Reply tokens • 256 short, 1024 detailed",["256","512","1024","2048","4096"])
            def preset(i):
                for name,value in zip(("aiModel","aiContext","aiLength"),
                        [(MODELS[1],"2048","256"),(MODELS[0],"4096","512"),(MODELS[2],"4096","1024")][i]):
                    self.fields[name].setCurrentText(value)
            self.fields["aiPreset"].activated.connect(preset)
            action("Unload model",ai.unload)
            action("Install guide",lambda:QMessageBox.information(self,"Setup",
                "Install the signed Windows distribution from https://ollama.com/download/windows. Start Ollama on 127.0.0.1:11434. Test the connection, then download the primary model. Other targets require separate manual setup."))
            action("Download qwen3:1.7b",lambda:self.pull_ai())
            field("aiHistory","Save chat history on this Windows account")
            action("Clear all saved AI conversations",self.clear_ai)
        else:
            next(icons)
            next(descriptions)
        form = section("About GhaziX")
        form.addRow(QLabel("GhaziX Browser   1.0.0\n\nDeveloped by Muhammad Ammar Khan\nYour Privacy. Your Power.\nGhazi AI uses Qwen through Ollama."))
        if window.profiles and not window.private:
            window.profiles.settings(section("Profiles & Accounts"))
        buttons = actions(layout,[("Reset defaults",self.reset),("Cancel",self.reject),("Apply",self.save)])

        primary = buttons.itemAt(2).widget()
        primary.setObjectName("primary")
        primary.setShortcut("Ctrl+Return")
        primary.setToolTip("Apply (Ctrl+Enter)")
        self.initial = {key:read() for key,read in self.readers.items()}
        self.categories.setCurrentRow(0)

    def links(self,restore):
        from core import link_backup
        import sqlite3
        picker = QFileDialog.getOpenFileName if restore else QFileDialog.getSaveFileName
        path,_ = picker(self,"Windows account link archive","","GhaziX links (*.gxl)")
        if not path:
            return
        try:
            if restore:
                count = link_backup.restore(self.window.db,path,lambda n:confirm(self,
                    f"Merge {n} bookmarks and shortcuts? Existing addresses and shortcut names take priority."))
                if count is None:
                    return
                self.window.tools.apply()
            else:
                count = link_backup.export(self.window.db,path)
            QMessageBox.information(self,"Links",f"{count} links {'added' if restore else 'backed up'}. Vault and browser data are separate.")
        except Exception:
            QMessageBox.warning(self,"Links","Check the Windows account, archive and disk. Choose a new filename for export.")

    def update_status(self):
        text = self.cli+self.window.ai.status
        if self.ai_status.text()!=text:
            self.ai_status.setText(text)

    def pull_ai(self):
        ai = self.window.ai
        if not ai.connected:
            ai.check()
            return
        if confirm(self,"Download qwen3:1.7b from Ollama's registry? This requires a large internet download."):
            ai.pull()

    def clear_ai(self):
        ai = self.window.ai
        if ai.storage and confirm(self,"Delete all saved AI conversations and clear this chat?"):
            ai.new()
            try:
                ai.storage.clear()
            except Exception:
                QMessageBox.warning(self,"History","Could not clear local AI history.")

    def sites(self,index,query=""):
        self.window.tools.dialog(SiteManager(self.window,index,query))

    def choose(self,name):
        for key,value in PRESETS.get(name,{}).items():
            field = self.fields[key]
            field.blockSignals(True)
            if isinstance(value,bool):
                field.setChecked(value)
            else:
                field.setCurrentText(value)
            field.blockSignals(False)

    def detect(self,*args):
        name = next((k for k,values in PRESETS.items() if all(self.readers[x]()==v for x,v in values.items())),"Custom")
        self.preset.blockSignals(True)
        self.preset.setCurrentText(name)
        self.preset.blockSignals(False)

    def filter(self,text):
        first = -1
        for i in range(self.categories.count()):
            item = self.categories.item(i)
            page = self.pages.widget(i)
            labels = [x.text() for cls in (QLabel,QPushButton,QCheckBox) for x in page.findChildren(cls)]
            hit = text.casefold() in " ".join([item.text()]+labels).casefold()
            item.setHidden(not hit)
            if hit and first<0:
                first = i
        self.pages.setVisible(first>=0)
        self.categories.setCurrentRow(first)

    def image(self):
        name,_ = QFileDialog.getOpenFileName(self,"Wallpaper","","Images (*.png *.jpg *.jpeg *.webp)")
        if name and QImageReader(name).canRead():
            self.fields["wallpaper"].setText(name)

    def directory(self):
        name = QFileDialog.getExistingDirectory(self,"Download location")
        if name:
            self.fields["directory"].setText(name)

    def purge(self,cookies):
        if confirm(self,"Delete cookies and sign out of sites?" if cookies else "Clear cached HTTP resources?"):
            profile = self.window.profile
            if cookies:
                profile.cookieStore().deleteAllCookies()
            else:
                profile.clearHttpCache()

    def clear(self):
        if confirm(self,"Delete all saved history and forget recently closed tabs?"):
            self.window.db.clear(0)
            self.window.session.closed.clear()

    def reset(self):
        if confirm(self,"Restore default preferences? Saved data will be kept."):
            self.window.shield.change({k:v for k,v in self.window.prefs.defaults.items() if k not in ("exceptions","decisions","localRules","previousRules","ruleTime")})
            self.accept()

    def save(self):
        values = {key:read() for key,read in self.readers.items()}
        try:
            if values["home"]:
                values["home"] = destination(values["home"],False).toString()
            if not Path(values["directory"]).is_dir() or not Path(values["directory"]).is_absolute():
                raise ValueError
        except ValueError:
            QMessageBox.warning(self,"Settings","Check the home URL and choose an existing download directory.")
            return
        changed = {k:v for k,v in values.items() if self.initial[k]!=v}
        if any(k.startswith("exit") and v for k,v in changed.items()) and not confirm(self,"Enable automatic deletion of selected data on exit?"):
            return
        if changed.get("aiHistory") and not confirm(self,"Save future conversations locally under this Windows account? Avoid entering personal or sensitive text."):
            return
        if changed:
            if "aiHistory" in changed and self.window.ai:
                self.window.ai.new()
            if self.window.ai and any(k.startswith("ai") for k in changed):
                self.window.ai.stop()
            self.window.shield.change(changed)
        self.accept()
