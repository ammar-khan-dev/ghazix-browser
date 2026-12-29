from pathlib import Path
from time import monotonic
import os
import re
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFileDialog,QMessageBox,QTreeWidget,
                               QTreeWidgetItem,QPushButton,QLabel,QGridLayout)
from ui.library import confirm
from core.inspection import inspect_name


def available(path, reserved=()):
    candidate = path
    count = 1
    while candidate.exists() or candidate in reserved:
        candidate = path.with_name(f"{path.stem} ({count}){path.suffix}")
        count += 1
    return candidate


def transfer_state(request):
    state = request.state().name.removeprefix("Download")
    if state == "InProgress" and request.isPaused():
        return "Paused"
    return state


class DownloadManager(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle("Downloads • This window")
        self.resize(960,520)
        self.samples = {}
        self.finished_at = {}
        self.jobs = {}
        layout = QVBoxLayout(self)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["File","Status","Transferred","Average speed","Current","Remaining"])
        self.tree.setColumnWidth(0,230)
        self.tree.setColumnWidth(2,210)
        layout.addWidget(self.tree)
        from ui.performance import Trace
        self.graph = Trace()
        self.summary = QLabel()
        layout.addWidget(self.summary)
        layout.addWidget(self.graph)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.PlainText)
        layout.addWidget(self.detail)
        grid = QGridLayout()
        layout.addLayout(grid)
        self.buttons = {}
        for i,name in enumerate(["Pause","Resume","Cancel","Retry","Open","Folder","Remove"]):
            button = QPushButton(name)
            grid.addWidget(button,i//4,i%4)
            self.buttons[name] = button
            button.clicked.connect(lambda checked=False,n=name:self.act(n))
        self.tree.currentItemChanged.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.setInterval(600)
        window.profile.downloadRequested.connect(self.requested)
        self.refresh()

    def showEvent(self,event):
        self.timer.start()
        self.refresh()
        super().showEvent(event)

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def requested(self, request):
        prefs = self.window.prefs
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_",request.suggestedFileName()).strip(". ") or "download"
        try:
            directory = Path(prefs.get("directory"))
            if not directory.is_dir():
                raise OSError
            reserved = [job[1] for job in self.jobs.values()]
            path = available(directory/name,reserved)
            if prefs.get("ask"):
                filename,_ = QFileDialog.getSaveFileName(self.window,"Save download",str(path))
                if not filename:
                    request.cancel()
                    return
                path = available(Path(filename),reserved)
            if not os.access(path.parent,os.W_OK):
                raise OSError
            if not confirm(self.window,f"Download this file to {path}?\n{request.url().host()} • {inspect_name(path.name)}"):
                request.cancel()
                return
            request.setDownloadDirectory(str(path.parent))
            request.setDownloadFileName(path.name)
            item = QTreeWidgetItem(self.tree,[path.name])
            item.setData(0,Qt.UserRole,request.id())
            self.jobs[request.id()] = (request,path,item,monotonic())
            self.samples[request.id()] = [(monotonic(),0,0)]
            request.isFinishedChanged.connect(lambda r=request:self.finished_at.setdefault(r.id(),monotonic()) if r.isFinished() else None)
            request.accept()
            self.tree.setCurrentItem(item)
            self.show()
            self.raise_()
        except OSError:
            request.cancel()
            QMessageBox.warning(self.window,"Downloads","Choose an available, writable folder in Settings.")

    def selected(self):
        item = self.tree.currentItem()
        return self.jobs.get(item.data(0,Qt.UserRole)) if item else None

    def refresh(self):
        for request,path,item,start in self.jobs.values():
            state = transfer_state(request)
            received,total = request.receivedBytes(),request.totalBytes()
            size = f"{received:,} B"
            if total >= 0:
                size += f" / {total:,} B"
            if total > 0:
                size += f"  {received/total:.0%}"
            item.setText(1,state)
            item.setText(2,size)
            now = monotonic()
            elapsed = self.finished_at.get(request.id(),now)-start
            history = self.samples.setdefault(request.id(),[(start,0,0)])
            previous,last,rate = history[-1]
            if now-previous>=.45:
                rate = max(0,(received-last)/(now-previous)) if state=="InProgress" else 0
                history.append((now,received,rate))
                del history[:-40]
            item.setText(4,f"{rate/1024:.1f} KiB/s" if state=="InProgress" and len(history)>1 else "—")
            item.setText(5,f"~{(total-received)/rate:.0f} s" if rate and state=="InProgress" and total>received else "—")
            speed = f"{received/elapsed/1024:.1f} KiB/s" if received and elapsed>0 and state in ("InProgress","Completed") else "—"
            item.setText(3,speed)
        allowed = set()
        self.detail.clear()
        count = sum(not r.isFinished() for r,*_ in self.jobs.values())
        self.summary.setText(f"{count} active   /   Selected transfer speed • relative to sampled maximum")
        self.graph.lines = []
        self.graph.update()
        if job := self.selected():
            request,path,*_ = job
            rates = [v[2] for v in self.samples.get(request.id(),[])]
            self.graph.lines = [([100*r/max([1]+rates) for r in rates],"#ff5266")]
            state = transfer_state(request)
            allowed.add("Folder")
            self.detail.setText(f"{path}\n{request.url().host()} • {inspect_name(path.name)}")
            if state in ("Paused","InProgress"):
                allowed.update(["Cancel","Resume" if state=="Paused" else "Pause"])
            else:
                allowed.add("Remove")
                if state=="Completed" and path.is_file():
                    allowed.add("Open")
                if state=="Interrupted":
                    # Avoid the native reason formatter for unmapped Chromium interruption codes.
                    self.detail.setText("Transfer interrupted" +" • Resume unavailable. Retry starts over.")
                    if request.url().scheme() in ("http","https") and not request.url().userInfo():
                        allowed.add("Retry")
        for name,button in self.buttons.items():
            button.setEnabled(name in allowed)

    def act(self, name):
        self.refresh()
        if not self.selected() or not self.buttons[name].isEnabled():
            return
        request,path,item,_ = self.selected()
        if name=="Remove":
            self.jobs.pop(request.id())
            self.samples.pop(request.id(),None)
            self.finished_at.pop(request.id(),None)
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
            if not request.isFinished():
                request.cancel()
            request.deleteLater()
        elif name=="Retry":
            if confirm(self,"Request this URL again as a new download?"):
                target = QUrl(request.url())
                if not request.isFinished():
                    request.cancel()
                page = self.window.current().page()
                QTimer.singleShot(150,page,lambda:page.download(target,path.name))
        elif name in ("Folder","Open"):
            target = path.parent if name=="Folder" else path
            if name=="Open" and not confirm(self,"Open this file with Windows? Only open trusted files.\n"+inspect_name(path.name)):
                return
            if not target.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
                QMessageBox.warning(self,"Downloads","Windows could not open that location.")
        else:
            getattr(request,name.lower())()
        self.refresh()

    def can_close(self):
        running = [job[0] for job in self.jobs.values() if transfer_state(job[0]) in ("InProgress","Paused")]
        if running and not confirm(self.window,"Cancel unfinished downloads and close the window?"):
            return False
        for job in self.jobs.values():
            if transfer_state(job[0])=="Interrupted" and not job[0].isFinished():
                job[0].cancel()
        for request in running:
            request.cancel()
        return True
