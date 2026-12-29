from weakref import ref
from PySide6.QtCore import Qt, QTimer,QUrl
from PySide6.QtWidgets import QMessageBox,QComboBox
from PySide6.QtNetwork import QSslCertificate
from core.shield import host,warning,local,cleaned
from ui.library import confirm


PERMISSIONS = {"MediaVideoCapture":"Camera","MediaAudioCapture":"Microphone",
               "MediaAudioVideoCapture":"Camera and microphone","Geolocation":"Location",
               "Notifications":"Notifications","ClipboardReadWrite":"Clipboard","Popup":"Pop-up"}


def origin(url):
    if url.scheme() not in ("https","http") or not url.host():
        return ""
    clean = QUrl()
    clean.setScheme(url.scheme())
    clean.setHost(url.host())
    if url.port() not in (-1,443 if url.scheme()=="https" else 80):
        clean.setPort(url.port())
    return bytes(clean.toEncoded()).decode()


class PagePolicy:
    def __init__(self,tab):
        self._tab = ref(tab)
        self.engine = tab.owner.shield
        self.errors = {}
        page = tab.page()
        page.certificateError.connect(self.certificate)
        page.permissionRequested.connect(self.route)
        page.newWindowRequested.connect(self.popup)
        page.guard = self.navigation

    @property
    def tab(self):
        return self._tab()

    @tab.setter
    def tab(self,value):
        # Injected policies may have no Qt parent to own the supplied object.
        self._tab = lambda:value

    def certificate(self,error):
        error.rejectCertificate()
        if not error.isMainFrame():
            return
        details = [error.description()]
        chain = error.certificateChain()
        if chain:
            leaf = chain[0]
            details += ["Issuer: "+", ".join(leaf.issuerInfo(QSslCertificate.CommonName)),
                        "Valid from "+leaf.effectiveDate().toString()+" to "+leaf.expiryDate().toString()]
        self.errors = {origin(error.url()):"\n".join(details)}
        self.engine.activity.add("Certificate",host(error.url().host()),"Rejected certificate")

    def navigation(self,url,kind):
        self.errors = {}
        if url.scheme() not in ("https","http"):
            return True
        site = host(url.host())
        reason = warning(url)
        if reason and not confirm(self.tab,reason+"\n"+site+"\nLocal heuristic only. Continue?"):
            self.engine.activity.add("Warning",site,reason)
            return False
        prefs = self.engine.prefs
        link = kind.name in ("NavigationTypeLinkClicked","NavigationTypeTyped")
        if prefs.get("https") and url.scheme()=="http" and not local(url):
            self.engine.activity.add("HTTP",site,"Insecure navigation prevented")
            if link and confirm(self.tab,"HTTP is blocked for "+site+". Try HTTPS instead?"):
                secure = QUrl(url)
                secure.setScheme("https")
                if secure.port()==80:
                    secure.setPort(-1)
                QTimer.singleShot(0,self.tab,lambda:self.tab.setUrl(secure))
            elif not link:
                QMessageBox.warning(self.tab,"HTTPS only","Blocked insecure navigation to "+site)
            return False
        if prefs.get("clean") and link and not reason:
            target = cleaned(url)
            if target!=url:
                QTimer.singleShot(0,self.tab,lambda:self.tab.setUrl(target))
                return False
        return True

    def decide(self,url,kind,user=False):
        site = origin(url)
        if not site or kind not in PERMISSIONS:
            return False
        saved = self.engine.decisions()
        decision = saved.get(site+" "+kind)
        # A joint capture request must respect either individual device veto.
        if kind == "MediaAudioVideoCapture" and any(
            saved.get(site+" "+device) == "Block"
            for device in ("MediaAudioCapture", "MediaVideoCapture")
        ):
            decision = "Block"
        if decision is None and kind=="Popup":
            if user:
                return True
            decision = self.engine.prefs.get("popups")
        if not decision or decision=="Ask":
            if self.tab is not self.tab.owner.current() or not self.tab.isVisible():
                decision = "Block"
            else:
                box = QMessageBox(self.tab)
                box.setWindowTitle("Website permission")
                box.setTextFormat(Qt.PlainText)
                box.setText(site+"\n\nAllow "+PERMISSIONS[kind]+"?")
                duration = QComboBox()
                duration.addItems(["Once","Session","10 minutes","1 hour","Remember"])
                duration.setAccessibleName("Allow duration • Remember also saves a block")
                box.setInformativeText("Duration applies to Allow. Choose Remember to save a block. Existing streams may continue.")
                grid = box.layout()
                grid.addWidget(duration,grid.rowCount(),0,1,grid.columnCount())
                yes = box.addButton("Allow",QMessageBox.AcceptRole)
                no = box.addButton("Block",QMessageBox.RejectRole)
                box.setDefaultButton(no)
                box.exec()
                decision = "Allow" if box.clickedButton()==yes else "Block"
                choice = duration.currentText()
                if choice=="Remember":
                    self.engine.remember(site,kind,decision)
                elif decision=="Allow" and choice!="Once":
                    self.engine.remember(site,kind,choice)
                box.deleteLater()
        if decision!="Allow":
            self.engine.activity.add("Denied",host(url.host()),PERMISSIONS[kind])
        return decision=="Allow"

    def route(self,request):
        kind = request.permissionType().name
        if kind in ("MediaAudioCapture","MediaVideoCapture","MediaAudioVideoCapture",
                    "DesktopVideoCapture","DesktopAudioVideoCapture"):
            if request.isValid():
                request.deny()
            self.engine.activity.add("Denied",host(request.origin().host()),"Capture unavailable on this device")
            if self.tab and self.tab.isVisible():
                self.tab.owner.notice.setText("Capture blocked • camera, microphone and desktop capture unavailable.")
                self.tab.owner.notice.show()
            return
        self.permission(request)

    def permission(self,request):
        allowed = self.decide(request.origin(),request.permissionType().name)
        if request.isValid():
            request.grant() if allowed else request.deny()

    def popup(self,request):
        if self.decide(self.tab.url(),"Popup",request.isUserInitiated()):
            request.openIn(self.tab.owner.new_tab(blank=True).page())
