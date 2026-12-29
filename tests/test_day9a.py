"""No configured identities or user files."""
import json
import time
import win32crypt
from PySide6.QtCore import QObject, Signal
from core.google_auth import AccountManager
from database.database_manager import DatabaseManager
from tests.test_ai import Window, Fake
from ghazi_ai.manager import AIManager
from ghazi_ai.provider import MODELS


def test_model_answer_from_verified_selection():
    w=Window()
    fake=Fake()
    a=AIManager(w,fake)
    text="Which model are you using?"
    assert not a.send(text)
    a.available.add(MODELS[1])
    a.change(aiModel=MODELS[1])
    assert a.send(text) and MODELS[1] in a.turns[-1]["output"]
    assert a.stats["done_reason"]=="configuration" and not hasattr(fake,"payload")
    assert a.send(text,"Explain")
    assert fake.op=="chat"
    a.stop()


def test_indexed_lookup(tmp_path):
    path=tmp_path/"links.sqlite"
    db=DatabaseManager(path)
    url="https://example.invalid/"
    assert not db.has_bookmark(url)
    db.bookmark("Sample",url,icon=b"preview")
    reopened=DatabaseManager(path)
    assert reopened.has_bookmark(url)
    reopened.remove_bookmark(reopened.bookmarks(url)[0][0])
    assert not db.has_bookmark(url)


def test_expired_fixture(tmp_path):
    class Owner(QObject):
        aboutToQuit=Signal()
    owner=Owner()
    cfg=tmp_path/"sample.json"
    client="test.apps.googleusercontent.com"
    cfg.write_text(json.dumps({"installed":{"client_id":client,"client_secret":"synthetic"}}))
    session=tmp_path/"google.session"
    data=dict(client=client,exp=time.time()-30,access="fixture")
    session.write_bytes(win32crypt.CryptProtectData(json.dumps(data).encode(),None,None,None,None,1))
    account=AccountManager(owner,tmp_path,cfg)
    assert not session.exists() and account.identity is None and "expired" in account.message



def test_roman_chat_has_no_invented_history():
    from ghazi_ai.tasks import messages
    rows = messages("Chat", "Roman Urdu", "Inheritance kya hai?", [], 1024)
    assert [row["role"] for row in rows] == ["system", "user"]
    assert "Inheritance kya hai?" in rows[-1]["content"]
