"""Extract Learn/Methods/Start/Capacity content from the ORIGINAL bot into app/content/*.json.

Telegram classes are stubbed only so the original modules can be imported; the text is copied verbatim.
Usage: python tools/port_learn.py /path/to/original/stegabot
"""
import json, pathlib, sys, types

root = pathlib.Path(sys.argv[1]).resolve()
out = pathlib.Path(__file__).resolve().parent.parent / "app" / "content"


class _Btn:
    def __init__(self, text, callback_data=None, **kw):
        self.text, self.callback_data = text, callback_data


tg = types.ModuleType("telegram"); tg.Update = object; tg.InlineKeyboardButton = _Btn
tg.InlineKeyboardMarkup = lambda rows: rows
tge = types.ModuleType("telegram.ext"); tge.ContextTypes = types.SimpleNamespace(DEFAULT_TYPE=object); tge.CallbackQueryHandler = object
sys.modules.update({"telegram": tg, "telegram.ext": tge})
sys.path.insert(0, str(root))
import ast
from handlers import learn, methods, start  # noqa: E402


def _capacity_text():
    """capacity_handler builds its text inline; read the literal without importing/running it."""
    tree = ast.parse((root / "handlers" / "capacity.py").read_text(encoding="utf-8"))
    for fn in ast.walk(tree):
        if isinstance(fn, ast.AsyncFunctionDef) and fn.name == "capacity_handler":
            for node in ast.walk(fn):
                if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "text":
                    return ast.literal_eval(node.value)
    raise RuntimeError("capacity text not found")


topics = {}
for key, t in learn.TOPICS.items():
    rows = [[(b.text, b.callback_data[len("learn_"):]) for b in row if (b.callback_data or "").startswith("learn_")] for row in t.get("buttons", [])]
    topics[key] = {"title": t["title"], "text": t["text"], "links": [r for r in rows if r]}
data = {
    "menu": learn.MAIN_MENU_TEXT,
    "pages": {k: {"title": k, "text": v, "links": []} for k, v in learn.MAIN_MENU.items()},
    "topics": topics,
    "methods": {k: {"name": v["name"], "desc": v["desc"]} for k, v in methods.METHOD_INFO.items()},
    "start": start.START_TEXT,
    "capacity": _capacity_text(),
}
(out / "learn_content.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
print("topics:", len(topics), "pages:", len(data["pages"]), "methods:", len(data["methods"]))
