import sqlite3
from unittest.mock import Mock
from time import time
import pytest
from PySide6.QtCore import QUrl
from core.link_backup import export,restore
from database.database_manager import DatabaseManager
from ui.privacy import PagePolicy
from core.shield import Activity


def test_links(tmp_path):
    a,b = [DatabaseManager(tmp_path/name) for name in ("a.sqlite","b.sqlite")]
    a.folder("Campus")
    a.bookmark("Synthetic","https://example.org/article",a.folders()[0][0])
    a.save("Class","https://example.org/")
    a.visit("https://example.org/visit","History")
    path = tmp_path/"example.gxl"
    assert export(a,path)==2
    assert b"Synthetic" not in path.read_bytes()
    with pytest.raises(FileExistsError):
        export(a,path)
    assert restore(b,path,lambda n:False) is None and not b.bookmarks()
    b.save("Class","https://example.org/existing")
    assert restore(b,path,lambda n:n==2)==1
    assert b.folders()[0][1]=="Campus" and not b.visits()
    assert b.shortcuts()[0][1].endswith("/existing")
    assert restore(b,path,lambda _:True)==0
    path.write_bytes(path.read_bytes()[:-8])
    with pytest.raises(ValueError):
        restore(b,path,lambda _:True)
    assert len(b.bookmarks())==1
    with pytest.raises(PermissionError):
        export(DatabaseManager(None),path)


def test_rollback(tmp_path):
    a,b = [DatabaseManager(tmp_path/name) for name in ("a.sqlite","b.sqlite")]
    a.bookmark("Topic","https://example.org/")
    a.save("Topic","https://example.org/")
    path = tmp_path/"links"
    export(a,path)
    b._execute("CREATE TRIGGER prevent BEFORE INSERT ON shortcuts BEGIN SELECT RAISE(ABORT,'fixture'); END")
    with pytest.raises(sqlite3.Error):
        restore(b,path,lambda _:True)
    assert not b.bookmarks()


@pytest.mark.parametrize("kind",["MediaAudioCapture","MediaVideoCapture","MediaAudioVideoCapture","DesktopVideoCapture","DesktopAudioVideoCapture"])
def test_hardware_guard(kind):
    policy = PagePolicy.__new__(PagePolicy)
    policy.engine = Mock()
    policy.tab = None
    request = Mock()
    request.permissionType.return_value.name = kind
    request.origin.return_value = QUrl("https://example.org/")
    policy.route(request)
    request.deny.assert_called_once()
    request.grant.assert_not_called()
    policy.engine.decisions.assert_not_called()


def test_bounded_graph():
    activity = Activity()
    now = int(time())
    activity.started = now-5000
    for i in range(5000):
        activity.blocked("Ad","fixture.invalid",now-4999+i)
    assert len(activity.buckets)<=1200 and len(activity.events)==500
    assert sum(activity.graph(0))==5000 and sum(activity.graph(60))<=60
    activity.clear()
    assert not activity.archive



def test_generation_budget():
    from ghazi_ai.manager import AIManager
    from tests.test_ai import Fake,Window
    window = Window()
    provider = Fake()
    ai = AIManager(window,provider)
    ai.available.add(ai.model)
    ai.change(aiConcurrency="0")
    assert not ai.send("Example") and not ai.busy
    ai.change(aiConcurrency="1",aiThreads="2",aiIdle="0s")
    assert ai.send("Example") and not ai.send("Second")
    assert provider.payload["options"]["num_thread"]==2 and provider.payload["keep_alive"]=="0s"
    ai.stop()


def test_lone_tracker_retained_in_bounded_archive():
    activity = Activity()
    now = int(time())
    activity.started = now-6000*3600
    activity.blocked("Tracker","fixture.invalid",activity.started)
    for i in range(1300):
        activity.blocked("Ad","fixture.invalid",now-3600*(1300-i))
    assert len(activity.archive)<=96
    assert sum(activity.graph(0,kind="Tracker"))==1
    assert sum(activity.graph(0))==1301
