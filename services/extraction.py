"""Extraction avec perimetre (modele complet, package ou Part) + metadonnees."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import extractors.connectors
import extractors.generic
import extractors.packages  # noqa: F401
import extractors.parts
import extractors.ports  # noqa: F401
from config import schema
from extractors.base import cached_rows
from models.index import ModelIndex

from config.version import __version__ as TOOL_VERSION  # noqa: E402,N812
CORE_DATASETS = ["parts", "ports", "connectors", "exchanges", "packages"]


def available_datasets() -> list[str]:
    """Jeux de donnees nommes (coeur + generiques du schema) ; 'type:<@type>' est aussi accepte."""
    return CORE_DATASETS + list(schema.get("generic_datasets"))


DATASETS = available_datasets()
EXCHANGE_COLS = ["id", "name", "@type", "directed", "sens", "item",
                 "end1_part_name", "end1_port_name", "end1_port_direction",
                 "end2_part_name", "end2_port_name", "end2_port_direction",
                 "end1_part_id", "end1_port_id", "end2_part_id", "end2_port_id"]


@dataclass
class Scope:
    kind: str = "model"            # model | package | part | selection (jeu d'elements choisis)
    element_id: str | None = None
    include_descendants: bool = True
    element_ids: tuple[str, ...] | None = None      # pour kind == "selection"

    def __post_init__(self) -> None:
        self._idset = frozenset(self.element_ids or ())

    def describe(self, index: ModelIndex) -> str:
        if self.kind == "selection":
            return f"selection de {len(self._idset)} element(s)" + \
                   ("" if self.include_descendants else " (sans descendants)")
        if self.kind == "model" or not self.element_id:
            return "modele complet"
        return f"{self.kind} {index.path(self.element_id)}" + \
               ("" if self.include_descendants else " (sans descendants)")


def _in_scope(index: ModelIndex, scope: Scope, el_id: str | None) -> bool:
    if scope.kind == "selection":                       # une selection vide ne retient rien (jamais "tout")
        if not el_id or not scope._idset:
            return False
        if scope.include_descendants:
            return index.is_within_any(el_id, set(scope._idset))
        parent = index.real_parent(el_id)
        return el_id in scope._idset or (parent is not None and parent["@id"] in scope._idset)
    if scope.kind == "model" or not scope.element_id:
        return True
    if not el_id:
        return False
    if scope.include_descendants:
        return index.is_within(el_id, scope.element_id)
    if el_id == scope.element_id:
        return True
    p = index.real_parent(el_id)
    return p is not None and p["@id"] == scope.element_id


def _with_annotations(rows: list[dict], annotations: dict[str, dict]) -> list[dict]:
    """Copie des lignes + colonnes d'annotation locale (les lignes memorisees ne sont jamais modifiees)."""
    out = []
    for r in rows:
        a = annotations.get(r.get("id", ""), {})
        out.append({**r, "annotation_status": a.get("status", ""),
                    "annotation_tags": "; ".join(a.get("tags", [])), "annotation_comment": a.get("comment", "")})
    return out


def extract_scope(index: ModelIndex, datasets: list[str], scope: Scope | None = None,
                  project_id: str = "", project_name: str = "",
                  annotations: dict[str, dict] | None = None) -> dict:
    scope = scope or Scope()
    known = set(available_datasets())
    unknown = {d for d in datasets if d not in known and not d.startswith("type:")}
    if unknown:
        raise ValueError(f"jeux de donnees inconnus : {sorted(unknown)}")
    ok = lambda i: _in_scope(index, scope, i)  # noqa: E731

    connectors_all = cached_rows(index, "connectors")
    connectors = [r for r in connectors_all
                  if ok(r["id"]) or ok(r.get("end1_part_id")) or ok(r.get("end2_part_id"))]
    data: dict[str, list[dict]] = {}
    for ds in datasets:
        if ds == "ports":
            data[ds] = [r for r in cached_rows(index, ds) if ok(r["owner_id"])]
        elif ds in ("parts", "packages") or ds.startswith("type:") or ds in schema.get("generic_datasets"):
            data[ds] = [r for r in cached_rows(index, ds) if ok(r["id"])]
        elif ds == "connectors":
            data[ds] = connectors
        elif ds == "exchanges":
            data[ds] = [{k: r.get(k) for k in EXCHANGE_COLS} for r in connectors
                        if r.get("end1_part_id") and r.get("end2_part_id")]
    if annotations is not None:
        data = {k: _with_annotations(v, annotations) for k, v in data.items()}
    unresolved = [r["id"] for r in connectors
                  if not (r.get("end1_resolved") and r.get("end2_resolved"))]
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool_version": TOOL_VERSION,
        "project_id": project_id, "project_name": project_name,
        "scope": scope.describe(index),
        "counts": {k: len(v) for k, v in data.items()},
        "unresolved_connectors": len(unresolved),
        "local_annotations_included": annotations is not None,
        "note": "Les valeurs 'non renseigne' / 'non resolu' signalent une information absente "
                "du modele ou non resolue ; elles ne sont jamais deduites.",
    }
    return {"metadata": meta, "data": data}
