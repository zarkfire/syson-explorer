"""Requetes sur les elements du modele : criteres combinables, enregistrables, jamais d'ecriture.

Champs textuels : type, name, id, path, owner, property:<champ>
Champs numeriques : n_children, n_relations_out, n_relations_in, n_unresolved (relations hors hierarchie)
Presence de relation : relation_out, relation_in (valeur = fragment du libelle, vide = n'importe laquelle)
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from models.index import ModelIndex, is_relationship
from models.relations import RelationGraph

TEXT_FIELDS = ("type", "name", "id", "path", "owner")
NUM_FIELDS = ("n_children", "n_relations_out", "n_relations_in", "n_unresolved")
REL_FIELDS = ("relation_out", "relation_in")
TEXT_OPS = ("=", "!=", "contient", "ne contient pas", "commence par", "regex", "existe", "n'existe pas")
NUM_OPS = ("=", "!=", ">", ">=", "<", "<=")
REL_OPS = ("existe", "n'existe pas")
MAX_REGEX = 200


@dataclass
class Criterion:
    field: str
    op: str
    value: str = ""


@dataclass
class Query:
    criteria: list[Criterion] = field(default_factory=list)
    combine: str = "AND"                 # AND | OR
    scope_id: str | None = None          # restreint a un element et ses descendants
    limit: int = 5000

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Query:
        return cls([Criterion(**c) for c in data.get("criteria", [])], data.get("combine", "AND"),
                   data.get("scope_id"), int(data.get("limit", 5000)))


def ops_for(field_name: str) -> tuple[str, ...]:
    if field_name in NUM_FIELDS:
        return NUM_OPS
    if field_name in REL_FIELDS:
        return REL_OPS
    return TEXT_OPS


def validate(q: Query) -> None:
    """Leve ValueError avec un message comprehensible si la requete est mal formee."""
    if q.combine not in ("AND", "OR"):
        raise ValueError(f"combinaison inconnue : {q.combine}")
    for c in q.criteria:
        known = c.field in TEXT_FIELDS + NUM_FIELDS + REL_FIELDS or c.field.startswith("property:")
        if not known:
            raise ValueError(f"champ inconnu : {c.field}")
        if c.op not in ops_for(c.field if not c.field.startswith("property:") else "name"):
            raise ValueError(f"operateur {c.op!r} invalide pour le champ {c.field}")
        if c.field in NUM_FIELDS:
            try:
                float(c.value)
            except ValueError as e:
                raise ValueError(f"valeur numerique attendue pour {c.field} : {c.value!r}") from e
        if c.op == "regex":
            if len(c.value) > MAX_REGEX:
                raise ValueError("expression reguliere trop longue")
            try:
                re.compile(c.value)
            except re.error as e:
                raise ValueError(f"expression reguliere invalide : {e}") from e


def _text_match(op: str, actual: str | None, expected: str) -> bool:
    has = actual is not None and actual != ""
    a, e = (actual or "").lower(), expected.lower()
    return {
        "existe": has, "n'existe pas": not has,
        "=": has and a == e, "!=": not (has and a == e),
        "contient": has and e in a, "ne contient pas": not (has and e in a),
        "commence par": has and a.startswith(e),
        "regex": has and re.search(expected, actual or "", re.IGNORECASE) is not None,
    }[op]


def _num_match(op: str, actual: int, expected: str) -> bool:
    x = float(expected)
    return {"=": actual == x, "!=": actual != x, ">": actual > x, ">=": actual >= x,
            "<": actual < x, "<=": actual <= x}[op]


def _scope_ids(index: ModelIndex, scope_id: str | None) -> set[str] | None:
    if not scope_id:
        return None
    seen, stack = set(), [scope_id]
    while stack:
        cur = stack.pop()
        if cur in seen or cur not in index.by_id:
            continue
        seen.add(cur)
        stack.extend(c["@id"] for c in index.children(cur))
    return seen


def run_query(index: ModelIndex, graph: RelationGraph, q: Query) -> list[str]:
    """Identifiants des elements (hors relations techniques) qui satisfont la requete, tries par type/nom."""
    validate(q)
    scope = _scope_ids(index, q.scope_id)
    need_path = any(c.field == "path" for c in q.criteria)

    def non_structural(edges):
        return [e for e in edges if e.kind != "structure"]

    def matches(el: dict, c: Criterion) -> bool:
        eid = el["@id"]
        f = c.field
        if f == "type":
            return _text_match(c.op, str(el.get("@type", "")), c.value)
        if f == "name":
            return _text_match(c.op, index.name(el), c.value)
        if f == "id":
            return _text_match(c.op, eid, c.value)
        if f == "path":
            return _text_match(c.op, index.path(eid) if need_path else "", c.value)
        if f == "owner":
            p = index.real_parent(eid)
            return _text_match(c.op, (index.name(p) or "(sans nom)") if p else None, c.value)
        if f.startswith("property:"):
            raw = el.get(f.split(":", 1)[1])
            return _text_match(c.op, None if raw is None or isinstance(raw, (dict, list)) else str(raw), c.value)
        if f == "n_children":
            return _num_match(c.op, len(index.children(eid)), c.value)
        if f == "n_relations_out":
            return _num_match(c.op, len(non_structural(graph.outgoing(eid))), c.value)
        if f == "n_relations_in":
            return _num_match(c.op, len(non_structural(graph.incoming(eid))), c.value)
        if f == "n_unresolved":
            return _num_match(c.op, graph.n_unresolved(eid), c.value)
        edges = non_structural(graph.outgoing(eid) if f == "relation_out" else graph.incoming(eid))
        found = any(c.value.lower() in e.label.lower() for e in edges)
        return found if c.op == "existe" else not found

    found: list[dict] = []
    for el in index.elements:
        eid = el.get("@id")
        if not eid or is_relationship(el.get("@type")) or (scope is not None and eid not in scope):
            continue
        results = (matches(el, c) for c in q.criteria)
        if not q.criteria or (all(results) if q.combine == "AND" else any(results)):
            found.append(el)
    found.sort(key=lambda e: (str(e.get("@type")), index.name(e) or ""))
    return [e["@id"] for e in found[: q.limit]]


PRESETS: dict[str, Query] = {
    "Elements sans nom": Query([Criterion("name", "n'existe pas")]),
    "Elements sans proprietaire": Query([Criterion("owner", "n'existe pas")]),
    "Usages de Part sans typage": Query([Criterion("type", "=", "PartUsage"),
                                         Criterion("relation_out", "n'existe pas", "Typing")]),
    "Elements sans relation (hors hierarchie)": Query([Criterion("n_relations_out", "=", "0"),
                                                       Criterion("n_relations_in", "=", "0")]),
    "Elements avec references non resolues": Query([Criterion("n_unresolved", ">", "0")]),
}
