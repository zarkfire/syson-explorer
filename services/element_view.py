"""Fiche d'un element : proprietes, hierarchie et relations entrantes/sortantes (donnees pour l'affichage)."""
from __future__ import annotations

import json
from typing import Any

from config import schema
from models.index import ModelIndex
from models.relations import Edge, RelationGraph

_SKIP = ("@id", "@type")


def _is_ref(value: Any) -> bool:
    if isinstance(value, dict):
        return "@id" in value
    return isinstance(value, list) and bool(value) and all(isinstance(v, dict) and "@id" in v for v in value)


def properties(index: ModelIndex, el: dict) -> list[dict]:
    """Champs non relationnels de l'element (les references sont presentees dans les relations)."""
    structural = set(schema.get("child_keys")) | set(schema.get("relationship_keys")) | set(schema.get("owner_keys"))
    rows = []
    for key, value in el.items():
        if key in _SKIP or key in structural or _is_ref(value):
            continue
        if isinstance(value, list) and all(not isinstance(v, (dict, list)) for v in value):
            shown = "; ".join(str(v) for v in value)
        elif isinstance(value, (dict, list)):
            shown = json.dumps(value, ensure_ascii=False)
        else:
            shown = value
        rows.append({"champ": key, "valeur": shown})
    return rows


def relation_row(index: ModelIndex, edge: Edge, direction: str) -> dict:
    """Ligne affichable pour une arete ; `direction` vaut 'out' ou 'in' (l'element lie est l'autre extremite)."""
    other = edge.dst if direction == "out" else edge.src
    el = index.by_id.get(other)
    label = edge.label
    if edge.kind == "structure":
        label = "contient" if direction == "out" else "contenu par"
    return {
        "sens": "→" if direction == "out" else "←",
        "relation": label,
        "nature": edge.kind,
        "element": index.name(el) or ("(sans nom)" if el else "(non resolu)"),
        "@type": el.get("@type") if el else "?",
        "id": other,
        "via": edge.via or "",
        "resolu": edge.resolved and el is not None,
    }


def describe_element(index: ModelIndex, graph: RelationGraph, el_id: str, technical: bool = False) -> dict | None:
    el = index.by_id.get(el_id)
    if el is None:
        return None
    parent = index.real_parent(el_id)
    out_rows = [relation_row(index, e, "out") for e in graph.outgoing(el_id, technical)]
    in_rows = [relation_row(index, e, "in") for e in graph.incoming(el_id, technical)]
    return {
        "id": el_id,
        "type": el.get("@type", "?"),
        "name": index.name(el) or "(sans nom)",
        "path": index.path(el_id),
        "owner": {"id": parent["@id"], "name": index.name(parent) or "(sans nom)",
                  "type": parent.get("@type")} if parent else None,
        "n_children": len(index.children(el_id)),
        "properties": properties(index, el),
        "outgoing": out_rows,
        "incoming": in_rows,
        "n_unresolved": sum(1 for r in out_rows if not r["resolu"]),
        "raw": el,
    }
