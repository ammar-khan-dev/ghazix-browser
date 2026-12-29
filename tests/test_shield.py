from time import time
import json
import pytest
from PySide6.QtCore import QSettings,QUrl
from core import ROOT
from core.shield import Activity,Policy,PRESETS,host,exception_host,cleaned,warning,local
from core.preferences import Preferences
from ui.privacy import origin


@pytest.fixture
def policy():
    data = json.loads((ROOT/"core/rules.json").read_text())
    return Policy(set(data["ads"]),set(data["trackers"]),set(),"Allow")


@pytest.mark.parametrize("name,kind",[("ad.doubleclick.net","Ad"),("google-analytics.com","Tracker"),
    ("stats.g.doubleclick.net","Tracker"),("notdoubleclick.net",None),
    ("doubleclick.net.example.org",None),("example.org",None)])
def test_rules(policy,name,kind):
    assert policy.match(name,"example.org")==kind


def test_scope(policy):
    policy.exceptions.add("example.org")
    assert not policy.match("doubleclick.net","example.org")
    assert policy.match("doubleclick.net","www.example.org")=="Ad"
    assert not Policy(set(),set(),set(),"Allow").match("doubleclick.net","example.org")
    assert not policy.match("doubleclick.net","doubleclick.net")


def test_hosts():
    assert exception_host("HTTPS://EXAMPLE.COM./")=="example.com"
    assert host("bücher.de")=="xn--bcher-kva.de"
    assert origin(QUrl("https://example.org:443/path"))=="https://example.org"
    assert origin(QUrl("https://example.org:8080/path"))=="https://example.org:8080"
    for val in ("file:///a","user@example.com","https://example.com/path","*.example.com"):
        with pytest.raises(ValueError):
            exception_host(val)
    assert local(QUrl("http://127.0.0.1:8000")) and not local(QUrl("http://localhost.example.org"))
    assert warning(QUrl("https://user@example.org"))
    assert warning(QUrl("https://xn--bcher-kva.de"))


@pytest.mark.parametrize("value",["checkout?utm_medium=x","auth?utm_source=x","?sig=123&utm_campaign=abc",
    "?utm_term=test&unknown=yes","payment?id=4&utm_term=test","?token=secret&utm_content=test"])
def test_skip(value):
    url = QUrl("https://example.com/"+value)
    assert cleaned(url)==url


def test_clean():
    assert cleaned(QUrl("https://example.com/a?id=1&utm_medium=abc&id=2#part"))==QUrl("https://example.com/a?id=1&id=2#part")


def test_statistics():
    a,b = Activity(),Activity()
    assert not a.events and not any(a.graph(60))
    a.blocked("Ad","example.org",time())
    a.blocked("Tracker","analytics.example.org",time()-90)
    a.add("Settings","","Changed")
    assert a.counts=={"Ad":1,"Tracker":1}
    assert sum(a.graph(60))==1 and sum(a.graph(600))==2
    assert not b.events and not b.counts
    a.clear()
    assert not a.events and not any(a.graph(0))


def test_presets(tmp_path):
    file = str(tmp_path/"prefs.ini")
    prefs = Preferences(QSettings(file,QSettings.IniFormat))
    assert all(prefs.get(k)==v for k,v in PRESETS["Standard"].items())
    prefs.update(PRESETS["Strict"])
    reopened = Preferences(QSettings(file,QSettings.IniFormat))
    assert reopened.get("https") and reopened.get("cookies")=="Block all"
    assert Preferences().get("cookies")=="Restrict third-party"


def test_permission_dispatch():
    from ui.privacy import PagePolicy,PERMISSIONS
    from PySide6.QtWebEngineCore import QWebEnginePermission
    from unittest.mock import Mock
    page = PagePolicy.__new__(PagePolicy)
    page.engine = Mock()
    for name in PERMISSIONS:
        if name=="Popup":
            continue
        request = Mock()
        request.permissionType.return_value = getattr(QWebEnginePermission.PermissionType,name)
        request.origin.return_value = QUrl("https://example.org")
        page.engine.decisions.return_value = {"https://example.org "+name:"Block"}
        page.permission(request)
        request.deny.assert_called_once()
        request.grant.assert_not_called()
        page.engine.decisions.return_value = {"https://example.org "+name:"Allow"}
        page.permission(request)
        request.grant.assert_called_once()


def test_https_policy(monkeypatch):
    from ui.privacy import PagePolicy
    from PySide6.QtWebEngineCore import QWebEnginePage
    from unittest.mock import Mock
    page = PagePolicy.__new__(PagePolicy)
    page.engine = Mock()
    page.tab = Mock()
    page.engine.prefs.get.side_effect = {"https":True,"clean":False}.get
    monkeypatch.setattr("ui.privacy.confirm",lambda *args:False)
    kind = QWebEnginePage.NavigationType.NavigationTypeTyped
    assert not page.navigation(QUrl("http://example.org"),kind)
    assert page.navigation(QUrl("https://example.org"),kind)
    assert page.navigation(QUrl("http://localhost:8000"),kind)
    page.tab.setUrl.assert_not_called()
    error = Mock()
    error.isMainFrame.return_value = False
    page.certificate(error)
    error.rejectCertificate.assert_called_once()
    error.acceptCertificate.assert_not_called()


@pytest.mark.parametrize("device", ["MediaAudioCapture", "MediaVideoCapture"])
def test_combined_capture_respects_device_veto(device):
    from unittest.mock import Mock
    from ui.privacy import PagePolicy
    policy = PagePolicy.__new__(PagePolicy)
    policy.engine = Mock()
    joint = "MediaAudioVideoCapture"
    policy.engine.decisions.return_value = {
        "https://example.org "+joint: "Allow",
        "https://example.org "+device: "Block",
        "https://example.org:8443 "+joint: "Allow",
    }
    assert not policy.decide(QUrl("https://example.org"), joint)
    assert policy.decide(QUrl("https://example.org:8443"), joint)


@pytest.mark.parametrize("broken", ["{", "[]", "null", '{"bad":"Allow"}'])
def test_invalid_permission_store(broken):
    from unittest.mock import Mock
    from core.shield import GhaziShield
    engine = Mock()
    engine.prefs.get.return_value = broken
    assert GhaziShield.decisions(engine) == {}

