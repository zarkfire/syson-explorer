"""Chemins de communication indirects entre Parts (A -> X -> B), a partir des connecteurs extraits.

Regles (aucun sens invente) :
  * connecteur oriente (flux) : franchissable de l'extremite 1 vers l'extremite 2 uniquement ;
  * connecteur non oriente    : franchissable dans les deux sens (connectivite, pas flux de donnees) ;
  * extremites non resolues ou connecteur boucle sur une meme Part : ignores.
Un chemin n'implique PAS qu'une donnee circule de bout en bout : le comportement interne des Parts
intermediaires n'est pas connu.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass

DEFAULT_MAX_HOPS = 4
DEFAULT_MAX_PATHS = 50


@dataclass(frozen=True)
class Hop:
    connector_id: str
    connector_name: str
    connector_type: str
    from_id: str
    from_part: str
    from_port: str | None
    to_id: str
    to_part: str
    to_port: str | None
    directed: bool


@dataclass(frozen=True)
class CommPath:
    hops: tuple[Hop, ...]

    @property
    def parts(self) -> list[str]:
        return [self.hops[0].from_part] + [h.to_part for h in self.hops]

    @property
    def length(self) -> int:
        return len(self.hops)

    @property
    def all_directed(self) -> bool:
        """Vrai si chaque saut suit un sens explicitement defini (flux)."""
        return all(h.directed for h in self.hops)

    def describe(self) -> str:
        out = self.hops[0].from_part
        for h in self.hops:
            out += f" {'-' + h.connector_name + '->' if h.directed else '-' + h.connector_name + '-'} {h.to_part}"
        return out


def _usable(r: dict) -> bool:
    a, b = r.get("end1_part_id"), r.get("end2_part_id")
    return bool(r.get("end1_resolved") and r.get("end2_resolved") and a and b and a != b)


def build_adjacency(rows: list[dict]) -> dict[str, list[Hop]]:
    adj: dict[str, list[Hop]] = defaultdict(list)
    for r in rows:
        if not _usable(r):
            continue
        directed = bool(r.get("directed"))
        common = (r["id"], r.get("name") or r["id"], r.get("@type", "?"))
        fwd = Hop(*common, r["end1_part_id"], r.get("end1_part_name") or r["end1_part_id"], r.get("end1_port_name"),
                  r["end2_part_id"], r.get("end2_part_name") or r["end2_part_id"], r.get("end2_port_name"), directed)
        adj[fwd.from_id].append(fwd)
        if not directed:
            adj[r["end2_part_id"]].append(Hop(*common, fwd.to_id, fwd.to_part, fwd.to_port,
                                              fwd.from_id, fwd.from_part, fwd.from_port, directed))
    for hops in adj.values():
        hops.sort(key=lambda h: (h.to_part, h.connector_name))
    return adj


def find_paths(rows: list[dict], src: str, dst: str, max_hops: int = DEFAULT_MAX_HOPS,
               max_paths: int = DEFAULT_MAX_PATHS) -> tuple[list[CommPath], bool]:
    """Chemins simples (sans Part repetee) de `src` a `dst`, tries par longueur ; (chemins, tronque)."""
    adj = build_adjacency(rows)
    found: list[CommPath] = []
    truncated = False
    # parcours en largeur : les chemins les plus courts sortent en premier
    queue: deque[tuple[str, tuple[Hop, ...], frozenset[str]]] = deque([(src, (), frozenset({src}))])
    while queue:
        node, hops, seen = queue.popleft()
        if len(hops) >= max_hops:
            continue
        for h in adj.get(node, []):
            if h.to_id in seen:
                continue
            path = hops + (h,)
            if h.to_id == dst:
                if len(found) >= max_paths:
                    truncated = True
                    return found, truncated
                found.append(CommPath(path))
            else:
                queue.append((h.to_id, path, seen | {h.to_id}))
    return found, truncated


def reachable_parts(rows: list[dict], src: str, max_hops: int = 3) -> dict[str, int]:
    """{id de Part: nombre minimal de sauts} atteignables depuis `src` (hors `src`)."""
    adj = build_adjacency(rows)
    dist = {src: 0}
    queue = deque([src])
    while queue:
        node = queue.popleft()
        if dist[node] >= max_hops:
            continue
        for h in adj.get(node, []):
            if h.to_id not in dist:
                dist[h.to_id] = dist[node] + 1
                queue.append(h.to_id)
    dist.pop(src)
    return dist


def communicating_parts(rows: list[dict], part_id: str) -> list[dict]:
    """Parts directement connectees a `part_id` : nom, nb de connecteurs, presence d'un sens defini."""
    agg: dict[str, dict] = {}
    for h in build_adjacency(rows).get(part_id, []):
        a = agg.setdefault(h.to_id, {"id": h.to_id, "part": h.to_part, "connecteurs": [], "oriente": False})
        a["connecteurs"].append(h.connector_name)
        a["oriente"] = a["oriente"] or h.directed
    return sorted(({**v, "nb": len(v["connecteurs"]), "connecteurs": "; ".join(v["connecteurs"])}
                   for v in agg.values()), key=lambda d: d["part"])
