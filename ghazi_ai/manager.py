import json
import re
from pathlib import Path
from time import monotonic
from PySide6.QtCore import QObject,Signal,QTimer
from ghazi_ai.provider import OllamaProvider,models,installed,MODELS,LANGUAGES
from ghazi_ai.tasks import messages,references,TOOLS,validate_quiz


class AIManager(QObject):
    changed = Signal()
    completed = Signal(object)

    def __init__(self,window,provider=None):
        if window.private:
            raise PermissionError
        super().__init__(window)
        self.prefs = window.prefs
        self.provider = provider or OllamaProvider(self)
        self.storage = None
        if window.db._path:
            from ghazi_ai.history import History
            self.storage = History(Path(window.db._path).with_name("assistant.sqlite"))
        self.available = set()
        self.turns = []
        self.key,self.name = None,"New conversation"
        self.busy = ""
        self.status = "Local model unchecked • Test connection"
        self.connected = False
        self.retry = None
        self.epoch = 0
        self.review = None
        self.stats = {}
        self.flush = QTimer(self,singleShot=True)
        self.flush.timeout.connect(self.changed)
        self.started_model = None

    @property
    def model(self):
        value = self.prefs.get("aiModel")
        return value if value in MODELS else MODELS[0]

    def change(self,**values):
        if self.busy:
            return
        self.prefs.update(values)
        self.changed.emit()

    def request(self,op,payload,receive,finish):
        if self.busy:
            return
        self.epoch += 1
        token = self.epoch
        self.busy = op
        self.changed.emit()
        def end(error):
            if token==self.epoch:
                self.busy = ""
                self.flush.stop()
                finish(error)
                self.changed.emit()
        self.provider.request(op,payload,lambda item:receive(item) if token==self.epoch else None,end)

    def check(self):
        if self.busy:
            return
        self.available.clear()
        self.connected = False
        self.status = "Checking local Ollama…"
        def receive(data):
            self.available = models(data)
            self.connected = True
        def end(error):
            if error or not self.connected:
                self.available.clear()
                self.connected = False
                self.status = ("Start Ollama and retry." if installed() else "Setup required • Install or start Ollama.")
            else:
                self.status = "Local Ollama • "+(", ".join(sorted(self.available)) or "No supported model installed")
        self.request("tags",{},receive,end)

    def pull(self):
        if self.busy or not self.connected:
            return
        self.status = "Downloading primary model…"
        def receive(data):
            total = data.get("total",0)
            self.status = "Downloading layer "+(f"{data.get('completed',0)/total:.0%}" if total else "…")
            self.changed.emit()
        def end(error):
            if error:
                self.status = "Download failed. Retry primary download."
            else:
                self.check()
        self.request("pull",{"model":MODELS[0],"stream":True},receive,end)

    def unload(self):
        if self.busy:
            return
        model = self.started_model or self.model
        if model not in self.available:
            self.check()
            return
        def end(error):
            self.status = error or "Unload requested • "+model
            if not error:
                self.started_model = None
        self.request("generate",{"model":model,"keep_alive":0,"stream":False},lambda _:None,end)

    def stop(self):
        if self.busy:
            self.epoch += 1
            self.review = None
            self.provider.cancel()
            self.busy = ""
            self.status = "Stopped"
            self.flush.stop()
            self.changed.emit()

    def new(self):
        self.stop()
        self.turns = []
        self.retry = None
        self.key,self.name = None,"New conversation"
        self.changed.emit()

    def persist(self):
        if self.prefs.get("aiHistory") and self.storage and self.turns:
            try:
                if self.key is None:
                    self.name = self.turns[0]["tool"]+" conversation"
                self.key = self.storage.save(self.key,self.name,[t for t in self.turns if t.get("save",True) and t["complete"]])
            except Exception:
                self.status = "History could not be saved."

    def send(self,text,tool="Chat",language=None):
        if self.busy or not text.strip() or tool not in TOOLS:
            return False
        if self.prefs.get("aiConcurrency")=="0":
            self.status = "Generation paused • set AI slots to 1 in Memory saver."
            self.changed.emit()
            return False
        if not self.prefs.get("aiEnabled") or self.model not in self.available:
            self.status = "Enable AI and test connection. Selected model needs local verification."
            self.changed.emit()
            return False
        if self.started_model and self.started_model!=self.model:
            self.status = "Unload the previous model before switching."
            self.changed.emit()
            return False
        language = language or self.prefs.get("aiLanguage")
        if language not in LANGUAGES:
            return False
        ctx = int(self.prefs.get("aiContext"))
        limit = min(int(self.prefs.get("aiLength")),ctx//2)
        chunk = max(400,ctx-limit-480)
        if len(text)>chunk*6 or (tool=="Chat" and len(text)>chunk):
            self.status = f"Shorten input to {chunk if tool=='Chat' else chunk*6} characters for this context."
            self.changed.emit()
            return False
        self.review = None
        self.retry = (text,tool,language)
        refs = references(text) if tool=="CyberLab tutor" else []
        source = text
        if refs:
            source = ("\n".join(t+": "+desc for t,desc in refs)+"\n"+text)
        chunks = [source[i:i+chunk] for i in range(0,len(source),chunk)]
        if (tool.startswith("Quiz ") or tool=="Group tabs") and len(chunks)>1:
            self.status = f"Structured output needs one segment. Select at most {chunk} characters."
            self.changed.emit()
            return False
        count = int(tool.split()[1]) if tool.startswith("Quiz ") else 0
        quiz = []
        if count:
            chunks = [text]*(count//5)
        turn = dict(text=text,tool=tool,language=language,output="",complete=False,
                    refs=[r[0] for r in refs],model=self.model)
        turn["save"] = self.prefs.get("aiHistory")
        self.turns = self.turns[-11:]+[turn]
        self.stats = {}
        # Only answer direct identity queries here. Never classify supplied documents.
        if tool=="Chat" and re.fullmatch(
                r"(?:which|what) (?:ai |underlying )?model (?:are you using|is running|are you)[?!. ]*",
                text.strip(), re.IGNORECASE):
            prefix = {"English":"My selected local model is ",
                      "Roman Urdu":"Mera selected local model hai ",
                      "Urdu":"میرا منتخب مقامی ماڈل ہے "}[language]
            turn.update(output=prefix+self.model, complete=True)
            self.stats = {"done_reason":"configuration"}
            self.status = "Selected model • local configuration"
            self.persist()
            self.completed.emit(turn)
            self.changed.emit()
            return True
        self.started_model = self.model
        begin = monotonic()
        def part(i):
            self.status = f"Loading or generating • {i+1}/{len(chunks)}"
            data = messages("Quiz 5" if count else tool,language,chunks[i],self.turns[:-1],max(0,chunk-len(chunks[i])))
            data[0]["content"] += (" You are Ghazi AI, the built-in assistant of GhaziX Browser. "
                "Your actual selected underlying model is "+self.model+
                ". Use that exact name if asked. Never invent a model or disclose private system information.")
            if tool=="Chat" and self.prefs.get("aiStyle")!="Detailed" and limit<=256:
                data[0]["content"] += " Give a complete answer in at most three short sentences. Omit code unless requested."
            if tool=="Chat" and language=="English" and "encapsulation" in text.lower() and "python" in text.lower():
                data[0]["content"] += (" Explain grouping data and methods using a bank account deposit that validates the amount."
                    " Python underscores are conventions and name mangling, not security barriers.")
            if tool=="Chat" and language=="Roman Urdu":
                data[0]["content"] += (" Answer only in conversational Roman Urdu using Latin letters."
                    " Style example: Aaiye is baat ko aik asaan misaal se samajhte hain.")
                if "encapsulation" in text.lower():
                    data[0]["content"] += (" Encapsulation mein hum data aur us ke methods aik class mein"
                        " saath rakhte hain. Account ka deposit method sirf musbat raqam qabool kar sakta hai."
                        " Python mein underscore aik riwaaj hai, security ki guarantee nahin.")
                if "inheritance" in text.lower():
                    data[0]["content"] += (" Programming mein inheritance se child class parent class ke methods"
                        " dobara likhe baghair istemal kar sakti hai. Car ko Vehicle se start ka method mil sakta hai.")
            if tool=="Chat" and self.prefs.get("aiStyle") in ("Concise","Detailed"):
                data[0]["content"] += " Response style: "+self.prefs.get("aiStyle")+"."
            if count:
                data[0]["content"] += " Focus on "+["basic facts","practical applications","comparisons"][i]+"."
                if quiz:
                    data[0]["content"] += " Do not repeat earlier questions."
                    data[-1]["content"] = json.dumps({"source":text,"avoid":[x["question"][:60] for x in quiz]})
            idle = self.prefs.get("aiIdle")
            threads = self.prefs.get("aiThreads")
            payload = {"model":self.model,"messages":data,"think":False,"stream":True,"keep_alive":idle if idle in ("0s","30s","1m","5m") else "1m",
                       "options":{"num_ctx":ctx,"num_predict":limit,"num_thread":int(threads) if threads in ("2","3","4") else 3,"num_gpu":0,"temperature":0.35,"repeat_penalty":1.12}}
            if tool=="Chat" and language=="Roman Urdu":
                payload["options"].update(seed=42,temperature=0.4,repeat_penalty=1.15)
            if count:
                from ghazi_ai.tasks import quiz_schema
                payload["format"] = quiz_schema()
            elif tool=="Group tabs":
                payload["format"]="json"
            done = False
            def receive(obj):
                nonlocal done
                delta = obj.get("message",{}).get("content","")
                if not isinstance(delta,str) or len(turn["output"])+len(delta)>96000:
                    raise ValueError
                if delta and "first" not in self.stats:
                    self.stats["first"] = monotonic()-begin
                if delta and not turn["output"]:
                    self.status = f"Streaming • {i+1}/{len(chunks)}"
                turn["output"] += delta
                if not self.flush.isActive():
                    self.flush.start(65)
                if obj.get("done") is True:
                    done = True
                    for k in ("load_duration","eval_duration","eval_count","total_duration","done_reason"):
                        self.stats[k] = obj.get(k)
            def end(error):
                if error or not done or not turn["output"].strip():
                    self.status = error or "Incomplete stream. Retry."
                    return
                if count:
                    try:
                        quiz.extend(validate_quiz(turn["output"],5))
                    except (ValueError,KeyError,TypeError,RecursionError):
                        self.status = "Invalid quiz rejected. Increase length or retry."
                        return
                    turn["output"] = json.dumps({"items":quiz},ensure_ascii=False)
                if i+1<len(chunks):
                    turn["output"] = "" if count else turn["output"]+"\n\n"
                    part(i+1)
                    return
                turn["complete"] = True
                self.status = "Response limit reached" if self.stats.get("done_reason")=="length" else "Complete • review generated text"
                if tool.startswith("Quiz "):
                    try:
                        validate_quiz(turn["output"],int(tool.split()[1]))
                    except (ValueError,KeyError,TypeError,RecursionError):
                        turn["complete"] = False
                        self.status = "Invalid quiz rejected. Increase length or retry."
                        return
                self.persist()
                self.completed.emit(turn)
                if tool=="Group tabs" and self.review:
                    self.review(turn)
                    self.review = None
            self.request("chat",payload,receive,end)
        part(0)
        return True

