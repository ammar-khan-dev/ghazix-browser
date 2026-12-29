"""Visible, disposable installer acceptance. Refuse an existing installation or shortcuts."""
from pathlib import Path
import hashlib
import sys, time, ctypes, subprocess, winreg, tempfile, json
import psutil, win32gui, win32process, win32con, win32ui
from win32com.shell import shell,shellcon
from PIL import Image

ctypes.windll.user32.SetProcessDPIAware()
root = Path(__file__).resolve().parents[1]
setup = root/"release-final/GhaziX-Setup-1.0.0-x64.exe"
out = root/"docs/day9b"
reg = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\GhaziX.Browser.MAK_is1"
links = [Path(shell.SHGetFolderPath(0,k,None,0))/"GhaziX Browser.lnk" for k in (shellcon.CSIDL_DESKTOPDIRECTORY,shellcon.CSIDL_PROGRAMS)]

def entry():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,reg) as key:
            return winreg.QueryValueEx(key,"InstallLocation")[0]
    except FileNotFoundError:
        return ""

def capture(hwnd,name):
    x,y,r,b = win32gui.GetWindowRect(hwnd)
    w,h = r-x,b-y
    dc = win32gui.GetWindowDC(hwnd)
    src = win32ui.CreateDCFromHandle(dc)
    dest = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(src,w,h)
    dest.SelectObject(bmp)
    if ctypes.windll.user32.PrintWindow(hwnd,dest.GetSafeHdc(),2):
        img = Image.frombuffer("RGB",(w,h),bmp.GetBitmapBits(True),"raw","BGRX",0,1)
        img.save(out/(name+".png"))
    dest.DeleteDC()
    src.DeleteDC()
    win32gui.ReleaseDC(hwnd,dc)
    win32gui.DeleteObject(bmp.GetHandle())

def run(args, label, interactive=False):
    process = subprocess.Popen(args)
    last = ""
    clicked = 0
    began = time.monotonic()
    while process.poll() is None:
        time.sleep(.35)
        if time.monotonic()-began>600:
            raise TimeoutError(label)
        try:
            children = psutil.Process(process.pid).children(recursive=True)
        except psutil.Error:
            continue
        ids = {p.pid for p in children}|{process.pid}
        windows = []
        def collect(h,_):
            if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] in ids:
                windows.append(h)
        win32gui.EnumWindows(collect,None)
        for h in windows:
            if not win32gui.IsWindow(h):
                continue
            cls = win32gui.GetClassName(h)
            if cls not in ("TWizardForm","TUninstallProgressForm","TUninstallForm"):
                continue
            buttons = []
            def collect_button(k,_):
                if win32gui.IsWindowVisible(k) and win32gui.IsWindowEnabled(k) and "Button" in win32gui.GetClassName(k):
                    buf = ctypes.create_unicode_buffer(128)
                    ctypes.windll.user32.SendMessageW(k,13,128,buf)
                    buttons.append((k,buf.value.replace("&","").strip()))
            win32gui.EnumChildWindows(h,collect_button,None)
            state = str([name for _,name in buttons])
            if last!=state:
                print(label,cls,state,flush=True)
                last = state
            if interactive:
                for k,name in buttons:
                    if name in ("Next","Next >","Install","Finish"):
                        time.sleep(.55)
                        if clicked==0:
                            capture(h,"welcome")
                        if name=="Finish":
                            capture(h,"complete")
                        if clicked>=10:
                            raise RuntimeError("Unexpected wizard sequence")
                        win32gui.PostMessage(k,win32con.BM_CLICK,0,0)
                        clicked+=1
                        time.sleep(.6)
                        break
                else:
                    if clicked>=4 and not (out/"progress.png").exists():
                        capture(h,"progress")
            elif not (out/(label+"-native.png")).exists():
                capture(h,label+"-native")
    if process.wait()!=0:
        raise RuntimeError(label)

if __name__=="__main__":
    if entry() or any(p.exists() for p in links) or ctypes.windll.shell32.IsUserAnAdmin():
        raise SystemExit("Requires a non-elevated account with no existing GhaziX installation or links")
    tmp = Path(tempfile.mkdtemp(prefix="GX Setup ",dir=root/"build"))
    folder = tmp/"Application"
    sentinel = tmp/"document.txt"
    sentinel.write_text("synthetic")
    run([setup,"/NORESTART","/TASKS=desktopicon","/DIR="+str(folder)],"install",True)
    assert Path(entry())==folder and (folder/"GhaziX.exe").exists()
    assert hashlib.sha256((folder/"GhaziX.exe").read_bytes()).digest()==hashlib.sha256((root/"dist-final/GhaziX/GhaziX.exe").read_bytes()).digest()
    from win32com.client import Dispatch
    ws = Dispatch("WScript.Shell")
    assert all(p.exists() and Path(ws.CreateShortcut(str(p)).TargetPath)==folder/"GhaziX.exe" for p in links)
    size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
    print("Installed bytes",size,"both links verified",flush=True)
    code = subprocess.call([sys.executable,root/"packaging/measure.py",folder/"GhaziX.exe","installed" if not (out/"installed").exists() else "reinstalled"])
    extra = folder/"synthetic-user-document.txt"
    extra.write_text("preserve")
    uninstaller = folder/"unins000.exe"
    assert Path(entry())==folder and uninstaller.exists()
    run([uninstaller,"/SILENT","/NORESTART"],"uninstall")
    time.sleep(3)
    assert not entry() and not any(p.exists() for p in links)
    assert not (folder/"GhaziX.exe").exists() and not (folder/"_internal").exists()
    assert sentinel.read_text()=="synthetic" and extra.read_text()=="preserve"
    print("Removal OK",flush=True)
    (out/("reinstall.json" if (out/"setup.json").exists() else "setup.json")).write_text(json.dumps(dict(installed_bytes=size,links=2,removed=True,launch=code)))
    sys.exit(code)
