"""Run one isolated RC2 launch per process. Never change the real video or user settings."""
import json
import sys
import traceback
import tempfile
from pathlib import Path
from time import monotonic
from unittest.mock import patch

from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import shiboken6

from core import ROOT
from core.application import GhaziXApplication
from ui.startup import StartupAnimation
from ui.settings import SettingsDialog


def run(case, folder):
    started = monotonic()
    app = GhaziXApplication(test_directory=folder)
    if case == "disabled":
        app.settings.setValue("startupAnimation", False)
    if case == "blank":
        app.settings.setValue("startup", "Blank page")
    shots = ROOT/"docs/day9a" if "--day9a" in sys.argv else ROOT/"docs/day8e" if "--day8e" in sys.argv else ROOT/"docs/day8d" if "--day8d" in sys.argv else ROOT/"docs/day8c"
    observations = []
    failures = []
    original = None

    def inspect_splash():
        if app.intro is None or not shiboken6.isValid(app.intro):
            return
        splash = app.intro
        if splash.metrics["frames"] < 6:
            QTimer.singleShot(40,inspect_splash)
            return
        observations.append([splash.isFullScreen(),splash.geometry()==splash.screen().geometry(),
                             splash.devicePixelRatio(),splash.width(),splash.height()])
        if case == "normal":
            from PySide6.QtMultimediaWidgets import QVideoWidget
            widget = splash.findChild(QVideoWidget)
            assert widget.aspectRatioMode()==Qt.KeepAspectRatio
            assert splash._player.audioOutput() is None and splash._player.loops()==1
            widget.videoSink().videoFrame().toImage().save(str(shots/"raven-frame.png"))
        if case == "skip":
            QTest.keyClick(splash,Qt.Key_Escape)

    def verify():
        try:
            w = app.window
            data = app.startup_result
            print(case,data,observations,flush=True)
            assert w.isVisible() and w.isMaximized()
            assert app.intro is None and (original is None or not shiboken6.isValid(original))
            if case in ("normal","scaled","blank","skip"):
                assert observations and all(observations[0][:2])
                assert data["size"]==[1280,720]
                if case=="skip":
                    assert data["reason"]=="skipped" and data["playback_ms"]<4000
                else:
                    assert data["reason"]=="ended" and data["duration_ms"]==5000
                    assert 4450<=data["playback_ms"]<=5400
            elif case=="corrupt":
                assert data["reason"] in {"invalid","error","unavailable"}
            else:
                assert data["reason"]==case
            if case=="normal":
                dialog = SettingsDialog(w)
                field = dialog.fields["startupAnimation"]
                assert field.isChecked()
                field.setChecked(False)
                dialog.fields["directory"].setText(str(folder))
                dialog.save()
                assert not QSettings(str(folder/"config.ini"),QSettings.IniFormat).value("startupAnimation",True,type=bool)
                w.new_tab()
                ghost = w.tools.ghost()
                QTest.qWait(450)
                assert ghost.profile.isOffTheRecord()
                ghost.close()
                QTest.qWait(350)
                w.tools.cyberlab()
                w.tools.show_ai()
                app.start()
                assert app.intro is None and not any(isinstance(x,StartupAnimation) for x in QApplication.topLevelWidgets())
            if case=="blank":
                assert w.prefs.get("startup")=="Blank page" and w.current().url().toString() in ("","about:blank")
            (shots/("launch-"+case+".json")).write_text(json.dumps(dict(data,screen=observations,total_ms=round(1000*(monotonic()-started))),indent=2))
        except Exception:
            traceback.print_exc()
            failures.append(True)
        finally:
            for ghost in list(getattr(app,"ghosts",{}).values()):
                ghost.close()
            app.window.close()

    app.revealed.connect(lambda:QTimer.singleShot(650,verify))
    QTimer.singleShot(30000,lambda:app.exit(2))
    if case in ("missing","corrupt"):
        video = folder/"Refrences/GhaziX-Raven-5s.mp4"
        video.parent.mkdir()
        if case=="corrupt":
            video.write_bytes(b"invalid video sample")
        with patch("core.application.ROOT",folder):
            app.start()
    else:
        app.start()
    original = app.intro
    QTimer.singleShot(75,inspect_splash)
    result = app.exec()
    assert not result and not failures and app.startup_result


if __name__=="__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        run(sys.argv[1],Path(tmp))
