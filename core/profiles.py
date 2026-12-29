"""Local profile catalogue. The original profile keeps its exact storage locations."""
import re
import sqlite3
from pathlib import Path
from dataclasses import dataclass
from uuid import uuid4
from contextlib import contextmanager, closing

ACCENTS = ("#ed193e","#e56f20","#087f74","#7051cd","#2467bd")
AVATARS = ("Initial","★","◆","☾","⚡","✦")


@dataclass(frozen=True)
class BrowserProfile:
    key: str
    name: str
    avatar: str
    color: str

    @property
    def symbol(self):
        return self.name[0].upper() if self.avatar=="Initial" else self.avatar


class ProfileRepository:
    def __init__(self,root):
        self.root = Path(root)
        self.path = self.root/"profiles.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version>1:
                raise ValueError("Unsupported profile catalogue")
            if not version:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("CREATE TABLE people(id TEXT PRIMARY KEY,name TEXT,avatar TEXT,color TEXT,removed INTEGER DEFAULT 0)")
                    db.execute("CREATE TABLE startup(last TEXT,preferred TEXT)")
                    db.execute("INSERT INTO people VALUES('default','Default','Initial',?,0)",(ACCENTS[0],))
                    db.execute("INSERT INTO startup VALUES('default','')")
                    db.execute("PRAGMA user_version=1")
            if db.execute("PRAGMA quick_check").fetchone()!=("ok",):
                raise ValueError("Profile storage unavailable")

    @contextmanager
    def write(self):
        with closing(sqlite3.connect(self.path)) as db:
            # Snapshot only the catalogue. No account secrets or browser records belong here.
            with closing(sqlite3.connect(self.root/"profiles.previous.sqlite")) as backup:
                db.backup(backup)
                if backup.execute("PRAGMA integrity_check").fetchone()!=("ok",):
                    raise OSError("Profile checkpoint failed")
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    def all(self):
        with closing(sqlite3.connect(self.path)) as db:
            return {row[0]:BrowserProfile(*row) for row in db.execute(
                "SELECT id,name,avatar,color FROM people WHERE removed=0 ORDER BY rowid")}

    def startup(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT last,preferred FROM startup").fetchone()

    def directory(self,key):
        if key not in self.all():
            raise ValueError("Unknown profile")
        if key=="default":
            return self.root
        if not re.fullmatch("[0-9a-f]{32}",key):
            raise ValueError("Invalid profile identifier")
        path = self.root/"people"/key
        if path.resolve()!=self.root.resolve()/"people"/key:
            raise ValueError("Unexpected profile directory")
        return path

    def save(self,name,avatar="Initial",color=ACCENTS[0],key=None):
        name = name.strip()
        if not name or len(name)>40 or not name.isprintable() or color not in ACCENTS or avatar not in AVATARS:
            raise ValueError("Invalid display options")
        with self.write() as db:
            if key is None:
                key = uuid4().hex
                db.execute("INSERT INTO people VALUES(?,?,?,?,0)",(key,name,avatar,color))
            elif not db.execute("UPDATE people SET name=?,avatar=?,color=? WHERE id=? AND removed=0",
                                (name,avatar,color,key)).rowcount:
                raise ValueError("Unknown profile")
        return key

    def select(self,key,preferred=False):
        if key not in self.all() and not (preferred and key==""):
            raise ValueError("Unknown profile")
        with self.write() as db:
            db.execute("UPDATE startup SET preferred=?" if preferred else "UPDATE startup SET last=?",(key,))

    def remove(self,key,opened,confirmed=False):
        if not confirmed or key=="default" or key in opened or key not in self.all():
            raise ValueError("Protected profile")
        with self.write() as db:
            db.execute("UPDATE people SET removed=1 WHERE id=?",(key,))
            db.execute("UPDATE startup SET preferred='' WHERE preferred=?",(key,))
            db.execute("UPDATE startup SET last='default' WHERE last=?",(key,))

