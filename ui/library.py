import sqlite3
from datetime import datetime
from PySide6.QtCore import Qt, QBuffer, QIODevice
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QVBoxLayout, QPushButton,
    QTreeWidget, QTreeWidgetItem, QLineEdit, QComboBox, QInputDialog, QMessageBox)
from core.address import destination


def actions(layout, pairs):
    line = QHBoxLayout()
    layout.addLayout(line)
    for text, callback in pairs:
        button = QPushButton(text)
        button.clicked.connect(lambda checked=False, fn=callback: fn())
        line.addWidget(button)
    return line


def confirm(parent, text):
    return QMessageBox.question(parent, "GhaziX", text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes


class BookmarkDialog(QDialog):
    def __init__(self, window, entry=None):
        super().__init__(window)
        self.window = window
        tab = window.current()
        if entry is None:
            rows = window.db.bookmarks(tab.url().toString())
            entry = rows[0] if rows else (None,tab.title(),tab.url().toString(),None,None)
        self.key, title, self.url, folder, self.icon = entry
        self.setWindowTitle("Edit bookmark" if self.key else "Add bookmark")
        self.resize(480,210)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.name = QLineEdit(title)
        self.address = QLineEdit(self.url)
        self.folders = QComboBox()
        self.folders.addItem("Unfiled")
        for key, name in window.db.folders():
            self.folders.addItem(name,key)
            if key == folder:
                self.folders.setCurrentIndex(self.folders.count()-1)
        form.addRow("Title",self.name)
        form.addRow("URL",self.address)
        form.addRow("Folder",self.folders)
        items = [("Save",self.save),("Cancel",self.reject)]
        if self.key:
            items.append(("Remove",self.remove))
        actions(layout,items)

    def remove(self):
        self.window.db.remove_bookmark(self.key)
        self.accept()

    def save(self):
        try:
            url = destination(self.address.text(),False).toString()
            icon = self.icon if url == self.url else None
            tab = self.window.current()
            if tab.url().toString()==url and not tab.icon().isNull():
                buffer = QBuffer()
                buffer.open(QIODevice.WriteOnly)
                tab.icon().pixmap(32,32).save(buffer,"PNG")
                icon = bytes(buffer.data())
            self.window.db.bookmark(self.name.text().strip() or url,url,self.folders.currentData(),icon,self.key)
            self.accept()
        except (ValueError,sqlite3.Error):
            QMessageBox.warning(self,"Bookmark","Check the address. Each URL can only be saved once.")


class Library(QDialog):
    def __init__(self, window, history=False):
        super().__init__(window)
        self.window, self.history, self.db = window, history, window.db
        self.setWindowTitle("History" if history else "Bookmarks")
        self.resize(780,520)
        layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText="Search titles and addresses")
        layout.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Page","Address","Time","Visits"] if history else ["Bookmark","Address"])
        self.tree.setColumnWidth(0,280)
        self.tree.setColumnWidth(1,270)
        layout.addWidget(self.tree)
        self.tree.itemDoubleClicked.connect(lambda *_: self.open_page(history))
        actions(layout,[("Open",self.open_page),("New tab",lambda:self.open_page(True)),("Remove",self.remove)])
        if history:
            from PySide6.QtWidgets import QCheckBox
            enabled = QCheckBox("Save future visits on this device")
            enabled.setChecked(window.prefs.get("history"))
            enabled.toggled.connect(lambda v:window.prefs.update({"history":v}))
            layout.addWidget(enabled)
            self.range = QComboBox()
            for label,seconds in [("Last hour",3600),("Last 24 hours",86400),("Last 7 days",604800),("All time",0)]:
                self.range.addItem(label,seconds)
            layout.addWidget(self.range)
            actions(layout,[("Clear selected period",self.clear)])
        else:
            actions(layout,[("Edit / move",self.edit),("New folder",self.folder),
                            ("Rename folder",lambda:self.folder(True)),("Delete folder",self.delete_folder)])
        self.search.textChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.tree.clear()
        needle = self.search.text().casefold()
        groups = {}
        if not self.history:
            for key,name in [(None,"Unfiled")]+self.db.folders():
                groups[key] = QTreeWidgetItem(self.tree,[name])
                groups[key].setData(0,Qt.UserRole,key)
        for row in (self.db.visits() if self.history else self.db.bookmarks()):
            key,title,url,group,extra = row
            if needle not in (title+" "+url).casefold():
                continue
            fields = [title,url]
            if self.history:
                date = datetime.fromtimestamp(group)
                group = date.strftime("%A, %d %B %Y")
                if group not in groups:
                    groups[group] = QTreeWidgetItem(self.tree,[group])
                fields += [date.strftime("%H:%M:%S"),str(extra)]
            item = QTreeWidgetItem(groups[group],fields)
            item.setData(0,Qt.UserRole,row)
            if not self.history and extra:
                pix = QPixmap()
                pix.loadFromData(extra)
                item.setIcon(0,QIcon(pix))
        self.tree.expandAll()

    def selection(self, folder=False):
        item = self.tree.currentItem()
        if item and bool(item.parent()) != folder:
            return item.data(0,Qt.UserRole)

    def open_page(self, new=False):
        if row := self.selection():
            self.window.tools.navigate(row[2],new)
            self.accept()

    def remove(self):
        if row := self.selection():
            (self.db.remove_visit if self.history else self.db.remove_bookmark)(row[0])
            if self.history:
                self.window.session.closed.clear()
            self.refresh()

    def edit(self):
        if row := self.selection():
            self.window.tools.dialog(BookmarkDialog(self.window,row))
            self.refresh()

    def folder(self, rename=False):
        key = self.selection(True) if rename else None
        if rename and not key:
            return
        name,ok = QInputDialog.getText(self,"Bookmarks","Folder name")
        if ok:
            try:
                self.db.folder(name,key)
                self.refresh()
            except (ValueError,sqlite3.Error):
                QMessageBox.warning(self,"Folder","Choose a unique, non-empty name.")

    def delete_folder(self):
        key = self.selection(True)
        if key and confirm(self,"Move bookmarks to Unfiled and delete this folder?"):
            self.db.delete_folder(key)
            self.refresh()

    def clear(self):
        if confirm(self,"Clear saved visits for this period and forget recently closed tabs?"):
            self.db.clear(self.range.currentData())
            self.window.session.closed.clear()
            self.refresh()
