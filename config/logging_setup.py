"""Logs exploitables : console + fichier tournant <dossier des logs>/syson_explorer.log (jamais de secrets)."""
from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

from config.paths import StorageLocationError, prepare_runtime, startup_notes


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
    log = logging.getLogger("syson")
    try:
        dirs = prepare_runtime()
        fh = RotatingFileHandler(dirs.logs / "syson_explorer.log", maxBytes=1_000_000, backupCount=3,
                                 encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
        for note in startup_notes(dirs):
            log.info(note)
    except (StorageLocationError, OSError) as e:
        log.warning("Journal fichier indisponible (%s) : journal console seulement.", e)
    root._syson_configured = True  # type: ignore[attr-defined]
