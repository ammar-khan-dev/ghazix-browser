from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QColor,QShortcut,QKeySequence
from PySide6.QtWidgets import (QLineEdit,QListWidget,QListWidgetItem,QInputDialog,
    QComboBox,QMessageBox,QKeySequenceEdit,QTreeWidget,QTreeWidgetItem)
from ui.performance import Surface,caption,button,line
from ui.library import confirm


class CommandPalette(Surface):
    def __init__(self,w,tabs=False):
        super().__init__(w,"Find tabs" if tabs else "Command palette",640,460)
        self.query = QLineEdit(placeholderText="Search commands or tabs…")
        self.box.addWidget(self.query)
        self.items = QListWidget()
        self.box.addWidget(self.items)
        self.actions = []
        self.targets = []
        if not tabs:
            for name,fn in w.desk.commands.items():
                self.add(name+"    "+w.desk.keys.get(name,""),fn,None)
        for t in w.desk.ordered():
            title = w.tabs.tabText(w.desk.index(t))
            self.add(f"{title}    {t.url().host()}    /    {t.space}    {t.group}",lambda t=t:w.desk.activate(t),t)
        self.query.textChanged.connect(self.search)
        self.items.itemActivated.connect(self.run)
        self.query.returnPressed.connect(self.run)
        for key,step in [("Down",1),("Up",-1)]:
            QShortcut(key,self.query,context=Qt.WidgetShortcut,activated=lambda s=step:self.move(s))
        self.items.setCurrentRow(self.targets.index(w.current()) if tabs else 0)
        if tabs:
            button(self.box,"Close selected tab…",self.remove).setAutoDefault(False)
        self.query.setFocus()

    def add(self,text,fn,target):
        self.items.addItem(text)
        self.actions.append(fn)
        self.targets.append(target)

    def move(self,step):
        for i in range(1,self.items.count()+1):
            n = (self.items.currentRow()+i*step)%self.items.count()
            if not self.items.item(n).isHidden():
                self.items.setCurrentRow(n)
                break

    def search(self,text):
        self.items.setCurrentRow(-1)
        for n in range(self.items.count()):
            item = self.items.item(n)
            item.setHidden(text.casefold() not in item.text().casefold())
            if not item.isHidden() and self.items.currentRow()<0:
                self.items.setCurrentRow(n)

    def run(self,*args):
        n = self.items.currentRow()
        if n>=0 and not self.items.item(n).isHidden():
            fn = self.actions[n]
            self.close()
            fn()

    def remove(self):
        n = self.items.currentRow()
        if n>=0 and confirm(self,"Close selected tab? Unsaved work may be lost."):
            self.w.desk.close(self.targets[n])
            self.close()


class ShortcutSettings(Surface):
    def __init__(self,w):
        super().__init__(w,"Keyboard shortcuts",630,480)
        self.query = QLineEdit(placeholderText="Find a command")
        self.box.addWidget(self.query)
        self.list = QTreeWidget()
        self.list.setHeaderLabels(["Command","Shortcut"])
        self.list.setColumnWidth(0,340)
        self.box.addWidget(self.list)
        self.editor = QKeySequenceEdit()
        self.editor.setMaximumSequenceLength(1)
        self.box.addWidget(self.editor)
        row = line(self.box)
        button(row,"Assign",self.apply)
        button(row,"Restore defaults",self.reset)
        self.query.textChanged.connect(self.populate)
        self.list.currentItemChanged.connect(self.read)
        self.populate()

    def populate(self):
        self.list.clear()
        for title,key in self.w.desk.keys.items():
            if self.query.text().casefold() in title.casefold():
                QTreeWidgetItem(self.list,[title,key])
        self.list.setCurrentItem(self.list.topLevelItem(0))

    def read(self,item):
        if item:
            self.editor.setKeySequence(QKeySequence(item.text(1)))

    def apply(self):
        item = self.list.currentItem()
        if not item:
            return
        key = self.editor.keySequence()
        name = item.text(0)
        desk = self.w.desk
        reserved = ("Ctrl+C","Ctrl+X","Ctrl+V","Ctrl+Z","Ctrl+Y","Ctrl+A","Ctrl+S")
        if (key.isEmpty() or not key.toString().startswith(("Ctrl+","Alt+","Shift+F","Shift+Esc"))
                or any(key==QKeySequence(k) for k in reserved)
                or any(s is not desk.bindings[name] and s.key()==key for s in self.w.findChildren(QShortcut))):
            QMessageBox.warning(self,"Shortcut","Use a free Ctrl or Alt combination. Navigation and editing keys are reserved.")
            return
        desk.keys[name] = key.toString()
        desk.bind()
        self.populate()

    def reset(self):
        self.w.desk.keys = self.w.desk.defaults.copy()
        self.w.desk.bind()
        self.populate()


class WorkspaceManager(Surface):
    def __init__(self,w):
        super().__init__(w,"Workspaces and groups",850,530)
        self.desk = w.desk
        caption(self.box,"Workspaces filter tabs within this window. Cookies and sign-ins are shared. Saved sessions can retain groups and workspace names.")
        row = line(self.box)
        self.spaces = QComboBox()
        row.addWidget(self.spaces,1)
        for name,fn in [("Switch",self.switch),("Create",self.create),("Rename",self.rename),("Delete",self.delete)]:
            button(row,name,fn)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Tab","Workspace","Group"])
        self.tree.setColumnWidth(0,365)
        self.tree.setColumnWidth(1,180)
        self.box.addWidget(self.tree)
        row = line(self.box)
        button(row,"Move to workspace",self.assign)
        button(row,"Set group",self.group)
        button(row,"Rename group",self.rename_group)
        button(row,"Ungroup",lambda:self.set_group("","#eeeeee"))
        row = line(self.box)
        button(row,"Collapse / expand",self.fold)
        button(row,"Close group…",self.close_group)
        button(row,"Go to tab",lambda:self.desk.activate(self.selected()))
        self.refresh()

    def refresh(self):
        self.spaces.clear()
        self.spaces.addItems(sorted(self.desk.spaces))
        self.spaces.setCurrentText(self.desk.space)
        self.tree.clear()
        self.rows = self.desk.ordered()
        for t in self.rows:
            item = QTreeWidgetItem(self.tree,[self.w.tabs.tabText(self.desk.index(t)),t.space,t.group])
            item.setForeground(2,QColor(t.color))
            if t is self.w.current():
                self.tree.setCurrentItem(item)

    def selected(self):
        i = self.tree.indexOfTopLevelItem(self.tree.currentItem())
        return self.rows[i] if i>=0 and self.rows[i] in self.w.views() else None

    def switch(self):
        self.desk.switch_space(self.spaces.currentText())
        self.refresh()

    def ask(self,prompt):
        value,ok = QInputDialog.getText(self,"GhaziX",prompt)
        return value.strip()[:40] if ok else ""

    def create(self):
        name = self.ask("Workspace name")
        if name:
            self.desk.spaces.add(name)
            self.desk.switch_space(name)
            self.refresh()

    def replace(self,name):
        old = self.spaces.currentText()
        if old=="Main" or not name or old==name:
            return
        for t in self.w.views():
            if t.space==old:
                t.space = name
        self.desk.spaces.discard(old)
        self.desk.spaces.add(name)
        if self.desk.space==old:
            self.desk.space = name
        self.desk.sync()
        self.refresh()

    def rename(self):
        self.replace(self.ask("New name • Main is reserved"))

    def delete(self):
        if confirm(self,"Delete workspace and move tabs to Main? Main is permanent."):
            self.replace("Main")

    def assign(self):
        t = self.selected()
        if t:
            t.space = self.spaces.currentText()
            self.desk.switch_space(t.space)
            self.desk.activate(t)
            self.refresh()

    def set_group(self,name,color):
        t = self.selected()
        if t:
            t.group,t.color = name,color
            self.desk.sync()
            self.refresh()

    def group(self):
        name = self.ask("New or existing group name")
        if name:
            color,ok = QInputDialog.getItem(self,"Group","Accent",["#ff7588","#89bdff","#63d7b2","#ffbd76"],0,False)
            if ok:
                self.set_group(name,color)
                for t in self.members():
                    t.color = color
                self.desk.sync()
                self.refresh()

    def members(self):
        t = self.selected()
        return [v for v in self.w.views() if t and t.group and (v.group,v.space)==(t.group,t.space)]

    def rename_group(self):
        names = self.members()
        name = self.ask("New group name")
        if name:
            for t in names:
                t.group = name
            self.desk.sync()
            self.refresh()

    def fold(self):
        t = self.selected()
        if t and t.group:
            self.desk.collapsed.symmetric_difference_update({(t.space,t.group)})
            self.desk.sync()

    def close_group(self):
        items = self.members()
        if items and confirm(self,f"Close {len(items)} tabs including unsaved work?"):
            for t in items:
                self.desk.close(t)
            self.refresh()


class Sessions(Surface):
    def __init__(self,w):
        super().__init__(w,"Saved sessions",650,420)
        self.manager = w.desk.sessions
        caption(self.box,"Opt in by saving. Only eligible website origins, group labels and workspace names are stored locally in plain text. Paths, queries, fragments and flagged addresses are excluded. Restoring opens site homepages.")
        self.list = QListWidget()
        self.box.addWidget(self.list)
        self.status = caption(self.box,"")
        row = line(self.box)
        button(row,"Save current…",self.save)
        button(row,"Restore",self.restore)
        button(row,"Delete",self.delete)
        button(row,"Use at startup",self.startup)
        button(row,"Disable startup",lambda:self.startup(False))
        self.refresh()

    def refresh(self):
        self.list.clear()
        self.list.addItems(sorted(self.manager.saved))
        self.status.setText("Startup   /   "+(self.w.prefs.get("startSession") or "Off"))

    def name(self):
        return self.list.currentItem().text() if self.list.currentItem() else ""

    def save(self):
        name,ok = QInputDialog.getText(self,"Save","Session name")
        if ok and name.strip() and (name not in self.manager.saved or confirm(self,"Replace existing snapshot?")):
            if not self.manager.save(name):
                QMessageBox.warning(self,"Session","Save failed. Check storage and select between 1 and 50 eligible websites.")
            self.refresh()

    def restore(self):
        if self.name():
            self.manager.restore(self.name())
            self.close()

    def startup(self,enabled=True):
        self.w.prefs.update({"startSession":self.name() if enabled else ""})
        self.refresh()

    def delete(self):
        name = self.name()
        if name and confirm(self,"Delete this saved session?"):
            del self.manager.saved[name]
            if not self.manager.write():
                QMessageBox.warning(self,"Session","Unable to update storage.")
            if name==self.w.prefs.get("startSession"):
                self.startup(False)
            self.refresh()

