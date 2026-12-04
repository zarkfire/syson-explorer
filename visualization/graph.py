"""Generation de diagrammes DOT (Graphviz) a partir des lignes d'echanges extraites.

Rendu : Part (cluster) > Port > Connecteur > Port > Part (cluster).
Aucune dependance au binaire Graphviz : st.graphviz_chart rend le DOT cote navigateur.
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable

PART_FILL = "#eef3fb"
PORT_FILL = "#ffffff"
CONN_FILL = "#fff4d6"
UNRES_COLOR = "#c0392b"


def _q(value) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _port_label(name: str | None, info: dict | None) -> str:
    label = name or "(port sans nom)"
    d = (info or {}).get("direction")
    if d and d != "non renseigne":
        label += f"\n[{d}]"
    if (info or {}).get("conjugated") is True:
        label += " ~"
    return label


class _Builder:
    def __init__(self, ports_by_id: dict[str, dict] | None):
        self.ports_by_id = ports_by_id or {}
        self.parts: dict[str, str] = {}              # part_id -> label
        self.part_nodes: dict[str, list[str]] = {}   # part_id -> lignes DOT de noeuds
        self.nodes: dict[tuple, str] = {}            # cle -> nom de noeud
        self.edges: list[str] = []
        self.loose: list[str] = []                   # noeuds hors cluster
        self.registry: dict[str, str] = {}           # nom de noeud -> id element SysML (navigation)

    def _node(self, key: tuple) -> tuple[str, bool]:
        if key in self.nodes:
            return self.nodes[key], False
        name = f"n{len(self.nodes)}"
        self.nodes[key] = name
        return name, True

    def endpoint(self, row: dict, side: str) -> str:
        part_id, part_name = row.get(f"{side}_part_id"), row.get(f"{side}_part_name")
        port_id, port_name = row.get(f"{side}_port_id"), row.get(f"{side}_port_name")
        if not part_id and not port_id:
            name, new = self._node(("unres", row["id"], side))
            if new:
                note = row.get(f"{side}_note") or "extremite non resolue"
                label = _q("? non resolu\n" + note[:60])   # hors f-string : Python 3.11 l'interdit
                self.loose.append(f'{name} [label={label}, shape=box, style=dashed, '
                                  f'color="{UNRES_COLOR}", fontcolor="{UNRES_COLOR}"];')
            return name
        if part_id and part_id not in self.parts:
            self.parts[part_id] = part_name or part_id
            self.part_nodes[part_id] = []
        if port_id:
            name, new = self._node(("port", port_id, part_id))
            if new:
                label = _port_label(port_name, self.ports_by_id.get(port_id))
                line = f'{name} [label={_q(label)}, shape=box, style=filled, fillcolor="{PORT_FILL}", ' \
                       f'tooltip={_q(port_id)}];'
                (self.part_nodes[part_id] if part_id else self.loose).append(line)
                self.registry[name] = port_id
            return name
        assert part_id is not None   # garanti : sans part ni port, l'extremite est deja traitee plus haut
        name, new = self._node(("part", part_id))  # connexion directe sur la part
        if new:
            self.part_nodes[part_id].append(
                f'{name} [label={_q(part_name or part_id)}, shape=box, style="rounded,dashed"];')
            self.registry[name] = part_id
        return name


def build_exchange_dot(rows: Iterable[dict], ports_by_id: dict[str, dict] | None = None,
                       connector_as_node: bool = True, rankdir: str = "LR") -> tuple[str, dict[str, str]]:
    """Retourne (dot, registre noeud->id) pour une liste de lignes ConnectorExtractor."""
    b = _Builder(ports_by_id)
    for row in rows:
        s, t = b.endpoint(row, "end1"), b.endpoint(row, "end2")
        directed = bool(row.get("directed"))
        arrow = "normal" if directed else "none"
        label = row.get("name") or "(connecteur sans nom)"
        item = row.get("item")
        if item and item != "non renseigne":
            label += f"\n<{item}>"
        if connector_as_node:
            c, new = b._node(("conn", row["id"]))
            if new:
                b.loose.append(f'{c} [label={_q(label)}, shape=ellipse, style=filled, '
                               f'fillcolor="{CONN_FILL}", tooltip={_q(row["@type"] + " " + row["id"])}];')
                b.registry[c] = row["id"]
            b.edges.append(f"{s} -> {c} [arrowhead=none];")
            b.edges.append(f"{c} -> {t} [arrowhead={arrow}];")
        else:
            b.edges.append(f"{s} -> {t} [label={_q(label)}, arrowhead={arrow}, dir=forward];")

    dup = Counter(b.parts.values())
    out = ["digraph G {", f"  rankdir={rankdir}; compound=true; nodesep=0.4; ranksep=0.9;",
           '  node [fontname="Helvetica", fontsize=10]; edge [fontname="Helvetica", fontsize=9];']
    for n, (pid, label) in enumerate(b.parts.items()):
        shown = f"{label}\n({pid[:8]})" if dup[label] > 1 else label
        out.append(f"  subgraph cluster_{n} {{")
        out.append(f'    label={_q(shown)}; style="rounded,filled"; fillcolor="{PART_FILL}"; color="#5b7db1";')
        out += [f"    {n}" for n in b.part_nodes[pid]]
        out.append("  }")
    out += [f"  {n}" for n in b.loose]
    out += [f"  {e}" for e in b.edges]
    out.append("}")
    return "\n".join(out), b.registry


def build_overview_dot(rows: Iterable[dict], rankdir: str = "LR") -> str:
    """Vue d'ensemble : une arete par couple de Parts, etiquetee par le nombre de connecteurs.

    Fleche uniquement pour les flux orientes ; les connexions non orientees sont regroupees sans fleche.
    """
    pairs: Counter = Counter()
    names: dict[str, str] = {}
    for r in rows:
        s, t = r.get("end1_part_id"), r.get("end2_part_id")
        if not s or not t:
            continue
        names[s], names[t] = r.get("end1_part_name") or s, r.get("end2_part_name") or t
        directed = bool(r.get("directed"))
        key = (s, t, True) if directed else (*sorted((s, t)), False)
        pairs[key] += 1
    ids = {pid: f"p{i}" for i, pid in enumerate(names)}
    out = ["digraph G {", f"  rankdir={rankdir};",
           '  node [fontname="Helvetica", shape=box, style="rounded,filled", '
           f'fillcolor="{PART_FILL}"]; edge [fontname="Helvetica", fontsize=9];']
    out += [f"  {n} [label={_q(names[pid])}];" for pid, n in ids.items()]
    for (s, t, directed), c in pairs.items():
        out.append(f'  {ids[s]} -> {ids[t]} [label="{c}", arrowhead={"normal" if directed else "none"}];')
    out.append("}")
    return "\n".join(out)


def build_neighborhood_dot(index, center: str, edges: Iterable, nodes: Iterable[str], rankdir: str = "LR") -> str:
    """Voisinage d'un element : noeuds = elements (nom + type), aretes = relations (pointilles = references)."""
    ids = {n: f"n{i}" for i, n in enumerate(sorted(nodes))}
    out = ["digraph G {", f"  rankdir={rankdir}; nodesep=0.35; ranksep=0.8;",
           '  node [fontname="Helvetica", fontsize=10, shape=box, style="rounded,filled", fillcolor="#ffffff"];',
           '  edge [fontname="Helvetica", fontsize=9];']
    for node, name in ids.items():
        el = index.by_id.get(node) or {}
        label = f"{index.name(el) or '(sans nom)'}\n{el.get('@type', '?')}"
        extra = f', fillcolor="{CONN_FILL}", penwidth=2' if node == center else ""
        out.append(f"  {name} [label={_q(label)}, tooltip={_q(node)}{extra}];")
    for e in edges:
        if e.src in ids and e.dst in ids:
            style = "dashed" if e.kind == "reference" else "solid"
            out.append(f"  {ids[e.src]} -> {ids[e.dst]} [label={_q(e.label)}, style={style}];")
    out.append("}")
    return "\n".join(out)


def build_paths_dot(paths: Iterable, src: str, dst: str, rankdir: str = "LR") -> str:
    """Chemins de communication entre Parts : fleche seulement pour un sens defini (flux)."""
    ids: dict[str, str] = {}
    labels: dict[str, str] = {}
    edges: dict[tuple[str, str, str], bool] = {}
    for p in paths:
        for h in p.hops:
            for pid, pname in ((h.from_id, h.from_part), (h.to_id, h.to_part)):
                ids.setdefault(pid, f"n{len(ids)}")
                labels[pid] = pname
            key = (h.from_id, h.to_id, h.connector_id)
            if h.directed or (h.to_id, h.from_id, h.connector_id) not in edges:
                edges[key] = h.directed
    out = ["digraph G {", f"  rankdir={rankdir}; nodesep=0.5; ranksep=1.0;",
           '  node [fontname="Helvetica", shape=box, style="rounded,filled", fillcolor="#eef3fb"];',
           '  edge [fontname="Helvetica", fontsize=9];']
    for pid, n in ids.items():
        extra = f', fillcolor="{CONN_FILL}", penwidth=2' if pid in (src, dst) else ""
        out.append(f"  {n} [label={_q(labels[pid])}{extra}];")
    names = {h.connector_id: h.connector_name for p in paths for h in p.hops}
    for (a, b, cid), directed in edges.items():
        out.append(f'  {ids[a]} -> {ids[b]} [label={_q(names[cid])}, arrowhead={"normal" if directed else "none"}];')
    out.append("}")
    return "\n".join(out)
