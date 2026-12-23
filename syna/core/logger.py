"""Logging setup for SYNA."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from syna.core.paths import LOGS_DIR, ensure_data_dirs

_CONFIGURED = False


def get_logger(name: str = "syna") -> logging.Logger:
    """Return a configured logger writing to console and a rotating file."""
    global _CONFIGURED
    if not _CONFIGURED:
        ensure_data_dirs()
        root = logging.getLogger("syna")
        root.setLevel(logging.INFO)
        fmt = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = RotatingFileHandler(
            LOGS_DIR / "syna.log",
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(fmt)
        root.addHandler(stream_handler)

        _CONFIGURED = True

    return logging.getLogger(name if name.startswith("syna") else f"syna.{name}")
