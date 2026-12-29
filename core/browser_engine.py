from PySide6.QtCore import Signal, QUrl
from PySide6.QtWebEngineCore import QWebEnginePage
from core import HOME

START = QUrl.fromLocalFile(str(HOME))


class BrowserPage(QWebEnginePage):
    ghostRequested = Signal()
    addRequested = Signal()

    def acceptNavigationRequest(self, url, kind, main):
        if main and self.url() == START and url.toString() == "https://ghost.ghazix.invalid/" and kind == self.NavigationType.NavigationTypeLinkClicked:
            self.ghostRequested.emit()
            return False
        if main and self.url() == START and url.toString() == "https://add.ghazix.invalid/" and kind == self.NavigationType.NavigationTypeLinkClicked:
            self.addRequested.emit()
            return False
        if main and hasattr(self,"guard") and not self.guard(url,kind):
            return False
        if url.scheme() in ("https", "http", "about"):
            return True
        return main and url == START

    def javaScriptConsoleMessage(self, *args):
        # Page scripts can include private user data in console messages.
        pass

