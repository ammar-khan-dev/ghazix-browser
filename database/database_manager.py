import sqlite3
from contextlib import closing, nullcontext
from time import time


class DatabaseManager:
    def __init__(self, path):
        self._path = path
        self.memory = sqlite3.connect(':memory:') if path is None else None
        with self.connection() as db, db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 2:
                raise RuntimeError("Database requires a newer GhaziX version")
            if version == 2:
                return
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS shortcuts(name TEXT PRIMARY KEY, url TEXT);
                CREATE TABLE IF NOT EXISTS folders(id INTEGER PRIMARY KEY,name TEXT UNIQUE COLLATE NOCASE);
                CREATE TABLE IF NOT EXISTS bookmarks(id INTEGER PRIMARY KEY,title TEXT,url TEXT UNIQUE,
                    folder INTEGER REFERENCES folders(id) ON DELETE SET NULL,icon BLOB);
                CREATE TABLE IF NOT EXISTS visits(id INTEGER PRIMARY KEY,url TEXT,title TEXT,stamp REAL);
                CREATE INDEX IF NOT EXISTS visits_time ON visits(stamp);
                PRAGMA user_version=2;
                COMMIT;
            """)

    def connection(self):
        return nullcontext(self.memory) if self.memory else closing(sqlite3.connect(self._path))

    def _execute(self, query, args=()):
        with self.connection() as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            return db.execute(query, args).fetchall()

    def save(self, name, url):
        self._execute("INSERT OR REPLACE INTO shortcuts VALUES (?, ?)", (name, url))

    def shortcuts(self):
        return self._execute("SELECT name, url FROM shortcuts ORDER BY rowid")

    def folders(self):
        return self._execute("SELECT id,name FROM folders ORDER BY name")

    def folder(self, name, key=None):
        if not name.strip():
            raise ValueError
        if key is None:
            self._execute("INSERT INTO folders(name) VALUES(?)", (name.strip(),))
        else:
            self._execute("UPDATE folders SET name=? WHERE id=?", (name.strip(), key))

    def delete_folder(self, key):
        self._execute("DELETE FROM folders WHERE id=?", (key,))

    def bookmark(self, title, url, folder=None, icon=None, key=None):
        self._execute("""INSERT INTO bookmarks(id,title,url,folder,icon) VALUES(?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title,url=excluded.url,
            folder=excluded.folder,icon=excluded.icon""", (key,title,url,folder,icon))

    def has_bookmark(self, url):
        """Toolbar lookup uses the unique URL index and never loads icon blobs."""
        return bool(self._execute("SELECT 1 FROM bookmarks WHERE url=?", (url,)))

    def bookmarks(self, url=None):
        return self._execute("""SELECT id,title,url,folder,icon FROM bookmarks
            WHERE ? IS NULL OR url=? ORDER BY title COLLATE NOCASE""", (url,url))

    def remove_bookmark(self, key):
        self._execute("DELETE FROM bookmarks WHERE id=?", (key,))

    def visit(self, url, title, stamp=None):
        self._execute("INSERT INTO visits(url,title,stamp) VALUES(?,?,?)",
                      (url,title,time() if stamp is None else stamp))

    def visits(self):
        return self._execute("""SELECT id,title,url,stamp,count(*) OVER(PARTITION BY url)
                                FROM visits ORDER BY stamp DESC""")

    def remove_visit(self, key):
        self._execute("DELETE FROM visits WHERE id=?", (key,))

    def clear(self, seconds):
        self._execute("DELETE FROM visits WHERE stamp>=?", (time()-seconds if seconds else 0,))
