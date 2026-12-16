"""Logging that never records passwords or hidden/cover content.

Application code logs only operation names, method names, sizes and error codes.
The core algorithm modules log metadata (bit counts, depth); they are capped at WARNING here
so that nothing derived from content can reach a log by accident.
"""
import logging
from logging.handlers import RotatingFileHandler

from app.settings import config_dir


def setup_logging(to_file: bool = False, level: int = logging.INFO) -> logging.Logger:
    root = logging.getLogger("stegadesk")
    root.setLevel(level)
    root.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)
    if to_file:
        d = config_dir()
        d.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(d / "stegadesk.log", maxBytes=256_000, backupCount=2, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    logging.getLogger("stegano").setLevel(logging.WARNING)
    return root


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"stegadesk.{name}")
