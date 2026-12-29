"""Window-local performance policy. Freezing never discards a renderer."""
from abc import ABC, abstractmethod
from collections import deque
from time import monotonic
import psutil
from PySide6.QtCore import QObject, QTimer
from PySide6.QtWebEngineCore import QWebEnginePage
from core.browser_engine import START

State = QWebEnginePage.LifecycleState


class BasePerformanceMode(ABC):
    quiet = False

    @abstractmethod
    def interval(self):
        """Dashboard refresh interval in milliseconds."""


class BalancedMode(BasePerformanceMode):
    def interval(self):
        return 2000


class GamingMode(BasePerformanceMode):
    quiet = True

    def interval(self):
        return 8000


class BatterySaverMode(BasePerformanceMode):
    quiet = True

    def interval(self):
        return 12000


MODES = {"Balanced":BalancedMode, "Gaming":GamingMode, "Battery":BatterySaverMode}


def battery():
    try:
        return psutil.sensors_battery()
    except (psutil.Error, OSError, AttributeError):
        return None


def choose_mode(name, threshold, power):
    if (name=="Balanced" and threshold and power is not None
            and power.power_plugged is False and power.percent<=threshold):
        return "Battery"
    return name if name in MODES else "Balanced"


def active_jobs(window):
    return sum(not job[0].isFinished() for job in window.tools.downloads.jobs.values())


class PerformanceMonitor:
    def __init__(self):
        self._previous = {}
        self._last = None
        self._runtime = None
        self._sample_time = -100
        self.history = deque(maxlen=60)
        self.started = monotonic()

    def processes(self):
        root = psutil.Process()
        try:
            children = root.children(recursive=True)
        except psutil.Error:
            children = []
        now = monotonic()
        current = {}
        rows = []
        for proc in [root,*children]:
            try:
                key = proc.pid,proc.create_time()
                cpu = proc.cpu_times()
                current[key] = cpu.user+cpu.system
                percent = None
                if key in self._previous and now>self._last:
                    percent = 100*(current[key]-self._previous[key])/(now-self._last)
                rows.append((proc.pid,proc.name(),proc.status(),proc.memory_info().rss/1048576,percent))
            except (psutil.Error,OSError):
                continue
        self._previous = current
        self._last = now
        return rows

    def sample(self):
        rows = self.processes()
        vm = psutil.virtual_memory()
        cpu = psutil.cpu_percent() if self.history else None
        if not self.history:
            psutil.cpu_percent()
        ram = sum(r[3] for r in rows)
        self.history.append((cpu,ram,vm.percent))
        return rows,cpu,ram,vm

    def ollama(self):
        if monotonic()-self._sample_time<8:
            return self._runtime
        self._sample_time = monotonic()
        found = {}
        for p in psutil.process_iter(["name"]):
            if "ollama" in (p.info["name"] or "").lower():
                try:
                    for child in [p,*p.children(recursive=True)]:
                        found[child.pid] = child.memory_info().rss
                except psutil.Error:
                    continue
        self._runtime = sum(found.values())/1048576 if found else None
        return self._runtime


class TabLifecycleManager:
    def __init__(self,window):
        self.w = window

    def frozen(self,tab):
        return tab.page().lifecycleState()==State.Frozen

    def wake(self,tab):
        tab.used = monotonic()
        if self.frozen(tab):
            tab.page().setLifecycleState(State.Active)
            self.w.describe(tab)

    def eligible(self,tab,manual=False):
        w = self.w
        if tab not in w.views() or tab is w.current() or tab.isVisible():
            return False
        page = tab.page()
        if (not tab.loaded or tab.failed or tab.progress<100 or page.isLoading()
                or page.recentlyAudible() or active_jobs(w) or w.media
                or getattr(tab,"pinned",False) or page.lifecycleState()!=State.Active
                or page.recommendedState()==State.Active):
            return False
        if tab.url().host() in w.prefs.get("awakeHosts").splitlines():
            return False
        # Application-owned start pages only for unattended freezing.
        return tab.url()==START or (manual and tab.url().scheme() in ("http","https"))

    def freeze(self,tab,manual=False):
        if not self.eligible(tab,manual):
            return False
        before = tab.url()
        def apply(safe):
            import shiboken6
            if shiboken6.isValid(self.w) and shiboken6.isValid(tab) and safe and self.eligible(tab,manual) and tab.url()==before:
                tab.page().setLifecycleState(State.Frozen)
                self.w.describe(tab)
        if before==START:
            tab.page().runJavaScript("!document.querySelector('input:not(:placeholder-shown),textarea,[contenteditable]')",1,apply)
        else:
            tab.page().runJavaScript("""!document.querySelector(
              'input,textarea,select,form,[contenteditable],audio,video,iframe,canvas,object,embed')
              && !document.pictureInPictureElement""",1,apply)
        return True

    def sleep_all(self,age=0):
        now = monotonic()
        return sum(self.freeze(t) for t in self.w.views()
                   if now-getattr(t,"used",now)>=age)


class MemoryManager(QObject):
    def __init__(self,window):
        super().__init__(window)
        self.w = window
        self.tabs = TabLifecycleManager(window)
        self.monitor = PerformanceMonitor()
        self.mode = BalancedMode()
        self.name = "Balanced"
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        QTimer.singleShot(0,self,self.check)

    def select(self,name):
        self.w.prefs.update({"mode":name})
        self.check()

    def check(self):
        get = self.w.prefs.get
        name = choose_mode(get("mode"),get("batteryAt"),battery() if get("batteryAt") else None)
        periodic = get("autoSleep") or get("batteryAt") or name!="Balanced"
        if periodic and not self.timer.isActive():
            self.timer.start(30000)
        elif not periodic:
            self.timer.stop()
        changed = self.name!=name
        self.name = name
        if changed:
            self.mode = MODES[name]()
            self.w.panel.dashboard.radar.motion()
            from ui.sidebar import IconButton
            for item in self.w.findChildren(IconButton):
                item.motion.setDuration(0 if self.mode.quiet or get("reduced") or
                    not get("animations") or not get("effects") else 125)
        if get("autoSleep") or self.mode.quiet:
            pressure = psutil.virtual_memory().available<1024**3
            excess = sum(not self.tabs.frozen(t) for t in self.w.views())>get("backgroundLimit")+1
            self.tabs.sleep_all(0 if (pressure or excess or self.mode.quiet) else get("idleMinutes")*60)

    def warnings(self,cpu,ram,vm):
        get = self.w.prefs.get
        result = []
        if ram>get("ramBudget"):
            result.append("Browser above RAM budget")
        if cpu is not None and cpu>get("cpuBudget"):
            result.append("System above CPU budget")
        if vm.available<1024**3:
            result.append("Low available RAM • unload idle AI")
        if sum(not self.tabs.frozen(t) for t in self.w.views())>get("backgroundLimit")+1:
            result.append("Background budget exceeded")
        return result

