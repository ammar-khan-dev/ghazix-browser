"""Profile-local filtering. Never consult a GUI or persistent store on the IO thread."""
from collections import Counter, deque
from dataclasses import dataclass
import ipaddress
import json
import re
from time import time, monotonic
from urllib.parse import unquote
from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor, QWebEngineProfile
from core import ROOT
from core.rule_update import validate


PRESETS = {
    "Standard": dict(ads=True, trackers=True, cookies="Restrict third-party", https=False, clean=False),
    "Strict": dict(ads=True, trackers=True, cookies="Block all", https=True, clean=True)
}
MARKETING = {"utm_source","utm_medium","utm_campaign","utm_content","utm_term"}


def host(value):
    return bytes(QUrl.toAce(value.rstrip(".").lower())).decode() if ":" not in value else value.lower()


def exception_host(text):
    value = text.strip()
    if value.count(":")>1 and "://" not in value and not value.startswith("["):
        value = "["+value+"]"
    url = QUrl(value if "://" in value else "https://"+value)
    if (not url.isValid() or url.scheme() not in ("http","https") or url.userInfo()
            or url.path() not in ("","/") or url.hasQuery() or url.hasFragment() or not url.host()):
        raise ValueError
    result = host(url.host())
    if not result:
        raise ValueError
    return result


def local(url):
    name = host(url.host())
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return name=="localhost" or name.endswith(".localhost")


def warning(url):
    name = host(url.host())
    if url.userInfo():
        return "Text before @ can disguise the destination."
    if any(label.startswith("xn--") for label in name.split(".")):
        return "Internationalized domain. Check the encoded spelling."
    if name.count(".")>=5:
        return "Many subdomains can make the registered domain hard to identify."
    return ""


def cleaned(url):
    if url.scheme() not in ("https","http") or not url.hasQuery() or url.userInfo():
        return url
    raw = bytes(url.toEncoded()).decode()
    if re.search(r"auth|sign|login|token|callback|pay|checkout|cart|order|session|reset|verify|password|oauth|bank|[a-z0-9_-]{32,}",unquote(raw),re.I):
        return url
    base,_,query = raw.partition("?")
    args,mark,fragment = query.partition("#")
    parts = args.split("&")
    # Unknown keys may be part of a signature. Only touch simple public links.
    names = [x.split("=")[0].lower() for x in parts]
    if any(k not in MARKETING | {"id","page","q","lang","category","v"} for k in names):
        return url
    keep = [p for p,k in zip(parts,names) if k not in MARKETING]
    return QUrl(base+("?"+"&".join(keep) if keep else "")+mark+fragment)


@dataclass(frozen=True)
class Policy:
    ads: frozenset
    trackers: frozenset
    exceptions: frozenset
    cookies: str

    def match(self, target, site):
        if not site or site in self.exceptions or target==site:
            return None
        suffix = target
        while suffix:
            if suffix in self.trackers:
                return "Tracker"
            if suffix in self.ads:
                return "Ad"
            suffix = suffix.partition(".")[2]
        return None


class RequestInterceptor(QWebEngineUrlRequestInterceptor):
    blocked = Signal(str,str,float)

    def interceptRequest(self, info):
        if info.resourceType().value in (0,19) or info.isDownload():
            return
        url = info.requestUrl()
        if url.scheme() not in ("http","https","ws","wss"):
            return
        target = host(url.host())
        kind = self.policy.match(target,host(info.firstPartyUrl().host()))
        if kind:
            info.block(True)
            self.blocked.emit(kind,target,time())

    def allow_cookie(self, request):
        mode = self.policy.cookies
        return mode=="Allow" or (mode=="Restrict third-party" and not request.thirdParty)


class Activity(QObject):
    changed = Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.events = deque(maxlen=500)
        self.buckets = Counter()
        self.archive = Counter()
        self.series = {"Ad":Counter(),"Tracker":Counter()}
        self.counts = Counter()
        self.started = int(time())

    @Slot(str,str,float)
    def blocked(self,kind,domain,stamp):
        self.counts[kind] += 1
        self.buckets[int(stamp)] += 1
        self.series[kind][int(stamp)] += 1
        # Preserve totals but compact old seconds into bounded historical bins.
        if len(self.buckets)>1200:
            for second in sorted(self.buckets)[:500]:
                del self.buckets[second]
                for category,series in self.series.items():
                    value = series.pop(second,0)
                    if value:
                        self.archive[second//3600*3600,category] += value
            while len(self.archive)>96:
                # Merge within the larger series, even if the oldest event was a lone tracker.
                category = Counter(k[1] for k in self.archive).most_common(1)[0][0]
                oldest,later = sorted(k for k in self.archive if k[1]==category)[:2]
                self.archive[later] += self.archive.pop(oldest)
        self.add(kind,domain,"Blocked by a local domain rule",stamp)

    def add(self,kind,domain,reason,stamp=None):
        self.events.appendleft((stamp or time(),kind,domain,reason))
        self.changed.emit()

    def clear(self):
        self.events.clear()
        self.buckets.clear()
        self.archive.clear()
        for series in self.series.values():
            series.clear()
        self.counts.clear()
        self.started = int(time())
        self.changed.emit()

    def graph(self,seconds,columns=48,kind=None):
        end = int(time())+1
        start = end-seconds if seconds else min(end-1,self.started)
        result = [0]*columns
        for stamp,count in (self.series[kind] if kind else self.buckets).items():
            if start<=stamp<end:
                result[(stamp-start)*columns//(end-start)] += count
        if not seconds:
            for (stamp,category),count in self.archive.items():
                if kind is None or category==kind:
                    result[min(columns-1,max(0,(stamp-start)*columns//(end-start)))] += count
        return result


class GhaziShield(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.prefs = window.prefs
        self.activity = Activity(self)
        self.ready = False
        self.interceptor = RequestInterceptor(window.profile)
        self.interceptor.blocked.connect(self.activity.blocked,Qt.QueuedConnection)
        self.temporary = {}
        self.cookies = {}
        self.rules = {}
        profile = window.profile
        profile.setPersistentPermissionsPolicy(QWebEngineProfile.PersistentPermissionsPolicy.AskEveryTime)
        try:
            bundle = (ROOT/"core/rules.json").read_text()
            raw = self.prefs.get("localRules") or bundle
            try:
                rules = validate(raw)
            except (ValueError,TypeError,RecursionError):
                raw,rules = bundle,validate(bundle)
            self.install(raw,rules)
            profile.setUrlRequestInterceptor(self.interceptor)
            self.ready = True
        except (OSError,ValueError,KeyError,TypeError):
            self.rules = {}
            self.apply()
        store = profile.cookieStore()
        store.setCookieFilter(self.interceptor.allow_cookie)
        store.cookieAdded.connect(self.remember_cookie)
        store.cookieRemoved.connect(self.forget_cookie)
        store.loadAllCookies()

    def install(self,raw,rules):
        self.raw = raw
        self.source = rules["source"]+"  v"+rules["version"]
        self.rules = {k:frozenset(rules[k]) for k in ("ads","trackers")}
        self.apply()

    def remember_cookie(self,cookie):
        cookie.setValue(b"")
        self.cookies[(cookie.domain(),cookie.path(),bytes(cookie.name()))] = cookie

    def forget_cookie(self,cookie):
        self.cookies.pop((cookie.domain(),cookie.path(),bytes(cookie.name())),None)

    def apply(self):
        read = self.prefs.get
        self.exceptions = frozenset(read("exceptions").split())
        self.interceptor.policy = Policy(*(self.rules.get(k,frozenset()) if read(k) else frozenset()
                                          for k in ("ads","trackers")),self.exceptions,read("cookies"))

    def change(self,values,domain=""):
        self.prefs.update(values)
        self.apply()
        self.activity.add("Settings",domain,"Changed "+", ".join(values))

    def exception(self,name,enabled):
        name = exception_host(name)
        updated = self.exceptions | {name} if enabled else self.exceptions - {name}
        self.change({"exceptions":" ".join(sorted(updated))},name)

    def persistent(self):
        return self.decisions(include_temporary=False)

    def decisions(self, include_temporary=True):
        try:
            saved = json.loads(self.prefs.get("decisions"))
        except (TypeError, ValueError):
            return {}
        if not isinstance(saved, dict):
            return {}
        saved = {key: value for key, value in saved.items()
                if len(key.split(" ")) == 2 and value in ("Allow", "Block")}

        if not include_temporary:
            return saved
        temporary = vars(self).get("temporary", {})
        now = monotonic()
        for key,(deadline,label) in tuple(temporary.items()):
            if deadline is not None and deadline <= now:
                del temporary[key]
            else:
                saved[key] = "Allow"
        return saved

    def displayed(self):
        saved = self.decisions()
        for key,(_,label) in self.temporary.items():
            saved[key] = "Allow • "+label
        return saved

    def remember(self,origin,kind,decision):
        saved = self.persistent()
        key = origin+" "+kind
        self.temporary.pop(key,None)
        if decision in ("Session","10 minutes","1 hour"):
            seconds = {"Session":None,"10 minutes":600,"1 hour":3600}[decision]
            self.temporary[key] = (monotonic()+seconds if seconds else None,decision)
            saved.pop(key,None)
        elif decision=="Ask":
            saved.pop(key,None)
        else:
            saved[key] = decision
        self.change({"decisions":json.dumps(saved)},host(QUrl(origin).host()))
