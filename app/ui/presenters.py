"""Turn service results, notices and errors into display text. No Qt imports, so it is unit-testable."""
from __future__ import annotations

from app.i18n import tr, has
from app.services.errors import ServiceError


def error_text(exc: BaseException) -> str:
    if isinstance(exc, ServiceError):
        key = f"err.{exc.code}"
        return tr(key, **exc.details) if has(key) else exc.message
    return tr("err.unexpected")


def notice_text(notice) -> str:
    key = f"notice.{notice.code}"
    return tr(key) if has(key) else notice.message


def notices_text(notices) -> str:
    return "\n".join("• " + notice_text(n) for n in notices)


def method_label(method: str) -> str:
    return tr(f"m.{method}")


def scan_lines(report) -> list:
    pairs = [("text.zwc_chars", report.zwc), ("text.vs_chars", report.variation_selector), ("text.emoji_chars", report.emoji),
             ("text.homoglyphs", report.homoglyph), ("text.snow_lines", report.snow_lines)]
    return [tr("text.scan_line", name=tr(k), n=n) for k, n in pairs if n]


def zwc_visible(stego: str) -> str:
    """Original /demo rendering: make zero-width characters visible."""
    return stego.replace("\u200b", "·").replace("\u200c", "‹").replace("\u200d", "›")
