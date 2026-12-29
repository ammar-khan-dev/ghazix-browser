"""Run once per ownership case, with no persistent user profile."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import shiboken6 as binding
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfileBuilder
from PySide6.QtWebEngineWidgets import QWebEngineView


def probe(folder, accessor):
    app = QApplication([])
    builder = QWebEngineProfileBuilder()
    builder.setPersistentStoragePath(str(folder / "storage"))
    builder.setCachePath(str(folder / "cache"))
    profile = builder.createProfile("Probe", app)
    owner = QWidget()
    destroyed = []
    profile.destroyed.connect(lambda: destroyed.append(True))
    for i in range(3):
        view = QWebEngineView(owner)
        page = QWebEnginePage(profile, view)
        view.setPage(page)
        assert page.parent() is view and profile.parent() is app
        if accessor:
            assert page.profile() is profile
        view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        print(i, "view/page/profile valid", *map(binding.isValid, (view,page,profile)),
              "profile destroyed", bool(destroyed), flush=True)
        assert not binding.isValid(page) and not binding.isValid(view)
        assert binding.isValid(profile), "shared wrapper invalid after view disposal"
    profile.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert destroyed and not binding.isValid(profile)


if __name__ == "__main__":
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        probe(Path(folder), "--accessor" in sys.argv)

