import re
from collections import deque
from PySide6.QtCore import QUrl, QStandardPaths
from core.browser_engine import START
from core.address import destination, ENGINES


class Preferences:
    def __init__(self, settings=None):
        self.store = settings
        self.defaults = dict(engine="Google", history=False, panel=True, sidebar=True,
            startupAnimation=True, animations=True, particles=True, birds=True, falcon=True, wallpaper="", reduced=False,
            effects=True, font=16, ask=True, home="", startup="New tab", 
            directory=QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        self.defaults.update(ads=True,trackers=True,cookies="Restrict third-party",https=False,
                             localRules="",previousRules="",ruleTime="",vaultTimeout=300,clipTimeout=30,panelWidth="Auto",clean=False,exceptions="",decisions="{}",exitHistory=False,
                             exitCookies=False,exitCache=False,popups="Block")
        self.defaults.update(rememberGoogle=False,aiFalcon=True,aiReduced=False,aiStyle="Balanced",aiConcurrency="1",aiThreads="3",aiIdle="1m",aiEnabled=True,aiHistory=False,aiModel="qwen3:1.7b",aiLanguage="English",
                             aiLength="512",aiContext="4096",aiPreset="Balanced")
        self.defaults.update(cachePending=False,cleanupPending=False,autoSleep=False,idleMinutes=15,mode="Balanced",batteryAt=0,
                             ramBudget=2048,cpuBudget=90,backgroundLimit=12,awakeHosts="",
                             startSession="",customKeys="{}")
        self.local = {}

    def get(self, name):
        default = self.defaults[name]
        if self.store is None:
            return self.local.get(name, default)
        return self.store.value(name, default, type=type(default))

    def update(self, values):
        for name, value in values.items():
            if self.store is None:
                self.local[name] = value
            else:
                self.store.setValue(name, value)
        if self.store is not None:
            self.store.sync()

    def homepage(self):
        try:
            return destination(self.get("home"), False)
        except ValueError:
            return START


class Session:
    def __init__(self, db, preferences, private=False):
        self.db, self.preferences, self.private = db, preferences, private
        self.closed = deque(maxlen=20)

    def safe_url(self, url):
        if self.private or url.scheme() not in ("http","https") or url.userInfo():
            return None
        if re.search(r"login|signin|auth|token|password|reset|session|verify|callback|[a-z0-9_-]{32,}", url.path(), re.I):
            return None
        clean = QUrl(url)
        clean.setQuery(None)
        clean.setFragment(None)
        return clean.toString()

    def record(self, url, title):
        clean = self.safe_url(url)
        if clean and self.preferences.get("history"):
            if url.hasQuery() or url.hasFragment() or "://" in title:
                title = url.host()
            self.db.visit(clean, title[:300] or url.host())

    def remember(self, url):
        clean = self.safe_url(url)
        if clean:
            self.closed.appendleft(clean)
