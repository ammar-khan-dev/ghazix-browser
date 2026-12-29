from types import SimpleNamespace as NS
from unittest.mock import Mock
import json
import pytest
from PySide6.QtCore import QUrl,QSettings
from core.browser_engine import START
from core.performance import MODES,State,TabLifecycleManager,choose_mode,PerformanceMonitor
from core.sessions import approved,origin,SessionManager
from ghazi_ai.tasks import validate_quiz,redact


@pytest.mark.parametrize("path",["file:///abc","about:blank","https://user@example.org/",
    "https://example.org/?a=123","https://example.org/#token","https://example.org/sign-in",
    "https://example.org/auth","https://example.org/verify","https://example.org/invite",
    "https://example.org/reset","https://example.org/%70assword","https://example.org/session"])
def test_excluded(path):
    assert not approved(QUrl(path)) and not origin(QUrl(path))


def test_snapshot(tmp_path):
    tab = NS(url=lambda:QUrl("https://example.org/article"),space="Study",group="Lab",color="#aaa")
    tabs = NS(count=lambda:1,tabData=lambda i:tab)
    store = QSettings(str(tmp_path/"local.ini"),QSettings.IniFormat)
    window = NS(tabs=tabs,private=False,prefs=NS(store=store))
    manager = SessionManager(window)
    assert not manager.saved and manager.save("one")
    assert SessionManager(window).saved=={"one":[["https://example.org/","Study","Lab","#aaa"]]}
    assert "article" not in (tmp_path/"local.ini").read_text()
    window.private = True
    private = SessionManager(window)
    assert not private.saved and not private.save("two")
    assert SessionManager(NS(tabs=tabs,private=False,prefs=NS(store=store))).saved==manager.saved


def test_modes():
    assert choose_mode("Balanced",40,None)=="Balanced"
    power = NS(power_plugged=False,percent=19)
    assert choose_mode("Balanced",20,power)=="Battery"
    assert choose_mode("Gaming",20,power)=="Gaming"
    power.power_plugged = True
    assert choose_mode("Balanced",20,power)=="Balanced"
    assert MODES["Gaming"]().interval()>MODES["Balanced"]().interval()


@pytest.mark.parametrize("block",["visible","current","media","audible","download","pin","loading","recommended","unknown","failed","external"])
def test_protection(block):
    page = NS(lifecycleState=lambda:State.Active,isLoading=lambda:block=="loading",
        recentlyAudible=lambda:block=="audible",recommendedState=lambda:State.Active if block=="recommended" else State.Frozen)
    tab = NS(pinned=block=="pin",isVisible=lambda:block=="visible",loaded=block!="unknown",failed=block=="failed",
        page=lambda:page,progress=100,url=lambda:QUrl("https://example.org/") if block=="external" else START)
    jobs = {1:(NS(isFinished=lambda:False),)} if block=="download" else {}
    window = NS(views=lambda:[tab],media=block=="media",current=lambda:tab if block=="current" else None,
        prefs=NS(get=lambda k:""),tools=NS(downloads=NS(jobs=jobs)))
    assert not TabLifecycleManager(window).eligible(tab)


def test_samples():
    monitor = PerformanceMonitor()
    rows,cpu,ram,vm = monitor.sample()
    assert rows and cpu is None and ram>0 and vm.total>0
    assert monitor.sample()[1] is not None


def test_quiz_rejects_reformatted_duplicates():
    item = dict(question="What is a class?",answer=0,options=list("abcd"),explanation="Reason")
    with pytest.raises(ValueError):
        validate_quiz(json.dumps({"items":[item,item|{"question":"WHAT  is a class!"}]}),2)


def test_document_redaction():
    assert redact("hello\nx@example.org\nPIN=1234")=="hello\n[redacted]\n[redacted]"

