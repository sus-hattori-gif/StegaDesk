"""Text steganography service: everything the Telegram handlers did around the core algorithms.

The algorithms in ``stegano/`` are called unchanged. This layer adds (all UI-free):
  * the capacity guard the bot ran before every encode,
  * size limits (configurable, original defaults),
  * round-trip verification,
  * optional password encryption of the secret (D2: same ``stegano.crypto`` scheme),
  * Persian/zero-width warnings and opt-in strict ZWC decoding (D1),
  * emoji unrecoverable-secret guard (D5),
  * homoglyph trailing-NUL cleanup for display/verification (D4),
  * manual method override and "all matching methods" display (D8).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.services.errors import ServiceError
from app.settings import Settings
from app.logging_setup import get_logger
from stegano.acrostic import encode_acrostic, decode_acrostic
from stegano.crypto import encrypt_secret, decrypt_secret
from stegano.detect import ZWC_CHARS, CYRILLIC_LOOKALIKES, VS_BASIC, VS_EXTENDED, detect_method
from stegano.emoji import encode_emoji, decode_emoji, EMOJI_INDEX, EMOJI_POOL
from stegano.homoglyph import encode_homoglyph, decode_homoglyph
from stegano.snow import encode_snow, decode_snow
from stegano.utils import capacity_check
from stegano.variation_selector import encode_vs, decode_vs
from stegano.zwc import encode_zwc, decode_zwc, ZWC_0, ZWC_1, ZWC_SEP

log = get_logger("text")

METHODS = ("zwc", "snow", "acrostic", "homoglyph", "variation_selector", "emoji")
NEEDS_COVER = ("zwc", "snow", "homoglyph", "variation_selector")
METHOD_NAMES = {
    "zwc": "Zero-Width Characters",
    "snow": "Whitespace/SNOW",
    "acrostic": "Acrostic",
    "homoglyph": "Unicode Homoglyph",
    "variation_selector": "Unicode Variation Selector",
    "emoji": "Emoji Steganography",
}
_ENCODERS = {"zwc": encode_zwc, "snow": encode_snow, "homoglyph": encode_homoglyph, "variation_selector": encode_vs}
_ZWC_STREAM = {ZWC_0, ZWC_1, ZWC_SEP}
_MIN_ZWC_RUN = 15  # one byte = 8 bit chars + 7 separators
_FERNET_B64_PREFIX = "Z0FBQUFB"  # base64("gAAAAA"): every Fernet token, wrapped once more by crypto.encrypt_secret
_EMOJI_BAD_INDEXES = {i for i, e in EMOJI_POOL.items() if len(e) > 1}  # pool emoji that are 2 code points


@dataclass(frozen=True)
class Notice:
    code: str
    message: str


@dataclass
class EncodeResult:
    stego: str
    method: str
    encrypted: bool
    needed_bits: int | None = None
    capacity_bits: int | None = None
    utilization: float | None = None
    verified: bool = False
    notices: list = field(default_factory=list)


@dataclass
class DecodeResult:
    found: bool
    method: str | None
    message: str = ""
    candidates: list = field(default_factory=list)
    decrypted: bool = False
    looks_encrypted: bool = False
    notices: list = field(default_factory=list)


@dataclass
class ScanReport:
    zwc: int = 0
    variation_selector: int = 0
    emoji: int = 0
    homoglyph: int = 0
    snow_lines: int = 0

    @property
    def clean(self) -> bool:
        return not (self.zwc or self.variation_selector or self.emoji or self.homoglyph or self.snow_lines)


# ----------------------------------------------------------------------------- helpers

def _is_vs(ch: str) -> bool:
    o = ord(ch)
    return o in VS_BASIC or o in VS_EXTENDED


def _snow_lines(text: str) -> int:
    return sum(1 for line in text.split("\n") if line.endswith("\t") or line.endswith("  "))


def longest_zwc_run(text: str) -> str:
    best = cur = ""
    for ch in text:
        if ch in _ZWC_STREAM:
            cur += ch
            if len(cur) > len(best):
                best = cur
        else:
            cur = ""
    return best


def looks_encrypted(message: str) -> bool:
    """Hint only: payload has the shape produced by stegano.crypto.encrypt_secret."""
    return message.startswith(_FERNET_B64_PREFIX)


def _norm(s: str) -> str:
    return s.rstrip("\x00").strip()


def _decode_zwc(text: str, strict: bool) -> str:
    if strict:
        run = longest_zwc_run(text)
        return decode_zwc(run) if len(run) >= _MIN_ZWC_RUN else ""
    return decode_zwc(text)


def emoji_unrecoverable_bytes(payload: str) -> bool:
    """True if the emoji method would produce output its own decoder cannot read back (finding #3)."""
    return any((b >> 2) in _EMOJI_BAD_INDEXES for b in payload.encode("utf-8"))


# ----------------------------------------------------------------------------- capacity / detection

def text_capacity(method: str, cover: str = "") -> dict:
    """Capacity in the unit the original bot reported (bits for most methods)."""
    if method not in METHODS:
        raise ServiceError("unknown_method", "Unknown method.")
    if method == "acrostic":
        return {"unit": "chars", "capacity": len(cover.split()) if cover else None, "note": "1 char per generated word (A-Z only)"}
    if method == "emoji":
        return {"unit": "bytes", "capacity": 200, "note": "up to 200 emoji (~1 byte each)"}
    bits = capacity_check(cover, "", method)["capacity_bits"]
    return {"unit": "bytes", "capacity": bits // 8, "bits": bits}


def detect_all(text: str, strict_zwc: bool = False) -> list:
    """Every method whose detector matches, in the original priority order (additive, D8)."""
    found = []
    if strict_zwc:
        if len(longest_zwc_run(text)) >= _MIN_ZWC_RUN:
            found.append("zwc")
    elif any(c in ZWC_CHARS for c in text):
        found.append("zwc")
    if any(_is_vs(c) for c in text):
        found.append("variation_selector")
    if sum(1 for c in text if c in EMOJI_INDEX) >= 2:
        found.append("emoji")
    if any(c in CYRILLIC_LOOKALIKES for c in text):
        found.append("homoglyph")
    if any(l.endswith("\t") or (l.endswith("  ") and len(l.rstrip()) < len(l)) for l in text.split("\n")):
        found.append("snow")
    return found


def scan_text(text: str) -> ScanReport:
    """/detect equivalent. Original counted ZWC, homoglyph and SNOW; VS and emoji are added."""
    text = text.replace("\r\n", "\n")
    return ScanReport(
        zwc=sum(1 for c in text if c in ZWC_CHARS),
        variation_selector=sum(1 for c in text if _is_vs(c)),
        emoji=sum(1 for c in text if c in EMOJI_INDEX),
        homoglyph=sum(1 for c in text if c in CYRILLIC_LOOKALIKES),
        snow_lines=_snow_lines(text),
    )


# ----------------------------------------------------------------------------- encode

def encode_text(method: str, secret: str, cover: str = "", password: str | None = None,
                settings: Settings | None = None, force: bool = False) -> EncodeResult:
    settings = settings or Settings()
    if method not in METHODS:
        raise ServiceError("unknown_method", "Unknown method.")
    if not secret:
        raise ServiceError("empty_secret", "The secret message is empty.")
    secret_bytes = len(secret.encode("utf-8"))
    if secret_bytes > settings.max_secret_bytes:
        raise ServiceError("secret_too_long", f"Secret too long ({secret_bytes} bytes). Max: {settings.max_secret_bytes} bytes.",
                           size=secret_bytes, limit=settings.max_secret_bytes)
    needs_cover = method in NEEDS_COVER
    if needs_cover:
        if not cover.strip():
            raise ServiceError("empty_cover", "This method needs a cover text.")
        if len(cover) > settings.max_cover_chars:
            raise ServiceError("cover_too_long", f"Cover text too long ({len(cover)} chars). Max: {settings.max_cover_chars}.",
                               size=len(cover), limit=settings.max_cover_chars)
        cover = cover.replace("\r\n", "\n").replace("\r", "\n")

    encrypted = bool(password)
    if encrypted and method == "acrostic":
        raise ServiceError("acrostic_no_encryption",
                           "Acrostic can only carry letters A-Z, so it cannot carry an encrypted payload. Choose another method.")
    payload = encrypt_secret(secret, password) if encrypted else secret

    notices: list = []
    if method == "zwc" and any(c in ZWC_CHARS for c in cover):
        notices.append(Notice("cover_has_zero_width",
                              "The cover already contains zero-width characters (for example the Persian half-space/ZWNJ). "
                              "The receiver must enable 'strict ZWC decode'; consider another method."))
    if method == "variation_selector" and any(_is_vs(c) for c in cover):
        notices.append(Notice("cover_has_vs", "The cover already contains variation selectors (for example from emoji). Decoding may include extra data."))
    if method == "homoglyph" and any(c in CYRILLIC_LOOKALIKES for c in cover):
        notices.append(Notice("cover_has_cyrillic", "The cover already contains Cyrillic look-alike letters, which will be read as hidden bits."))

    needed_bits = capacity_bits = util = None
    if method == "acrostic":
        stego = encode_acrostic(payload)
        if stego is None:
            raise ServiceError("acrostic_charset", "Acrostic can only encode the letters A-Z (no spaces, digits or Persian).")
    elif method == "emoji":
        if emoji_unrecoverable_bytes(payload) and not force:
            raise ServiceError("emoji_unrecoverable",
                               "This secret contains characters the emoji method cannot decode back (a limitation of the original format). "
                               "Use another method, or enable encryption, or encode anyway.")
        if emoji_unrecoverable_bytes(payload):
            notices.append(Notice("emoji_unrecoverable", "Encoded anyway: this output will NOT decode back correctly."))
        try:
            stego = encode_emoji(payload)
        except ValueError as e:
            raise ServiceError("emoji_too_long", str(e))
    else:
        cap = capacity_check(cover, payload, method)
        needed_bits, capacity_bits, util = cap["needed_bits"], cap["capacity_bits"], cap["utilization"]
        if not cap["enough"]:
            raise ServiceError("cover_too_short",
                               f"Cover text too short: need {needed_bits} bits, capacity {capacity_bits} bits.",
                               needed_bits=needed_bits, capacity_bits=capacity_bits)
        stego = _ENCODERS[method](cover, payload)

    verified = _verify(method, stego, payload, secret, strict_ok=False)
    if not verified and method == "zwc" and _verify(method, stego, payload, secret, strict_ok=True):
        verified = True
        notices.append(Notice("needs_strict_zwc", "Decodes correctly only with 'strict ZWC decode' enabled on the receiving side."))
    if not verified:
        notices.append(Notice("verify_failed", "Round-trip verification failed: the hidden message may not decode correctly."))
    log.info("encode method=%s secret_bytes=%d encrypted=%s verified=%s", method, secret_bytes, encrypted, verified)
    return EncodeResult(stego, method, encrypted, needed_bits, capacity_bits, util, verified, notices)


def _verify(method: str, stego: str, payload: str, secret: str, strict_ok: bool) -> bool:
    try:
        if method == "acrostic":
            return decode_acrostic(stego) == payload.upper()
        if method == "emoji":
            return decode_emoji(stego) == payload
        if method == "zwc":
            return _norm(_decode_zwc(stego, strict_ok)) == payload.strip()
        decoder = {"snow": decode_snow, "homoglyph": decode_homoglyph, "variation_selector": decode_vs}[method]
        return _norm(decoder(stego)) == payload.strip()
    except Exception:
        return False


# ----------------------------------------------------------------------------- decode

def decode_text(text: str, method: str = "auto", password: str | None = None,
                settings: Settings | None = None) -> DecodeResult:
    settings = settings or Settings()
    if not text:
        raise ServiceError("empty_input", "Nothing to decode.")
    text = text.replace("\r\n", "\n")  # CRLF would hide SNOW's trailing whitespace behind a \r
    strict = settings.strict_zwc_decode
    candidates = detect_all(text, strict_zwc=strict)
    notices: list = []

    if method == "auto":
        chosen = (candidates[0] if candidates else None) if strict else detect_method(text)
        if chosen is None:
            return DecodeResult(False, None, candidates=candidates)
        if len(candidates) > 1:
            notices.append(Notice("multiple_candidates", "More than one method matches; showing the first. Pick another method manually if the result looks wrong."))
    elif method in METHODS:
        chosen = method
    else:
        raise ServiceError("unknown_method", "Unknown method.")

    if chosen == "zwc":
        raw = _decode_zwc(text, strict)
    elif chosen == "snow":
        raw = decode_snow(text)
    elif chosen == "homoglyph":
        raw = decode_homoglyph(text).rstrip("\x00")
    elif chosen == "variation_selector":
        raw = decode_vs(text)
    elif chosen == "emoji":
        raw = decode_emoji(text)
    else:
        raw = decode_acrostic(text)

    if not raw.strip("\x00"):  # empty, or only NULs (e.g. ordinary Persian ZWNJs read as zero bits)
        if chosen == "zwc" and any(c in ZWC_CHARS for c in text):
            notices.append(Notice("zwc_no_payload", "Zero-width characters were found but they do not form a hidden message (Persian text uses ZWNJ normally)."))
        return DecodeResult(False, chosen, candidates=candidates, notices=notices)

    hint = looks_encrypted(raw)
    decrypted = False
    if password:
        try:
            raw = decrypt_secret(raw, password)
            decrypted = True
        except Exception:
            raise ServiceError("wrong_password", "Wrong password, or the hidden message is not encrypted.")
    log.info("decode method=%s decrypted=%s", chosen, decrypted)
    return DecodeResult(True, chosen, raw, candidates, decrypted, hint and not decrypted, notices)
