"""Extraction d'un sous-modele : elements choisis + descendants (+ elements references, en profondeur bornee).

Le resultat est une liste d'elements au format de l'API, rechargeable comme jeu de test.
Les references qui sortent du sous-modele sont listees (jamais ignorees en silence).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from config import schema
from models.index import ModelIndex
from models.relations import iter_refs


@dataclass
class SubModel:
    element_ids: list[str]                       # ordre d'origine du modele
    roots: list[str]
    missing_roots: list[str] = field(default_factory=list)
    referenced_ids: list[str] = field(default_factory=list)   # ajoutes pour referencement (incomplets : sans leurs descendants)
    external_refs: list[dict] = field(default_factory=list)   # references sortantes non incluses

    def elements(self, index: ModelIndex) -> list[dict]:
        keep = set(self.element_ids)
        return [e for e in index.elements if e.get("@id") in keep]


def extract_submodel(index: ModelIndex, root_ids: list[str], include_descendants: bool = True,
                     referenced_depth: int = 0) -> SubModel:
    if not 0 <= referenced_depth <= 5:
        raise ValueError("referenced_depth doit etre compris entre 0 et 5")
    owner_keys = set(schema.get("owner_keys"))
    roots = [r for r in dict.fromkeys(root_ids) if r in index.by_id]
    missing = [r for r in dict.fromkeys(root_ids) if r not in index.by_id]

    included: set[str] = set(roots)
    if include_descendants:
        stack = list(roots)
        while stack:
            for child in index.raw_children(stack.pop()):
                if child not in included:
                    included.add(child)
                    stack.append(child)

    referenced: set[str] = set()
    frontier = set(included)
    for _ in range(referenced_depth):
        new: set[str] = set()
        for eid in frontier:
            for key, dst in iter_refs(index.by_id[eid]):
                if key not in owner_keys and dst in index.by_id and dst not in included and dst not in new:
                    new.add(dst)
        referenced |= new
        included |= new
        frontier = new

    external: list[dict] = []
    for eid in sorted(included):
        for key, dst in iter_refs(index.by_id[eid]):
            if key in owner_keys or dst in included:
                continue
            target = index.by_id.get(dst)
            external.append({"element": index.label(eid), "id": eid, "champ": key, "cible": index.label(dst),
                             "cible_id": dst, "cible_dans_le_modele": target is not None})
    order = {e["@id"]: i for i, e in enumerate(index.elements) if "@id" in e}
    return SubModel(sorted(included, key=lambda i: order.get(i, 0)), roots, missing,
                    sorted(referenced, key=lambda i: order.get(i, 0)), external)
