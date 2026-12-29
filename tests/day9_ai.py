"""Local primary model only. Synthetic prompts. Raw responses stay in build/."""
import json
from pathlib import Path
import sys
from time import monotonic

from PySide6.QtCore import QCoreApplication, QObject, QEventLoop, QTimer
from core.preferences import Preferences
from ghazi_ai.manager import AIManager

questions = [
    "What is your name?",
    "Which model are you using?",
    "Explain Python OOP in simple English.",
    "Python mein encapsulation kya hoti hai?",
    "Mujhe inheritance simple Roman Urdu mein samjhao.",
    "Explain browser cookies.",
    "What is the difference between HTTP and HTTPS?",
    "Explain phishing prevention.",
    "Our student library opens at nine. Each student may borrow three books for two weeks. Returns are accepted at the front desk.",
    "Explain the difference between a class and object.",
]


def wait(ai):
    loop = QEventLoop()
    def done():
        if not ai.busy:
            loop.quit()
    ai.changed.connect(done)
    QTimer.singleShot(245000,loop,loop.quit)
    if ai.busy:
        loop.exec()
    ai.changed.disconnect(done)
    assert not ai.busy


def bench(label):
    app=QCoreApplication([])
    parent=QObject()
    parent.private=False
    parent.prefs=Preferences()
    parent.prefs.update({"aiLength":"128","aiContext":"2048"})
    parent.db=type("Synthetic",(),{"_path":None})()
    ai=AIManager(parent)
    ai.check()
    wait(ai)
    assert ai.model=="qwen3:1.7b" and ai.model in ai.available, "Verified primary tag missing"
    print("Local primary tag verified",flush=True)
    rows=[]
    for i,text in enumerate(questions):
        if "--roman" in sys.argv and i not in (3,4):
            continue
        ai.new()
        start=monotonic()
        assert ai.send(text,"Short summary" if i==8 else "Chat","Roman Urdu" if i in (3,4) else "English")
        wait(ai)
        turn=ai.turns[-1]
        row=dict(case=i+1,elapsed=monotonic()-start,complete=turn["complete"],first=ai.stats.get("first"),
                 reason=ai.stats.get("done_reason"),tokens=ai.stats.get("eval_count"))
        print(row,flush=True)
        rows.append(row)
        (Path("docs/day9a")/(label+"-ai.json")).write_text(json.dumps(rows,indent=2))
        Path(f"build/{label}-answer-{i+1}.txt").write_text(turn["output"],encoding="utf8")
    ai.new()
    assert ai.send("Explain a classroom library design in depth.")
    assert ai.busy
    QTimer.singleShot(120,ai.stop)
    wait(ai)
    assert ai.status=="Stopped" and ai.provider.reply is None
    print("Cancellation passed")


if __name__=="__main__":
    bench(sys.argv[1])
