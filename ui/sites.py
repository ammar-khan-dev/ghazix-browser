from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLineEdit,QListWidget,QTabWidget,
    QLabel,QMessageBox,QWidget,QComboBox)
from core.shield import exception_host,host
from ui.library import actions,confirm


class SiteManager(QDialog):
    def __init__(self,w,index=0,query=""):
        super().__init__(w)
        self.w,self.engine = w,w.shield
        self.setWindowTitle("Site controls")
        self.resize(700,470)
        layout = QVBoxLayout(self)
        self.search = QLineEdit(query)
        self.search.setPlaceholderText("Filter by host or enter a new exception")
        layout.addWidget(self.search)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.lists = []
        self.keys = []
        for i,(title,description) in enumerate([
            ("Exceptions","Skip ad and tracker rules for this exact host across ports. Reload affected tabs."),
            ("Permissions","Select a remembered origin and capability. Reset returns to the default policy."),
            ("Cookies","Observed cookie domains only. Domain cookies may affect subdomains. Current-site controls cover this tab’s top-level origin. Other frames and site databases are excluded.")]):
            page = QWidget()
            column = QVBoxLayout(page)
            note = QLabel(description)
            note.setWordWrap(True)
            column.addWidget(note)
            items = QListWidget()
            self.lists.append(items)
            column.addWidget(items)
            self.tabs.addTab(page,title)
            if i==0:
                actions(column,[("Add host",self.add),("Remove",self.remove),("Reset all exceptions",self.reset)])
            elif i==1:
                actions(column,[("Allow",lambda:self.edit("Allow")),("Block",lambda:self.edit("Block")),
                                ("Reset",lambda:self.edit("Ask")),("Reset origin",self.reset_origin)])
            else:
                actions(column,[("Refresh",self.refresh),("Delete selected cookies",self.delete)])
                actions(column,[("Inspect current storage",lambda:self.storage(False)),("Clear current web storage…",lambda:self.storage(True))])
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.tabs.setCurrentIndex(index)
        self.search.textChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        counts = {}
        for domain,_,_ in self.engine.cookies:
            counts[domain] = counts.get(domain,0)+1
        self.keys = []
        for items,mapping in zip(self.lists,[dict.fromkeys(self.engine.exceptions,"Filtering off"),
                                            self.engine.displayed(),counts]):
            items.clear()
            keys = [k for k in sorted(mapping) if self.search.text().lower() in k.lower()]
            self.keys.append(keys)
            for k in keys:
                items.addItem(f"{k}    •    {mapping[k]}")

    def selected(self,index):
        row = self.lists[index].currentRow()
        return self.keys[index][row] if row>=0 else None

    def add(self):
        try:
            name = exception_host(self.search.text())
            self.engine.exception(name,True)
            self.search.clear()
            self.refresh()
        except ValueError:
            QMessageBox.warning(self,"Host","Enter a valid hostname without a path or credentials.")

    def remove(self):
        if key := self.selected(0):
            self.engine.exception(key,False)
            self.refresh()

    def reset(self):
        if confirm(self,"Remove every filtering exception?"):
            self.engine.change({"exceptions":""})
            self.refresh()

    def edit(self,value):
        if key := self.selected(1):
            if value=="Allow" and key.split(" ")[-1] in ("MediaAudioCapture","MediaVideoCapture","MediaAudioVideoCapture"):
                self.status.setText("Camera and microphone unavailable. Saved permissions cannot enable these devices.")
                return
            if confirm(self,f"Set {key} to {value}?"):
                self.engine.remember(*key.split(" "),value)
                self.refresh()

    def reset_origin(self):
        if key := self.selected(1):
            origin = key.split(" ")[0]
            if confirm(self,"Reset all saved decisions for "+origin+"?"):
                for k in self.engine.decisions():
                    if k.startswith(origin+" "):
                        self.engine.remember(*k.split(" "),"Ask")
                self.refresh()

    def storage(self,clear):
        import json,shiboken6
        from ui.privacy import origin
        tab = self.w.current()
        if self.w.in_settings():
            tab = getattr(self.w.options,"source_tab",None)
        if tab not in self.w.views() or not origin(tab.url()) or not tab.loaded:
            self.status.setText("Open an HTTP(S) site before opening Settings.")
            return
        site = origin(tab.url())
        if clear and not confirm(self,"Clear localStorage and this tab's sessionStorage for "+site+"? This can remove unsaved work or sign you out. Cookies and IndexedDB stay unchanged."):
            return
        if tab not in self.w.views() or origin(tab.url())!=site:
            return
        script = """(()=>{try{
          if(location.origin!==TARGET)return "";
          if(REMOVE){localStorage.clear();sessionStorage.clear()}
          return "Local keys "+localStorage.length+" • Session keys "+sessionStorage.length
        }catch(e){return ""}})()"""
        def result(value):
            if shiboken6.isValid(self):
                self.status.setText(site+" • "+(value or "Access unavailable or page changed"))
        tab.page().runJavaScript(script.replace("TARGET",json.dumps(site)).replace("REMOVE",json.dumps(clear)),1,result)

    def delete(self):
        domain = self.selected(2)
        if domain and confirm(self,f"Delete cookies scoped to {domain}? This can sign you out."):
            from PySide6.QtCore import QTimer
            selected = {k:c for k,c in self.engine.cookies.items() if k[0]==domain}
            if not selected:
                self.status.setText("Inventory changed. Refresh and try again.")
                return
            self.status.setText("Waiting for cookie removal events…")
            for cookie in selected.values():
                self.w.profile.cookieStore().deleteCookie(cookie)
            def verify():
                left = sum(key in self.engine.cookies for key in selected)
                self.status.setText(f"{len(selected)-left} of {len(selected)} selected cookies absent from inventory. {left} unconfirmed.")
                self.refresh()
            QTimer.singleShot(1000,self,verify)
