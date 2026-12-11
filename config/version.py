"""Version de l'application : source unique = fichier VERSION a la racine du programme."""
from __future__ import annotations

from pathlib import Path


def _read() -> str:
    try:
        return (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0+inconnue"


__version__ = _read()
