"""Capture only the first page of the university installer and cancel."""
import subprocess
import time
import psutil
import win32con
import win32gui
import win32process
from setup_check import setup, capture


def inspect():
    proc = subprocess.Popen([str(setup), "/SP-", "/NORESTART"])
    start = time.monotonic()
    captured = False
    while proc.poll() is None:
        if time.monotonic()-start > 60:
            raise TimeoutError("Cancel the welcome page manually")
        time.sleep(.25)
        try:
            ids = {p.pid for p in psutil.Process(proc.pid).children(recursive=True)}
        except psutil.Error:
            continue
        ids.add(proc.pid)
        handles = []
        def visible(h, _):
            if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] in ids:
                handles.append(h)
        win32gui.EnumWindows(visible, None)
        for h in handles:
            kind = win32gui.GetClassName(h)
            if not captured and kind=="TWizardForm":
                time.sleep(.8)
                capture(h,"wizard")
                captured = True
                win32gui.PostMessage(h,win32con.WM_CLOSE,0,0)
            elif captured and kind in ("#32770","TMessageForm","TTaskDialogForm"):
                # Only confirm the installer's explicit exit prompt.
                controls = []
                win32gui.EnumChildWindows(h,lambda c,_:controls.append(c),None)
                words = " ".join(win32gui.GetWindowText(c) for c in controls).lower()
                if "exit" in words or "quit" in words or "exit" in win32gui.GetWindowText(h).lower():
                    for c in controls:
                        if win32gui.GetWindowText(c).replace("&","")=="Yes":
                            win32gui.PostMessage(c,win32con.BM_CLICK,0,0)
    assert captured and proc.returncode in (2,5), proc.returncode
    print("Welcome captured, cancelled",proc.returncode)


if __name__=="__main__":
    inspect()

