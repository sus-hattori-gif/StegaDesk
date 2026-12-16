"""Image steganography service (standard LSB, secure LSB, legacy encrypted-payload decode).

Core algorithms in ``stegano.image_lsb`` / ``stegano.image_lsb_secure`` are called unchanged.
Added here: input validation, size limits, safe output writing (temp file + atomic replace),
round-trip verification before the output is committed, and the bot's decode order
(standard first, then secure with password, plus the legacy ``crypto.py``-encrypted payload).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.logging_setup import get_logger
from app.services.errors import ServiceError
from app.services.files import require_file, check_output_path
from app.services.text_service import Notice, looks_encrypted
from app.settings import Settings
from stegano.crypto import decrypt_secret
from stegano.image_lsb import capacity_lsb, encode_lsb, decode_lsb
from stegano.image_lsb_secure import encode_lsb_secure, decode_lsb_secure

log = get_logger("image")
_LOSSY = {"JPEG", "WEBP", "MPO"}


@dataclass
class ImageInfo:
    path: str
    width: int
    height: int
    mode: str
    format: str | None
    has_alpha: bool
    capacity_chars: dict = field(default_factory=dict)  # standard mode, depth -> chars (what the bot showed)


@dataclass
class ImageEncodeResult:
    output_path: str
    secret_bytes: int
    depth: int
    secure: bool
    verified: bool
    notices: list = field(default_factory=list)


@dataclass
class ImageDecodeResult:
    found: bool
    mode: str | None = None  # "standard" | "secure"
    message: str = ""
    looks_encrypted: bool = False
    decrypted: bool = False
    needs_password: bool = False
    notices: list = field(default_factory=list)


@dataclass
class ImageScanReport:
    info: ImageInfo
    standard_data_found: bool
    message_length: int = 0
    preview: str = ""
    notices: list = field(default_factory=list)


def inspect_image(path, settings: Settings | None = None) -> ImageInfo:
    settings = settings or Settings()
    p = require_file(path, settings.max_input_file_mb)
    try:
        with Image.open(p) as im:
            w, h, mode, fmt = im.width, im.height, im.mode, im.format
            im.verify()
    except Image.DecompressionBombError:
        raise ServiceError("image_too_large", "The image is too large to process safely.")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ServiceError("unsupported_image", "This file is not a readable image (corrupted or unsupported format).")
    if w * h > settings.max_image_megapixels * 1_000_000:
        raise ServiceError("image_too_large", f"The image is larger than {settings.max_image_megapixels} megapixels.",
                           limit_mp=settings.max_image_megapixels)
    caps = {}
    try:
        for d in (1, 2, 3):
            caps[d] = capacity_lsb(str(p), depth=d)["capacity_chars"]
    except Exception:
        raise ServiceError("unsupported_image", "This image cannot be read for steganography.")
    return ImageInfo(str(p), w, h, mode, fmt, mode == "RGBA", caps)


def secure_capacity_estimate(info: ImageInfo, depth: int, use_alpha: bool = False) -> int:
    """Approximate max plaintext bytes in secure mode (worst case: no compression benefit).

    The secure blob is a Fernet token stored as text (base64), so it is ~4/3 larger than the secret
    plus fixed overhead, and 20 metadata bytes sit at the start.
    """
    channels = 4 if (use_alpha and info.has_alpha) else 3
    usable = (info.width * info.height * channels * depth - 160) // 8

    def blob_chars(n: int) -> int:
        pt = n + 6
        raw = 1 + 8 + 16 + (pt // 16 + 1) * 16 + 32
        return 4 * ((raw + 2) // 3)

    if usable <= 0 or blob_chars(0) > usable:
        return 0
    lo, hi = 0, usable
    while lo < hi:
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if blob_chars(mid) <= usable else (lo, mid - 1)
    return lo


def encode_image(cover_path, secret: str, output_path, depth: int = 1, secure: bool = False,
                 password: str | None = None, compress: bool = True, use_alpha: bool = False,
                 overwrite: bool = False, settings: Settings | None = None) -> ImageEncodeResult:
    settings = settings or Settings()
    if depth not in (1, 2, 3):
        raise ServiceError("bad_depth", "LSB depth must be 1, 2 or 3.")
    if not secret:
        raise ServiceError("empty_secret", "The secret message is empty.")
    size = len(secret.encode("utf-8"))
    if size > settings.max_secret_bytes:
        raise ServiceError("secret_too_long", f"Secret too long ({size} bytes). Max: {settings.max_secret_bytes} bytes.",
                           size=size, limit=settings.max_secret_bytes)
    if secure and not password:
        raise ServiceError("password_required", "Secure mode needs a password.")
    inspect_image(cover_path, settings)
    out = check_output_path(output_path, overwrite, inputs=[cover_path], required_suffix=".png")

    tmp = out.with_name(f".{out.stem}.stegadesk-tmp.png")
    try:
        try:
            if secure:
                encode_lsb_secure(str(cover_path), secret, str(tmp), passphrase=password, depth=depth,
                                  compress=compress, use_alpha=use_alpha)
            else:
                encode_lsb(str(cover_path), secret, str(tmp), depth=depth, compress=compress, use_alpha=use_alpha)
        except ValueError as e:
            raise ServiceError("secret_too_big_for_image", str(e))
        except ServiceError:
            raise
        except Exception:
            raise ServiceError("image_error", "The image could not be processed (it may be corrupted).")

        try:
            back = decode_lsb_secure(str(tmp), password) if secure else decode_lsb(str(tmp))
        except Exception:
            back = None
        if back != secret:
            raise ServiceError("verify_failed", "Round-trip verification failed; the output was not saved.")
        os.replace(tmp, out)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    log.info("image encode secure=%s depth=%d secret_bytes=%d", secure, depth, size)
    return ImageEncodeResult(str(out), size, depth, secure, True)


def _lossy_notice(info: ImageInfo):
    if info.format in _LOSSY:
        return Notice("lossy_format", "This image is in a lossy format; compression destroys hidden LSB data. Use the original PNG.")
    return None


def decode_image(path, password: str | None = None, settings: Settings | None = None) -> ImageDecodeResult:
    info = inspect_image(path, settings)
    notices = []
    n = _lossy_notice(info)
    if n:
        notices.append(n)

    try:
        standard = decode_lsb(info.path)
    except Exception:
        standard = ""
    if standard:
        hint = looks_encrypted(standard)
        if password and hint:
            try:
                return ImageDecodeResult(True, "standard", decrypt_secret(standard, password), hint, True, False, notices)
            except Exception:
                raise ServiceError("wrong_password", "Wrong password, or the hidden message is not encrypted.")
        return ImageDecodeResult(True, "standard", standard, hint, False, False, notices)

    if not password:
        return ImageDecodeResult(False, None, needs_password=True, notices=notices)
    try:
        message = decode_lsb_secure(info.path, password)
    except ValueError:
        raise ServiceError("wrong_password_or_no_data", "Decryption failed: wrong password or no hidden message in this image.")
    except Exception:
        raise ServiceError("image_error", "The image could not be processed (it may be corrupted).")
    log.info("image decode mode=secure")
    return ImageDecodeResult(True, "secure", message, notices=notices)


def scan_image(path, settings: Settings | None = None) -> ImageScanReport:
    info = inspect_image(path, settings)
    notices = [Notice("secure_undetectable", "Secure-mode images have no header and cannot be detected without the password.")]
    n = _lossy_notice(info)
    if n:
        notices.append(n)
    try:
        standard = decode_lsb(info.path)
    except Exception:
        standard = ""
    return ImageScanReport(info, bool(standard), len(standard), standard[:100], notices)
