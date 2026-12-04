"""Graphe de relations entre elements : navigation entrante/sortante a partir des references du modele.

Trois natures d'aretes :
  structure : hierarchie de possession (Memberships transparents)      -> "contient" / "contenu par"
  relation  : relations SysML (FeatureTyping, Subsetting...) repliees sur l'element qui les possede
              ex. PartUsage --FeatureTyping.type--> PartDefinition
  reference : champ d'un element qui designe un autre element (connectorEnd, chainingFeature...)
Les elements-relations eux-memes (Membership, Typing...) restent consultables via `technical=True`.
Aucune relation n'est inventee : tout est lu dans les champs reels ; une cible absente du modele
est conservee avec resolved=False.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from config import schema
from models.index import ModelIndex, is_relationship

SKIP_KEYS = ("@id", "@type")


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    label: str
    kind: str                  # structure | relation | reference | technical
    via: str | None = None     # id de l'element-relation replie (ex. le FeatureTyping)
    resolved: bool = True


def _refs(value) -> list[str]:
    """Identifiants designes par une valeur {"@id": ..} ou une liste de telles valeurs (jamais une simple chaine)."""
    if isinstance(value, dict):
        return [value["@id"]] if isinstance(value.get("@id"), str) else []
    if isinstance(value, list):
        return [i for v in value for i in _refs(v)]
    return []


def iter_refs(element: dict) -> Iterator[tuple[str, str]]:
    """(champ, id cible) pour chaque reference portee par l'element."""
    for key, value in element.items():
        if key not in SKIP_KEYS:
            for ref in _refs(value):
                yield key, ref


class RelationGraph:
    def __init__(self, index: ModelIndex):
        self.index = index
        self._out: dict[str, list[Edge]] = {}
        self._in: dict[str, list[Edge]] = {}
        self._tech_out: dict[str, list[Edge]] = {}
        self._tech_in: dict[str, list[Edge]] = {}
        self._build()

    def _add(self, e: Edge, tech: bool = False) -> None:
        (self._tech_out if tech else self._out).setdefault(e.src, []).append(e)
        (self._tech_in if tech else self._in).setdefault(e.dst, []).append(e)

    def _build(self) -> None:
        idx = self.index
        structural = (set(schema.get("child_keys")) | set(schema.get("relationship_keys"))
                      | set(schema.get("owner_keys")))
        is_rel = {i: is_relationship(e.get("@type")) for i, e in idx.by_id.items()}

        # 1. hierarchie
        for el in idx.elements:
            eid = el.get("@id")
            if not eid or is_rel.get(eid):
                continue
            parent = idx.real_parent(eid)
            if parent:
                self._add(Edge(parent["@id"], eid, "contient", "structure"))

        # 2. proprietaire des elements-relations (a defaut de possession : l'element qui les designe)
        fallback_owner: dict[str, str] = {}
        for el in idx.elements:
            eid = el.get("@id")
            if not eid or is_rel.get(eid):
                continue
            for key, dst in iter_refs(el):
                if key not in structural and is_rel.get(dst) and idx.real_parent(dst) is None:
                    fallback_owner.setdefault(dst, eid)

        # 3. relations et references
        for el in idx.elements:
            eid = el.get("@id")
            if not eid:
                continue
            if not is_rel.get(eid):
                for key, dst in iter_refs(el):
                    if key in structural:
                        if dst not in idx.by_id:        # lien de possession casse : a signaler
                            self._add(Edge(eid, dst, key, "reference", resolved=False))
                        continue
                    if is_rel.get(dst):                 # alias d'une relation possedee : deja repliee
                        continue
                    self._add(Edge(eid, dst, key, "reference", resolved=dst in idx.by_id))
                continue
            owner = idx.real_parent(eid)
            owner_id = owner["@id"] if owner else fallback_owner.get(eid)
            rtype = str(el.get("@type"))
            for key, dst in iter_refs(el):
                if key in structural:
                    continue
                known = dst in idx.by_id
                parent_of_dst = idx.real_parent(dst) if known else None
                if owner_id is None:
                    self._add(Edge(eid, dst, key, "technical", resolved=known), tech=True)
                    continue
                if dst == owner_id or (parent_of_dst and parent_of_dst["@id"] == owner_id):
                    continue                             # retour vers le proprietaire ou doublon de la hierarchie
                self._add(Edge(owner_id, dst, f"{rtype}.{key}", "relation", via=eid, resolved=known))
            # vue technique de l'element-relation lui-meme
            for key, dst in iter_refs(el):
                if key not in structural:
                    self._add(Edge(eid, dst, key, "technical", resolved=dst in idx.by_id), tech=True)

        for table in (self._out, self._in, self._tech_out, self._tech_in):
            for edges in table.values():
                edges.sort(key=lambda e: (e.label, e.dst, e.src))

    # -- acces ---------------------------------------------------------
    def outgoing(self, el_id: str, technical: bool = False) -> list[Edge]:
        return self._out.get(el_id, []) + (self._tech_out.get(el_id, []) if technical else [])

    def incoming(self, el_id: str, technical: bool = False) -> list[Edge]:
        return self._in.get(el_id, []) + (self._tech_in.get(el_id, []) if technical else [])

    def n_unresolved(self, el_id: str) -> int:
        return sum(1 for e in self.outgoing(el_id, technical=True) if not e.resolved)

    def neighbors(self, el_id: str, technical: bool = False) -> set[str]:
        return ({e.dst for e in self.outgoing(el_id, technical)}
                | {e.src for e in self.incoming(el_id, technical)}) - {el_id}


def relation_graph(index: ModelIndex) -> RelationGraph:
    """Graphe memorise sur l'index (construit une seule fois par chargement du modele)."""
    if "relation_graph" not in index.memo:
        index.memo["relation_graph"] = RelationGraph(index)
    return index.memo["relation_graph"]
