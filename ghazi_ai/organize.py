"""Title-only selection and review. Never close or navigate tabs."""
import json
from PySide6.QtWidgets import QDialog,QVBoxLayout,QListWidget,QAbstractItemView,QTableWidget,QTableWidgetItem,QComboBox,QMessageBox
from ghazi_ai.panel import label,action
from ghazi_ai.tasks import sensitive,redact

GROUPS = ["Education","Programming","Research","Entertainment","Shopping","Social Media","Other"]


def organize(chat):
    w = chat.w
    if w.private or w.ai.busy:
        return
    def slots():
        return [w.tabs.tabData(i) for i in range(w.tabs.count())]
    tabs = [tab for tab in slots() if not sensitive(tab.url())]
    d = QDialog(chat)
    d.resize(570,420)
    layout = QVBoxLayout(d)
    label(layout,"Select public tabs. Only the selected titles shown below go to Ollama and optional chat history.")
    items = QListWidget()
    items.setSelectionMode(QAbstractItemView.MultiSelection)
    items.addItems([redact(tab.title())[:80] for tab in tabs])
    layout.addWidget(items)
    action(layout,"Send selected titles",d.accept)
    if not d.exec():
        d.deleteLater()
        return
    pairs = [(tabs[items.row(i)],i.text()) for i in items.selectedItems()]
    d.deleteLater()
    if not pairs:
        return
    def review(turn):
        if turn["tool"]!="Group tabs":
            return
        try:
            groups = json.loads(turn["output"])["groups"]
            if not isinstance(groups,list) or len(groups)!=len(pairs) or any(g not in GROUPS for g in groups):
                raise ValueError
        except (ValueError,TypeError,KeyError,RecursionError):
            w.ai.status = "Invalid groups. No tabs changed."
            return
        form = QDialog(w)
        form.resize(640,440)
        layout = QVBoxLayout(form)
        label(layout,"Review categories. Apply sorts selected tabs by category, leaving other positions intact.")
        table = QTableWidget(len(pairs),2)
        table.setHorizontalHeaderLabels(["Title","Category"])
        table.setColumnWidth(0,330)
        table.setColumnWidth(1,210)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(table)
        for i,(_,title) in enumerate(pairs):
            table.setItem(i,0,QTableWidgetItem(title))
            picker = QComboBox()
            picker.addItems(GROUPS)
            picker.setCurrentText(groups[i])
            table.setCellWidget(i,1,picker)
        action(layout,"Apply order",form.accept)
        if form.exec():
            order = slots()
            if all(tab in order and not sensitive(tab.url()) and redact(tab.title())[:80]==title for tab,title in pairs):
                positions = sorted(order.index(t) for t,_ in pairs)
                indices = sorted(range(len(pairs)),key=lambda i:table.cellWidget(i,1).currentIndex())
                for pos,i in zip(positions,indices):
                    order[pos] = pairs[i][0]
                for i,tab in enumerate(order):
                    if slots()[i] is not tab:
                        w.tabs.moveTab(slots().index(tab),i)
            else:
                QMessageBox.information(w,"Tabs","Tabs changed. Start a new review.")
        form.deleteLater()
    if w.ai.send(json.dumps([name for _,name in pairs]),"Group tabs"):
        w.ai.review = review

