"""Index d'un modele SysML v2 (liste plate d'elements) avec resolution des references.

Hypotheses de format (a valider avec probe_api.py) : chaque element est un dict avec
"@id" et "@type" ; les liens sont {"@id": "..."} ou des listes de tels objets.
Les Memberships/relations sont transparents pour la hierarchie (real_parent).
"""
from __future__ import annotations

from typing import Any, Iterable

from config import schema


def is_relationship(type_name: str | None) -> bool:
    return type_name is not None and type_name.endswith(tuple(schema.get("relationship_suffixes")))


class ModelIndex:
    def __init__(self, elements: Iterable[dict]):
        self.elements = [e for e in elements if isinstance(e, dict)]
        self.by_id: dict[str, dict] = {e["@id"]: e for e in self.elements if "@id" in e}
        self._parent: dict[str, str] = {}
        self._children: dict[str, list[dict]] | None = None
        self._raw_children: dict[str, list[str]] | None = None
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
        parts: list[str] = []
        seen: set[str] = set()
        cur = self.by_id.get(el_id)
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

    def is_within_any(self, el_id: str, ancestor_ids: set[str]) -> bool:
        """Vrai si l'element ou l'un de ses ancetres figure dans `ancestor_ids` (O(profondeur))."""
        cur, seen = self.by_id.get(el_id), set()
        while cur and cur["@id"] not in seen:
            if cur["@id"] in ancestor_ids:
                return True
            seen.add(cur["@id"])
            cur = self.real_parent(cur["@id"])
        return False

    def raw_parent(self, el_id: str) -> str | None:
        """Proprietaire direct, Memberships et autres relations compris (non transparent)."""
        return self._parent.get(el_id)

    def raw_children(self, el_id: str) -> list[str]:
        """Elements directement possedes, relations incluses (utile pour copier un sous-modele complet)."""
        if self._raw_children is None:
            self._raw_children = {}
            for child, parent in self._parent.items():
                if child in self.by_id:
                    self._raw_children.setdefault(parent, []).append(child)
        return self._raw_children.get(el_id, [])

    def roots(self) -> list[dict]:
        """Elements sans proprietaire (hors relations), tries par type puis nom."""
        if "roots" not in self.memo:
            found = [e for e in self.elements if e.get("@id") and not is_relationship(e.get("@type"))
                     and self.real_parent(e["@id"]) is None]
            self.memo["roots"] = sorted(found, key=lambda e: (str(e.get("@type")), self.name(e) or ""))
        return self.memo["roots"]

    def label(self, el_id: str) -> str:
        """Libelle lisible : 'nom (Type)', ou 'id (non resolu)' si l'element est absent du modele."""
        el = self.by_id.get(el_id)
        if el is None:
            return f"{el_id} (non resolu)"
        return f"{self.name(el) or '(sans nom)'} ({el.get('@type', '?')})"

    # -- typage -------------------------------------------------------
    def typed_by(self, el: dict) -> list[tuple[str, dict | None]]:
        targets = schema.get("typing_target_keys")
        ids = [i for k in targets for i in self.ref_ids(el.get(k))]
        for key in schema.get("typing_container_keys"):
            for rid in self.ref_ids(el.get(key)):
                rel = self.by_id.get(rid)
                if rel and str(rel.get("@type", "")).endswith("Typing"):
                    ids.extend(i for k in targets for i in self.ref_ids(rel.get(k)))
        seen: set[str] = set()
        out: list[tuple[str, dict | None]] = []
        for i in ids:
            if i not in seen:
                seen.add(i)
                out.append((i, self.by_id.get(i)))
        return out
