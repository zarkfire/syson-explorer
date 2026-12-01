"""Sens des echanges : un sens n'est affiche que s'il est defini dans le modele."""
import json
from pathlib import Path

import pytest

from extractors.base import cached_rows
from models.index import ModelIndex
from services.exchanges import exchanges_between, n2_matrix
from services.extraction import extract_scope
from visualization.graph import build_exchange_dot, build_overview_dot

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


def _elements(resolve_flow: bool):
    els = json.loads(FIX.read_text())
    if resolve_flow:     # c2 (FlowConnectionUsage) : sensor1.dataOut -> ctrl.dataIn, entierement resolu
        for e in els:
            if e["@id"] == "rs3":
                e["referencedFeature"] = {"@id": "f1"}
            if e["@id"] == "rs4":
                e["referencedFeature"] = {"@id": "f2"}
    return els


@pytest.fixture
def idx_flow():
    return ModelIndex(_elements(True))


def row(idx, name):
    return next(r for r in cached_rows(idx, "connectors") if r["name"] == name)


def test_columns_are_neutral_not_source_target(idx_flow):
    r = row(idx_flow, "c1")
    assert not [k for k in r if k.startswith(("source_", "target_"))]
    assert {"end1_part_name", "end2_part_name", "end1_port_direction", "sens"} <= set(r)


def test_undirected_connection_has_no_sens(idx_flow):
    c1 = row(idx_flow, "c1")
    assert c1["directed"] is False and c1["sens"] == "non defini"
    for a, b in (("sensor1", "ctrl"), ("ctrl", "sensor1")):
        rows = [r for r in exchanges_between(idx_flow, a, b) if r["name"] == "c1"]
        assert rows[0]["orientation"] == "non oriente"


def test_resolved_flow_is_oriented(idx_flow):
    c2 = row(idx_flow, "c2")
    assert c2["directed"] is True and c2["sens"].startswith("end1 -> end2")
    assert (c2["end1_part_name"], c2["end2_part_name"]) == ("sensor1", "ctrl")
    fwd = [r for r in exchanges_between(idx_flow, "sensor1", "ctrl") if r["name"] == "c2"]
    rev = [r for r in exchanges_between(idx_flow, "ctrl", "sensor1") if r["name"] == "c2"]
    assert fwd[0]["orientation"] == "A->B" and rev[0]["orientation"] == "B->A"


def test_port_direction_comes_from_model(idx_flow):
    c1 = row(idx_flow, "c1")
    assert (c1["end1_port_direction"], c1["end2_port_direction"]) == ("out", "in")


def test_port_without_direction_is_not_invented():
    els = _elements(False)
    for e in els:
        e.pop("direction", None)
    c1 = row(ModelIndex(els), "c1")
    assert c1["end1_port_direction"] == "non renseigne"


def test_n2_directed_counts_one_way_undirected_both(idx_flow):
    m = n2_matrix(cached_rows(idx_flow, "connectors"))
    assert m.loc["sensor1", "ctrl"] == 2      # c1 (non oriente) + c2 (flux)
    assert m.loc["ctrl", "sensor1"] == 1      # c1 seulement


def test_overview_arrows_only_for_flows(idx_flow):
    rows = cached_rows(idx_flow, "connectors")
    dot = build_overview_dot(rows)
    assert dot.count("arrowhead=normal") == 1 and dot.count("arrowhead=none") == 1
    assert "arrowhead=normal" not in build_overview_dot([r for r in rows if r["name"] == "c1"])


def test_exchange_export_exposes_sens_and_port_directions(idx_flow):
    ex = extract_scope(idx_flow, ["exchanges"])["data"]["exchanges"]
    assert {r["name"] for r in ex} == {"c1", "c2"}
    assert {"sens", "end1_port_direction", "end2_port_direction"} <= set(ex[0])
    assert next(r for r in ex if r["name"] == "c1")["sens"] == "non defini"


def test_graph_still_draws_both_kinds(idx_flow):
    dot, _ = build_exchange_dot(cached_rows(idx_flow, "connectors"))
    assert "arrowhead=normal" in dot and "arrowhead=none" in dot
