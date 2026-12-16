"""Local JSON settings (no network, no telemetry). Defaults mirror the original bot's limits (D7)."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, asdict, fields
from pathlib import Path


def config_dir() -> Path:
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "StegaDesk"


@dataclass
class Settings:
    language: str = "en"                 # "en" | "fa"
    max_secret_bytes: int = 500          # original config.MAX_SECRET_BYTES (text + image)
    max_cover_chars: int = 10_000        # original config.MAX_COVER_CHARS
    max_image_megapixels: int = 100      # input validation (decompression-bomb guard)
    max_input_file_mb: int = 500
    strict_zwc_decode: bool = False      # D1(b): opt-in, off by default
    default_output_dir: str = ""
    log_to_file: bool = False            # logs never contain passwords or content either way

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or config_dir() / "settings.json"
        s = cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return s
        known = {f.name: f for f in fields(cls)}
        for key, value in data.items():
            if key in known and isinstance(value, type(getattr(s, key))):
                setattr(s, key, value)
        s.max_secret_bytes = max(1, s.max_secret_bytes)
        s.max_cover_chars = max(1, s.max_cover_chars)
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or config_dir() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
