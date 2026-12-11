"""Donnees LOCALES de l'utilisateur (jeux d'elements, annotations, requetes) : jamais envoyees a SysON.

Un dossier par projet : <dossier de donnees>/<project_id>/{sets,annotations,queries}.json (voir config/paths.py)
Ecritures atomiques ; un fichier corrompu est sauvegarde en .corrupt puis ignore (jamais d'exception fatale).
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.paths import data_dir

log = logging.getLogger("syson.local")
STATUSES = ("", "a verifier", "valide", "anomalie")
DEFAULT_SET = "Panier"
_FILES = ("sets", "annotations", "queries")


def default_dir() -> Path:
    return data_dir()


def _safe(name: str) -> str:
    # jamais de point en tete : ".." ou "." designeraient un dossier parent / courant
    return re.sub(r"[^A-Za-z0-9._-]", "_", name).lstrip(".")[:80] or "projet"


class LocalStore:
    def __init__(self, project_id: str, base_dir: str | Path | None = None, persist: bool = True):
        self.project_id = project_id
        self.persist = persist
        self.dir = Path(base_dir) / _safe(project_id) if base_dir else default_dir() / _safe(project_id)
        self.sets: dict[str, list[str]] = {}
        self.annotations: dict[str, dict[str, Any]] = {}
        self.queries: dict[str, dict[str, Any]] = {}
        if persist:
            self._load()

    # -- persistance ------------------------------------------------------
    def _path(self, kind: str) -> Path:
        return self.dir / f"{kind}.json"

    def _load(self) -> None:
        for kind in _FILES:
            path = self._path(kind)
            if not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))["data"]
                if not isinstance(data, dict):
                    raise ValueError("format inattendu")
                getattr(self, kind).update(data)
            except (OSError, ValueError, KeyError) as e:
                backup = path.with_suffix(".corrupt")
                log.warning("Fichier local illisible %s (%s) : sauvegarde en %s", path, e, backup.name)
                try:
                    os.replace(path, backup)
                except OSError:
                    pass

    def _save(self, kind: str) -> None:
        if not self.persist:
            return
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self._path(kind).with_suffix(".tmp")
            payload = {"version": 1, "project_id": self.project_id, "data": getattr(self, kind)}
            tmp.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self._path(kind))
        except OSError as e:
            log.error("Ecriture locale impossible (%s) : %s", kind, e)

    # -- jeux d'elements --------------------------------------------------
    def set_ids(self, name: str) -> list[str]:
        return list(self.sets.get(name, []))

    def put_set(self, name: str, ids: list[str]) -> None:
        name = name.strip()
        if not name:
            raise ValueError("nom de jeu vide")
        self.sets[name] = list(dict.fromkeys(ids))
        self._save("sets")

    def add_to_set(self, name: str, ids: list[str]) -> int:
        current = self.sets.get(name, [])
        merged = list(dict.fromkeys(current + list(ids)))
        added = len(merged) - len(current)
        self.put_set(name, merged)
        return added

    def remove_from_set(self, name: str, ids: list[str]) -> None:
        drop = set(ids)
        self.put_set(name, [i for i in self.sets.get(name, []) if i not in drop])

    def delete_set(self, name: str) -> None:
        if self.sets.pop(name, None) is not None:
            self._save("sets")

    # -- annotations ------------------------------------------------------
    def annotate(self, el_id: str, status: str = "", tags: list[str] | None = None, comment: str = "") -> None:
        if status not in STATUSES:
            raise ValueError(f"statut inconnu : {status!r}")
        clean_tags = list(dict.fromkeys(t.strip() for t in (tags or []) if t.strip()))
        if not status and not clean_tags and not comment.strip():
            self.remove_annotation(el_id)
            return
        self.annotations[el_id] = {"status": status, "tags": clean_tags, "comment": comment.strip(),
                                   "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        self._save("annotations")

    def remove_annotation(self, el_id: str) -> None:
        if self.annotations.pop(el_id, None) is not None:
            self._save("annotations")

    def annotation(self, el_id: str) -> dict[str, Any] | None:
        return self.annotations.get(el_id)

    # -- requetes ---------------------------------------------------------
    def save_query(self, name: str, query: dict[str, Any]) -> None:
        if not name.strip():
            raise ValueError("nom de requete vide")
        self.queries[name.strip()] = query
        self._save("queries")

    def delete_query(self, name: str) -> None:
        if self.queries.pop(name, None) is not None:
            self._save("queries")
