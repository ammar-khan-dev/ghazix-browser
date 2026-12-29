"""Account-bound link archives, separate from Vault, history and web storage."""
import json
from pathlib import Path
from PySide6.QtCore import QUrl
import win32crypt

MAGIC = b"GXLinks1"
MAX = 8*1024*1024


def valid(url):
    parsed = QUrl(url)
    return parsed.isValid() and parsed.scheme() in ("https","http") and parsed.host() and not parsed.userInfo()


def decode(blob):
    if len(blob)>MAX or not blob.startswith(MAGIC):
        raise ValueError
    try:
        raw = win32crypt.CryptUnprotectData(blob[len(MAGIC):],MAGIC,None,None,1)[1]
        rows = json.loads(raw)
    except Exception as exc:
        raise ValueError("Link archive unreadable") from exc
    if not isinstance(rows,list) or len(rows)>20000:
        raise ValueError
    for row in rows:
        if (not isinstance(row,list) or len(row)!=4 or not all(isinstance(x,str) for x in row)
                or row[0] not in ("bookmark","shortcut") or not valid(row[2])):
            raise ValueError
    return rows


def export(db,path):
    if db._path is None:
        raise PermissionError
    with db.connection() as conn:
        conn.execute("BEGIN")
        rows = conn.execute("""SELECT 'bookmark',title,url,coalesce(f.name,'')
            FROM bookmarks b LEFT JOIN folders f ON b.folder=f.id
            UNION ALL SELECT 'shortcut',name,url,'' FROM shortcuts""").fetchall()
    raw = json.dumps(rows).encode()
    if len(raw)>MAX:
        raise ValueError
    blob = MAGIC+win32crypt.CryptProtectData(raw,None,MAGIC,None,None,1)
    if decode(blob)!=json.loads(raw):
        raise ValueError
    # Exclusive creation prevents replacement of a previous archive or profile.
    with Path(path).open("xb") as handle:
        if handle.write(blob)!=len(blob):
            raise OSError
    if Path(path).read_bytes()!=blob:
        raise OSError
    return len(rows)


def restore(db,path,approve):
    if db._path is None:
        raise PermissionError
    with Path(path).open("rb") as handle:
        rows = decode(handle.read(MAX+1))
    if not approve(len(rows)):
        return None
    with db.connection() as conn,conn:
        conn.execute("BEGIN IMMEDIATE")
        added = 0
        for kind,name,url,folder in rows:
            if kind=="shortcut":
                statement = conn.execute("INSERT OR IGNORE INTO shortcuts VALUES (?,?)",(name,url))
            else:
                if folder and not conn.execute("SELECT 1 FROM bookmarks WHERE url=?",(url,)).fetchone():
                    conn.execute("INSERT OR IGNORE INTO folders(name) VALUES (?)",(folder,))
                statement = conn.execute("""INSERT OR IGNORE INTO bookmarks(title,url,folder)
                    VALUES (?,?,(SELECT id FROM folders WHERE name=?))""",(name,url,folder))
            added += statement.rowcount
        return added

