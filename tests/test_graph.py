import json
from pathlib import Path

from extractors.connectors import ConnectorExtractor
from extractors.ports import PortExtractor
from models.index import ModelIndex
from visualization.graph import build_exchange_dot, build_overview_dot

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


def _rows():
    idx = ModelIndex(json.loads(FIX.read_text()))
    ports = {p["id"]: p for p in PortExtractor().extract(idx)}
    return ConnectorExtractor().extract(idx), ports


def test_dot_structure_part_port_connector():
    rows, ports = _rows()
    dot, reg = build_exchange_dot(rows, ports)
    assert dot.startswith("digraph G {") and dot.rstrip().endswith("}")
    assert dot.count("subgraph cluster_") == 2          # sensor1 et ctrl
    assert '"sensor1"' in dot and '"ctrl"' in dot
    assert "dataOut\\n[out]" in dot                      # direction affichee quand connue
    assert "<Temperature>" in dot                        # item echange
    # le registre relie chaque noeud a l'id SysML de l'element (navigation vers les proprietes)
    assert {"dataOut", "dataIn", "c1"} <= set(reg.values())


def test_unresolved_end_is_drawn_as_placeholder():
    rows, ports = _rows()
    dot, _ = build_exchange_dot([r for r in rows if r["name"] == "c2"], ports)
    assert "? non resolu" in dot and "dashed" in dot


def test_directed_arrow_only_for_flows():
    rows, ports = _rows()
    c1 = [r for r in rows if r["name"] == "c1"]
    c2 = [r for r in rows if r["name"] == "c2"]
    assert "arrowhead=normal" not in build_exchange_dot(c1, ports)[0]
    assert "arrowhead=normal" in build_exchange_dot(c2, ports)[0]


def test_edge_mode_without_connector_node():
    rows, ports = _rows()
    dot, _ = build_exchange_dot([r for r in rows if r["name"] == "c1"], ports, connector_as_node=False)
    assert "shape=ellipse" not in dot and 'label="c1' in dot


def test_quotes_are_escaped():
    row = {"id": "x", "name": 'a"b', "@type": "ConnectionUsage", "directed": False,
           "end1_part_id": "p", "end1_part_name": "P", "end1_port_id": "q", "end1_port_name": "Q",
           "end2_part_id": "p", "end2_part_name": "P", "end2_port_id": "q2", "end2_port_name": "Q2"}
    assert 'a\\"b' in build_exchange_dot([row])[0]


def test_overview_counts_pairs():
    rows, _ = _rows()
    dot = build_overview_dot(rows)
    assert 'label="ConnectionUsage (1)"' in dot
    assert 'label="FlowConnectionUsage (1)"' in dot
    assert "Non rattaché" in dot                             # c2 : extremite non resolue affichee
    assert dot.count("->") == 2
    assert 'label=""' in build_overview_dot(rows, label_mode="Aucune")
