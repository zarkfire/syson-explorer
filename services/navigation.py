"""Navigation libre entre elements : historique (retour/avance), fil d'Ariane, arborescence.

Logique pure (sans Streamlit) pour rester testable ; l'interface ne fait que l'afficher.
`current = None` designe le niveau des racines.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from models.index import ModelIndex

HISTORY_LIMIT = 100


@dataclass
class NavigationState:
    current: str | None = None
    back_stack: list[str | None] = field(default_factory=list)
    forward_stack: list[str | None] = field(default_factory=list)

    def goto(self, el_id: str | None) -> bool:
        if el_id == self.current:
            return False
        self.back_stack.append(self.current)
        del self.back_stack[:-HISTORY_LIMIT]
        self.forward_stack.clear()
        self.current = el_id
        return True

    @property
    def can_back(self) -> bool:
        return bool(self.back_stack)

    @property
    def can_forward(self) -> bool:
        return bool(self.forward_stack)

    def back(self) -> bool:
        if not self.back_stack:
            return False
        self.forward_stack.append(self.current)
        self.current = self.back_stack.pop()
        return True

    def forward(self) -> bool:
        if not self.forward_stack:
            return False
        self.back_stack.append(self.current)
        self.current = self.forward_stack.pop()
        return True

    def up(self, index: ModelIndex) -> bool:
        """Remonte au proprietaire (ou aux racines s'il n'y en a pas)."""
        if self.current is None:
            return False
        parent = index.real_parent(self.current)
        return self.goto(parent["@id"] if parent else None)

    def reset_if_missing(self, index: ModelIndex) -> None:
        """Apres un rafraichissement, un element disparu du modele ramene aux racines."""
        if self.current is not None and self.current not in index.by_id:
            self.current = None
        self.back_stack[:] = [i for i in self.back_stack if i is None or i in index.by_id]
        self.forward_stack[:] = [i for i in self.forward_stack if i is None or i in index.by_id]


def breadcrumb(index: ModelIndex, el_id: str | None) -> list[tuple[str | None, str]]:
    """[(id, libelle)] de la racine jusqu'a l'element ; commence par (None, 'Racines')."""
    trail: list[tuple[str | None, str]] = []
    cur, seen = index.by_id.get(el_id) if el_id else None, set()
    while cur and cur["@id"] not in seen:
        seen.add(cur["@id"])
        trail.append((cur["@id"], index.name(cur) or f"<{cur.get('@type')}>"))
        cur = index.real_parent(cur["@id"])
    return [(None, "Racines")] + list(reversed(trail))


def _sort_key(index: ModelIndex, el: dict) -> tuple[str, str]:
    return (index.name(el) or "~", str(el.get("@type")))


def subtree_rows(index: ModelIndex, root_id: str | None, depth: int = 2,
                 max_nodes: int = 500) -> tuple[list[dict], bool]:
    """Arborescence aplatie, indentee, a partir d'un element (ou des racines si None).

    Retourne (lignes, tronque). Chaque ligne : id, arbre (nom indente), nom, @type, depth, n_enfants.
    """
    rows: list[dict] = []
    truncated = False

    def add(el: dict, level: int) -> bool:
        nonlocal truncated
        if len(rows) >= max_nodes:
            truncated = True
            return False
        kids = index.children(el["@id"])
        mark = "  " * level + ("▾ " if kids and level < depth else "▸ " if kids else "• ")
        rows.append({"id": el["@id"], "arbre": mark + (index.name(el) or "(sans nom)"),
                     "nom": index.name(el) or "(sans nom)", "@type": el.get("@type", "?"),
                     "depth": level, "n_enfants": len(kids)})
        if level < depth:
            for child in sorted(kids, key=lambda e: _sort_key(index, e)):
                if not add(child, level + 1):
                    return False
        return True

    start = [index.by_id[root_id]] if root_id and root_id in index.by_id else index.roots()
    for el in start:
        if not add(el, 0):
            break
    return rows, truncated
