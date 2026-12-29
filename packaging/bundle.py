"""Validate the release tree and generate checked archives."""
from pathlib import Path
import hashlib, zipfile, sys, collections

root = Path(__file__).resolve().parents[1]
release = root/"release-final"
bundle = root/"dist-final/GhaziX"
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def archive(path, files, parent):
    with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for p in files:
            z.write(p,p.relative_to(parent))
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        print(path.name,len(z.namelist()),path.stat().st_size,flush=True)

if sys.argv[1]=="portable":
    files = sorted(p for p in bundle.rglob("*") if p.is_file())
    names = {p.name.lower() for p in files}
    for name in ("GhaziX.exe","python311.dll","QtWebEngineProcess.exe","Qt6WebEngineCore.dll","Qt6WebEngineWidgets.dll","Qt6Pdf.dll","qwindows.dll","qsvg.dll","qsvgicon.dll","qtexttospeech_sapi.dll","icudtl.dat","v8_context_snapshot.bin","qtwebengine_resources.pak","en-US.pak","win32crypt.pyd","README.txt","THIRD_PARTY_NOTICES.txt"):
        assert name.lower() in names,name
    assert sha(bundle/"_internal/homepage/animation.js")==sha(root/"homepage/animation.js")==sha(root/"Refrences/GhaziX-Falcon.js")=="4d0ee15eda099f0a757842e4c0b27438113b507a05a65c234717bb49ed59533c"
    movie = "Refrences/GhaziX-Raven-5s.mp4"
    assert sha(bundle/"_internal"/movie)==sha(root/movie)=="0b7a3b92d927cab0ef4801d9a80575c224f09eaba2627540ba0207315ab4c433"
    assert {"qtmultimedia.pyd","qtmultimediawidgets.pyd","ffmpegmediaplugin.dll"} <= names
    for name in ("falcon.mp4","falcon.webp"):
        asset = "Refrences/Ghazi-AI-Source/"+name
        assert sha(bundle/"_internal"/asset)==sha(root/asset)
    hashes = collections.defaultdict(list)
    with (root/"docs/day9b/manifest.txt").open("w",encoding="utf-8") as manifest:
        for p in files:
            relative = p.relative_to(bundle).as_posix()
            assert relative in ("_internal/"+movie,"_internal/Refrences/Ghazi-AI-Source/falcon.mp4") or p.suffix.lower() not in (".sqlite",".db",".gxv",".gxl",".pem",".key",".log",".gguf",".py",".pyc",".pfx",".mp4"),relative
            assert not set(relative.lower().split("/")) & {"tests","docs","__pycache__",".venv","cache","profile","cookies","history"}
            digest = sha(p)
            hashes[digest].append(p)
            print(digest,p.stat().st_size,relative,file=manifest)
    print("bytes",sum(p.stat().st_size for p in files),"duplicate large",[[p.name for p in group] for group in hashes.values() if len(group)>1 and group[0].stat().st_size>1000000],flush=True)
    archive(release/"GhaziX-Portable-1.0.0-x64.zip",files,bundle.parent)
elif sys.argv[1]=="source":
    files = [root/x for x in ("README.md","main.py","requirements.txt","AGENTS.md",".gitignore","pytest.ini")]
    for d in ("core","ui","database","ghazi_ai","cyberlab","assets","styles","homepage","tests","docs","packaging","Refrences"):
        for p in (root/d).rglob("*"):
            if p.suffix.lower()==".json" and d!="docs" and p!=root/"core/rules.json":
                continue
            if p.name.lower() not in ("start.py","google-desktop.json","google_oauth.json") and not p.name.lower().startswith("client_secret") and p.suffix.lower() in ".py .md .txt .csv .xlsx .json .qss .png .ico .css .js .html .svg .webp .mp4 .spec .iss .ps1 .bmp".split() and "__pycache__" not in p.parts:
                files.append(p)
    files.extend(release/name for name in ("README.txt","INSTALLATION_GUIDE.txt","AI_SETUP_GUIDE.txt","THIRD_PARTY_NOTICES.txt","RELEASE_NOTES.md","KNOWN_LIMITATIONS.md"))
    archive(release/"GhaziX-Source-1.0.0.zip",files,root)
    artifacts = sorted([*release.glob("GhaziX-*.zip"),*release.glob("GhaziX-*.exe")])
    assert len(artifacts)==3
    sums = release/"SHA256SUMS.txt"
    sums.write_text("".join(sha(p)+"  "+p.name+"\n" for p in artifacts))
    for line in sums.read_text().splitlines():
        digest,name=line.split("  ")
        assert sha(release/name)==digest
    print(sums.read_text())
