"""Native performance views. Process numbers are never allocated across tabs."""
from pathlib import Path
import sqlite3
from time import monotonic
from PySide6.QtCore import Qt,QTimer,QPointF
from PySide6.QtGui import QColor,QPainter,QPen,QPainterPath
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QTreeWidget,QTreeWidgetItem,QFormLayout,QCheckBox,QSpinBox,QComboBox,QMessageBox,QWidget)
from core.performance import MODES,active_jobs,battery
from ui.library import confirm


def button(layout,title,fn):
    item = QPushButton(title)
    item.clicked.connect(lambda checked=False:fn())
    layout.addWidget(item)
    return item


def line(layout):
    row = QHBoxLayout()
    layout.addLayout(row)
    return row


def caption(layout,text):
    item = QLabel()
    item.setTextFormat(Qt.PlainText)
    item.setWordWrap(True)
    item.setText(text)
    layout.addWidget(item)
    return item


class Surface(QDialog):
    def __init__(self,w,title,width=840,height=570):
        super().__init__(w)
        self.w = w
        self.setWindowTitle(title)
        self.setObjectName("station")
        self.resize(width,height)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(22,18,22,18)
        self.box.setSpacing(12)
        self.heading = caption(self.box,title)
        self.heading.setStyleSheet("font-size:23px;font-weight:600;color:#fff")
        self.setAttribute(Qt.WA_DeleteOnClose)


class Trace(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(86)
        self.lines = []

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor("#14141c"))
        p.setPen(QColor("#282832"))
        for n in range(1,5):
            y = n*self.height()//5
            p.drawLine(0,y,self.width(),y)
        for values,color in self.lines:
            path = QPainterPath()
            for n,value in enumerate(values):
                point = QPointF(6+n*(self.width()-12)/max(1,len(values)-1),
                                self.height()-6-(self.height()-12)*min(100,max(0,value))/100)
                if n:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
            p.setPen(QPen(QColor(color),2))
            p.drawPath(path)
        p.end()


class MemorySettings(Surface):
    FIELDS = [
        ("idleMinutes","Inactive minutes",1,240),
        ("batteryAt","Auto Battery below % • 0 disables",0,100),
        ("ramBudget","Browser RAM warning • MiB",128,65536),
        ("cpuBudget","System CPU warning • %",1,100),
        ("backgroundLimit","Active background tab budget",0,100),
    ]

    def __init__(self,w):
        super().__init__(w,"Memory saver",620,480)
        self.mode = QComboBox()
        self.mode.addItems(MODES.keys())
        self.mode.setCurrentText(w.prefs.get("mode"))
        self.box.addWidget(self.mode)
        self.auto = QCheckBox("Automatically freeze eligible inactive tabs")
        self.auto.setChecked(w.prefs.get("autoSleep"))
        self.box.addWidget(self.auto)
        form = QFormLayout()
        self.box.addLayout(form)
        self.values = {}
        for key,title,low,high in self.FIELDS:
            field = QSpinBox()
            field.setRange(low,high)
            field.setValue(w.prefs.get(key))
            form.addRow(title,field)
            self.values[key] = field
        if w.ai:
            self.concurrency = QComboBox()
            self.concurrency.addItems(["0","1"])
            self.concurrency.setCurrentText(w.prefs.get("aiConcurrency"))
            form.addRow("AI generation slots • 0 pauses generation",self.concurrency)
        caption(self.box,"Soft budgets only. At most one local AI request at a time. Automatic freezing is restricted to idle GhaziX home tabs with empty search fields. Modes or pressure may bypass the timeout. Websites require manual review. Frozen tabs resume on selection without reload. GhaziX never discards tabs.")
        caption(self.box,"Always awake • "+(w.prefs.get("awakeHosts") or "No websites"))
        actions = line(self.box)
        button(actions,"Apply",self.save)
        button(actions,"Cancel",self.close)

    def save(self):
        options = {k:v.value() for k,v in self.values.items()}
        options.update(mode=self.mode.currentText(),autoSleep=self.auto.isChecked())
        if self.w.ai:
            options["aiConcurrency"] = self.concurrency.currentText()
            if options["aiConcurrency"]=="0" and self.w.ai.busy=="chat":
                if not confirm(self,"Stop the current generation and pause new answers?"):
                    return
                self.w.ai.stop()
        self.w.prefs.update(options)
        if self.w.ai:
            self.w.ai.changed.emit()
        self.w.memory.check()
        self.close()


def learning(w):
    if w.private or not w.db._path:
        return "Unavailable"
    path = Path(w.db._path).with_name("learning.sqlite")
    if not path.is_file():
        return "No learning file"
    try:
        db = sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=.1)
        try:
            return str(db.execute("SELECT COALESCE(SUM(xp),0) FROM earned").fetchone()[0])+" XP"
        finally:
            db.close()
    except sqlite3.Error:
        return "Unavailable"


class CommandCenter(Surface):
    def __init__(self,w,title="Command Center"):
        super().__init__(w,title,940,615)
        self.manager = w.memory
        self.monitor = self.manager.monitor
        self.mode = caption(self.box,"")
        self.mode.setStyleSheet("color:#ff8290;font-weight:bold")
        row = line(self.box)
        self.cards = []
        for name in ("SYSTEM CPU","BROWSER TREE","RAM AVAILABLE","FROZEN"):
            item = caption(row,name)
            item.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #381820,stop:1 #191920);padding:14px;border-radius:10px;font-size:15px")
            self.cards.append((name,item))
        self.graph = Trace()
        self.box.addWidget(self.graph,1)
        caption(self.box,"Red   System CPU %      /      Blue   System memory %      •      Last 60 samples")
        self.info = caption(self.box,"")
        self.warning = caption(self.box,"")
        self.warning.setStyleSheet("color:#ffb38e")
        self.xp = learning(w)
        row = line(self.box)
        for name in MODES:
            button(row,name,lambda n=name:self.select(n))
        button(row,"Memory saver",lambda:w.desk.open(MemorySettings))
        button(row,"Optimize…",self.optimize)
        row = line(self.box)
        button(row,"Task manager",lambda:w.desk.open(BrowserTaskManager))
        button(row,"Freeze eligible",self.sleep)
        button(row,"Downloads",w.tools.downloads.show)
        button(row,"Refresh",self.refresh)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.refresh()

    def hideEvent(self,event):
        self.timer.stop()
        super().hideEvent(event)

    def showEvent(self,event):
        super().showEvent(event)
        self.timer.start(self.manager.mode.interval())

    def select(self,name):
        self.manager.select(name)
        self.refresh()

    def sleep(self):
        queued = self.manager.tabs.sleep_all()
        self.warning.setText(f"Checking {queued} eligible home tabs. Protected pages stay awake.")
        QTimer.singleShot(1300,self,self.refresh)

    def refresh(self):
        w = self.w
        rows,cpu,ram,vm = self.monitor.sample()
        sleeping = sum(self.manager.tabs.frozen(t) for t in w.views())
        total = len(w.views())
        numbers = ["Sampling…" if cpu is None else f"{cpu:.1f}%",f"{ram:.0f} MiB",
                   f"{vm.available/2**30:.1f} / {vm.total/2**30:.1f} GiB",f"{sleeping} / {total} tabs"]
        for (name,item),number in zip(self.cards,numbers):
            item.setText(name+"\n"+number)
        power = battery()
        charge = f"{power.percent:.0f}% battery" if power else "Battery unavailable"
        self.mode.setText(f"{self.manager.name.upper()}    /    {charge}    /    {int(monotonic()-self.monitor.started)}s window uptime    /    {len(rows)} processes")
        self.graph.lines = [([v[i] for v in self.monitor.history if v[i] is not None],color)
                            for i,color in ((0,"#ff445b"),(2,"#64aafa"))]
        self.graph.update()
        ollama = self.monitor.ollama() if w.ai else None
        model = f"{ollama:.0f} MiB" if ollama else "unavailable"
        ai = (w.ai.busy or w.ai.status) if w.ai else "Disabled in Ghost"
        self.info.setText(f"Active   {total-sleeping}    •    Current   {w.tabs.tabText(w.tabs.currentIndex())[:50]}\n"
            f"Shield   {sum(w.shield.activity.counts.values())} blocked    •    Downloads   {active_jobs(w)}    •    CyberLab   {self.xp}\n"
            f"Ollama   {model}    •    AI   {ai[:80]}")
        self.warning.setText("   /   ".join(self.manager.warnings(cpu,ram,vm)) or "No current budget warnings")
        if self.isVisible():
            self.timer.start(self.manager.mode.interval())

    def optimize(self):
        self.refresh()
        before = self.monitor.history[-1][1]
        candidates = sum(self.manager.tabs.eligible(t) for t in self.w.views())
        radar = self.w.panel.dashboard.radar.timer.isActive()
        if confirm(self,f"{candidates} candidate home tabs. Radar running: {radar}. {self.warning.text()}\n"
                   "Enable Battery mode, slow monitoring, reduce effects and freeze eligible home tabs? Active downloads and AI continue."):
            self.select("Battery")
            def report():
                self.refresh()
                after = self.monitor.history[-1][1]
                self.warning.setText(f"Browser tree before {before:.1f} MiB   /   after {after:.1f} MiB • snapshot only")
            QTimer.singleShot(1500,self,report)


class BrowserTaskManager(Surface):
    def __init__(self,w):
        super().__init__(w,"Browser task manager",910,560)
        caption(self.box,"Process CPU uses 100% per core. Refresh for a second sample. Tabs may share renderers. Memory belongs to the process.")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Process / tab","PID","MiB","CPU","State"])
        self.tree.setColumnWidth(0,350)
        self.box.addWidget(self.tree)
        controls = line(self.box)
        button(controls,"Refresh",self.refresh)
        button(controls,"Freeze tab",self.freeze)
        button(controls,"Close tab",self.remove)
        button(controls,"Performance",lambda:w.desk.open(CommandCenter))
        self.message = caption(self.box,"Select a tab row to manage it.")
        self.refresh()

    def refresh(self):
        self.tree.clear()
        self.items = {}
        for pid,name,state,mem,cpu in self.w.memory.monitor.processes():
            QTreeWidgetItem(self.tree,[name,str(pid),f"{mem:.1f}","—" if cpu is None else f"{cpu:.1f}%",state])
        for i in range(self.w.tabs.count()):
            t = self.w.tabs.tabData(i)
            pid = t.page().renderProcessPid()
            item = QTreeWidgetItem(self.tree,["Tab   "+self.w.tabs.tabText(i),str(pid or "—"),"—","—",t.page().lifecycleState().name])
            self.items[id(item)] = t

    def selected(self):
        tab = self.items.get(id(self.tree.currentItem()))
        if tab in self.w.views():
            return tab
        self.message.setText("Select a current tab row. Processes cannot be terminated.")

    def freeze(self):
        t = self.selected()
        if t and confirm(self,"Only freeze a background page with no important work. Timers and scripts pause. Continue?"):
            ok = self.w.memory.tabs.freeze(t,True)
            self.message.setText("Checking eligibility. Forms and media stay awake." if ok else "Protected or currently ineligible.")
            QTimer.singleShot(500,self,self.refresh)

    def remove(self):
        t = self.selected()
        if t and confirm(self,"Close this tab? Unsaved work could be lost."):
            self.w.desk.close(t)
            self.refresh()

