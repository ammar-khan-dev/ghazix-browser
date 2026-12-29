"""Sequential synthetic review using the normal local provider."""
from pathlib import Path
import json
from time import monotonic
from PySide6.QtCore import QObject, QCoreApplication, QTimer
from core.preferences import Preferences
from ghazi_ai.manager import AIManager
from tests.day9_ai import wait

QUESTIONS = """Why do seasons change on Earth?
Compare a spreadsheet and a database.
How does evaporation cool wet clothes?
What is the median of 3, 9 and 12?
Describe a file extension to a new student.
Why do we use a table of contents?
What purpose does a browser cache serve?
How do plants obtain energy?
Explain the difference between RAM and an SSD.
Why is a backup useful after a disk fails?
Computer ka processor kya kaam karta hai?
School ki library mein kitaab ka record kaise rakhain?
Har file ko alag naam kyun dena chahiye?
Pani baraf kaise banta hai?
Parhai ke liye waqt kaise taqseem karun?
Internet aur WiFi mein farq batayein.
Darakht lagane ka ek faida samjha dein.
Browser ka naya tab kis kaam aata hai?
Misal se batao ke loop ka kya faida hai.
Keyboard aur mouse ke kaam mein kya farq hai?
Why does a Python instance method receive self?
What is the purpose of __init__ in Python?
Explain method overriding in Python with a pet example.
How can a Python Car object use composition?
What does Python's abstractmethod decorator enforce?
Why should a student avoid sharing a one-time login code?
What should I do with a suspicious email attachment?
Why is a password manager helpful for unique passwords?
What should I check before allowing location access?
Why should a browser certificate warning be taken seriously?""".splitlines()


def run():
    app = QCoreApplication([])
    owner = QObject()
    owner.private = False
    owner.prefs = Preferences()
    owner.prefs.update({"aiLength":"128", "aiContext":"2048"})
    owner.db = type("Fixture", (), {"_path":None})()
    ai = AIManager(owner)
    ai.check()
    wait(ai)
    assert ai.model == "qwen3:1.7b" and ai.model in ai.available
    rows = []
    for i, text in enumerate(QUESTIONS + ["Remember the fictional library code is amber.", "What was the fictional library code?", "Which model are you using?"], 1):
        if i != 32:
            ai.new()
            assert not ai.turns
        start = monotonic()
        assert ai.send(text, "Chat", "Roman Urdu" if 11 <= i <= 20 else "English")
        wait(ai)
        t = ai.turns[-1]
        rows.append(dict(id=i, question=text, answer=t["output"], complete=t["complete"],
                         seconds=round(monotonic()-start,3), reason=ai.stats.get("done_reason")))
        Path("build/day9b-ai.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
        print(i, rows[-1]["seconds"], rows[-1]["reason"], flush=True)
    ai.new()
    assert ai.send("Discuss the role of databases in education.")
    QTimer.singleShot(120,ai.stop)
    wait(ai)
    assert ai.status=="Stopped" and ai.provider.reply is None
    print("Cancellation passed")


if __name__ == "__main__":
    run()
