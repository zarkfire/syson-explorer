"""Graphe de relations, navigation (historique, arborescence), recherche et fiche element."""
import json
from pathlib import Path

import pytest

from models.index import ModelIndex
from models.relations import iter_refs, relation_graph
from services.element_view import describe_element, properties
from services.navigation import NavigationState, breadcrumb, subtree_rows
from services.search import search

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


@pytest.fixture(scope="module")
def idx():
    return ModelIndex(json.loads(FIX.read_text()))


@pytest.fixture(scope="module")
def graph(idx):
    return relation_graph(idx)


def labels(edges):
    return {(e.label, e.dst) for e in edges}


def test_relationship_elements_are_folded_onto_their_owner(graph):
    assert ("FeatureTyping.type", "sensorDef") in labels(graph.outgoing("sensor1"))
    assert ("FeatureTyping.type", "sensor1") in {(e.label, e.src) for e in graph.incoming("sensorDef")}
    assert not any(e.dst == "t_s1" for e in graph.outgoing("sensor1"))   # pas d'arete vers l'element-relation


def test_hierarchy_edges_ignore_memberships(graph):
    assert {e.dst for e in graph.outgoing("sys") if e.kind == "structure"} >= {"sensor1", "ctrl"}
    assert [e.src for e in graph.incoming("sensor1") if e.kind == "structure"] == ["sys"]


def test_can_walk_from_connector_to_port(graph):
    """connecteur -> extremite -> feature -> (chainingFeature) -> port : navigation par relations reelles."""
    end = next(e.dst for e in graph.outgoing("c1") if e.label == "connectorEnd")
    feat = next(e.dst for e in graph.outgoing(end) if e.label == "ReferenceSubsetting.referencedFeature")
    assert {e.dst for e in graph.outgoing(feat) if e.label == "chainingFeature"} == {"sensor1", "dataOut"}


def test_unresolved_target_is_kept_and_flagged(graph):
    e = next(e for e in graph.outgoing("c2e2") if e.dst == "ghost")
    assert e.resolved is False and graph.n_unresolved("c2e2") == 1


def test_technical_view_exposes_relationship_elements(graph):
    assert not any(e.kind == "technical" for e in graph.outgoing("t_s1"))
    tech = graph.outgoing("t_s1", technical=True)
    assert {"type", "typedFeature"} >= {e.label for e in tech} and tech


def test_neighbors_are_symmetric(graph):
    assert "sensorDef" in graph.neighbors("sensor1") and "sensor1" in graph.neighbors("sensorDef")


def test_strings_are_never_treated_as_references():
    refs = list(iter_refs({"@id": "a", "@type": "T", "declaredName": "b", "x": [{"@id": "c"}], "y": {"@id": "d"}}))
    assert refs == [("x", "c"), ("y", "d")]


def test_navigation_history():
    n = NavigationState()
    assert n.goto("a") and n.goto("b") and not n.goto("b")
    assert n.back() and n.current == "a" and n.can_forward
    assert n.forward() and n.current == "b"
    n.back()
    n.goto("c")                                  # une nouvelle destination efface l'historique d'avance
    assert not n.can_forward and n.back_stack == [None, "a"]
    assert n.goto(None) and n.current is None


def test_navigation_up_and_missing_element(idx):
    n = NavigationState(current="sensor1")
    assert n.up(idx) and n.current == "sys"
    n.goto("disparu"); n.reset_if_missing(idx)
    assert n.current is None and "disparu" not in n.back_stack


def test_breadcrumb_and_subtree(idx):
    assert [lab for _, lab in breadcrumb(idx, "sensor1")] == ["Racines", "Demo", "system", "sensor1"]
    rows, truncated = subtree_rows(idx, "sys", depth=1)
    assert [r["nom"] for r in rows] == ["system", "c1", "c2", "ctrl", "sensor1"] and not truncated
    assert rows[1]["arbre"].startswith("  ") and rows[0]["depth"] == 0
    rows, truncated = subtree_rows(idx, None, depth=0, max_nodes=2)
    assert len(rows) == 2 and truncated


def test_search_ranking(idx):
    assert search(idx, "sensor")[:2] == ["sensorDef", "sensor1"]      # meme rang : le nom le plus court d'abord
    assert search(idx, "SENSOR1") == ["sensor1"]
    assert search(idx, "dataout") == ["dataOut"]
    assert search(idx, "") == [] and search(idx, "FeatureTyping") == []         # relations masquees
    assert "t_s1" in search(idx, "FeatureTyping", include_technical=True)


def test_describe_element(idx, graph):
    d = describe_element(idx, graph, "sensor1")
    assert d["name"] == "sensor1" and d["owner"]["name"] == "system" and d["path"].endswith("system::sensor1")
    assert any(r["relation"] == "FeatureTyping.type" and r["element"] == "Sensor" for r in d["outgoing"])
    assert any(r["relation"] == "contenu par" and r["sens"] == "←" for r in d["incoming"])
    assert {"champ": "isReference", "valeur": False} in d["properties"]
    assert describe_element(idx, graph, "absent") is None
    assert describe_element(idx, graph, "c2e2")["n_unresolved"] == 1


def test_properties_skip_references(idx):
    names = {p["champ"] for p in properties(idx, idx.by_id["c1"])}
    assert "connectorEnd" not in names and "payloadType" not in names
