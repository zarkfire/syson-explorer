"""Arborescence du modele : lignes visibles selon l'etat deplie/replie et un filtre par type.

Logique pure (sans Streamlit). La hierarchie suit la possession reelle (Memberships transparents,
voir ModelIndex.real_parent) ; les elements-relations n'apparaissent jamais comme noeuds.
"""
from __future__ import annotations

from dataclasses import dataclass

from models.index import ModelIndex, is_relationship

MAX_ROWS = 300


@dataclass(frozen=True)
class TreeRow:
    id: str
    level: int
    name: str
    type: str
    n_children: int      # enfants visibles (apres filtre)
    expanded: bool


def _sort_key(index: ModelIndex, el: dict) -> tuple[str, str]:
    return ((index.name(el) or "~").lower(), str(el.get("@type")))


def ancestors(index: ModelIndex, el_id: str) -> list[str]:
    """Proprietaires successifs, de la racine jusqu'au parent direct (sans l'element lui-meme)."""
    out: list[str] = []
    seen = {el_id}
    cur = index.real_parent(el_id)
    while cur and cur["@id"] not in seen:
        seen.add(cur["@id"])
        out.append(cur["@id"])
        cur = index.real_parent(cur["@id"])
    out.reverse()
    return out


def expand_to(index: ModelIndex, el_id: str, expanded: set[str]) -> None:
    """Deplie toutes les branches menant a l'element (pour le rendre visible dans l'arbre)."""
    expanded.update(ancestors(index, el_id))


def visible_ids(index: ModelIndex, types: set[str] | None = None, text: str = "") -> set[str] | None:
    """Ids a afficher pour un filtre (elements correspondants + leurs proprietaires) ; None = pas de filtre."""
    q = text.strip().lower()
    if not types and not q:
        return None
    keep: set[str] = set()
    for el in index.elements:
        eid, etype = el.get("@id"), str(el.get("@type", ""))
        if not eid or is_relationship(etype) or (types and etype not in types):
            continue
        if q and q not in (index.name(el) or "").lower() and q not in eid.lower():
            continue
        keep.add(eid)
        keep.update(ancestors(index, eid))
    return keep


def tree_rows(index: ModelIndex, expanded: set[str], visible: set[str] | None = None,
              max_rows: int = MAX_ROWS) -> tuple[list[TreeRow], bool]:
    """Lignes de l'arbre (parcours en profondeur) ; retourne (lignes, tronque).

    Avec un filtre (`visible`), toutes les branches menant aux correspondances sont depliees.
    Les cycles de possession (modele malforme) sont coupes.
    """
    filtered = visible is not None
    rows: list[TreeRow] = []

    def kids(el_id: str) -> list[dict]:
        ks = index.children(el_id)
        if visible is not None:
            ks = [k for k in ks if k["@id"] in visible]
        return sorted(ks, key=lambda k: _sort_key(index, k))

    roots = sorted((r for r in index.roots() if visible is None or r["@id"] in visible),
                   key=lambda r: _sort_key(index, r))      # elements nommes d'abord, comme pour les enfants
    stack: list[tuple[dict, int, frozenset[str]]] = [(r, 0, frozenset()) for r in reversed(roots)]
    while stack:
        if len(rows) >= max_rows:
            return rows, True
        el, level, path = stack.pop()
        eid = el["@id"]
        children = kids(eid)
        is_open = bool(children) and (filtered or eid in expanded)
        rows.append(TreeRow(eid, level, index.name(el) or "(sans nom)", str(el.get("@type", "?")),
                            len(children), is_open))
        if is_open:
            stack.extend((c, level + 1, path | {eid}) for c in reversed(children) if c["@id"] not in path
                         and c["@id"] != eid)
    return rows, False
