from abc import ABC, abstractmethod
import json
import os
from pathlib import Path
import shutil

from PySide6.QtCore import QUrl,QTimer
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest,QNetworkProxy,QNetworkReply

MODELS = ("qwen3:1.7b","qwen3:0.6b","qwen3:4b")
LANGUAGES = ("English","Roman Urdu","Urdu")
BASE = "http://127.0.0.1:11434/api/"


def installed():
    return bool(shutil.which("ollama") or (Path(os.getenv("LOCALAPPDATA",""))/"Programs/Ollama/ollama.exe").is_file())


def models(data):
    return {item["name"] for item in data["models"] if item.get("name") in MODELS
            and not item.get("remote_model") and not item.get("remote_host")}


class Stream:
    def __init__(self):
        self.pending = b""

    def feed(self,block,final=False):
        self.pending += block
        if len(self.pending)>2000000:
            raise ValueError
        rows = self.pending.split(b"\n")
        self.pending = b"" if final else rows.pop()
        for row in rows:
            if row.strip():
                item = json.loads(row)
                if not isinstance(item,dict) or "error" in item:
                    raise ValueError
                yield item


class AIProvider(ABC):
    @abstractmethod
    def request(self,operation,payload,receive,finish):
        """Deliver JSON objects and finish once with a safe status."""

    @abstractmethod
    def cancel(self):
        """Stop any pending local operation."""


class OllamaProvider(AIProvider):
    def __init__(self,parent):
        self.parent = parent
        self.net = None
        self.reply = None

    def request(self,operation,payload,receive,finish):
        if operation not in ("tags","chat","generate","pull") or self.reply is not None:
            raise ValueError
        if operation!="tags" and payload.get("model") not in MODELS:
            raise ValueError
        if self.net is None:
            self.net = QNetworkAccessManager(self.parent)
            self.net.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        req = QNetworkRequest(QUrl(BASE+operation))
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,QNetworkRequest.ManualRedirectPolicy)
        for attr in (QNetworkRequest.CookieLoadControlAttribute,QNetworkRequest.CookieSaveControlAttribute):
            req.setAttribute(attr,QNetworkRequest.Manual)
        req.setTransferTimeout(4000 if operation=="tags" else 120000)
        req.setHeader(QNetworkRequest.ContentTypeHeader,"application/json")
        reply = self.net.get(req) if operation=="tags" else self.net.post(req,json.dumps(payload).encode())
        self.reply = reply
        timeout = QTimer(reply,singleShot=True)
        timeout.setInterval(5000 if operation=="tags" else 125000)
        def expired():
            if self.reply is reply:
                self.cancel()
                finish("Local request timed out. Retry.")
        timeout.timeout.connect(expired)
        timeout.start()
        if operation=="chat":
            QTimer.singleShot(240000,reply,expired)
        parser = Stream()
        def read(final=False):
            if self.reply is not reply or reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)!=200:
                return
            timeout.start()
            try:
                for data in parser.feed(bytes(reply.readAll()),final):
                    receive(data)
            except (TypeError,KeyError,ValueError,AttributeError,RecursionError):
                self.reply = None
                reply.abort()
                finish("Invalid local response. Retry.")
        def end():
            reply.deleteLater()
            if self.reply is not reply:
                return
            if reply.error()==QNetworkReply.NoError and reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)==200:
                read(True)
                if self.reply is not reply:
                    return
                error = ""
            elif reply.error()==QNetworkReply.TimeoutError:
                error = "Local request timed out. Retry."
            else:
                error = "Local request failed. Check Ollama and retry."
            self.reply = None
            finish(error)
        reply.readyRead.connect(read)
        reply.finished.connect(end)

    def cancel(self):
        old,self.reply = self.reply,None
        if old is not None:
            old.abort()
            old.deleteLater()

