"""Run only the GhaziX disposable diagnostic entry point."""
import os, sys, subprocess, tempfile, time, json, shutil
from pathlib import Path
import psutil

exe = Path(sys.argv[1]).resolve()
name = sys.argv[2]
out = Path('docs/day9b')/name
out.mkdir(parents=True,exist_ok=False)
tmp = Path(tempfile.gettempdir())
before = set(tmp.glob('GX-check-*'))
env = {k:v for k,v in os.environ.items() if not k.upper().startswith(('PYTHON','QT_','PYSIDE'))}
env['PATH'] = os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot']
start = time.time()
child = subprocess.Popen([exe,'--verify-release' if 'full' in sys.argv else '--verify-start'],env=env,cwd=tmp)
proc = psutil.Process(child.pid)
samples = []
seen = {}
last = {}
while child.poll() is None:
    now = time.time()
    dirs = set(tmp.glob("GX-check-*"))-before
    if len(dirs)==1:
        check = dirs.pop()
    ram = cpu = main = 0
    try:
        tree = [proc]+proc.children(recursive=True)
    except psutil.Error:
        break
    for p in tree:
        try:
            seen[p.pid] = p
            mem = p.memory_info().rss/2**20
            ram += mem
            if p.pid==proc.pid:
                main = mem
            t = sum(p.cpu_times()[:2])
            cpu += t-last.get(p.pid,t)
            last[p.pid] = t
        except psutil.Error:
            pass
    samples.append([now,main,ram,cpu,len(tree)])
    time.sleep(.18)
code = child.wait()
end = time.time()
time.sleep(1)
for p in check.iterdir():
    if p.suffix in ('.json','.png') or p.name=='ready':
        shutil.copyfile(p,out/p.name)
ready = float((out/'ready').read_text())
def stats(rows):
    if len(rows)<2:
        return None
    return [round(sum(x[i] for x in rows)/len(rows),1) for i in (1,2)]+[round(sum(x[3] for x in rows[1:])*100/(rows[-1][0]-rows[0][0])/psutil.cpu_count(),2)]
intro = json.loads((out/"result.json").read_text()).get("startup",{})
during = stats([x for x in samples if ready-5.2<x[0]<ready-.3]) if intro.get("reason")=="ended" else None
report = dict(intro=during,exit=code,ready=round(ready-start,2),idle=stats([x for x in samples if ready+.4<x[0]<ready+4.4]),
              active=stats([x for x in samples if x[0]>ready+5]),peakProcesses=max(x[4] for x in samples),
              shutdown=round(end-(check/'result.json').stat().st_mtime,2),survivors=sum(p.is_running() for p in seen.values()))
print(report)
(out/'metrics.json').write_text(json.dumps(report,indent=2))
print((out/'result.json').read_text())
sys.exit(code)
