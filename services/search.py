"""Recherche d'elements par nom, type ou identifiant (classement par pertinence)."""
from __future__ import annotations

from models.index import ModelIndex, is_relationship


def search(index: ModelIndex, text: str, types: set[str] | None = None, limit: int = 100,
           include_technical: bool = False) -> list[str]:
    """Identifiants des elements correspondants : nom exact, debut de nom, nom contenant, type, id."""
    q = text.strip().lower()
    if not q:
        return []
    ranked: list[tuple[int, str, str]] = []
    for el in index.elements:
        eid, etype = el.get("@id"), str(el.get("@type", ""))
        if not eid or (types and etype not in types):
            continue
        if not include_technical and is_relationship(etype):
            continue
        name = (index.name(el) or "").lower()
        if q == eid.lower():
            rank = 0
        elif name == q:
            rank = 1
        elif name.startswith(q):
            rank = 2
        elif q in name:
            rank = 3
        elif q in etype.lower():
            rank = 4
        elif q in eid.lower():
            rank = 5
        else:
            continue
        ranked.append((rank, name, eid))
    ranked.sort()
    return [eid for _, _, eid in ranked[:limit]]
