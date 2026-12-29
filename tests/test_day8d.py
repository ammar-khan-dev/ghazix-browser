"""Disposable local profiles and simulated OpenID Connect only."""
import json
import time
import sqlite3
from http.client import HTTPConnection
from queue import SimpleQueue
from threading import Event, Thread
from urllib.parse import urlsplit, parse_qs

import pytest
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from PySide6.QtCore import QObject, Signal
from core import google_auth as auth
from core.profiles import ProfileRepository, ACCENTS
from ghazi_ai.formatting import markdown


def test_existing_catalog(tmp_path):
    old = tmp_path/"links.sqlite"
    old.write_bytes(b"legacy sentinel")
    repo = ProfileRepository(tmp_path)
    assert repo.directory("default")==tmp_path
    key = repo.save("Second")
    repo.save("Renamed","★",ACCENTS[1],key)
    repo.select(key)
    repo.select(key,True)
    assert ProfileRepository(tmp_path).startup()==(key,key)
    assert repo.directory(key)==tmp_path/"people"/key
    for target,opened,confirmed in [("default",{},True),(key,{key},True),(key,{},False)]:
        with pytest.raises(ValueError):
            repo.remove(target,opened,confirmed)
    with pytest.raises(RuntimeError):
        with repo.write() as db:
            db.execute("DELETE FROM people")
            raise RuntimeError
    assert repo.all()[key].name=="Renamed"
    repo.remove(key,{},True)
    assert repo.startup()==("default","")
    with pytest.raises(ValueError):
        repo.directory(key)
    with sqlite3.connect(tmp_path/"profiles.previous.sqlite") as db:
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert db.execute("SELECT removed FROM people WHERE id=?",(key,)).fetchone()==(0,)
    assert old.read_bytes()==b"legacy sentinel"


def test_local_session(tmp_path):
    class Owner(QObject):
        aboutToQuit = Signal()
    owner = Owner()
    acct = auth.AccountManager(owner,tmp_path,tmp_path/"missing")
    acct.start()
    assert "setup" in acct.message and not acct.identity
    acct.cancelled = flag = Event()
    acct.cancel()
    assert flag.is_set()
    acct.identity = {"access":"synthetic-fixture","exp":time.time()+100}
    acct.remember(True)
    assert b"synthetic-fixture" not in acct.file.read_bytes()
    acct.sign_out()
    assert not acct.identity and not acct.file.exists()
    acct.activate({"exp":0})
    assert "expired" in acct.message


def test_loopback_denial(tmp_path):
    cfg = tmp_path/"fixture.json"
    cfg.write_text(json.dumps({"installed":{"client_id":"fixture.apps.googleusercontent.com","client_secret":"test"}}))
    events = SimpleQueue()
    results = []
    stop = Event()
    worker = Thread(target=lambda:results.append(auth.GoogleAuthProvider(cfg).login(stop,events)),daemon=True)
    worker.start()
    try:
        args = parse_qs(urlsplit(events.get(timeout=5)[1]).query)
        assert args["scope"]==["openid email profile"] and args["code_challenge_method"]==["S256"]
        url = urlsplit(args["redirect_uri"][0])
        assert url.hostname=="127.0.0.1"
        for state,status in [("invalid",400),(args["state"][0],200)]:
            conn = HTTPConnection(url.hostname,url.port,timeout=5)
            conn.request("GET",url.path+"?error=access_denied&state="+state)
            assert conn.getresponse().status==status
            conn.close()
    finally:
        stop.set()
        worker.join(5)
    assert results==[None]


def test_synthetic_identity(monkeypatch):
    private = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(),as_dict=True)
    monkeypatch.setattr(auth,"request",lambda *_:json.dumps({"keys":[dict(public,kid="test")]}))
    now = int(time.time())
    base = dict(iss="accounts.google.com",aud="fixture",iat=now,exp=now+300,
                nonce="nonce",sub="sample",email="sample@example.invalid",email_verified=True)
    def validate(**changes):
        token = jwt.encode(dict(base,**changes),private,algorithm="RS256",headers={"kid":"test"})
        return auth.validate_id(token,"fixture","nonce")
    assert validate()==base
    for changes in [dict(iss="invalid"),dict(exp=now-10),dict(aud="wrong"),dict(nonce="wrong"),dict(email_verified=False)]:
        with pytest.raises((ValueError,jwt.InvalidTokenError)):
            validate(**changes)


def test_inert_text():
    out = markdown("**note** <img src=x> ```html\n<script>x</script>```")
    assert "<b>note</b>" in out and "<img" not in out and "<script" not in out


def test_notes_independent_of_history(tmp_path):
    from ghazi_ai.history import History
    store = History(tmp_path/"data.sqlite")
    store.save(None,"demo",[])
    key = store.save_note("sample private note")
    store.clear()
    assert list(store.notes())==[(key,"sample private note")]
    assert b"sample private note" not in store.path.read_bytes()
    store.remove_note(key)
    assert not list(store.notes())


def test_cancel_before_browser_launch(tmp_path,monkeypatch):
    class Owner(QObject):
        aboutToQuit = Signal()
    owner = Owner()
    acct = auth.AccountManager(owner,tmp_path,tmp_path/"missing")
    acct.cancelled = Event()
    acct.events = SimpleQueue()
    acct.events.put(("open","https://example.invalid"))
    monkeypatch.setattr(auth.QDesktopServices,"openUrl",lambda _:pytest.fail("cancelled"))
    acct.cancel()
    acct.receive()
    assert acct.events is None and not acct.identity
