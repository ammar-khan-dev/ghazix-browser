import hashlib
from pathlib import Path
from PIL import Image
import zxingcpp


def inspect_name(name):
    suffixes = Path(name.rstrip(" .")).suffixes
    extension = suffixes[-1].lower() if suffixes else ""
    hints = [extension or "No extension"]
    if len(suffixes)>1:
        hints.append("Multiple extensions")
    if extension in ".exe .msi .msix .com .scr .bat .ps1 .lnk .url .vbs .js .jar .cmd .hta .reg .dll .pif .wsf .cpl .iso".split():
        hints.append("Warning — may run code or change Windows")
    if any(c in name for c in "\u202e\u202d\u2067"):
        hints.append("Text direction override")
    return "  •  ".join(hints+["Not scanned for malware"])


def digest(path, algorithm, cancelled, progress):
    if algorithm not in ("sha256","sha512"):
        raise ValueError
    h = hashlib.new(algorithm)
    size = path.stat().st_size
    done = 0
    with path.open("rb") as source:
        while True:
            if cancelled.is_set():
                return None
            block = source.read(1024*1024)
            if not block:
                break
            h.update(block)
            done += len(block)
            progress(min(100,done*100//max(1,size)))
    progress(100)
    return h.hexdigest()


def compare(value,expected):
    return value.lower()==expected.strip().lower()


def decode_qr(path):
    with Image.open(path,formats=["PNG","JPEG","BMP"]) as image:
        if image.width*image.height>16000000:
            raise ValueError
        result = zxingcpp.read_barcode(image.convert("RGB"),formats=zxingcpp.BarcodeFormat.QRCode)
        if not result or not result.valid:
            raise ValueError
        return result.bytes.decode("utf-8")

