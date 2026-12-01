"""Index d'un modele SysML v2 (liste plate d'elements) avec resolution des references.

Hypotheses de format (a valider avec probe_api.py) : chaque element est un dict avec
"@id" et "@type" ; les liens sont {"@id": "..."} ou des listes de tels objets.
Les Memberships/relations sont transparents pour la hierarchie (real_parent).
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

from config import schema


def is_relationship(type_name: str | None) -> bool:
    return bool(type_name) and type_name.endswith(tuple(schema.get("relationship_suffixes")))


class ModelIndex:
    def __init__(self, elements: Iterable[dict]):
        self.elements = [e for e in elements if isinstance(e, dict)]
        self.by_id: dict[str, dict] = {e["@id"]: e for e in self.elements if "@id" in e}
        self._parent: dict[str, str] = {}
        self._children: dict[str, list[str]] | None = None
        self.memo: dict[str, Any] = {}   # cache des extractions (voir extractors.base.cached_rows)
        self._build_parents()

    # -- references ---------------------------------------------------
    @staticmethod
    def ref_ids(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            return [value["@id"]] if "@id" in value else []
        if isinstance(value, list):
            out: list[str] = []
            for v in value:
                out.extend(ModelIndex.ref_ids(v))
            return out
        return []

    def get(self, ref: Any) -> dict | None:
        ids = self.ref_ids(ref)
        return self.by_id.get(ids[0]) if ids else None

    def resolve_all(self, ref: Any) -> list[tuple[str, dict | None]]:
        """Liste (id, element|None) : les references non resolues restent visibles."""
        return [(i, self.by_id.get(i)) for i in self.ref_ids(ref)]

    @staticmethod
    def name(el: dict | None) -> str | None:
        if not el:
            return None
        for k in schema.get("name_keys"):
            if el.get(k):
                return el[k]
        return None

    # -- hierarchie ---------------------------------------------------
    def _build_parents(self) -> None:
        for el in self.elements:
            eid = el.get("@id")
            if not eid:
                continue
            for key in schema.get("child_keys") + schema.get("relationship_keys"):
                # ownedRelatedElement is a membership ownership relation only for
                # Memberships. On Typing/Subsetting/etc. it identifies semantic
                # participants and must not be interpreted as containment.
                if key == "ownedRelatedElement" and not str(el.get("@type", "")).endswith("Membership"):
                    continue
                for child in self.ref_ids(el.get(key)):
                    self._parent.setdefault(child, eid)
            for key in schema.get("owner_keys"):
                for owner in self.ref_ids(el.get(key)):
                    self._parent.setdefault(eid, owner)

    def real_parent(self, el_id: str) -> dict | None:
        """Premier ancetre qui n'est pas une relation (Membership, Typing...)."""
        seen: set[str] = set()
        pid = self._parent.get(el_id)
        while pid and pid not in seen:
            seen.add(pid)
            p = self.by_id.get(pid)
            if p is None:
                return None
            if not is_relationship(p.get("@type")):
                return p
            pid = self._parent.get(pid)
        return None

    def children(self, el_id: str) -> list[dict]:
        if self._children is None:
            self._children = {}
            for el in self.elements:
                eid = el.get("@id")
                if not eid or is_relationship(el.get("@type")):
                    continue
                p = self.real_parent(eid)
                if p:
                    self._children.setdefault(p["@id"], []).append(el)
        return self._children.get(el_id, [])

    def path(self, el_id: str) -> str:
        parts, cur, seen = [], self.by_id.get(el_id), set()
        while cur and cur["@id"] not in seen:
            seen.add(cur["@id"])
            parts.append(self.name(cur) or f"<{cur.get('@type')}>")
            cur = self.real_parent(cur["@id"])
        return "::".join(reversed(parts))

    def is_within(self, el_id: str, ancestor_id: str) -> bool:
        cur, seen = self.by_id.get(el_id), set()
        while cur and cur["@id"] not in seen:
            if cur["@id"] == ancestor_id:
                return True
            seen.add(cur["@id"])
            cur = self.real_parent(cur["@id"])
        return False

    # -- typage -------------------------------------------------------
    def typed_by(self, el: dict) -> list[tuple[str, dict | None]]:
        targets = schema.get("typing_target_keys")
        ids = [i for k in targets for i in self.ref_ids(el.get(k))]
        for key in schema.get("typing_container_keys"):
            for rid in self.ref_ids(el.get(key)):
                rel = self.by_id.get(rid)
                if rel and str(rel.get("@type", "")).endswith("Typing"):
                    ids.extend(i for k in targets for i in self.ref_ids(rel.get(k)))
        seen, out = set(), []
        for i in ids:
            if i not in seen:
                seen.add(i)
                out.append((i, self.by_id.get(i)))
        return out
