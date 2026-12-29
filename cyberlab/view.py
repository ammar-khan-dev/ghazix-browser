"""Native offline view. Receives a learning repository and a motion preference only."""
from functools import partial
import random
import sqlite3
from time import monotonic
from PySide6.QtCore import Qt,QTimer,QPropertyAnimation,QSize,Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QWidget,QFrame,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QProgressBar,QComboBox,QScrollArea,QListWidget,QLineEdit,QCheckBox,QTreeWidget,
    QTreeWidgetItem,QMessageBox,QGridLayout)
from cyberlab.model import HERE,Curriculum,Round,evidence
from cyberlab.diagram import Diagram,Emblem
from core.strength import strength,LEVELS


def text(layout,value,role="muted"):
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setText(value)
    label.setWordWrap(True)
    label.setObjectName(role)
    layout.addWidget(label)
    return label


def row(layout):
    line = QHBoxLayout()
    line.setSpacing(10)
    layout.addLayout(line)
    return line


def card(layout,hero=False):
    pane = QFrame()
    pane.setObjectName("hero" if hero else "tile")
    layout.addWidget(pane,1 if isinstance(layout,QHBoxLayout) else 0)
    body = QVBoxLayout(pane)
    body.setContentsMargins(20,16,20,16)
    body.setSpacing(10)
    return body


def button(layout,name,action,role="",icon=None):
    b = QPushButton(name)
    b.setAccessibleName({"←":"Previous step","→":"Next step"}.get(name,name.strip()))
    b.setObjectName(role)
    if icon:
        b.setIcon(QIcon(str(HERE.parent/"assets/icons"/(icon+".svg"))))
        b.setIconSize(QSize(18,18))
    def activate():
        try:
            action()
        except sqlite3.Error:
            QMessageBox.warning(b,"CyberLab","Learning storage unavailable. Check space and permissions, then reopen the lab.")
    b.clicked.connect(activate)
    layout.addWidget(b)
    return b


class CyberLab(QWidget):
    tutoring = Signal(str,bool)
    def __init__(self,store,motion=True):
        super().__init__()
        self.data = Curriculum()
        self.store,self.motion = store,motion
        self.setObjectName("campus")
        self.setStyleSheet((HERE/"theme.qss").read_text())
        self.nav = []
        self.page = self.module = self.lang = 0
        self.game = None
        shell = QHBoxLayout(self)
        shell.setContentsMargins(12,12,12,12)
        left = QWidget()
        left.setFixedWidth(205)
        shell.addWidget(left)
        side = QVBoxLayout(left)
        side.setSpacing(9)
        text(side,"GHAZI   /   CYBERLAB","tag")
        self.profile = text(side,"Local student   •   Offline")
        side.addSpacing(12)
        for i,(name,icon) in enumerate([("Overview","home"),("Learning labs","lab"),("Challenges","shield"),
                      ("Quiz","bookmarks"),("Dictionary","search"),("Achievements","star"),("My progress","history")]):
            self.nav.append(button(side,"  "+name,partial(self.go,i),icon=icon))
        side.addStretch()
        self.language = QComboBox()
        self.language.setAccessibleName("Language / Zaban")
        self.language.addItems(["English","Roman Urdu"])
        self.language.currentIndexChanged.connect(self.translate)
        side.addWidget(self.language)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        shell.addWidget(self.area,1)
        self.study = QTimer(self)
        self.study.timeout.connect(self.track)
        self.deadline = QTimer(self)
        self.deadline.timeout.connect(self.countdown)
        self.go(0)

    def showEvent(self,event):
        self.start = monotonic()
        self.study.start(15000)
        if getattr(self,"timing",False):
            self.end = monotonic()+self.remaining
            self.deadline.start(200)

    def track(self):
        duration = int(monotonic()-self.start)
        if duration and self.isVisible():
            self.save_time(duration)
            self.start += duration

    def save_time(self,seconds):
        try:
            self.store.tick(seconds)
        except sqlite3.Error:
            self.profile.setText("Study time not saved")
            self.study.stop()

    def hideEvent(self,event):
        if self.study.isActive():
            self.save_time(int(monotonic()-self.start))
            self.study.stop()
        if self.deadline.isActive():
            self.remaining = max(0,self.end-monotonic())
            self.deadline.stop()

    def tr2(self,en,ur):
        return ur if self.lang else en

    def translate(self,index):
        self.lang = index
        self.profile.setText(self.tr2("Local student   •   Offline","Talib-e-ilm   •   Offline"))
        for b,name in zip(self.nav,["Khulasa","Sabaq","Mashq","Sawal","Lughat","Kamyabiyan","Taraqqi"] if index else
                          ["Overview","Learning labs","Challenges","Quiz","Dictionary","Achievements","My progress"]):
            b.setText("  "+name)
        if self.page==1:
            self.lesson(self.module)
        elif self.page==2 and self.screen=="challenge":
            self.puzzle(self.selected)
        elif self.page==3 and self.screen=="question":
            remaining = self.end-monotonic() if self.timed else None
            self.ask()
            if remaining is not None:
                self.end = monotonic()+remaining
        elif self.page==3 and self.screen=="feedback":
            if len(self.game.answers)==len(self.game.items):
                self.results()
            else:
                self.ask()
        else:
            self.go(self.page)

    def clear(self,page,title,screen=""):
        self.page,self.screen = page,screen
        self.deadline.stop()
        self.timing = False
        for i,b in enumerate(self.nav):
            b.setObjectName("active" if i==page else "")
            b.style().unpolish(b)
            b.style().polish(b)
        self.chart = None
        old = self.area.takeWidget()
        if old:
            old.hide()
            old.deleteLater()
        pane = QWidget()
        self.area.setWidget(pane)
        self.body = QVBoxLayout(pane)
        self.body.setContentsMargins(18,12,22,16)
        self.body.setSpacing(14)
        head = row(self.body)
        text(head,title,"title")
        head.addStretch()
        text(head,f"{sum(self.store.tasks().values())} XP    /    LOCAL","tag")
        return self.body

    def go(self,i):
        [self.dashboard,self.labs,self.challenges,self.quiz,self.glossary,self.badges,self.progress][i]()

    def bar(self,layout,value,total):
        b = QProgressBar()
        b.setAccessibleName(f"{value} / {total}")
        b.setTextVisible(False)
        b.setRange(0,total*100)
        b.setFixedHeight(8)
        b.setValue(value*100)
        layout.addWidget(b)
        if self.motion and value:
            anim = QPropertyAnimation(b,b"value",b)
            anim.setStartValue(0)
            anim.setEndValue(value*100)
            anim.setDuration(450)
            anim.start()

    def stats(self,layout):
        tasks = self.store.tasks()
        history = self.store.history()
        line = row(layout)
        for title,val in [("Lessons",f"{sum(k.startswith('L:') for k in tasks)} / 10"),
                          ("Challenges left",str(15-sum(k.startswith('C:') for k in tasks))),
                          ("Best quiz",f"{max(s/t for s,t,_ in history):.0%}" if history else "—"),
                          ("Study time",f"{self.store.seconds()//60}m {self.store.seconds()%60}s")]:
            tile = card(line)
            text(tile,{"Lessons":"Sabaq","Challenges left":"Baqi mashq","Best quiz":"Behtareen nateeja","Study time":"Parhai ka waqt"}.get(title,title) if self.lang else title)
            text(tile,val,"metric")

    def dashboard(self):
        body = self.clear(0,"Ghazi CyberLab")
        tasks = self.store.tasks()
        missing = [i for i in range(10) if f"L:{i}" not in tasks]
        i = missing[0] if missing else 0
        hero = row(card(body,True))
        lead = QVBoxLayout()
        hero.addLayout(lead,1)
        text(lead,self.tr2("NEXT LESSON","AGLA SABAQ")+f"    /    {i+1:02}" if missing else self.tr2("REVIEW","DOHRAI"),"tag")
        text(lead,self.data.lessons[i][0][self.lang],"title")
        text(lead,self.tr2("Practice in a local simulation. No live targets or accounts.","Maqami misaal se seekhein. Koi asal account nahi."))
        action = row(lead)
        button(action,self.tr2("Continue learning   →","Sabaq jari rakhein   →"),lambda:self.lesson(i),"primary")
        action.addStretch()
        hero.addWidget(Emblem())
        self.bar(lead,10-len(missing),10)
        self.stats(body)
        attempts = self.store.history()[:12]
        if attempts:
            from cyberlab.charts import Score
            performance = card(body)
            text(performance,self.tr2("Recent quiz scores","Pichlay quiz ke nateeje"),"heading")
            performance.addWidget(Score([(s,t) for s,t,_ in reversed(attempts)]))
        line = row(body)
        a,b = card(line),card(line)
        text(a,self.tr2("Recent activity","Haal ki mashq"),"heading")
        names = self.names()
        if not tasks:
            text(a,self.tr2("Your first completed task will appear here.","Pehla mukammal kaam yahan nazar aaye ga."))
        for key in list(tasks)[:3]:
            text(a,f"+{tasks[key]} XP    /    "+names.get(key,key))
        text(b,self.tr2("Achievement track","Kamyabiyan"),"heading")
        awards = self.store.badges()
        text(b,f"{sum(v>=n for _,v,n in awards)} / 7 "+self.tr2("earned","mil gaye"),"tag")
        text(b,"   •   ".join(name for name,v,n in awards if v>=n) or self.tr2("Finish one lab to earn First Steps.","First Steps ke liye aik sabaq mukammal karein."))
        button(b,self.tr2("View badges","Tamghay dekhein"),self.badges,icon="star")
        body.addStretch()

    def names(self):
        names = {f"L:{i}":v[0][self.lang] for i,v in enumerate(self.data.lessons)}
        names.update({q.key:q.title for q in self.data.challenges+self.data.scenarios})
        names.update({q.key:"Quiz • "+q.answer for q in self.data.quiz})
        return names

    def labs(self):
        body = self.clear(1,self.tr2("Learning labs","Sabaq chunein"))
        tasks = self.store.tasks()
        for i,(title,_) in enumerate(self.data.lessons):
            status = self.tr2("Completed","Mukammal") if f"L:{i}" in tasks else "+20 XP"
            button(body,f"{i+1:02}     /     {title[self.lang]}      •      {status}",partial(self.lesson,i),icon="lab")
        body.addStretch()

    def lesson(self,i):
        self.module = i
        title,rows = self.data.lessons[i]
        body = self.clear(1,title[self.lang])
        line = row(body)
        button(line,self.tr2("← All labs","← Sare sabaq"),self.labs)
        line.addStretch()
        button(line,self.tr2("Ask Ghazi AI","Ghazi AI se poochein"),lambda:self.tutoring.emit(
               title[self.lang]+"\n"+"\n".join(r[1+self.lang] for r in rows),bool(self.lang)))
        text(line,f"LAB    {i+1:02} / 10    •    OFFLINE","tag")
        panel = card(body)
        self.visited = set()
        self.finish_button = button(body,self.tr2("Mark lesson complete","Sabaq mukammal karein"),self.finish_lesson,"primary")
        self.finish_button.setEnabled(False)
        self.instruction = text(body,self.tr2("Explore every step to unlock completion.","Har qadam dekhein phir sabaq mukammal karein."))
        if i in (1,2,3):
            self.simulate(panel,rows)
        elif i==6:
            done = self.store.tasks()
            self.scenario(next((j for j,q in enumerate(self.data.scenarios) if q.key not in done),0))
            return
        elif i==8:
            self.case(panel)
        elif i==9:
            self.logs(panel)
        else:
            self.explorer(panel,rows,i)
        body.addStretch()

    def seen(self,index,total):
        self.visited.add(index)
        self.finish_button.setEnabled(len(self.visited)>=total)
        self.instruction.setText(f"{len(self.visited)} / {total}    •    "+self.tr2("Steps explored","Qadam dekhe gaye"))

    def finish_lesson(self):
        self.store.award(f"L:{self.module}",20)
        self.dashboard()

    def explorer(self,panel,rows,module):
        line = row(panel)
        choices = QListWidget()
        choices.addItems([r[0] for r in rows])
        choices.setMinimumHeight(320)
        choices.setMinimumWidth(270)
        choices.setWordWrap(True)
        line.addWidget(choices,1)
        detail = QVBoxLayout()
        line.addLayout(detail,1)
        name = text(detail,"","heading")
        info = text(detail,"","body")
        example = text(detail,"","tag")
        detail.addStretch()
        switch = QCheckBox(self.tr2("Simulate less disclosure","Kam maloomat dikhayein"))
        if module==5:
            detail.addWidget(switch)
            text(detail,self.tr2("Fictional values only. No settings change.","Sirf misaal hai. Settings nahi badlein gi."))
        if module==7:
            sample = QComboBox()
            sample.addItems(self.data.samples[-1])
            detail.addWidget(sample)
            text(detail,self.tr2("Compare these public samples only. Never use them for a login.",
                                 "Sirf misaalein milayein. Inhein login ke liye na rakhein."))
            def rate(value):
                example.setText(LEVELS[strength(value)]+"    •    "+self.tr2("Offline estimate","Maqami andaza"))
            sample.currentTextChanged.connect(rate)
        def select(index):
            if index<0:
                return
            name.setText(rows[index][0])
            info.setText(rows[index][1+self.lang])
            if module==5:
                example.setText(self.data.samples[index][int(switch.isChecked())])
            if module==7:
                sample.setCurrentIndex(index)
                rate(sample.currentText())
            self.seen(index,len(rows))
        switch.toggled.connect(lambda _:select(choices.currentRow()))
        choices.currentRowChanged.connect(select)
        choices.setCurrentRow(0)

    def simulate(self,panel,rows):
        chart = Diagram(rows,self.motion)
        self.chart = chart
        panel.addWidget(chart)
        step = text(panel,"","tag")
        info = text(panel,"","heading")
        info.setMinimumHeight(60)
        controls = row(panel)
        def show(index):
            chart.step = index
            step.setText(f"{index+1:02} / {len(rows):02}    •    "+rows[index][0].replace(">","   →   "))
            info.setText(rows[index][1+self.lang])
            self.seen(index,len(rows))
            chart.update()
        def seek(index):
            chart.clock.stop()
            chart.phase = 0
            show(index%len(rows))
        def play():
            if chart.phase>=1:
                seek(0)
            chart.clock.start(30)
        chart.advanced.connect(show)
        button(controls,self.tr2("Play","Chalayein"),play,"primary")
        button(controls,self.tr2("Pause","Rokein"),chart.clock.stop)
        button(controls,self.tr2("Restart","Dobara"),lambda:seek(0))
        button(controls,"←",lambda:seek(chart.step-1))
        button(controls,self.tr2("Next →","Agla →"),lambda:seek(chart.step+1))
        speed = QComboBox()
        speed.addItems(["0.5×","1×","2×"])
        speed.setCurrentIndex(1)
        speed.currentIndexChanged.connect(lambda i:setattr(chart,"rate",(.5,1,2)[i]))
        controls.addWidget(speed)
        show(0)

    def case(self,panel):
        choice = QComboBox()
        choice.addItems(["A   /   Roster transfer","B   /   Archive revision"])
        panel.addWidget(choice)
        info = text(panel,"","body")
        report = text(panel,"","tag")
        def load(i):
            a,b = evidence(i)
            info.setText(self.tr2("Sample timeline   /   10 Feb 2026 UTC","Misaali tarteeb   /   10 Feb 2026 UTC")+
                "\n09:00   "+a[0]+f"    {a[1]} B\n"+a[2]+"\n09:10   "+b[0]+f"    {b[1]} B\n"+b[2])
            report.setText(self.tr2("Classify the second file by SHA-256.","SHA-256 se doosri file ko pehchanein."))
        def classify(same):
            i = choice.currentIndex()
            a,b = evidence(i)
            if same!=(a[2]==b[2]):
                report.setText(self.tr2("Compare every digit again.","Har hissa dobara milayein."))
                return
            self.seen(i,2)
            report.setText(self.tr2("Evidence report • "+("Consistent copy." if same else "Different bytes.")+
                " Preserve both files. The digest cannot identify the author.",
                "Saboot ki report • "+("Naqal milti hai." if same else "Data alag hai.")+" Dono bachayein. Digest se likhne wala maloom nahi hota."))
        choice.currentIndexChanged.connect(load)
        actions = row(panel)
        button(actions,self.tr2("Consistent copy","Milti naqal"),lambda:classify(True))
        button(actions,self.tr2("Different content","Alag data"),lambda:classify(False))
        load(0)

    def logs(self,panel):
        line = row(panel)
        date,kind = QComboBox(),QComboBox()
        events = self.data.events
        date.addItems([self.tr2("All dates","Sari tareekhein")]+sorted({r[0][:10] for r in events}))
        kind.addItems([self.tr2("All types","Sab qisamein")]+sorted({r[1] for r in events}))
        query = QLineEdit(placeholderText=self.tr2("Search sample events","Waqea dhoondein"))
        group = QCheckBox(self.tr2("Group","Giroh"))
        for item in (date,kind,query,group):
            line.addWidget(item)
        tree = QTreeWidget()
        tree.setHeaderLabels(["UTC","Category","Event"])
        tree.setColumnWidth(0,220)
        tree.setMinimumHeight(230)
        panel.addWidget(tree)
        info = text(panel,self.tr2("Select both Review events.","Dono Review waqiat chunein."),"tag")
        def refresh():
            tree.clear()
            parents = {}
            for i,r in enumerate(events):
                if date.currentIndex() and not r[0].startswith(date.currentText()):
                    continue
                if kind.currentIndex() and kind.currentText()!=r[1] or query.text().casefold() not in " ".join(r).casefold():
                    continue
                if group.isChecked() and r[1] not in parents:
                    parents[r[1]] = QTreeWidgetItem(tree,[r[1]])
                item = QTreeWidgetItem(parents.get(r[1],tree),[r[0],r[1],r[2+self.lang]])
                item.setData(0,Qt.UserRole,i)
            tree.expandAll()
        def explain(item):
            if item and (i:=item.data(0,Qt.UserRole)) is not None:
                info.setText(events[i][4+self.lang])
                if events[i][1]=="Review":
                    self.seen(i,2)
        tree.currentItemChanged.connect(explain)
        for sig in (date.currentIndexChanged,kind.currentIndexChanged,query.textChanged,group.toggled):
            sig.connect(refresh)
        refresh()

    def scenario(self,i):
        q = self.data.scenarios[i]
        body = self.clear(1,self.data.lessons[6][0][self.lang])
        panel = card(body,True)
        text(panel,f"INBOX   /   {i+1:02} OF 15    •    {q.title}","tag")
        text(panel,q.prompt[self.lang],"heading")
        text(panel,q.goal[self.lang])
        button(panel,"Ask Ghazi AI",lambda:self.tutoring.emit(q.prompt[self.lang],bool(self.lang)))
        def answer(ok):
            if ok:
                self.store.award(q.key,0)
                if i==14 and all(x.key in self.store.tasks() for x in self.data.scenarios):
                    button(body,self.tr2("Complete lesson","Sabaq mukammal karein"),self.finish_lesson,"primary")
                else:
                    button(body,self.tr2("Next scenario","Agli misaal"),partial(self.scenario,(i+1)%15),"primary")
            else:
                button(body,self.tr2("Try again","Dobara"),partial(self.scenario,i))
        self.options(body,q,answer)
        body.addStretch()

    def options(self,body,q,callback):
        self.choices = []
        def choose(value):
            for b in buttons:
                b.setEnabled(False)
            ok = q.correct(value)
            result.setText((self.tr2("Correct","Sahi") if ok else self.tr2("Review","Dobara dekhein"))+
                           "    /    "+q.answer+"   •   "+q.reason[self.lang])
            callback(ok)
        buttons = self.choices
        for value in random.sample(q.choices,len(q.choices)):
            buttons.append(button(body,value,partial(choose,value)))
        result = text(body,"","tag")
        self.timeout = partial(choose,None)

    def challenges(self):
        body = self.clear(2,self.tr2("Challenges","Mashq"))
        tasks = self.store.tasks()
        for i,q in enumerate(self.data.challenges):
            level = ["Beginner","Intermediate","Advanced"][i//5]
            button(body,f"{i+1:02}    /    {level}     •     {q.title}     /     "+
                   (self.tr2("Completed","Mukammal") if q.key in tasks else f"+{q.xp} XP"),partial(self.puzzle,i),icon="shield")

    def puzzle(self,i):
        self.selected = i
        q = self.data.challenges[i]
        body = self.clear(2,q.title,"challenge")
        panel = card(body,True)
        text(panel,f"CHALLENGE {i+1:02}    /    {q.xp} XP    •    "+q.goal[self.lang],"tag")
        text(panel,q.prompt[self.lang],"heading")
        line = row(panel)
        button(line,self.tr2("Hint","Ishara"),lambda:hint.setText(q.reason[self.lang]))
        hint = text(line,"")
        def answer(ok):
            if ok:
                self.store.award(q.key,q.xp)
                button(body,self.tr2("Next challenge","Agli mashq"),partial(self.puzzle,(i+1)%15),"primary")
            else:
                button(body,self.tr2("Try again","Dobara"),partial(self.puzzle,i))
        self.options(body,q,answer)
        button(body,self.tr2("← Challenges","← Mashq"),self.challenges)
        body.addStretch()

    def quiz(self):
        body = self.clear(3,self.tr2("Knowledge check","Apni samajh jaanchein"))
        panel = card(body,True)
        text(panel,self.tr2("104 QUESTIONS    /    8 SUBJECTS","104 SAWAL    /    8 MAZAMEEN"),"tag")
        text(panel,self.tr2("Match each example to the most specific concept. Earn 5 XP once per question on finishing a round.",
                            "Har misaal ka sahi matlab chunein. Round mukammal karne par har sahi sawal ke 5 XP aik martaba milte hain."),"heading")
        pending = self.store.resume(self.data.quiz)
        if pending:
            def resume():
                self.game,self.timed = pending
                self.ask()
            button(panel,self.tr2("Resume unfinished quiz","Adhoora quiz jari rakhein"),resume)
        timer = QCheckBox(self.tr2("30 seconds per question","Har sawal ke liye 30 second"))
        panel.addWidget(timer)
        button(panel,self.tr2("Start 10 questions","10 sawal shuru karein"),lambda:self.begin(self.data.quiz,timer.isChecked()),"primary")
        self.history(body)
        body.addStretch()

    def begin(self,questions,timed=False):
        self.game = Round(questions)
        self.store.checkpoint(self.game,timed)
        self.timed = timed
        self.ask()

    def ask(self):
        game = self.game
        q = game.current
        body = self.clear(3,self.tr2("Knowledge check","Apni samajh jaanchein"),"question")
        panel = card(body,True)
        status = text(panel,f"{len(game.answers)+1:02} / {len(game.items):02}    •    {q.title.upper()}","tag")
        self.bar(panel,len(game.answers),len(game.items))
        text(panel,q.prompt[self.lang],"heading")
        self.clock_label = text(panel,"")
        def answer(ok):
            self.timing = False
            self.screen = "feedback"
            self.deadline.stop()
            game.submit(q.answer if ok else None)
            button(body,self.tr2("Ask Ghazi AI","Ghazi AI se poochein"),lambda:self.tutoring.emit(q.prompt[self.lang]+" "+q.reason[self.lang],bool(self.lang)))
            if len(game.answers)==len(game.items):
                self.store.finish(game)
                button(body,self.tr2("See results","Nateeja dekhein"),self.results,"primary")
            else:
                self.store.checkpoint(game,self.timed)
                button(body,self.tr2("Next question","Agla sawal"),self.ask,"primary")
        self.options(body,q,answer)
        if self.timed:
            self.timing = True
            self.end = monotonic()+30
            self.deadline.start(200)
            self.countdown()
        body.addStretch()

    def countdown(self):
        if self.timing:
            left = self.end-monotonic()
            self.clock_label.setText(str(max(0,int(left+.99)))+" s")
            if left<=0:
                self.timeout()

    def results(self):
        game = self.game
        body = self.clear(3,self.tr2("Quiz results","Quiz ka nateeja"))
        panel = card(body,True)
        score,total = sum(game.answers),len(game.items)
        text(panel,f"{score} / {total}     •     {score/total:.0%}","title")
        from cyberlab.charts import Score
        panel.addWidget(Score([(score,total)],True))
        text(panel,self.tr2("Incorrect","Ghalat")+"   /   "+str(total-score))
        self.bar(panel,score,total)
        text(panel,self.tr2("Correct answers","Sahi jawabat")+"   /   "+str(score))
        if game.missed():
            button(panel,self.tr2("Retry incorrect questions","Ghalat sawal dobara"),lambda:self.begin(game.missed(),self.timed),"primary")
        button(panel,self.tr2("New round","Naya round"),self.quiz)
        self.history(body)
        body.addStretch()

    def history(self,body):
        from cyberlab.charts import Score
        text(body,self.tr2("Quiz history","Pichlay nateeje")+"   /   UTC","heading")
        rows = self.store.history()
        if rows:
            body.addWidget(Score([(s,t) for s,t,_ in reversed(rows[:16])]))
        table = QListWidget()
        table.setMinimumHeight(145)
        for s,t,date in self.store.history():
            table.addItem(f"{date}      •      {s} / {t}      •      {s/t:.0%}")
        body.addWidget(table)

    def glossary(self):
        body = self.clear(4,self.tr2("Dictionary","Lughat"))
        query = QLineEdit(placeholderText="Search 104 terms   /   Lafz dhoondein")
        body.addWidget(query)
        line = row(body)
        terms = QListWidget()
        terms.setMinimumHeight(380)
        line.addWidget(terms)
        detail = card(line)
        title = text(detail,"","heading")
        definition = text(detail,"","body")
        example = text(detail,"","tag")
        related = text(detail,"")
        detail.addStretch()
        def show(term):
            if not term:
                for item in (title,definition,example,related):
                    item.clear()
                return
            title.setText(term)
            fields = self.data.terms[term]
            definition.setText(fields[self.lang])
            example.setText(fields[2+self.lang])
            related.setText("Related   /   "+"   •   ".join(self.data.related[term]))
        def search(value):
            terms.clear()
            terms.addItems(self.data.search(value))
            terms.setCurrentRow(0)
        terms.currentTextChanged.connect(show)
        query.textChanged.connect(search)
        search("")

    def badges(self):
        body = self.clear(5,self.tr2("Achievements","Kamyabiyan"))
        grid = QGridLayout()
        body.addLayout(grid)
        goals = ["Finish a lesson","Cookies, privacy and awareness","Network, DNS and HTTPS",
                 "All challenges","Perfect ten-question round","Forensics and logs","All labs, challenges and Quiz Champion"]
        for i,(name,v,n) in enumerate(self.store.badges()):
            pane = QFrame()
            pane.setObjectName("tile")
            grid.addWidget(pane,i//2,i%2)
            tile = QVBoxLayout(pane)
            heading = row(tile)
            icon = QLabel()
            icon.setPixmap(QIcon(str(HERE.parent/"assets/icons"/f"badge{i}.svg")).pixmap(22,22))
            heading.addWidget(icon)
            text(heading,name,"heading")
            text(heading,self.tr2("Earned","Mil gaya") if v>=n else f"{v} / {n}","tag")
            urdu = ["Aik sabaq poora karein","Cookies, privacy aur dhoka","Network, DNS aur HTTPS",
                    "Sari mashq","Das ke das jawab sahi","Saboot aur logs","Sare sabaq, mashq aur Quiz Champion"]
            text(tile,self.tr2(goals[i],urdu[i]))
            self.bar(tile,v,n)
        body.addStretch()

    def progress(self):
        self.track()
        body = self.clear(6,self.tr2("Learning progress","Taleemi taraqqi"))
        self.stats(body)
        tasks = self.store.tasks()
        names = self.names()
        panel = card(body)
        for label,key,total in [("Lessons","L:",10),("Challenges","C:",15),("Quiz concepts","Q:",104)]:
            n = sum(k.startswith(key) for k in tasks)
            if self.lang:
                label = {"Lessons":"Sabaq","Challenges":"Mashq","Quiz concepts":"Sawal"}[label]
            text(panel,f"{label}    /    {n} / {total}","heading")
            self.bar(panel,n,total)
        text(body,self.tr2("Study time counts visible tab time. The activity list shows first completions.","Waqt sirf khulay tab ka hai. List mein pehli kamyabi hai."))
        log = QListWidget()
        log.addItems([f"{names.get(k,k)}     /     {v} XP" for k,v in tasks.items()])
        body.addWidget(log)
        button(body,self.tr2("Reset learning progress","Taraqqi saaf karein"),self.reset)

    def reset(self):
        if QMessageBox.question(self,"CyberLab",self.tr2("Erase all lesson, quiz, XP and study records?","Sabaq, quiz, XP aur waqt ka record mita dein?"),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.store.reset()
            self.start = monotonic()
            self.game = None
            self.dashboard()

