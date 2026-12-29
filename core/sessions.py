"""Opt-in, origin-only snapshots. No page titles, form state or raw URLs."""
import json
import re
from PySide6.QtCore import QUrl
from ghazi_ai.tasks import sensitive


def approved(url):
    raw = url.path(QUrl.FullyDecoded)
    return (not sensitive(url) and url.isValid() and not url.hasQuery() and not url.hasFragment()
            and not re.search(r"auth|login|sign[-_]?in|session|pass|token|reset|verify|callback|secret|key|oauth|invite|code|%|@|[a-z0-9_-]{24,}",raw,re.I))


def origin(url):
    if not approved(url):
        return ""
    copy = QUrl(url)
    copy.setPath("/")
    return copy.toString()


class SessionManager:
    def __init__(self,window):
        self.w = window
        self._store = None if window.private else window.prefs.store
        self.saved = {}
        if self._store is not None:
            try:
                data = json.loads(self._store.value("day7/sessions","{}"))
                if isinstance(data,dict):
                    self.saved = {k:v for k,v in data.items() if isinstance(v,list)}
            except (ValueError,TypeError):
                pass

    def entries(self):
        tabs = self.w.tabs
        for i in range(tabs.count()):
            t = tabs.tabData(i)
            address = origin(t.url())
            if address:
                yield [address,t.space,t.group,t.color]

    def save(self,name):
        if self._store is None or not name.strip():
            return False
        rows = list(self.entries())
        if not rows or len(rows)>50:
            return False
        self.saved[name] = rows
        return self.write()

    def write(self):
        if self._store is None:
            return False
        self._store.setValue("day7/sessions",json.dumps(self.saved))
        self._store.sync()
        return self._store.status()==self._store.Status.NoError

    def restore(self,name):
        if self._store is None:
            return
        for row in self.saved.get(name,[])[:50]:
            if not isinstance(row,list) or len(row)!=4 or not all(isinstance(x,str) for x in row):
                continue
            address,space,group,color = row
            if not address or origin(QUrl(address))!=address:
                continue
            desk = self.w.desk
            desk.spaces.add(space)
            desk.space = space
            tab = self.w.new_tab(blank=True)
            tab.group,tab.color = group,color
            tab.setUrl(QUrl(address))
        self.w.desk.sync()

