from dataclasses import dataclass
from pathlib import Path
import random
import sqlite3
import json
import hashlib

HERE = Path(__file__).parent


def records(path, width):
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split("|")
        if not all(f.strip() for f in fields) or (not line.startswith("#") and len(fields)!=width):
            raise ValueError("Invalid lesson row")
        yield fields


@dataclass(frozen=True)
class Question:
    key: str
    title: str
    prompt: tuple
    choices: tuple
    answer: str
    reason: tuple
    goal: tuple
    xp: int

    def __post_init__(self):
        if len(set(self.choices))!=len(self.choices) or self.answer not in self.choices:
            raise ValueError("Invalid choices")

    def correct(self,value):
        return value==self.answer


class Curriculum:
    def __init__(self, root=HERE):
        self.terms = {}
        self.related = {}
        self.quiz,self.scenarios,self.challenges,self.lessons = [],[],[],[]
        groups = {}
        for row in records(root/"terms.txt",5):
            if row[0].startswith("#"):
                group = row[0][1:]
                groups[group] = []
            else:
                term = row[0]
                if term in self.terms:
                    raise ValueError("Duplicate term")
                groups[group].append(term)
                self.terms[term] = row[1:]
        for group,names in groups.items():
            for i,term in enumerate(names):
                near = (names[i-1],names[(i+1)%len(names)])
                self.related[term] = near
                definition,urdu,example,local = self.terms[term]
                self.quiz.append(Question("Q:"+term,group,
                    (example+". Which concept fits best?",local+". Kaunsa tasawwur behtar hai?"),
                    (term,*near,names[(i+4)%len(names)]),term,(definition,urdu),("",""),5))
        for row in records(root/"lessons.txt",3):
            if row[0].startswith("#"):
                if len(row)!=2:
                    raise ValueError
                self.lessons.append(((row[0][1:],row[1]),[]))
            else:
                self.lessons[-1][1].append(row)
        for i,(title,en,ur,term) in enumerate(records(root/"scenarios.txt",4)):
            alternatives = ("Lookalike domain","Vishing","Suspicious attachment","Least privilege","Urgency cue")
            choices = (term,*[x for x in alternatives if x!=term][:2])
            self.scenarios.append(Question(f"S:{i}",title,(en,ur),choices,term,
                tuple(self.terms[term][:2]),("Identify the warning sign","Khatra pehchanein"),0))
        for i,row in enumerate(records(root/"challenges.txt",9)):
            name,goal,local,en,ur,a,b,c,term = row
            self.challenges.append(Question(f"C:{i}",name,(en,ur),(a,b,c),a,
                tuple(self.terms[term][:2]),(goal,local),10+5*(i//5)))
        self.events = list(records(root/"events.txt",6))
        self.samples = [line.split("|") for line in (root/"samples.txt").read_text(encoding="utf-8").splitlines()]
        if len(self.samples)!=6 or [len(r) for r in self.samples]!=[2,2,2,2,2,6]:
            raise ValueError("Bad demonstration samples")
        if (len(self.lessons)!=10 or len(groups)!=8 or len(self.quiz)<100 or
            len(self.scenarios)<15 or len(self.challenges)<15 or not self.events or
            any(not rows for i,(_,rows) in enumerate(self.lessons) if i not in (6,8,9))):
            raise ValueError("Incomplete curriculum")

    def search(self,text):
        return [term for term,fields in self.terms.items()
                if text.casefold() in " ".join([term,*fields]).casefold()]


class Round:
    def __init__(self,questions,size=10):
        self.items = random.sample(questions,min(size,len(questions)))
        if not self.items:
            raise ValueError
        self.answers = []

    @property
    def current(self):
        return self.items[len(self.answers)]

    def submit(self,value):
        q = self.current
        if value is not None and value not in q.choices:
            raise ValueError
        self.answers.append(q.correct(value))
        return self.answers[-1]

    def missed(self):
        return [q for q,ok in zip(self.items,self.answers) if not ok]


class Progress:
    def __init__(self,path):
        self.db = sqlite3.connect(path or ":memory:",timeout=.4)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS earned(task TEXT PRIMARY KEY, xp INTEGER, stamp TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS scores(id INTEGER PRIMARY KEY, score INTEGER,total INTEGER,stamp TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS pending(id INTEGER PRIMARY KEY, data TEXT);
            CREATE TABLE IF NOT EXISTS study(id INTEGER PRIMARY KEY, seconds INTEGER);
            INSERT OR IGNORE INTO study VALUES(1,0);
        """)

    def award(self,key,xp):
        with self.db:
            return self.db.execute("INSERT OR IGNORE INTO earned(task,xp) VALUES(?,?)",(key,xp)).rowcount

    def checkpoint(self,game,timed):
        values = [[q.key for q in game.items],game.answers,timed]
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO pending VALUES(1,?)",(json.dumps(values),))

    def resume(self,bank):
        row = self.db.execute("SELECT data FROM pending WHERE id=1").fetchone()
        if row:
            try:
                keys,answers,timed = json.loads(row[0])
                lookup = {q.key:q for q in bank}
                if not (0<=len(answers)<len(keys)<=10 and len(set(keys))==len(keys)
                        and type(answers)==list and all(type(x)==bool for x in answers)):
                    return None
                game = Round(bank)
                game.items = [lookup[k] for k in keys]
                game.answers = answers
                return game,bool(timed)
            except (ValueError,TypeError,KeyError):
                return None

    def finish(self,game):
        if len(game.items)!=len(game.answers):
            raise ValueError
        with self.db:
            for q,ok in zip(game.items,game.answers):
                if ok:
                    self.db.execute("INSERT OR IGNORE INTO earned(task,xp) VALUES(?,?)",(q.key,q.xp))
            self.db.execute("DELETE FROM pending")
            self.db.execute("INSERT INTO scores(score,total) VALUES(?,?)",(sum(game.answers),len(game.answers)))

    def history(self):
        return self.db.execute("SELECT score,total,stamp FROM scores ORDER BY id DESC").fetchall()

    def tasks(self):
        return dict(self.db.execute("SELECT task,xp FROM earned ORDER BY rowid DESC"))

    def tick(self,seconds):
        with self.db:
            self.db.execute("UPDATE study SET seconds=seconds+? WHERE id=1",(seconds,))

    def seconds(self):
        return self.db.execute("SELECT seconds FROM study WHERE id=1").fetchone()[0]

    def reset(self):
        with self.db:
            self.db.execute("DELETE FROM earned")
            self.db.execute("DELETE FROM scores")
            self.db.execute("DELETE FROM pending")
            self.db.execute("UPDATE study SET seconds=0")

    def badges(self):
        done = self.tasks()
        lessons = sum(k.startswith("L:") for k in done)
        challenges = sum(k.startswith("C:") for k in done)
        champion = any(s==t and t>=10 for s,t,_ in self.history())
        return [("First Steps",min(lessons,1),1),("Privacy Defender",sum(f"L:{i}" in done for i in (4,5,6)),3),
                ("Network Explorer",sum(f"L:{i}" in done for i in (1,2,3)),3),
                ("Security Analyst",challenges,15),("Quiz Champion",int(champion),1),
                ("Digital Investigator",sum(f"L:{i}" in done for i in (8,9)),2),
                ("Ghazi Cyber Expert",lessons+challenges+int(champion),26)]


def evidence(index):
    result = []
    for name in ("roster.txt",("duplicate.txt","revision.txt")[index]):
        data = (HERE/name).read_bytes()
        result.append((name,len(data),hashlib.sha256(data).hexdigest()))
    return result

