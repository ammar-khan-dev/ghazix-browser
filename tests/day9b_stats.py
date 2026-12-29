"""Offline source census, run from repository root."""
import ast
import dis
from pathlib import Path
import re
from types import CodeType

APP = ["core","database","ghazi_ai","cyberlab","ui"]
VIVA = ["core/performance.py","ui/performance.py","ui/desktop.py","core/sessions.py"]


def python_lines(code):
    lines = {n for _,n in dis.findlinestarts(code) if n and n>0}
    for obj in code.co_consts:
        if isinstance(obj,CodeType):
            lines.update(python_lines(obj))
    return lines


def count(path):
    raw = path.read_bytes()
    tree = ast.parse(raw)
    classes = [n for n in ast.walk(tree) if isinstance(n,ast.ClassDef)]
    defs = (ast.FunctionDef,ast.AsyncFunctionDef)
    methods = sum(isinstance(n,defs) for c in classes for n in c.body)
    functions = sum(isinstance(n,defs) for n in ast.walk(tree))-methods
    return (1,len(raw.splitlines()),len(python_lines(compile(raw,str(path),"exec"))),len(classes),methods,functions)


def report():
    app = [Path("main.py")]+[f for d in APP for f in Path(d).rglob("*.py")]
    groups = {"Production":app,"Tests":list(Path("tests").rglob("*.py")),
              "Packaging":list(Path("packaging").rglob("*.py"))}
    total = sum(groups.values(),[])
    assert len(total)==len(set(total))
    text = """# Source census · 1.0.0

| Scope | Files | Physical lines | Bytecode line starts | Classes | Methods | Other functions |
|---|---:|---:|---:|---:|---:|---:|
"""
    for key,paths in [*groups.items(),("Total", total)]:
        text += "| "+key+" | "+" | ".join(map(str,map(sum,zip(*map(count,paths)))))+" |\n"
    text += """
Physical lines include comments and blanks. Bytecode counts distinct positive source line starts per file including nested code objects, a proxy for executable lines. These are not coverage counts. Methods are direct def or async def members of classes. Other functions include nested definitions. Lambdas and inherited methods are excluded. Reproduce with python -m tests.day9b_stats.

"""
    text += f"{len(app)} application Python modules including main.py and package initializers across {len(APP)} production packages.\n\n"
    for ext in ("html","css","js","qss"):
        files=[p for d in APP+["homepage","assets","styles"] for p in Path(d).rglob("*."+ext)]
        text+=f"* {ext.upper()} · {len(files)} files, {sum(len(p.read_bytes().splitlines()) for p in files)} physical lines\n"
    tables=set()
    for p in app:
        tables.update(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)",p.read_text(encoding="utf-8-sig"),re.I))
    text+=f"\n{len(tables)} distinct application table names from static CREATE TABLE statements, excluding SQLite internals and WebEngine stores. {', '.join(sorted(tables))}.\n"
    text+="\n## Viva selection\n\n"
    counts=[len(Path(p).read_bytes().splitlines()) for p in VIVA]
    text+="\n".join(f"* {p} · {n}" for p,n in zip(VIVA,counts))
    text+=f"\n\nTotal {sum(counts)} lines. These files are already included in production. Reference copies, evidence, vendor runtimes, build trees, archives and the submission staging folder are excluded.\n"
    Path("docs/DAY_09B_CODE_STATISTICS.md").write_text(text,encoding="utf8")
    print(text)


if __name__=="__main__":
    report()

