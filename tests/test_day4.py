from hashlib import sha256,sha512
from threading import Event
from unittest.mock import Mock
import pytest
from nacl.exceptions import CryptoError
from PIL import Image
import zxingcpp
from core.inspection import digest,compare,decode_qr,inspect_name
from core.vault import Entry,Vault,generate,health,strength


@pytest.fixture
def opened(tmp_path):
    master = generate(28,[True]*4)
    vault = Vault(tmp_path/"test.gxv")
    vault.setup(master)
    return vault,master


def test_roundtrip(opened):
    v,key = opened
    entries = (Entry.edited(title="Synthetic login",password=generate(24,[True]*4),
                          category="Test group",username="invented-user"),
               Entry.edited(note=True,title="Note title",notes="Synthetic content",favorite=True))
    v.save(entries)
    data = v.path.read_bytes()
    for value in (key, entries[0].password, "Test group","invented-user","Note title","Synthetic content"):
        assert value.encode() not in data
    v.lock()
    assert not v.entries and v.box is None
    with pytest.raises(PermissionError):
        v.save([])
    with pytest.raises(CryptoError):
        v.unlock(key+"!")
    v.unlock(key)
    assert v.entries==entries
    v.save(entries)
    assert v.path.read_bytes()!=data
    v.path.write_bytes(data[:-1]+bytes([data[-1]^1]))
    with pytest.raises(CryptoError):
        v.unlock(key)
    assert v.box is None


def test_migration(opened,monkeypatch,tmp_path):
    v,key = opened
    new = generate(30,[True]*4)
    v.save([Entry.edited(note=True,title="Synthetic")])
    original = v.path.read_bytes()
    backup = tmp_path/"backup.gxv"
    v.backup(backup)
    with pytest.raises(FileExistsError):
        v.backup(backup)
    with monkeypatch.context() as m:
        m.setattr("core.vault.os.replace",Mock(side_effect=OSError))
        with pytest.raises(OSError):
            v.setup(new,key)
        with pytest.raises(OSError):
            v.restore([])
    assert v.path.read_bytes()==original
    v.setup(new,key)
    with pytest.raises(CryptoError):
        v.unlock(key)
    v.unlock(new)
    assert len(v.entries)==1
    v.save([])
    v.restore(v.preview(backup,key))
    v.unlock(new)
    assert v.entries[0].title=="Synthetic"
    backup.write_bytes(original[:-5])
    with pytest.raises(CryptoError):
        v.preview(backup,key)
    assert len(v.entries)==1


def test_generator():
    flags = [True]*4
    s = generate(48,flags)
    assert len(s)==48 and not set(s)&set("0O1Il")
    assert all(any(fn(c) for c in s) for fn in (str.islower,str.isupper,str.isdigit))
    assert not s.isalnum()
    assert generate(12,[False,False,True,False]).isdigit()
    with pytest.raises(ValueError):
        generate(20,[])


def test_health():
    poor = str(1234)*2
    assert strength(poor)<3
    assert health([Entry("a",password=poor),Entry("b",password=poor),Entry("c",note=True)])==[
        ("a",True,True),("b",True,True)]


@pytest.mark.parametrize("algorithm", [sha256,sha512])
def test_hash(tmp_path,algorithm):
    p = tmp_path/"test.bin"
    data = bytes(2000000)
    p.write_bytes(data)
    stop = Event()
    samples = []
    value = digest(p,algorithm().name,stop,samples.append)
    assert compare(value,algorithm(data).hexdigest().upper())
    assert not compare(value,"0"*64) and samples[-1]==100
    stop.set()
    assert digest(p,algorithm().name,stop,samples.append) is None


def test_qr(tmp_path):
    path = tmp_path/"code.png"
    value = "https://example.invalid/preview"
    code = zxingcpp.create_barcode(value,zxingcpp.BarcodeFormat.QRCode)
    buf = memoryview(zxingcpp.write_barcode_to_image(code,scale=5))
    Image.frombytes("L",tuple(reversed(buf.shape)),buf.tobytes()).save(path)
    assert decode_qr(path)==value


def test_download():
    result = inspect_name("notes.pdf.EXE")
    assert "Multiple" in result and "Warning" in result and "Not scanned" in result
    assert "Not scanned" in inspect_name("notes.txt")



@pytest.mark.parametrize("duration,seconds",[("Session",None),("10 minutes",600),("1 hour",3600)])
def test_expiry(duration,seconds,monkeypatch):
    from core.preferences import Preferences
    from core.shield import GhaziShield
    engine = GhaziShield.__new__(GhaziShield)
    engine.prefs = Preferences()
    engine.temporary = {}
    engine.change = lambda values,domain:engine.prefs.update(values)
    monkeypatch.setattr("core.shield.monotonic",lambda:15)
    origin = "https://example.invalid"
    engine.remember(origin,"Geolocation","Allow")
    engine.remember(origin,"Geolocation",duration)
    assert engine.persistent()=={}
    assert engine.decisions()=={origin+" Geolocation":"Allow"}
    monkeypatch.setattr("core.shield.monotonic",lambda:15+(seconds or 10000))
    assert bool(engine.decisions())==(seconds is None)
    engine.remember(origin,"Geolocation","Ask")
    assert not engine.decisions()


@pytest.mark.parametrize("bad",["*", "example.org/","single","foo..org","*.example.org","123.456"])
def test_invalid_lists(bad):
    import json
    from core import ROOT
    from core.rule_update import apply_update
    data = json.loads((ROOT/"core/rules.json").read_text())
    data["ads"].append(bad)
    engine = Mock()
    with pytest.raises(ValueError):
        apply_update(engine,json.dumps(data))
    engine.install.assert_not_called()
    engine.prefs.update.assert_not_called()


def test_import_recovery():
    from core import ROOT
    from core.rule_update import apply_update
    from core.preferences import Preferences
    from core.shield import GhaziShield
    engine = GhaziShield.__new__(GhaziShield)
    engine.activity = Mock()
    engine.interceptor = Mock()
    engine.prefs = Preferences()
    engine.ready = True
    engine.raw = (ROOT/"core/rules.json").read_text()
    update = engine.raw.replace("doubleclick.net","demo.invalid")
    apply_update(engine,update)
    assert "demo.invalid" in engine.rules["ads"]
    apply_update(engine,engine.prefs.get("previousRules"))
    assert "doubleclick.net" in engine.rules["ads"]
