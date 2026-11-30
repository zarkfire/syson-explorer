"""Logs exploitables : console + fichier tournant logs/syson_explorer.log (jamais de secrets)."""
from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_syson_configured", False):
        return
    level = os.getenv("SYSON_LOG_LEVEL", "INFO").upper()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s")
    root.setLevel(level)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)
    try:
        Path("logs").mkdir(exist_ok=True)
        fh = RotatingFileHandler("logs/syson_explorer.log", maxBytes=1_000_000, backupCount=3,
                                 encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        logging.getLogger("syson").warning("Impossible d'ecrire logs/ : journal console seulement")
    root._syson_configured = True  # type: ignore[attr-defined]
