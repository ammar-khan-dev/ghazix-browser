"""Small noninteractive Markdown subset. No links, images or raw HTML."""
import html
import re


def markdown(text):
    parts = []
    for index,part in enumerate(text.split("```")):
        value = html.escape(part)
        if index%2:
            value = re.sub(r"^[\w+#.-]{1,24}\n","",value)
            parts.append('<pre style="color:#ffe3e6">'+value+'</pre>')
        else:
            value = re.sub(r"\*\*([^*\n]+)\*\*",r"<b>\1</b>",value)
            value = re.sub(r"`([^`\n]+)`",r"<code>\1</code>",value)
            value = re.sub(r"(?m)^#{1,4} (.+)$",r"<b>\1</b>",value)
            parts.append(value.replace("\n","<br>"))
    return "".join(parts)
