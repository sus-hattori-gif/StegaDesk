"""Learn-center content, ported verbatim from the Telegram bot (see tools/port_learn.py).

Telegram Markdown is converted to HTML for QTextBrowser, and bot command names (/encode ...)
are mapped to the matching desktop pages so the original text stays accurate.
"""
from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path

from app.i18n import tr

_PATH = Path(__file__).with_name("learn_content.json")

# command -> (page key, action key); resolved through tr() at render time
_COMMANDS = {
    "encode": ("nav.text", "c.encode"), "decode": ("nav.text", "c.decode"), "detect": ("nav.text", "c.scan"),
    "imgencode": ("nav.image", "c.encode"), "imgdecode": ("nav.image", "c.decode"), "imgdetect": ("nav.image", "c.scan"),
    "audioencode": ("nav.audio", "c.encode"), "audiodecode": ("nav.audio", "c.decode"), "audiodetect": ("nav.audio", "c.scan"),
    "demo": ("nav.learn", "learn.demo"), "imgdemo": ("nav.learn", "learn.demo"), "learn": ("nav.learn", "learn.topics"),
    "methods": ("nav.learn", "learn.methods"), "capacity": ("nav.learn", "learn.capacity"), "encrypt": ("nav.settings", "c.password"),
}
_CMD_RE = re.compile(r"(?<![\w/])/(" + "|".join(sorted(_COMMANDS, key=len, reverse=True)) + r")\b(?:\s+on\|off)?")


@lru_cache(maxsize=1)
def load() -> dict:
    return json.loads(_PATH.read_text(encoding="utf-8"))


def map_commands(text: str) -> str:
    def repl(m):
        page, action = _COMMANDS[m.group(1)]
        return f"{tr(page)} › {tr(action)}"
    return _CMD_RE.sub(repl, text)


def md_to_html(text: str) -> str:
    """Telegram 'Markdown' subset used by the bot: *bold*, `code`, ```blocks```."""
    text = map_commands(text)
    parts = re.split(r"(```.*?```)", text, flags=re.S)
    out = []
    for part in parts:
        if part.startswith("```") and part.endswith("```"):
            out.append("<pre>" + html.escape(part[3:-3].strip("\n")) + "</pre>")
            continue
        esc = html.escape(part)
        esc = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", esc)
        esc = re.sub(r"\*([^*\n]+)\*", r"<b>\1</b>", esc)
        out.append(esc.replace("\n", "<br>"))
    return "".join(out)


def topic_keys() -> list:
    d = load()
    return list(d["pages"]) + list(d["topics"])


def get_topic(key: str) -> dict:
    d = load()
    t = d["pages"].get(key) or d["topics"][key]
    title = t.get("title") if key in d["topics"] else {"what": "📖 What is Steganography?", "history": "📜 History of Steganography"}.get(key, key)
    return {"key": key, "title": title, "html": md_to_html(t["text"]), "links": t.get("links", [])}
