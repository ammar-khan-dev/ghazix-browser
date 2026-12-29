"""Read-only RC3 default-profile diagnostics. No network or token decryption."""
import os
from pathlib import Path

from PySide6.QtCore import QSettings


def status(root, settings):
    if settings.value("rememberGoogle", False, type=bool):
        yield "Session remembering enabled"
    else:
        yield "Session remembering disabled"
    if not (root / "google-desktop.json").is_file():
        yield "Desktop configuration missing"
    session = root / "google.session"
    try:
        with session.open("rb") as stream:
            prefix = stream.read(20)
    except FileNotFoundError:
        yield "No saved default-profile session"
    except OSError:
        yield "Session file inaccessible"
    else:
        # Windows DPAPI v1 header only. This cannot establish validity or expiry.
        if prefix == bytes.fromhex("01000000d08c9ddf0115d1118c7a00c04fc297eb"):
            yield "DPAPI header present. Verify restoration in the same profile."
        else:
            yield "Unrecognized session format. Leave the browser open."


if __name__ == "__main__":
    folder = Path(os.environ["LOCALAPPDATA"]) / "GhaziX" / "GhaziX"
    for message in status(folder, QSettings("GhaziX", "GhaziX")):
        print(message)
