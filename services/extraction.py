"""Extraction avec perimetre (modele complet, package ou Part) + metadonnees."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import extractors.connectors, extractors.generic, extractors.packages  # noqa: F401
import extractors.parts, extractors.ports  # noqa: F401
from config import schema
from extractors.base import cached_rows
from models.index import ModelIndex

TOOL_VERSION = "1.0"
CORE_DATASETS = ["parts", "ports", "connectors", "exchanges", "packages"]


def available_datasets() -> list[str]:
    """Jeux de donnees nommes (coeur + generiques du schema) ; 'type:<@type>' est aussi accepte."""
    return CORE_DATASETS + list(schema.get("generic_datasets"))


DATASETS = available_datasets()
EXCHANGE_COLS = ["id", "name", "@type", "directed", "item",
                 "source_part_name", "source_port_name", "target_part_name", "target_port_name",
                 "source_part_id", "source_port_id", "target_part_id", "target_port_id"]


@dataclass
class Scope:
    kind: str = "model"            # model | package | part
    element_id: str | None = None
    include_descendants: bool = True

    def describe(self, index: ModelIndex) -> str:
        if self.kind == "model" or not self.element_id:
            return "modele complet"
        return f"{self.kind} {index.path(self.element_id)}" + \
               ("" if self.include_descendants else " (sans descendants)")


def _in_scope(index: ModelIndex, scope: Scope, el_id: str | None) -> bool:
    if scope.kind == "model" or not scope.element_id:
        return True
    if not el_id:
        return False
    if scope.include_descendants:
        return index.is_within(el_id, scope.element_id)
    if el_id == scope.element_id:
        return True
    p = index.real_parent(el_id)
    return bool(p) and p["@id"] == scope.element_id


def extract_scope(index: ModelIndex, datasets: list[str], scope: Scope | None = None,
                  project_id: str = "", project_name: str = "") -> dict:
    scope = scope or Scope()
    known = set(available_datasets())
    unknown = {d for d in datasets if d not in known and not d.startswith("type:")}
    if unknown:
        raise ValueError(f"jeux de donnees inconnus : {sorted(unknown)}")
    ok = lambda i: _in_scope(index, scope, i)  # noqa: E731

    connectors_all = cached_rows(index, "connectors")
    connectors = [r for r in connectors_all
                  if ok(r["id"]) or ok(r.get("source_part_id")) or ok(r.get("target_part_id"))]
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
                        if r.get("is_flow") and r.get("n_ends") == 2
                        and r.get("source_resolved") and r.get("target_resolved")]
    unresolved = [r["id"] for r in connectors
                  if not (r.get("source_resolved") and r.get("target_resolved"))]
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool_version": TOOL_VERSION,
        "project_id": project_id, "project_name": project_name,
        "scope": scope.describe(index),
        "counts": {k: len(v) for k, v in data.items()},
        "unresolved_connectors": len(unresolved),
        "note": "Les valeurs 'non renseigne' / 'non resolu' signalent une information absente "
                "du modele ou non resolue ; elles ne sont jamais deduites.",
    }
    return {"metadata": meta, "data": data}
