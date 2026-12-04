"""Dependances et voisinage d'un element, a partir du graphe de relations (profondeur bornee).

`out` = ce dont l'element depend (relations/references sortantes) ; `in` = ce qui le designe.
Seules les aretes resolues sont suivies ; la hierarchie n'est incluse que sur demande.
"""
from __future__ import annotations

from collections import deque

from models.relations import Edge, RelationGraph

SEMANTIC_KINDS = ("relation", "reference")


def _edges(graph: RelationGraph, node: str, direction: str, technical: bool) -> list[Edge]:
    out = graph.outgoing(node, technical) if direction in ("out", "both") else []
    inc = graph.incoming(node, technical) if direction in ("in", "both") else []
    return out + inc


def reachable(graph: RelationGraph, start: str, direction: str = "out", max_depth: int = 2,
              kinds: tuple[str, ...] = SEMANTIC_KINDS, technical: bool = False) -> dict[str, int]:
    """{id: distance minimale} des elements atteignables depuis `start` (hors `start`)."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if dist[node] >= max_depth:
            continue
        for e in _edges(graph, node, direction, technical):
            if e.kind not in kinds or not e.resolved:
                continue
            nxt = e.dst if e.src == node else e.src
            if direction == "out" and e.src != node:
                continue
            if direction == "in" and e.dst != node:
                continue
            if nxt not in dist:
                dist[nxt] = dist[node] + 1
                queue.append(nxt)
    dist.pop(start)
    return dist


def neighborhood(graph: RelationGraph, center: str, depth: int = 1, direction: str = "both",
                 kinds: tuple[str, ...] = SEMANTIC_KINDS, max_nodes: int = 40,
                 technical: bool = False) -> tuple[list[Edge], set[str], bool]:
    """Aretes et noeuds a moins de `depth` relations de `center` ; (aretes, noeuds, tronque)."""
    nodes = {center}
    edges: dict[tuple[str, str, str], Edge] = {}
    dist = {center: 0}
    queue = deque([center])
    truncated = False
    while queue:
        node = queue.popleft()
        if dist[node] >= depth:
            continue
        for e in _edges(graph, node, direction, technical):
            if e.kind not in kinds or not e.resolved:
                continue
            nxt = e.dst if e.src == node else e.src
            if nxt not in nodes:
                if len(nodes) >= max_nodes:
                    truncated = True
                    continue
                nodes.add(nxt)
                dist[nxt] = dist[node] + 1
                queue.append(nxt)
            edges[(e.src, e.dst, e.label)] = e
    return list(edges.values()), nodes, truncated
