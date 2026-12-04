"""Informations propres au type d'un element (fiche adaptative) : reutilise les extracteurs existants."""
from __future__ import annotations

from typing import Any

from extractors.base import cached_rows
from models.index import ModelIndex
from config import schema


def _by_id(index: ModelIndex, dataset: str, key: str = "id") -> dict[str, list[dict]]:
    memo_key = f"rows_by_{key}:{dataset}"
    if memo_key not in index.memo:
        table: dict[str, list[dict]] = {}
        for row in cached_rows(index, dataset):
            table.setdefault(row[key], []).append(row)
        index.memo[memo_key] = table
    return index.memo[memo_key]


def _row(champ: str, valeur: Any) -> dict:
    return {"champ": champ, "valeur": valeur}


def specific_info(index: ModelIndex, el: dict) -> list[dict]:
    """Lignes {champ, valeur} specifiques au type ; liste vide si le type n'a pas de fiche dediee."""
    etype, eid = str(el.get("@type")), el["@id"]
    if etype in schema.get("part_types"):
        r = next(iter(_by_id(index, "parts").get(eid, [])), None)
        if not r:
            return []
        n_ports = len(_by_id(index, "ports", "owner_id").get(eid, []))
        n_conn = sum(1 for c in cached_rows(index, "connectors")
                     if eid in (c.get("end1_part_id"), c.get("end2_part_id")))
        return [_row("nature", "definition" if r["kind"] == "definition" else "usage"),
                _row("type (definition)", r["typed_by"]),
                _row("usage de reference", r["is_reference"] if r["kind"] == "usage" else "-"),
                _row("ports", n_ports), _row("connecteurs", n_conn), _row("chemin", r["path"])]
    if etype == "PortUsage":
        r = next(iter(_by_id(index, "ports").get(eid, [])), None)
        if not r:
            return []
        return [_row("direction", r["direction"]), _row("conjugue", r["conjugated"]),
                _row("type de port", r["port_type"]), _row("Part proprietaire", r.get("owner_name"))]
    if etype in schema.get("connector_types"):
        r = next(iter(_by_id(index, "connectors").get(eid, [])), None)
        if not r:
            return []
        def end(k: str) -> str:
            part, port = r.get(f"{k}_part_name"), r.get(f"{k}_port_name")
            return f"{part or '?'} . {port or '(sans port)'}" if r.get(f"{k}_resolved") else \
                   f"non resolu ({r.get(f'{k}_note') or 'extremite inconnue'})"
        return [_row("extremite 1", end("end1")), _row("extremite 2", end("end2")),
                _row("sens", r["sens"]), _row("item echange", r["item"]),
                _row("nb extremites", r["n_ends"])]
    if etype in ("Package", "LibraryPackage"):
        return [_row("membres", len(index.children(eid)))]
    return []
