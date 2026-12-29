"""Native assistant widgets. Never interpret HTML or execute returned text."""
import json
import re
from PySide6.QtCore import Qt,Signal,QTimer,QThreadPool,Slot
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPlainTextEdit,
    QPushButton,QDialog,QApplication,QMessageBox,QInputDialog,QListWidget,QLineEdit,QFileDialog,
    QProgressBar,QSpinBox,QProgressDialog,QScrollArea,QListWidgetItem,QDialogButtonBox)
from core import ROOT
from ghazi_ai.tasks import TOOLS,validate_quiz,sensitive,redact,EXTRACT
from ghazi_ai.provider import MODELS,LANGUAGES
from ui.library import confirm


def row(layout):
    line = QHBoxLayout()
    line.setSpacing(5)
    layout.addLayout(line)
    return line


def label(layout,value):
    item = QLabel()
    item.setWordWrap(True)
    item.setTextFormat(Qt.PlainText)
    item.setText(value)
    layout.addWidget(item)
    return item


def action(layout,title,fn):
    b = QPushButton(title)
    b.clicked.connect(lambda _:fn())
    layout.addWidget(b)
    return b


def combo(layout,items):
    widget = QComboBox()
    widget.addItems(items)
    layout.addWidget(widget)
    return widget


class Composer(QPlainTextEdit):
    send = Signal()
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key_Enter,Qt.Key_Return):
            if event.modifiers()&Qt.ShiftModifier:
                self.insertPlainText("\n")
            else:
                self.send.emit()
        else:
            super().keyPressEvent(event)


class Chat(QWidget):
    def __init__(self,w,full=False):
        super().__init__()
        self.w,self.ai,self.full = w,w.ai,full
        self.setObjectName("assistant")
        self.setAttribute(Qt.WA_StyledBackground)
        from ghazi_ai.falcon import FalconAnimationController
        self.setStyleSheet("""
        #assistant, #assistant QScrollArea, #assistant QScrollArea QWidget {background:black;border:0}
        #assistant > QWidget {background:transparent}
        #assistant QLabel {background:transparent;padding:0}
        #assistant QPushButton {background:#171318;border:1px solid #391c24;border-radius:10px;padding:6px;color:#e7dfe3}
        #assistant QPushButton:hover {background:#49101e}
        #assistant #prompt {background:#101012;border:1px solid #bc1731;border-radius:26px}
        #assistant #prompt QPlainTextEdit {background:transparent;border:none;padding:0;color:white;font-size:15px}
        #assistant #send {background:#eb102e;border:0;border-radius:18px;font:600 23px 'Segoe UI';padding:0;color:white}
        #assistant #send:hover {background:#ff334a}
        #assistant #more {font-size:24px;background:transparent;border:none;padding:0}
        """)
        layout = QVBoxLayout(self)
        edge = 23 if full else 10
        layout.setContentsMargins(edge,10,edge,16)
        layout.setSpacing(6)
        head = row(layout)
        icon = QLabel()
        icon.setPixmap(QIcon(str(ROOT/"assets/logos/falcon.png")).pixmap(29,29))
        head.addWidget(icon)
        title = label(head,"Ghazi AI")
        title.setStyleSheet("font-size:19px;font-weight:650;color:#fff")
        head.addStretch()
        self.more = action(head,"⋮",self.menu)
        self.more.setObjectName("more")
        self.more.setFixedSize(32,32)
        self.more.setAccessibleName("Ghazi AI menu")
        self.falcon = FalconAnimationController(self)
        layout.addWidget(self.falcon,1)
        self.greeting = QLabel('I am <span style="color:#f21232">Ghazi.</span>')
        self.greeting.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.greeting)
        self.subtitle = QLabel("Your personal AI companion.")
        self.subtitle.setAlignment(Qt.AlignCenter)
        self.subtitle.setStyleSheet("color:#b7b5bc;font-size:16px")
        layout.addWidget(self.subtitle)
        self.gap = QWidget()
        self.gap.setFixedHeight(20 if full else 36)
        layout.addWidget(self.gap)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll,4)
        self.signature = self.reader = None
        self.status = label(layout,"")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setStyleSheet("color:#ff99a7;font-size:12px")
        self.tool = QComboBox(self)
        self.tool.addItems(list(TOOLS))
        self.tool.hide()
        self.tool.currentTextChanged.connect(self.refresh)
        from PySide6.QtWidgets import QFrame,QGraphicsDropShadowEffect
        self.prompt = QFrame()
        self.prompt.setObjectName("prompt")
        self.prompt.setMaximumWidth(790)
        self.prompt.setMinimumHeight(54)
        glow = QGraphicsDropShadowEffect(self.prompt)
        glow.setBlurRadius(22)
        glow.setOffset(0,0)
        from PySide6.QtGui import QColor
        glow.setColor(QColor(212,0,36,90))
        self.prompt.setGraphicsEffect(glow)
        bar = QHBoxLayout(self.prompt)
        bar.setContentsMargins(18,8,9,8)
        self.input = Composer()
        self.input.setAccessibleName("Message Ghazi AI")
        self.input.setPlaceholderText("Message Ghazi...")
        self.input.setFixedHeight(32)
        self.input.send.connect(self.send)
        self.input.setTabChangesFocus(True)
        bar.addWidget(self.input,1)
        self.submit = action(bar,"↑",self.submit_or_stop)
        self.submit.setObjectName("send")
        self.submit.setFixedSize(36,36)
        self.submit.setAccessibleName("Send")
        base = row(layout)
        base.addStretch(1)
        base.addWidget(self.prompt,9 if full else 100)
        base.addStretch(1)
        self.input.textChanged.connect(self.typing)
        self.ai.changed.connect(self.refresh)
        self.refresh()

    def typing(self):
        self.input.setFixedHeight(min(100,32+21*(self.input.blockCount()-1)))
        self.falcon.sync()

    def submit_or_stop(self):
        if self.ai.busy:
            self.ai.stop()
        else:
            self.send()

    def resizeEvent(self,event):
        self.greeting.setStyleSheet("font:700 %dpx 'Segoe UI';color:white" % min(54,max(24,self.width()//20)))
        super().resizeEvent(event)

    def showEvent(self,event):
        self.refresh()
        if self.ai.status.startswith("Local model unchecked") and self.ai.prefs.get("aiEnabled") and not self.ai.busy:
            self.ai.check()

    def switch_view(self):
        if not self.full:
            self.w.tools.ai_tab()
            target = self.w.chat
        else:
            self.return_to_site()
            target = self.w.tools.show_ai()
        if not target.input.toPlainText():
            target.input.setPlainText(self.input.toPlainText())
            target.tool.setCurrentText(self.tool.currentText())
            self.input.clear()

    def return_to_site(self):
        if self.w.internal():
            native = [p.tab for p in (self.w.options,self.w.chat,self.w.lab) if p]
            tabs = [t for t in self.w.views() if t not in native and t.space==self.w.desk.space]
            if tabs:
                self.w.desk.activate(max(tabs,key=lambda t:getattr(t,"used",0)))
            else:
                self.w.new_tab()

    def article(self,selection=False):
        self.return_to_site()
        target = self.w.tools.show_ai()
        if selection:
            tab = self.w.current()
            if sensitive(tab.url()):
                QMessageBox.information(self.w,"Selection","Select text on an ordinary public page first.")
                return
            target.preview(redact(tab.page().selectedText()[:16000]),"Explain","Review selected text from the current page.")
        else:
            target.summarize()

    def build_menu(self):
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        m.setStyleSheet("QMenu{background:#101013;border:1px solid #392029;padding:6px;color:#eee} QMenu::item{padding:8px 24px 8px 13px;border-radius:6px} QMenu::item:selected{background:#51101f}")
        ai = self.ai
        def add(menu,text,fn,enabled=True):
            item = menu.addAction(text)
            item.triggered.connect(lambda _:fn())
            item.setEnabled(enabled)
            return item
        def options(title,items,current,fn):
            sub = m.addMenu(title)
            for value in items:
                a = add(sub,value,lambda v=value:fn(v),not ai.busy)
                a.setCheckable(True)
                a.setChecked(current==value)
        add(m,"New Chat",self.new_chat)
        add(m,"Chat History",self.history,bool(ai.storage and not ai.busy))
        add(m,"Clear Conversation",self.clear_chat)
        add(m,"Open in Sidebar" if self.full else "Expand to Full Tab",self.switch_view)
        add(m,"Saved Notes",self.notes,bool(ai.storage))
        m.addSeparator()
        tasks = m.addMenu("Tools")
        add(tasks,"Summarize Current Page",self.article)
        add(tasks,"Summarize PDF",self.pdf)
        add(tasks,"Explain Selected Text",lambda:self.article(True))
        add(tasks,"Privacy Assistant",self.advice)
        add(tasks,"Organize Tabs",self.organize)
        for n in (5,10,15):
            add(tasks,"Generate Quiz • "+str(n),lambda count=n:self.tool.setCurrentText(f"Quiz {count}"))
        options("Task",TOOLS,self.tool.currentText(),self.tool.setCurrentText)
        options("Select AI Model",MODELS,ai.model,lambda v:ai.change(aiModel=v))
        options("Select Language",LANGUAGES,ai.prefs.get("aiLanguage"),lambda v:ai.change(aiLanguage=v))
        options("Response Style",["Balanced","Concise","Detailed"],ai.prefs.get("aiStyle"),lambda v:ai.change(aiStyle=v))
        system = m.addMenu("Local AI")
        add(system,"Test Connection",ai.check,not ai.busy)
        add(system,"Unload Model",ai.unload,not ai.busy)
        add(system,"Stop generation",ai.stop,bool(ai.busy))
        for key,title in (("aiFalcon","Falcon Animation"),("aiReduced","Reduced Motion")):
            a = m.addAction(title)
            a.setCheckable(True)
            a.setChecked(ai.prefs.get(key))
            a.triggered.connect(lambda checked,k=key:self.motion(k,checked))
        add(m,"AI Settings",lambda:self.w.tools.settings("Ghazi AI"))
        return m

    def menu(self):
        m = self.build_menu()
        m.exec(self.more.mapToGlobal(self.more.rect().bottomRight()))
        m.deleteLater()

    def motion(self,key,value):
        self.ai.prefs.update({key:value})
        self.ai.changed.emit()

    def new_chat(self):
        self.ai.new()
        self.input.clear()
        self.tool.setCurrentText("Chat")

    def refresh(self,*_):
        from ghazi_ai.formatting import markdown
        ai = self.ai
        if not self.isVisible():
            self.signature = None
            return
        enabled = ai.prefs.get("aiEnabled")
        paused = ai.prefs.get("aiConcurrency")=="0"
        self.input.setEnabled(enabled)
        self.submit.setEnabled(bool(ai.busy) or (enabled and not paused))
        self.submit.setText("■" if ai.busy else "↑")
        self.submit.setAccessibleName("Stop" if ai.busy else "Send")
        info = []
        if self.tool.currentText()!="Chat":
            info.append(self.tool.currentText())
        if ai.prefs.get("aiHistory"):
            info.append("Saving history locally")
        if not enabled:
            info.append("AI disabled • Enable in Settings")
        elif paused:
            info.append("Paused • set AI slots to 1 in Memory saver")
        elif not ai.status.startswith(("Local Ollama • qwen","Local model unchecked","Checking local","Complete")):
            info.append(ai.status)
        elif ai.connected and ai.model not in ai.available:
            info.append("Selected model unavailable • Open AI Settings")
        self.status.setText("  ·  ".join(info))
        self.status.setVisible(bool(info))
        turns = ai.turns
        for item in (self.greeting,self.subtitle,self.gap):
            item.setVisible(not turns)
        self.scroll.setVisible(bool(turns))
        if self.falcon.compact!=bool(turns):
            self.falcon.compact = bool(turns)
            self.falcon.setMaximumHeight(108 if turns else 16777215)
            self.falcon.update()
        self.falcon.sync()
        scroll = self.scroll.verticalScrollBar()
        pos = scroll.value()
        follow = scroll.maximum()-pos<35 or self.signature is None
        signature = (tuple(id(x) for x in turns),ai.busy)
        if self.signature!=signature:
            if self.signature and len(turns)>len(self.signature[0]):
                follow = True
            first = self.signature is not None and not self.signature[0] and turns
            self.signature = signature
            old = self.scroll.takeWidget()
            if old:
                old.deleteLater()
            pane = QWidget()
            self.scroll.setWidget(pane)
            thread = QVBoxLayout(pane)
            thread.setSpacing(9)
            thread.setContentsMargins(5,8,5,8)
            if first and not ai.prefs.get("aiReduced") and not ai.prefs.get("reduced"):
                from PySide6.QtWidgets import QGraphicsOpacityEffect
                from PySide6.QtCore import QPropertyAnimation
                fade = QGraphicsOpacityEffect(pane)
                pane.setGraphicsEffect(fade)
                transition = QPropertyAnimation(fade,b"opacity",fade)
                transition.setDuration(240)
                transition.setStartValue(0.)
                transition.setEndValue(1.)
                transition.start()
            for turn in turns:
                self.bubble(thread,turn["text"],True)
                self.last = self.bubble(thread,self.presentation(turn),False)
                if turn.get("complete"):
                    self.last.setTextFormat(Qt.RichText)
                    self.last.setText(markdown(self.presentation(turn)))
                    if turn["tool"] in ("Coding tutor","Improve code","Explain code"):
                        highlight_python(self.last,turn["output"])
                if turn.get("refs"):
                    label(thread,"CyberLab • "+", ".join(turn["refs"]))
                if turn["complete"]:
                    tools = row(thread)
                    action(tools,"Copy",lambda t=turn:QApplication.clipboard().setText(t["output"]))
                    action(tools,"Save note",lambda t=turn:self.note(t))
                    if turn is turns[-1] and ai.retry:
                        action(tools,"Retry",self.regenerate)
                    tools.addStretch()
                    if turn["tool"].startswith("Quiz "):
                        action(thread,"Take generated quiz",lambda t=turn:self.quiz(t))
                    for i,code in enumerate(re.findall(r"```[^\n]*\n(.*?)```",turn["output"],re.S)):
                        action(thread,f"Copy code {i+1}",lambda c=code:QApplication.clipboard().setText(c))
                elif not ai.busy:
                    action(thread,"Incomplete • Retry",self.regenerate)
            thread.addStretch()
        if turns:
            if not turns[-1].get("complete"):
                value = self.presentation(turns[-1])
                if self.last.text()!=value:
                    self.last.setText(value)
            QTimer.singleShot(0,self,self.bottom if follow else lambda:scroll.setValue(pos))


    @staticmethod
    def presentation(turn):
        if turn["tool"].startswith("Quiz "):
            if turn["complete"]:
                return turn["tool"]+" • Generated practice • verify accuracy before use."
            return "Generating questions…" if not turn["output"] else "Checking generated questions…"
        return turn["output"] or "…"

    def bottom(self):
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def bubble(self,layout,value,user):
        line = row(layout)
        if user:
            line.addStretch(1)
        b = label(line,value)
        line.setStretch(line.indexOf(b),5)
        if not user:
            line.addStretch(1)
        b.setTextInteractionFlags(Qt.TextSelectableByMouse|Qt.TextSelectableByKeyboard)
        color = "#40131e" if user else "#1b1b23"
        b.setStyleSheet("background:"+color+";border-radius:12px;padding:12px;color:#f6f4f8")
        return b

    def clear_chat(self):
        if confirm(self,"Clear this conversation from the screen? Manage saved copies in History."):
            self.ai.new()
            self.input.clear()

    def send(self):
        if self.ai.send(self.input.toPlainText(),self.tool.currentText()):
            self.input.clear()

    def regenerate(self):
        if self.ai.retry:
            self.ai.send(*self.ai.retry)

    def preview(self,value,tool="Short summary",notice="",language=None):
        if not value.strip():
            QMessageBox.information(self,"Ghazi AI",notice or "No eligible text.")
            return
        d = QDialog(self)
        d.setWindowTitle("Review local AI input")
        d.resize(650,510)
        layout = QVBoxLayout(d)
        label(layout,notice+" Review and remove any sensitive data. Only this text goes into the selected task. Large inputs use separate segments. Saved history may include this input.")
        select = combo(layout,TOOLS.keys())
        select.setCurrentText(tool)
        lang = combo(layout,LANGUAGES)
        lang.setCurrentText(language or self.ai.prefs.get("aiLanguage"))
        area = QPlainTextEdit()
        area.setPlainText(value)
        layout.addWidget(area)
        buttons = row(layout)
        action(buttons,"Cancel",d.reject)
        action(buttons,"Use in composer",d.accept)
        if d.exec():
            self.w.tools.show_ai(self.full)
            self.ai.change(aiLanguage=lang.currentText())
            self.tool.setCurrentText(select.currentText())
            self.input.setPlainText(area.toPlainText())
            self.input.setFocus()
        d.deleteLater()

    def summarize(self):
        tab = self.w.current()
        url = tab.url()
        if sensitive(url) or self.w.internal():
            QMessageBox.information(self,"Ghazi AI","Open an ordinary public article first.")
            return
        def got(value):
            import shiboken6
            if shiboken6.isValid(self) and self.w.current() is tab and tab.url()==url and isinstance(value,str):
                self.preview(redact(value),notice="Article excerpt • capped at 16,000 characters and 12,000 nodes. Content may be truncated.")
        tab.page().runJavaScript(EXTRACT,1,got)

    def advice(self):
        get = self.ai.prefs.get
        self.preview(json.dumps({k:get(k) for k in ("cookies","https","ads","trackers","clean","popups")},indent=2),"Privacy advice")

    def pdf(self):
        from ghazi_ai.documents import PDFReader
        name,_ = QFileDialog.getOpenFileName(self,"Choose PDF","","PDF (*.pdf)")
        if not name:
            return
        start,ok = QInputDialog.getInt(self,"Pages","First page",1,1,100000)
        if not ok:
            return
        end,ok = QInputDialog.getInt(self,"Pages","Last page (up to 50 pages)",start+4,start,start+49)
        if not ok:
            return
        if self.reader:
            self.cancel_pdf()
        self.reader = job = PDFReader(name,start,end)
        dialog = QProgressDialog("Extracting local PDF…","Cancel",0,100,self)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.canceled.connect(self.cancel_pdf)
        job.signals.progress.connect(dialog.setValue)
        self.reader_dialog = dialog
        dialog.setWindowModality(Qt.WindowModal)
        self.cancel_link = self.destroyed.connect(job.cancelled.set)
        job.signals.result.connect(self.pdf_ready,Qt.QueuedConnection)
        dialog.show()
        QThreadPool.globalInstance().start(job)

    def cancel_pdf(self):
        if self.reader is not None:
            self.reader.cancelled.set()
            self.reader = None
            self.destroyed.disconnect(self.cancel_link)
            self.reader_dialog.deleteLater()
            self.reader_dialog = None

    @Slot(str,str)
    def pdf_ready(self,value,warning):
        job = self.reader
        if job and self.sender() is job.signals and not job.cancelled.is_set():
            self.reader = None
            self.destroyed.disconnect(self.cancel_link)
            self.reader_dialog.accept()
            self.reader_dialog.deleteLater()
            self.reader_dialog = None
            self.preview(redact(value),notice=warning)

    def notes(self):
        d = QDialog(self)
        d.setWindowTitle("Saved notes • This profile")
        d.resize(520,440)
        box = QVBoxLayout(d)
        items = QListWidget()
        body = QPlainTextEdit()
        body.setReadOnly(True)
        box.addWidget(items)
        box.addWidget(body)
        try:
            notes = list(self.ai.storage.notes())
        except Exception:
            QMessageBox.warning(self,"Notes","Unable to read these notes.")
            d.deleteLater()
            return
        for key,text in notes:
            items.addItem(text[:64].replace("\n"," "))
        items.currentRowChanged.connect(lambda i:body.setPlainText(notes[i][1] if i>=0 else ""))
        if not notes:
            body.setPlaceholderText("Save a reply as a note to find it here.")
        items.setCurrentRow(0)
        def remove():
            i = items.currentRow()
            if i>=0 and confirm(d,"Delete this saved note?"):
                self.ai.storage.remove_note(notes[i][0])
                d.accept()
        action(box,"Delete selected note",remove)
        action(box,"Export as text",lambda:self.export_note({"output":body.toPlainText()}))
        d.exec()
        d.deleteLater()

    def note(self,turn):
        if not self.ai.storage:
            return self.export_note(turn)
        if confirm(self,"Save this response in protected notes for this profile?"):
            try:
                self.ai.storage.save_note(turn["output"])
            except Exception:
                QMessageBox.warning(self,"Notes","Unable to save this note.")

    def export_note(self,turn):
        name,_ = QFileDialog.getSaveFileName(self,"Save unencrypted generated note","study.txt","Text (*.txt)")
        if name:
            try:
                with open(name,"x",encoding="utf-8") as file:
                    file.write("AI-generated • verify independently\n\n"+turn["output"])
            except OSError:
                QMessageBox.warning(self,"Notes","Choose a new writable file.")

    def history(self):
        ai = self.ai
        if not ai.storage or ai.busy:
            return
        d = QDialog(self)
        d.setWindowTitle("Local conversations • Windows account")
        d.resize(640,400)
        layout = QVBoxLayout(d)
        search = QLineEdit(placeholderText="Search encrypted history locally")
        layout.addWidget(search)
        items = QListWidget()
        layout.addWidget(items)
        rows = []
        def load():
            items.clear()
            rows.clear()
            try:
                rows.extend(ai.storage.search(search.text()))
            except Exception:
                QMessageBox.warning(d,"History","Unable to open this history under the current Windows account.")
            items.addItems([r[1] for r in rows])
        def act(key):
            if items.currentRow()<0:
                return
            ident,name,turns = rows[items.currentRow()]
            if key=="Open":
                ai.new()
                ai.key,ai.name,ai.turns = ident,name,turns
                ai.changed.emit()
                d.accept()
            elif key=="Rename":
                title,ok = QInputDialog.getText(d,"Rename","Title")
                if ok and title.strip():
                    ai.storage.save(ident,title[:120],turns)
                    if ai.key==ident:
                        ai.name = title[:120]
            elif confirm(d,"Delete this saved conversation?"):
                ai.storage.delete(ident)
                if ai.key==ident:
                    ai.new()
            load()
        search.returnPressed.connect(load)
        buttons = row(layout)
        action(buttons,"Search",load)
        for name in ("Open","Rename","Delete"):
            action(buttons,name,lambda n=name:act(n))
        load()
        d.exec()
        d.deleteLater()

    def quiz(self,turn):
        try:
            items = validate_quiz(turn["output"],int(turn["tool"].split()[1]))
        except (KeyError,TypeError,ValueError):
            return
        score = 0
        for q in items:
            d = QDialog(self)
            d.setWindowTitle("AI quiz • verify accuracy")
            layout = QVBoxLayout(d)
            label(layout,q["question"])
            choices = combo(layout,q["options"])
            action(layout,"Check answer",d.accept)
            ok = d.exec()
            answer = choices.currentText()
            d.deleteLater()
            if not ok:
                return
            score += answer==q["options"][q["answer"]]
            box = QMessageBox(self)
            box.setTextFormat(Qt.PlainText)
            box.setText(q["options"][q["answer"]]+"\n"+q["explanation"])
            box.exec()
            box.deleteLater()
        QMessageBox.information(self,"Generated quiz",f"{score} / {len(items)} • No CyberLab XP")

    def organize(self):
        from ghazi_ai.organize import organize
        organize(self)



def highlight_python(widget, value):
    """Escape every model-supplied character before adding fixed presentation tags."""
    import html
    import keyword
    if not re.search(r"```(?:python|py)\s",value,re.I):
        return
    def paint(match):
        token = match.group()
        color = "#ff8191" if keyword.iskeyword(token) else "#95deb5" if token[:1] in ("'",'"') else "#90baff" if token.isdecimal() else None
        safe = html.escape(token)
        return f'<span style="color:{color}">{safe}</span>' if color else safe
    parts = re.split(r"```(?:python|py)[ \t]*\n(.*?)```",value,flags=re.S|re.I)
    result = []
    for i,part in enumerate(parts):
        if i%2:
            tokens = re.finditer(r"""'[^'\n]*'|"[^"\n]*"|\w+|.""",part,re.S)
            result.append("<pre>"+"".join(map(paint,tokens))+"</pre>")
        else:
            result.append(html.escape(part).replace("\n","<br>"))
    widget.setTextFormat(Qt.RichText)
    widget.setText("".join(result))
