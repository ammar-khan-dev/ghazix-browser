"""Small local vault. Only authenticated ciphertext crosses the storage boundary."""
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import string
from tempfile import NamedTemporaryFile

from nacl.pwhash import argon2id
from nacl.secret import SecretBox
from core.strength import LEVELS, strength

MAGIC = b"GXVAULT1"
LIMIT = 8 * 1024 * 1024


def generate(length, flags, exclude=True):
    alphabet = (string.ascii_uppercase, string.ascii_lowercase, string.digits, "!@#$%^&*_-+=?")
    groups = [chars.translate(str.maketrans("", "", "0O1Il" if exclude else ""))
              for chars, enabled in zip(alphabet, flags) if enabled]
    if not groups or not 12 <= length <= 128:
        raise ValueError
    chars = [secrets.choice(group) for group in groups]
    chars.extend(secrets.choice("".join(groups)) for _ in range(length-len(groups)))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


@dataclass(frozen=True)
class Entry:
    title: str
    url: str = ""
    username: str = ""
    password: str = ""
    notes: str = ""
    category: str = ""
    favorite: bool = False
    note: bool = False
    created: str = ""
    modified: str = ""

    def __post_init__(self):
        for name, value in vars(self).items():
            if type(value) is not (bool if name in ("favorite", "note") else str):
                raise ValueError
        if not self.title.strip() or (not self.note and not self.password):
            raise ValueError
        if self.note and (self.password or self.username or self.url):
            raise ValueError

    @classmethod
    def edited(cls, previous=None, **values):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return cls(**values, created=previous.created if previous else now, modified=now)


def health(entries):
    counts = Counter(e.password for e in entries if not e.note)
    return [(e.title, strength(e.password) < 3, counts[e.password] > 1)
            for e in entries if not e.note]


def derive(password, salt):
    return SecretBox(argon2id.kdf(SecretBox.KEY_SIZE, password.encode(), salt,
                     opslimit=argon2id.OPSLIMIT_MODERATE, memlimit=argon2id.MEMLIMIT_MODERATE))


def read(path):
    with Path(path).open("rb") as source:
        data = source.read(LIMIT+1)
    if len(data) > LIMIT or not data.startswith(MAGIC):
        raise ValueError
    return data


def decode(data, box):
    payload = box.decrypt(data[len(MAGIC)+argon2id.SALTBYTES:])
    rows = json.loads(payload)
    if type(rows) is not list or len(rows) > 2000:
        raise ValueError
    return tuple(Entry(**row) for row in rows)


def authenticate(data, password):
    salt = data[len(MAGIC):len(MAGIC)+argon2id.SALTBYTES]
    box = derive(password, salt)
    return decode(data, box), salt, box


def atomic(path, data, old=None):
    # Flush and verify a sibling ciphertext file before publishing it.
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            if read(temp) != data:
                raise ValueError
            if old is None:
                os.link(temp, path)  # exclusive creation, never replace an existing file
            else:
                if read(path) != old:
                    raise ValueError
                os.replace(temp, path)
        finally:
            file.close()
            temp.unlink(missing_ok=True)


class Vault:
    def __init__(self, path):
        self.path = Path(path)
        self.lock()

    def lock(self):
        self.entries = ()
        self.box = self.salt = self.snapshot = None

    def unlock(self, password):
        self.lock()
        data = read(self.path)
        self.entries, self.salt, self.box = authenticate(data, password)
        self.snapshot = data

    def setup(self, password, current=None):
        if len(password) < 12 or strength(password) < 3:
            raise ValueError
        if self.path.exists():
            self.require_open()
            if authenticate(read(self.path), current)[0] != self.entries:
                raise ValueError
        elif self.snapshot is not None:
            raise ValueError
        salt = secrets.token_bytes(argon2id.SALTBYTES)
        self._commit(self.entries, salt, derive(password, salt), password)

    def require_open(self):
        if self.box is None:
            raise PermissionError

    def save(self, entries):
        self.require_open()
        self._commit(tuple(entries), self.salt, self.box)

    def _commit(self, entries, salt, box, verify=None):
        payload = json.dumps([asdict(e) for e in entries]).encode()
        data = MAGIC + salt + box.encrypt(payload)
        if len(data) > LIMIT or decode(data, box) != entries:
            raise ValueError
        if verify is not None and authenticate(data, verify)[0] != entries:
            raise ValueError
        atomic(self.path, data, self.snapshot)
        self.entries, self.salt, self.box, self.snapshot = entries, salt, box, data

    def backup(self, path):
        self.require_open()
        atomic(Path(path), self.snapshot)

    @staticmethod
    def preview(path, password):
        return authenticate(read(path), password)[0]

    def restore(self, entries):
        self.save(entries)  # re-encrypt under the currently unlocked master

