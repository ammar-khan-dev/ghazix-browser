"""Controlled local synthetic comparison. No model pulls, remote services or user documents."""
import json
import time
import psutil
from http.client import HTTPConnection
from core import ROOT
from ghazi_ai.tasks import messages

MODEL = "qwen3:1.7b"
OUT = ROOT/"docs/day8a/model-lab.json"


def api(path,payload=None):
    c = HTTPConnection("127.0.0.1",11434,timeout=150)
    try:
        c.request("GET" if payload is None else "POST","/api/"+path,
                  None if payload is None else json.dumps(payload),{"Content-Type":"application/json"})
        response = c.getresponse()
        if response.status!=200:
            raise RuntimeError("Local API unavailable")
        return json.load(response)
    finally:
        c.close()


def main():
    assert MODEL in {m["name"] for m in api("tags")["models"] if not m.get("remote_host")}
    results = []
    variants = [(2,2048),(3,2048),(4,2048),(3,4096)]
    for i in range(3):
        for threads,ctx in variants[i:]+variants[:i]:
            prompt = messages("Chat","English","Explain a Python class in two sentences.",[],1000)
            data = dict(model=MODEL,stream=False,think=False,keep_alive="1m",messages=prompt,
                        options=dict(num_thread=threads,num_ctx=ctx,num_predict=128,num_gpu=0,seed=42,
                                     temperature=.35,repeat_penalty=1.12))
            cpu = psutil.cpu_percent(.5)
            start = time.monotonic()
            answer = api("chat",data)
            elapsed = time.monotonic()-start
            row = dict(run=i+1,threads=threads,context=ctx,seconds=round(elapsed,3),before_cpu=cpu,
                       cpu=psutil.cpu_percent(),load=round(answer["load_duration"]/1e9,3),
                       rate=round(answer["eval_count"]*1e9/answer["eval_duration"],2),
                       stop=answer.get("done_reason"),answer=answer["message"]["content"],
                       loaded_bytes=sum(m["size"] for m in api("ps")["models"] if m["name"]==MODEL))
            results.append(row)
            OUT.write_text(json.dumps(results,indent=2))
            print(i+1,threads,ctx,row["rate"],row["seconds"],flush=True)
    api("generate",dict(model=MODEL,keep_alive=0,stream=False))


if __name__=="__main__":
    main()

