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

_TYPE_COLORS = ("#0072B2", "#E69F00", "#009E73", "#CC79A7", "#D55E00", "#56B4E9",
                "#6A3D9A", "#8C6D31", "#1B9E77", "#E7298A", "#7570B3", "#A6761D")
_TYPE_FONT_COLORS = ("#ffffff", "#17202A", "#ffffff", "#17202A", "#ffffff", "#17202A",
                     "#ffffff", "#ffffff", "#17202A", "#ffffff", "#ffffff", "#17202A")
_TYPE_SHAPES = ("ellipse", "hexagon", "diamond", "component", "octagon", "parallelogram",
                "box", "invhouse", "trapezium", "doublecircle", "folder", "note")
_KNOWN_TYPE_ORDER = ("ConnectionUsage", "FlowConnectionUsage", "FlowUsage",
                     "SuccessionFlowConnectionUsage", "SuccessionAsUsage", "ItemFlow",
                     "InterfaceUsage", "Dependency", "BindingConnectorAsUsage",
                     "ConnectorAsUsage", "Connector")


def connector_style_map(types: Iterable[str]) -> dict[str, dict[str, str]]:
    """Styles stables et distincts pour les types de connecteurs d'un diagramme."""
    kinds = set(types)
    unknown = sorted(kinds - set(_KNOWN_TYPE_ORDER))
    positions = {kind: i for i, kind in enumerate(_KNOWN_TYPE_ORDER) if kind in kinds}
    positions.update({kind: len(_KNOWN_TYPE_ORDER) + i for i, kind in enumerate(unknown)})
    return {kind: {"color": _TYPE_COLORS[i % len(_TYPE_COLORS)],
                   "fontcolor": _TYPE_FONT_COLORS[i % len(_TYPE_FONT_COLORS)],
                   "shape": _TYPE_SHAPES[i % len(_TYPE_SHAPES)]}
            for kind, i in positions.items()}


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
                       connector_as_node: bool = True, rankdir: str = "LR",
                       label_mode: str = "Nom + type") -> tuple[str, dict[str, str]]:
    """Retourne (dot, registre noeud->id) pour une liste de lignes ConnectorExtractor."""
    rows = list(rows)
    styles = connector_style_map(str(row.get("@type", "?")) for row in rows)
    b = _Builder(ports_by_id)
    for row in rows:
        s, t = b.endpoint(row, "end1"), b.endpoint(row, "end2")
        directed = bool(row.get("directed"))
        arrow = "normal" if directed else "none"
        kind = str(row.get("@type", "?"))
        style = styles[kind]
        name = row.get("name") or "(connecteur sans nom)"
        label = {"Nom + type": f"{name}\n[{kind}]", "Nom": name,
                 "Type": kind, "Aucune": ""}.get(label_mode, f"{name}\n[{kind}]")
        item = row.get("item")
        if item and item != "non renseigne":
            label += f"\n<{item}>"
        if connector_as_node:
            c, new = b._node(("conn", row["id"]))
            if new:
                b.loose.append(f'{c} [label={_q(label)}, shape={style["shape"]}, style=filled, '
                               f'fillcolor="{style["color"]}", fontcolor="{style["fontcolor"]}", '
                               f'tooltip={_q(kind + " " + row["id"])}];')
                b.registry[c] = row["id"]
            b.edges.append(f'{s} -> {c} [arrowhead=none, color="{style["color"]}"];')
            b.edges.append(f'{c} -> {t} [arrowhead={arrow}, color="{style["color"]}"];')
        else:
            b.edges.append(f'{s} -> {t} [label={_q(label)}, arrowhead={arrow}, dir=forward, '
                           f'color="{style["color"]}", fontcolor="{style["color"]}"];')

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


def build_overview_dot(rows: Iterable[dict], rankdir: str = "LR", label_mode: str = "Type + nombre") -> str:
    """Vue d'ensemble : aretes regroupees par paire de Parts et type de connecteur.

    Fleche pour les relations orientees ; les connexions non orientees sont regroupees sans fleche.
    """
    pairs: Counter = Counter()
    names: dict[str, str] = {}
    orphans: set[str] = set()
    rows = list(rows)
    styles = connector_style_map(str(r.get("@type", "?")) for r in rows)
    for r in rows:
        endpoints = []
        for side in ("end1", "end2"):
            pid = r.get(f"{side}_part_id")
            if pid:
                names[pid] = r.get(f"{side}_part_name") or pid
                endpoints.append(pid)
            else:
                orphan = f"orphan:{r['id']}:{side}"
                note = r.get(f"{side}_note") or "cible absente"
                names[orphan] = f"Non rattaché — {r.get('name') or r['id']} ({side})\n{note[:70]}"
                orphans.add(orphan)
                endpoints.append(orphan)
        s, t = endpoints
        directed = bool(r.get("directed"))
        kind = str(r.get("@type", "?"))
        key = (s, t, True, kind) if directed else (*sorted((s, t)), False, kind)
        pairs[key] += 1
    ids = {pid: f"p{i}" for i, pid in enumerate(names)}
    out = ["digraph G {", f"  rankdir={rankdir};",
           '  node [fontname="Helvetica", shape=box, style="rounded,filled", '
           f'fillcolor="{PART_FILL}"]; edge [fontname="Helvetica", fontsize=9];']
    for pid, n in ids.items():
        if pid in orphans:
            out.append(f'  {n} [label={_q(names[pid])}, shape=box, style="dashed,filled", '
                       f'fillcolor="#FDEDEC", color="{UNRES_COLOR}", fontcolor="{UNRES_COLOR}"];')
        else:
            out.append(f"  {n} [label={_q(names[pid])}];")
    for (s, t, directed, kind), c in pairs.items():
        style = styles[kind]
        label = {"Type + nombre": f"{kind} ({c})", "Type": kind, "Aucune": ""}.get(label_mode, f"{kind} ({c})")
        out.append(f'  {ids[s]} -> {ids[t]} [label={_q(label)}, '
                   f'arrowhead={"normal" if directed else "none"}, color="{style["color"]}", '
                   f'fontcolor="{style["color"]}", penwidth=2];')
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
