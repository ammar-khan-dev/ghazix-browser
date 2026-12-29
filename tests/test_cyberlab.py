"""Pure classroom contracts plus a complete answer-bank check."""
import ast
from collections import Counter
from pathlib import Path
import shutil
import socket

import pytest
from cyberlab.model import Curriculum, HERE, Progress, Question, Round, evidence


@pytest.fixture(scope="module")
def course():
    return Curriculum()


def test_lesson_localization(course):
    assert len(course.lessons)==10
    assert [len(rows) for _,rows in course.lessons]==[8,8,6,5,7,5,0,6,0,0]
    for title,steps in course.lessons:
        assert len(title)==2
        assert all(en!=ur for _,en,ur in steps)
    assert all(r[2]!=r[3] and r[4]!=r[5] for r in course.events)


def test_all_answer_keys(course):
    assert len(course.quiz)==104
    assert set(Counter(q.title for q in course.quiz).values())=={13}
    assert len({q.prompt[0] for q in course.quiz})==104
    for q in course.quiz:
        definition,local,en,ur = course.terms[q.answer]
        assert q.reason==(definition,local)
        assert en in q.prompt[0] and ur in q.prompt[1]
        assert len(q.choices)==4
        assert [c for c in q.choices if q.correct(c)]==[q.answer]
        assert all(c in course.terms for c in q.choices)
        assert q.key=="Q:"+q.answer and q.xp==5


def test_challenge_key(course):
    expected = ["p0rtal.example","404 Not Found","Microphone","Anomaly","Pay in 10 seconds",
        "8F29C4","Color only","Root → TLD → Authority","Content-Security-Policy","HttpOnly",
        "Key + password","Bytes differ","no-store","Chain of custody","Call the known office number"]
    assert [q.answer for q in course.challenges]==expected
    assert Counter(q.xp for q in course.challenges)=={10:5,15:5,20:5}
    assert len(course.scenarios)==15
    for q in course.challenges+course.scenarios:
        assert q.prompt[0]!=q.prompt[1]
        assert q.reason[0]!=q.reason[1]
        assert sum(q.correct(v) for v in q.choices)==1


def test_search(course):
    assert course.search("htTPonLy")==["HttpOnly"]
    assert "Salt" in course.search("izafi value")
    assert course.search("zzzznothing")==[]
    for term,pair in course.related.items():
        assert term not in pair and all(x in course.terms for x in pair)


@pytest.mark.parametrize("filename",["terms.txt","events.txt","challenges.txt","lessons.txt","samples.txt"])
def test_reject_bad_fixture(tmp_path,filename):
    for f in HERE.glob("*.txt"):
        shutil.copyfile(f,tmp_path/f.name)
    (tmp_path/filename).write_text("broken",encoding="utf-8")
    with pytest.raises(ValueError):
        Curriculum(tmp_path)


@pytest.mark.parametrize("choices",[("wrong","bad"),("yes","yes")])
def test_question_validation(choices):
    with pytest.raises(ValueError):
        Question("x","x",("a","b"),choices,"yes",("a","b"),(),1)


def test_game(course):
    game = Round(course.quiz)
    with pytest.raises(ValueError):
        game.submit("unlisted")
    assert not game.answers
    assert not game.submit(None)
    for i in range(9):
        assert game.submit(game.current.answer)
    assert sum(game.answers)==9 and game.missed()==game.items[:1]
    assert Round(game.missed()).items==game.items[:1]


def test_xp_and_persistence(course,tmp_path):
    file = tmp_path/"learning.sqlite"
    store = Progress(file)
    assert not store.tasks() and not store.history()
    for q in course.challenges:
        assert store.award(q.key,q.xp)
        assert not store.award(q.key,q.xp)
    store.tick(45)
    store.db.close()
    store = Progress(file)
    assert sum(store.tasks().values())==225
    assert store.seconds()==45
    store.db.close()


def test_badges_and_reset(course,tmp_path):
    store = Progress(tmp_path/"learning.sqlite")
    game = Round(course.quiz)
    with pytest.raises(ValueError):
        store.finish(game)
    for q in game.items:
        game.submit(q.answer)
    store.finish(game)
    store.finish(game)
    assert sum(store.tasks().values())==50
    assert len(store.history())==2
    for i in range(10):
        store.award(f"L:{i}",20)
    for q in course.challenges:
        store.award(q.key,q.xp)
    assert all(v==n for _,v,n in store.badges())
    store.tick(45)
    store.reset()
    assert not store.tasks() and not store.history() and not store.seconds()
    assert not any(v for _,v,_ in store.badges())
    store.db.close()


def test_evidence():
    for i in (0,1):
        a,b = evidence(i)
        assert (a[2]==b[2])==(i==0)


def test_offline_boundary(monkeypatch):
    def refuse(*args,**kwargs):
        raise AssertionError("A network connection was attempted")
    monkeypatch.setattr(socket,"socket",refuse)
    assert len(Curriculum().terms)==104
    for file in HERE.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node,ast.ImportFrom):
                assert node.module not in ("core.vault","core.shield","database.database_manager",
                                           "PySide6.QtWebEngineCore","subprocess","socket")

