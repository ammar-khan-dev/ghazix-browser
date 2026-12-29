"""Launch the real entry point and verify the persistent profile without navigating."""
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import QLockFile
from PySide6.QtCore import QTimer
from core import ROOT
from core.application import GhaziXApplication

original = GhaziXApplication.__init__
checks = []


def instrument(app):
    original(app,test_directory=Path(temp.name))
    checks.append(not QLockFile(str(Path(temp.name)/'browser.lock')).tryLock(0))
    def complete():
        checks.extend([app.applicationVersion()=="1.0.0",app.window.isMaximized(),
                       not app.profile.isOffTheRecord(),app.window.current() is not None])
        if app.window.prefs.get("startup")=="New tab":
            checks.append(app.window.current().title()=="New Tab")
        app.window.close()
    app.revealed.connect(lambda: QTimer.singleShot(1500,complete))
    QTimer.singleShot(30000,lambda:app.exit(2))


if __name__=="__main__":
    temp = TemporaryDirectory(ignore_cleanup_errors=True)
    GhaziXApplication.__init__ = instrument
    try:
        runpy.run_path(str(ROOT/"main.py"),run_name="__main__")
    except SystemExit as result:
        assert result.code==0 and checks and all(checks)
        print("Startup and exit OK")
