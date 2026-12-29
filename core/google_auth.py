"""Desktop OpenID Connect. Never use a WebEngine page for Google authorization."""
import base64
import hashlib
import http.client
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlencode, urlsplit, parse_qs
from threading import Event, Thread
from queue import SimpleQueue

from PySide6.QtCore import QObject,QTimer,QUrl,Signal,QSaveFile,QIODevice
from PySide6.QtGui import QDesktopServices
import win32crypt


def request(host,path,fields=None,limit=262144):
    connection = http.client.HTTPSConnection(host,timeout=12)
    try:
        if fields is None:
            connection.request("GET",path)
        else:
            connection.request("POST",path,urlencode(fields),{"Content-Type":"application/x-www-form-urlencoded"})
        response = connection.getresponse()
        data = response.read(limit+1)
        if response.status!=200 or len(data)>limit:
            raise ValueError("Google request failed")
        return data
    finally:
        connection.close()


def validate_id(token,client,nonce):
    import jwt
    kid = jwt.get_unverified_header(token)["kid"]
    keys = json.loads(request("www.googleapis.com","/oauth2/v3/certs"))["keys"]
    key = next(jwt.PyJWK.from_dict(k).key for k in keys if k["kid"]==kid and k["kty"]=="RSA")
    claims = jwt.decode(token,key,algorithms=["RS256"],audience=client,
                        issuer=["https://accounts.google.com","accounts.google.com"],
                        options={"require":["iss","aud","sub","iat","exp","nonce","email"]})
    if (not secrets.compare_digest(claims["nonce"],nonce) or claims.get("email_verified") is not True
            or claims.get("azp",client)!=client or claims["aud"]!=client):
        raise ValueError("Invalid identity")
    return claims


class Callback(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def do_GET(self):
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        if (parts.path!="/callback" or parts.netloc or self.headers.get("Host")!=self.server.authority
                or query.get("state")!=[self.server.state]):
            self.send_error(400,"Invalid authorization response")
            return
        code = query.get("code",[])
        self.server.code = code[0] if len(code)==1 and "error" not in query else ""
        self.send_response(200)
        self.send_header("Content-Type","text/plain")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        self.wfile.write(b"Return to GhaziX Browser to check the result. You can close this tab.")


class Loopback(HTTPServer):
    def get_request(self):
        sock,peer = super().get_request()
        sock.settimeout(2)
        return sock,peer

    def handle_error(self,*args):
        pass


class GoogleAuthProvider:
    def __init__(self,file):
        self.file = file

    def client(self):
        try:
            client = json.loads(self.file.read_text(encoding="utf-8-sig"))["installed"]
            if isinstance(client["client_secret"],str) and client["client_id"].endswith(".apps.googleusercontent.com") and client["client_secret"]:
                return client
        except (ValueError,OSError,KeyError,TypeError,AttributeError):
            pass
        return None

    def login(self,cancel,events):
        client = self.client()
        verifier = secrets.token_urlsafe(64)
        nonce = secrets.token_urlsafe(32)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        with Loopback(("127.0.0.1",0),Callback) as server:
            server.timeout = .25
            server.authority = f"127.0.0.1:{server.server_port}"
            redirect = "http://"+server.authority+"/callback"
            server.state = secrets.token_urlsafe(32)
            server.code = None
            args = dict(client_id=client["client_id"],response_type="code",redirect_uri=redirect,
                        scope="openid email profile",nonce=nonce,state=server.state,
                        code_challenge=challenge,code_challenge_method="S256",prompt="select_account")
            events.put(("open","https://accounts.google.com/o/oauth2/v2/auth?"+urlencode(args)))
            deadline = time.monotonic()+150
            while server.code is None and not cancel.is_set() and time.monotonic()<deadline:
                server.handle_request()
            if cancel.is_set() or not server.code:
                return None
        fields = dict(client_id=client["client_id"],client_secret=client["client_secret"],
                      code=server.code,code_verifier=verifier,redirect_uri=redirect,grant_type="authorization_code")
        tokens = json.loads(request("oauth2.googleapis.com","/token",fields))
        claims = validate_id(tokens["id_token"],client["client_id"],nonce)
        picture = ""
        try:
            url = urlsplit(claims.get("picture",""))
            if url.scheme=="https" and (url.hostname or "").endswith(".googleusercontent.com"):
                raw = request(url.hostname,url.path+("?"+url.query if url.query else ""),limit=524288)
                picture = base64.b64encode(raw).decode()
        except Exception:
            pass
        return dict(name=claims.get("name") or claims["email"],email=claims["email"],photo=picture,
                    exp=min(claims["exp"],time.time()+int(tokens.get("expires_in",3600))),
                    access=tokens["access_token"],client=client["client_id"])


class AccountManager(QObject):
    changed = Signal()

    def __init__(self,app,folder,config):
        super().__init__(app)
        self.provider = GoogleAuthProvider(config)
        self.file = folder/"google.session"
        self.identity = None
        self.message = ""
        self.cancelled = None
        self.events = None
        self.poll = QTimer(self,interval=125)
        self.poll.timeout.connect(self.receive)
        self.expiry = QTimer(self,singleShot=True)
        self.expiry.timeout.connect(self.expired)
        app.aboutToQuit.connect(self.cancel)
        if self.file.is_file():
            try:
                data = json.loads(win32crypt.CryptUnprotectData(self.file.read_bytes(),None,None,None,1)[1])
                if data["client"]==self.provider.client()["client_id"]:
                    self.activate(data)
            except Exception:
                self.message = "Session unavailable. Sign in again."

    def activate(self,data):
        seconds = data["exp"]-time.time()
        if seconds<=0:
            self.expired()
            return
        self.identity = data
        self.expiry.start(int(min(3600,seconds)*1000))

    def remember(self,enabled):
        if not enabled or not self.identity:
            self.file.unlink(missing_ok=True)
            return
        blob = win32crypt.CryptProtectData(json.dumps(self.identity).encode(),None,None,None,None,1)
        target = QSaveFile(str(self.file))
        if not target.open(QIODevice.WriteOnly) or target.write(blob)!=len(blob) or not target.commit():
            raise OSError

    def start(self,remember=False,disconnect=False):
        if self.cancelled is not None:
            return
        if not disconnect and not self.provider.client():
            self.message = "Google sign-in requires desktop OAuth setup."
            self.changed.emit()
            return
        self.cancelled = flag = Event()
        self.events = queue = SimpleQueue()
        provider = self.provider
        token = self.identity["access"] if disconnect else None
        def worker():
            try:
                if disconnect:
                    request("oauth2.googleapis.com","/revoke",{"token":token})
                    queue.put(("revoked",None))
                else:
                    queue.put(("login",provider.login(flag,queue)))
            except Exception:
                queue.put(("error",None))
        self.save_session = remember
        self.message = "Disconnecting…" if disconnect else "Waiting for Google in your system browser…"
        Thread(target=worker,daemon=True).start()
        self.poll.start()
        self.changed.emit()

    def receive(self):
        if not self.events or self.events.empty():
            return
        event,data = self.events.get()
        if event=="open":
            if not QDesktopServices.openUrl(QUrl(data)):
                self.cancel()
            return
        self.poll.stop()
        self.cancelled = self.events = None
        if event=="revoked":
            self.sign_out()
            return
        if event=="login" and data:
            self.message = ""
            self.activate(data)
            try:
                self.remember(self.save_session)
            except Exception:
                self.message = "Could not save this session."
        else:
            self.message = "Google request failed. Check connection or setup." if event=="error" else "Sign-in cancelled or timed out."
        self.changed.emit()

    def cancel(self):
        if self.cancelled:
            self.cancelled.set()
            self.cancelled = self.events = None
            self.poll.stop()
            self.message = "Request cancelled."
            self.changed.emit()

    def sign_out(self):
        self.cancel()
        self.expiry.stop()
        self.identity = None
        self.message = ""
        try:
            self.remember(False)
        except OSError:
            self.message = "Unable to remove saved session. Check folder permissions."
        self.changed.emit()

    def expired(self):
        self.sign_out()
        self.message = "Google session expired. Sign in again."
        self.changed.emit()
