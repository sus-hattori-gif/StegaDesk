"""Safe local file helpers: validation, overwrite protection, exact-bytes text I/O."""
from __future__ import annotations

import os
from pathlib import Path

from app.services.errors import ServiceError


def require_file(path: str | os.PathLike, max_mb: int = 500) -> Path:
    p = Path(path)
    if not p.exists():
        raise ServiceError("file_not_found", "File not found.")
    if not p.is_file():
        raise ServiceError("not_a_file", "The selected path is not a file.")
    if p.stat().st_size == 0:
        raise ServiceError("empty_file", "The selected file is empty.")
    if p.stat().st_size > max_mb * 1024 * 1024:
        raise ServiceError("file_too_large", f"File is larger than {max_mb} MB.", limit_mb=max_mb)
    return p


def check_output_path(output: str | os.PathLike, overwrite: bool = False, inputs=(), required_suffix: str | None = None) -> Path:
    """Refuse to clobber anything unless the caller (i.e. the user, via a confirmation) passes overwrite=True."""
    out = Path(output)
    if required_suffix and out.suffix.lower() != required_suffix:
        raise ServiceError("bad_output_extension", f"Output file must end with {required_suffix}.", suffix=required_suffix)
    if not out.parent.exists() or not out.parent.is_dir():
        raise ServiceError("output_dir_missing", "The output folder does not exist.")
    if not os.access(out.parent, os.W_OK):
        raise ServiceError("output_dir_not_writable", "The output folder is not writable.")
    out_res = out.resolve()
    for i in inputs:
        if i and Path(i).resolve() == out_res and not overwrite:
            raise ServiceError("output_is_input", "The output path is the same as the input file; this would overwrite the original.")
    if out.exists() and not overwrite:
        raise ServiceError("output_exists", "The output file already exists.")
    return out


def read_text_file(path: str | os.PathLike, max_mb: int = 50) -> str:
    """Read UTF-8 text (BOM tolerated). Line endings are normalised to \\n for use as a cover."""
    p = require_file(path, max_mb)
    raw = p.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ServiceError("not_utf8", "The file is not valid UTF-8 text.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_text_file_exact(path: str | os.PathLike, max_mb: int = 50) -> str:
    """Read UTF-8 text without touching line endings (used for stego text to decode)."""
    p = require_file(path, max_mb)
    try:
        return p.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ServiceError("not_utf8", "The file is not valid UTF-8 text.")


def write_text_file(path: str | os.PathLike, text: str, overwrite: bool = False) -> Path:
    """Write UTF-8 exactly as given: no BOM and NO newline translation (Windows would turn \\n into \\r\\n and break SNOW)."""
    out = check_output_path(path, overwrite)
    out.write_bytes(text.encode("utf-8"))
    return out
