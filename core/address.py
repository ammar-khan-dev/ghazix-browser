import re
from urllib.parse import quote_plus
from PySide6.QtCore import QUrl, Signal


ENGINES = {"Google":"https://www.google.com/search", "Bing":"https://www.bing.com/search",
           "DuckDuckGo":"https://duckduckgo.com/", "Brave Search":"https://search.brave.com/search"}


def destination(text, search=True, engine="Google"):
    text = text.strip()
    if not text:
        raise ValueError
    explicit = text.lower().startswith(("https://", "http://"))
    host = re.split(r"[/?:#]", text)[0]
    local = re.match(r"^(localhost|\[[0-9a-f:]+\])(:\d+)?(/|$)", text, re.I)
    if not explicit and not local and re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", text) and not re.match(r"^[^/ ]+\.\w+:\d+(/|$)", text):
        raise ValueError
    if explicit or local or ("." in host and not re.search(r"\s", text)):
        prefix = "" if explicit else ("http://" if local else "https://")
        url = QUrl(prefix + text)
        if url.isValid() and url.host() and not url.userInfo() and "\\" not in text:
            return url
        raise ValueError
    if search:
        return QUrl(ENGINES.get(engine, ENGINES["Google"]) + "?q=" + quote_plus(text))
    raise ValueError


