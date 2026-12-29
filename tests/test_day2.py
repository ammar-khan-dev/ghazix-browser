import sqlite3
from time import time
from types import SimpleNamespace
from urllib.parse import parse_qs,urlsplit

import pytest
from PySide6.QtCore import QSettings,QUrl
from core.address import ENGINES,destination
from core.preferences import Preferences,Session
from database.database_manager import DatabaseManager
from ui.downloads import available,transfer_state


def test_migration_and_folders(tmp_path):
    path = tmp_path/"links.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE shortcuts(name TEXT PRIMARY KEY,url TEXT)")
        db.execute("INSERT INTO shortcuts VALUES('Test','https://example.org')")
    data = DatabaseManager(path)
    data.folder("Uni")
    key = data.folders()[0][0]
    data.bookmark("Site","https://example.org",key)
    with pytest.raises(sqlite3.IntegrityError):
        data.bookmark("Other","https://example.org")
    data.folder("Work",key)
    data = DatabaseManager(path)
    assert data.shortcuts()==[("Test","https://example.org")]
    assert data.folders()==[(key,"Work")]
    record = data.bookmarks()[0]
    assert record[3]==key
    data.delete_folder(key)
    assert data.bookmarks()[0][3] is None
    data.bookmark("Changed","https://example.com",key=record[0])
    assert data.bookmarks()[0][1:3]==("Changed","https://example.com")
    data.remove_bookmark(record[0])
    assert not data.bookmarks()


def test_history():
    db,prefs = DatabaseManager(None),Preferences()
    session = Session(db,prefs)
    url = QUrl("https://example.org/path?token=secret#part")
    session.record(url,"title")
    assert not db.visits()
    prefs.update({"history":True})
    for address in ["file:///home","https://example.org/login","https://name:pass@example.org/"]:
        session.record(QUrl(address),"secret")
    session.record(url,"secret")
    assert len(db.visits())==1
    assert db.visits()[0][1:3]==("example.org","https://example.org/path")
    db.visit("https://example.org/path","old",time()-4000)
    assert db.visits()[0][-1]==2
    db.clear(3600)
    assert len(db.visits())==1
    db.remove_visit(db.visits()[0][0])
    assert not db.visits()


def test_session():
    db,prefs = DatabaseManager(None),Preferences()
    prefs.update({"history":True})
    private = Session(db,prefs,True)
    normal = Session(db,prefs)
    url = QUrl("https://example.org/a")
    private.record(url,"test")
    private.remember(url)
    assert not db.visits() and not private.closed
    normal.remember(url)
    assert normal.closed.popleft()==url.toString()


@pytest.mark.parametrize("name",ENGINES)
def test_settings(tmp_path,name):
    path = str(tmp_path/"prefs.ini")
    prefs = Preferences(QSettings(path,QSettings.IniFormat))
    prefs.update({"engine":name,"history":True,"font":20})
    loaded = Preferences(QSettings(path,QSettings.IniFormat))
    assert loaded.get("font")==20 and loaded.get("history")
    url = destination("A & B",engine=loaded.get("engine")).toString()
    assert url.startswith(ENGINES[name])
    assert parse_qs(urlsplit(url).query)=={"q":["A & B"]}


def test_downloads(tmp_path):
    file = tmp_path/"test.txt"
    file.touch()
    assert available(file,[tmp_path/"test (1).txt"]).name=="test (2).txt"
    req = SimpleNamespace(state=lambda: SimpleNamespace(name="DownloadInProgress"),isPaused=lambda:True)
    assert transfer_state(req)=="Paused"
    req.state = lambda: SimpleNamespace(name="DownloadInterrupted")
    assert transfer_state(req)=="Interrupted"
