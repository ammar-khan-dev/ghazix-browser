"""Collect license material from installed distributions without copying environment paths."""
import sys
import shutil
from pathlib import Path
from importlib.metadata import distribution

root = Path(__file__).resolve().parents[1]
bundle = root/"dist-final/GhaziX"
dest = bundle/"licenses"
dest.mkdir(exist_ok=True,parents=True)
shutil.copytree(root/"packaging/licenses",dest,dirs_exist_ok=True)
shutil.copyfile(Path(sys.base_prefix)/"LICENSE.txt",dest/"Python.txt")
items = ["Python "+sys.version.split()[0]+" (PSF and included notices)"]
for name in ("PySide6","PySide6_Addons","PySide6_Essentials","PySide6_Pdf","PySide6_WebEngine","shiboken6",
             "PyNaCl","zxcvbn","psutil","zxing-cpp","Pillow","cffi","pycparser","pywin32","PyInstaller","PyJWT","cryptography"):
    d = distribution(name)
    items.append(name+" "+d.version)
    for f in d.files:
        path = str(f)
        if ".dist-info/" in path and ("licenses/" in path or f.name.upper().startswith(("COPYING","LICENSE","NOTICE"))):
            if "Commercial" in path:
                continue
            target = dest/name/Path(path.split(".dist-info/")[1])
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(d.locate_file(f),target)
text = """GhaziX Browser • University release candidate
Your Privacy. Your Power.

Developer Muhammad Ammar Khan, Superior University. This notice identifies third-party components. Their respective licenses apply. No license to redistribute the developer's artwork or third-party marks is implied.

"""+"\n".join(items)+"""

See licenses/ for supplied texts and Python notices. This build uses dynamically loaded Qt and PySide6 libraries under the open-source route. Users may replace compatible libraries and debug modifications under the applicable LGPL terms. See LGPL-3.0-only.txt, GPL-3.0-only.txt and LGPL-2.1-only.txt.
Qt and Qt for Python • The Qt Company Ltd and contributors
https://www.qt.io/development/download-open-source
https://download.qt.io/archive/qt/
https://doc.qt.io/qt-6/qtwebengine-licensing.html
Qt WebEngine and Qt PDF use Chromium and additional code including PDFium. Copyright The Chromium Authors and other contributors. Consult the version-specific attributions and licenses before redistribution.
https://www.chromium.org/chromium-projects/
PyInstaller bootloader • GPL with distribution exception, see PyInstaller/COPYING.txt or its licenses folder.
Inno Setup 6.7.3 • Jordan Russell and Martijn Laan, https://jrsoftware.org/
Other components include SQLite, OpenSSL, Microsoft runtime libraries, libsodium and image codecs. See Python, PyNaCl and Pillow notices. Service icons for Google Drive, Gmail, YouTube, ChatGPT and GitHub belong to their respective rights holders. No endorsement is implied. Original project rules declare CC0-1.0.

Internal demonstration candidate. Before external distribution confirm exact Qt source delivery, Chromium and embedded library credits, codecs, Microsoft runtime terms, dictionary and artwork rights. This inventory does not constitute legal clearance.
"""
(root/"release-final/THIRD_PARTY_NOTICES.txt").write_text(text,encoding="utf-8-sig")
for path in (root/"release-final").glob("*.txt"):
    if path.name!="SHA256SUMS.txt":
        shutil.copyfile(path,bundle/path.name)

shutil.copyfile(root/"docs/GOOGLE_LOGIN_SETUP.md",bundle/"GOOGLE_LOGIN_SETUP.md")
