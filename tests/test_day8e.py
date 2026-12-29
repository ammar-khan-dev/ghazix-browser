"""Integrity and preferences for the approved homepage."""
from hashlib import sha256
from PySide6.QtCore import QSettings
from core import ROOT
from core.preferences import Preferences


def test_approved_canvas():
    supplied = (ROOT/"Refrences/GhaziX-Falcon.js").read_bytes()
    assert sha256(supplied).hexdigest()=="4d0ee15eda099f0a757842e4c0b27438113b507a05a65c234717bb49ed59533c"
    assert supplied==(ROOT/"homepage/animation.js").read_bytes()
    page=(ROOT/"homepage/index.html").read_text()
    assert page.count('src="animation.js"')==1 and '<canvas' in page
    assert not any(token in page for token in ('id="tools"', 'data-at=', '<video', 'id="hold"'))


def test_bird_preferences(tmp_path):
    def profile(name):
        return Preferences(QSettings(str(tmp_path/name), QSettings.IniFormat))
    first=profile("one.ini")
    assert first.get("birds")
    first.update({"birds":False})
    assert not profile("one.ini").get("birds")
    assert first.get("falcon") and first.get("particles") and first.get("effects")
    assert profile("two.ini").get("birds")
    private=Preferences()
    private.update({"birds":False})
    assert Preferences().get("birds")
