"""Tiny translation layer: tr("key", **fmt). English is the fallback for missing Persian keys."""
from app.i18n.strings import EN, FA

LANGUAGES = {"en": EN, "fa": FA}
_current = "en"


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGES else "en"


def get_language() -> str:
    return _current


def is_rtl(code: str | None = None) -> bool:
    return (code or _current) == "fa"


def has(key: str) -> bool:
    return key in EN


def tr(key: str, **kw) -> str:
    s = LANGUAGES[_current].get(key) or EN.get(key) or key
    try:
        return s.format(**kw) if kw else s
    except (KeyError, IndexError, ValueError):
        return s
