"""Strict, declarative, user-verified CC0 hostname imports. No network fetch."""
from datetime import datetime,timezone
import json
import re

MAX_BYTES = 256*1024


def unique(pairs):
    result = dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError
    return result


def validate(text):
    if not isinstance(text,str) or len(text.encode())>MAX_BYTES:
        raise ValueError
    data = json.loads(text,object_pairs_hook=unique)
    if not isinstance(data,dict) or set(data)!={"license","source","version","scope","ads","trackers"}:
        raise ValueError
    if data["license"]!="CC0-1.0" or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",data["version"]):
        raise ValueError
    for key in ("source","scope"):
        if not isinstance(data[key],str) or not 1<=len(data[key])<=500 or not data[key].isprintable():
            raise ValueError
    for key in ("ads","trackers"):
        names = data[key]
        if type(names)!=list or not 1<=len(names)<=5000 or len(set(names))!=len(names):
            raise ValueError
        for name in names:
            if len(name)>253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",name):
                raise ValueError
    return data


def apply_update(engine,text):
    rules = validate(text)
    if not engine.ready:
        raise ValueError
    old = engine.raw
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    engine.prefs.update({"previousRules":old,"localRules":text,"ruleTime":stamp})
    engine.install(text,rules)
    engine.activity.add("Settings","","Filter list changed")

