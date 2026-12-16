"""Audio LSB service (16-bit PCM WAV). Core algorithms in ``stegano.audio_lsb`` are called unchanged.

Added here: WAV validation (D3), stereo->mono confirmation, size/capacity guard, safe output writing,
round-trip verification, and a decode/scan check that does not inherit the original
``has_audio_data`` false negative for long non-ASCII (e.g. Persian) messages (finding D9).
"""
from __future__ import annotations

import os
import warnings
from dataclasses import dataclass, field

import numpy as np
from scipy.io import wavfile

from app.logging_setup import get_logger
from app.services.errors import ServiceError
from app.services.files import require_file, check_output_path
from app.services.text_service import Notice
from app.settings import Settings
from stegano.audio_lsb import encode_audio, decode_audio, has_audio_data, audio_capacity

log = get_logger("audio")


@dataclass
class AudioInfo:
    path: str
    sample_rate: int
    channels: int
    dtype: str
    duration: float
    capacity_bytes: int
    supported: bool
    reason: str = ""


@dataclass
class AudioEncodeResult:
    output_path: str
    secret_bytes: int
    capacity_bytes: int
    verified: bool
    downmixed: bool
    notices: list = field(default_factory=list)


@dataclass
class AudioDecodeResult:
    found: bool
    message: str = ""
    notices: list = field(default_factory=list)


@dataclass
class AudioScanReport:
    info: AudioInfo
    data_found: bool
    notices: list = field(default_factory=list)


_DTYPE_REASON = {
    "uint8": "8-bit WAV is not supported (the original method would corrupt the audio). Convert to 16-bit PCM first.",
    "int32": "24/32-bit WAV is not supported (the original method would truncate the audio). Convert to 16-bit PCM first.",
    "float32": "Floating-point WAV is not supported (the original method would silence the audio). Convert to 16-bit PCM first.",
    "float64": "Floating-point WAV is not supported (the original method would silence the audio). Convert to 16-bit PCM first.",
}


def _problem(info: "AudioInfo") -> tuple:
    """(error code, message) for an unusable file."""
    if info.dtype == "int16":
        return "audio_too_short", info.reason
    return "unsupported_wav_format", info.reason


def _read(path):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return wavfile.read(str(path))
    except Exception:
        raise ServiceError("unsupported_wav", "This is not a readable PCM WAV file (corrupted, compressed or unsupported).")


def inspect_audio(path, settings: Settings | None = None) -> AudioInfo:
    settings = settings or Settings()
    p = require_file(path, settings.max_input_file_mb)
    sr, data = _read(p)
    channels = 1 if data.ndim == 1 else data.shape[1]
    dtype = str(data.dtype)
    supported = dtype == "int16"
    reason = "" if supported else _DTYPE_REASON.get(dtype, f"Unsupported sample format ({dtype}). Convert to 16-bit PCM.")
    if len(data) < 64:
        supported, reason = False, "The audio is too short to hold hidden data."
    cap = audio_capacity(str(p)) if supported else 0
    return AudioInfo(str(p), int(sr), channels, dtype, len(data) / sr if sr else 0.0, cap, supported, reason)


def encode_audio_file(input_path, secret: str, output_path, overwrite: bool = False,
                      accept_mono_downmix: bool = False, settings: Settings | None = None) -> AudioEncodeResult:
    settings = settings or Settings()
    if not secret:
        raise ServiceError("empty_secret", "The secret message is empty.")
    info = inspect_audio(input_path, settings)
    if not info.supported:
        code, msg = _problem(info)
        raise ServiceError(code, msg, dtype=info.dtype)
    notices = []
    downmixed = info.channels > 1
    if downmixed:
        if not accept_mono_downmix:
            raise ServiceError("stereo_needs_confirmation",
                               "This file has more than one channel. The original method keeps only the first channel and "
                               "writes a mono file. Confirm to continue.", channels=info.channels)
        notices.append(Notice("downmixed", "Only the first channel was kept; the output is mono (original behaviour)."))
    size = len(secret.encode("utf-8"))
    if size > info.capacity_bytes:
        raise ServiceError("secret_too_big_for_audio",
                           f"Secret too long! {size:,} bytes > {info.capacity_bytes:,} bytes capacity.",
                           size=size, capacity=info.capacity_bytes)
    out = check_output_path(output_path, overwrite, inputs=[input_path], required_suffix=".wav")

    tmp = out.with_name(f".{out.stem}.stegadesk-tmp.wav")
    try:
        try:
            encode_audio(info.path, secret, str(tmp))
        except ValueError as e:
            raise ServiceError("secret_too_big_for_audio", str(e))
        except Exception:
            raise ServiceError("audio_error", "The audio could not be processed.")
        try:
            ok = decode_audio(str(tmp)) == secret
        except Exception:
            ok = False
        if not ok:
            raise ServiceError("verify_failed", "Round-trip verification failed; the output was not saved.")
        os.replace(tmp, out)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    log.info("audio encode secret_bytes=%d capacity=%d", size, info.capacity_bytes)
    return AudioEncodeResult(str(out), size, info.capacity_bytes, True, downmixed, notices)


def _detect(path):
    """Return (found, message, lenient). Original check first; lenient fallback fixes finding D9."""
    original = has_audio_data(str(path))
    try:
        message = decode_audio(str(path))
    except Exception:
        return False, "", False
    if original:
        return bool(message), message, False
    if message and "\ufffd" not in message:
        return True, message, True
    return False, "", False


def decode_audio_file(path, settings: Settings | None = None) -> AudioDecodeResult:
    info = inspect_audio(path, settings)
    if not info.supported:
        code, msg = _problem(info)
        raise ServiceError(code, msg, dtype=info.dtype)
    found, message, lenient = _detect(info.path)
    notices = []
    if lenient:
        notices.append(Notice("lenient_detection", "Found with extended detection (the original check misses some long non-ASCII messages)."))
    log.info("audio decode found=%s", found)
    return AudioDecodeResult(found, message, notices)


def scan_audio_file(path, settings: Settings | None = None) -> AudioScanReport:
    info = inspect_audio(path, settings)
    if not info.supported:
        return AudioScanReport(info, False, [Notice(_problem(info)[0], info.reason)])
    found, _, lenient = _detect(info.path)
    notices = [Notice("lenient_detection", "Found with extended detection.")] if lenient else []
    return AudioScanReport(info, found, notices)
