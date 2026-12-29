from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files
root = Path(SPECPATH).parent
data = collect_data_files("zxcvbn")
for directory in ("assets","homepage","styles","core","cyberlab"):
    for p in (root/directory).rglob("*"):
        if p.suffix.lower() == ".json" and p != root/"core/rules.json":
            continue
        if p.suffix.lower() in {".png",".ico",".svg",".html",".css",".js",".qss",".txt",".json"}:
            data.append((str(p), str(p.parent.relative_to(root))))
data.append((str(root/"Refrences/GhaziX-Raven-5s.mp4"),"Refrences"))
for name in ("falcon.mp4","falcon.webp"):
    data.append((str(root/"Refrences/Ghazi-AI-Source"/name),"Refrences/Ghazi-AI-Source"))
a = Analysis([str(root/"main.py")], pathex=[str(root)], datas=data,
             hiddenimports=["PySide6.QtMultimedia","PySide6.QtMultimediaWidgets","win32crypt","pywintypes","PySide6.QtSvg","_cffi_backend"],
             excludes=["pytest","tkinter","IPython"])
a.binaries = [entry for entry in a.binaries if "qtexttospeech_mock" not in entry[0].lower()]
# Widgets-only shell. Keep Qt Quick and QML DLL dependencies, omit designer/import trees.
def runtime(entry):
    path = entry[0].replace(chr(92), "/").lower()
    return "/qml/" not in path and "/qmltooling/" not in path and ".debug." not in path
a.binaries = list(filter(runtime,a.binaries))
a.datas = list(filter(runtime,a.datas))
pyz = PYZ(a.pure,name=str(Path(workpath)/"GhaziX-academic.pyz"))
exe = EXE(pyz,a.scripts,[],exclude_binaries=True,name="GhaziX",console=False,
          upx=False,icon=str(root/"assets/icons/GhaziX.ico"),version=str(root/"packaging/version.txt"))
coll = COLLECT(exe,a.binaries,a.datas,name="GhaziX",upx=False)
