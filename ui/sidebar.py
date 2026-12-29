from PySide6.QtCore import QSize, QPropertyAnimation
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget, QPushButton, QVBoxLayout, QLabel, QTabWidget
from core import ROOT


class IconButton(QPushButton):
    def __init__(self):
        super().__init__()
        self.motion = QPropertyAnimation(self,b"iconSize",self)
        self.motion.setDuration(125)

    def scale_icon(self,size):
        if self.isEnabled():
            self.motion.stop()
            self.motion.setStartValue(self.iconSize())
            self.motion.setEndValue(QSize(size,size))
            self.motion.start()

    def enterEvent(self,event):
        self.scale_icon(21)
        super().enterEvent(event)

    def leaveEvent(self,event):
        self.scale_icon(19)
        super().leaveEvent(event)


def button(icon, name, action=None):
    item = IconButton()
    item.setAccessibleName(name)
    item.setIcon(QIcon(str(ROOT / "assets/icons" / (icon + ".svg"))))
    item.setIconSize(QSize(19, 19))
    item.setFixedSize(38, 36)
    item.setToolTip(name if action else name + " • Planned")
    if action:
        item.clicked.connect(action)
    else:
        item.setEnabled(False)
    return item


class Sidebar(QWidget):
    def __init__(self, window):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 22, 6, 14)
        layout.setSpacing(10)
        keys = ["home", "bookmarks", "history", "downloads", "shield", "checkup", "settings"]
        if not window.private:
            keys.insert(4, "vault")
            keys.insert(6, "lab")
        actions = {
            "vault": lambda: window.tools.vault(),
            "lab": lambda: window.tools.cyberlab(),
            "checkup": lambda: window.tools.checkup(),
            "home": window.home,
            "shield": window.toggle_panel,
            "bookmarks": lambda: window.tools.bookmarks(),
            "history": lambda: window.tools.history(),
            "settings": lambda: window.tools.settings(),
            "downloads": lambda: window.tools.downloads.show(),
        }
        names = {"lab": "Ghazi CyberLab", "shield": "Ghazi Shield panel",
                 "checkup": "Security checkup", "vault": "Ghazi Vault"}
        for key in keys:
            if key == "settings":
                layout.addStretch()
            icon = ("lab" if window.private else "info") if key == "checkup" else key
            item = button(icon, names.get(key, key.title()), actions[key])
            if key == "home":
                item.setObjectName("home")
            layout.addWidget(item)


class SecurityPanel(QTabWidget):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("security")
        self.setCornerWidget(button("close", "Collapse", window.toggle_panel))
        from ui.dashboard import Dashboard
        self.dashboard = Dashboard(window)
        self.addTab(self.dashboard,"Ghazi Shield")
        if not window.private:
            from ghazi_ai.panel import Chat
            self.chat = Chat(window)
            self.addTab(self.chat,"Ghazi AI")
