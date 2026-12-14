import json
from pathlib import Path

import pytest

from models.index import ModelIndex
from models.relations import relation_graph
from services.compare import compare_elements, compare_sets, compare_snapshots
from services.query import PRESETS, Criterion, Query, run_query, validate
from services.submodel import extract_submodel

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


@pytest.fixture(scope="module")
def idx():
    return ModelIndex(json.loads(FIX.read_text()))


@pytest.fixture(scope="module")
def graph(idx):
    return relation_graph(idx)


def q(idx, graph, *crit, combine="AND", scope=None):
    return run_query(idx, graph, Query(list(crit), combine, scope))


def test_text_operators(idx, graph):
    assert q(idx, graph, Criterion("type", "=", "PortUsage")) == ["dataIn", "c2e1", "dataOut"]   # tri type puis nom
    assert q(idx, graph, Criterion("name", "commence par", "SENSOR"), Criterion("type", "=", "PartUsage")) == ["sensor1"]
    assert q(idx, graph, Criterion("name", "regex", r"^data(In|Out)$")) == ["dataIn", "dataOut"]
    assert "sensor1" not in q(idx, graph, Criterion("name", "ne contient pas", "sensor"))


def test_property_and_combination(idx, graph):
    assert q(idx, graph, Criterion("property:direction", "=", "out")) == ["dataOut"]
    both = q(idx, graph, Criterion("property:direction", "=", "out"), Criterion("name", "=", "ctrl"), combine="OR")
    assert both == ["ctrl", "dataOut"]
    assert q(idx, graph, Criterion("property:direction", "=", "out"), Criterion("name", "=", "ctrl")) == []


def test_relation_and_numeric_criteria(idx, graph):
    untyped = q(idx, graph, Criterion("type", "=", "PartUsage"), Criterion("relation_out", "n'existe pas", "Typing"))
    assert set(untyped) == {"sys", "ctrl"}                       # sensor1 est type
    assert q(idx, graph, Criterion("n_unresolved", ">", "0")) == ["c2e2"]
    assert "sensorDef" in q(idx, graph, Criterion("relation_in", "existe", "FeatureTyping"))


def test_scope_restricts_to_subtree(idx, graph):
    names = {idx.name(idx.by_id[i]) for i in q(idx, graph, Criterion("type", "=", "PortUsage"), scope="ctrl")}
    assert names == {"dataIn"}


def test_owner_and_presets(idx, graph):
    assert "sys" not in q(idx, graph, Criterion("owner", "n'existe pas"))
    for name, preset in PRESETS.items():
        validate(preset)
        assert isinstance(run_query(idx, graph, preset), list), name
    assert run_query(idx, graph, PRESETS["Elements avec references non resolues"]) == ["c2e2"]


def test_relationship_elements_are_never_returned(idx, graph):
    assert not set(q(idx, graph)) & {"t_s1", "m_sys", "rs1"}


@pytest.mark.parametrize("crit,msg", [
    (Criterion("nope", "="), "champ inconnu"),
    (Criterion("name", ">"), "operateur"),
    (Criterion("n_children", ">", "abc"), "numerique"),
    (Criterion("name", "regex", "(["), "reguliere"),
    (Criterion("name", "regex", "a" * 300), "trop longue"),
])
def test_invalid_queries_give_clear_errors(crit, msg):
    with pytest.raises(ValueError, match=msg):
        validate(Query([crit]))


def test_query_roundtrip():
    original = Query([Criterion("name", "contient", "x")], "OR", "abc", 10)
    assert Query.from_dict(json.loads(json.dumps(original.to_dict()))) == original


def test_compare_elements(idx, graph):
    r = compare_elements(idx, graph, "dataIn", "dataOut")
    status = {row["champ"]: row["statut"] for row in r["properties"]}
    assert status["direction"] == "different" and status["@type"] == "identique"
    assert status["isConjugated"] == "seulement A" and r["n_differences"] >= 2
    with pytest.raises(KeyError):
        compare_elements(idx, graph, "dataIn", "absent")


def test_compare_snapshots_by_stable_id_and_fingerprint():
    before = [
        {"@id": "x", "@type": "PartUsage", "declaredName": "X", "val": 1},
        {"@id": "y", "@type": "PartUsage", "declaredName": "Y"},
        {"@id": "old", "@type": "PortUsage", "declaredName": "Ancien"},
        {"@type": "PartUsage", "declaredName": "Sans id"},
    ]
    after = [
        {"@id": "x", "@type": "PartUsage", "declaredName": "X", "val": 2},
        {"@id": "y", "@type": "PartUsage", "declaredName": "Y"},
        {"@id": "new", "@type": "PortUsage", "declaredName": "Nouveau"},
    ]
    r = compare_snapshots(before, after)
    assert (r["added"], r["deleted"], r["modified"], r["unchanged"]) == (1, 1, 1, 1)
    assert (r["ignored_a"], r["ignored_b"]) == (1, 0)
    rows = {row["id"]: row for row in r["changes"]}
    assert set(rows) == {"x", "old", "new"}
    assert rows["x"]["statut"] == "modifie" and rows["x"]["champs_modifies"] == "val"
    assert rows["old"]["statut"] == "supprime" and rows["new"]["statut"] == "ajoute"
    same = compare_snapshots(after, after)
    assert same["changes"] == [] and same["unchanged"] == 3


def test_compare_sets(idx):
    r = compare_sets(idx, ["sensor1", "ctrl", "x"], ["ctrl", "sys"])
    assert r["common"] == ["ctrl"] and r["only_a"] == ["sensor1", "x"] and r["only_b"] == ["sys"]
    assert r["types_a"] == {"PartUsage": 2, "(absent)": 1}


def test_submodel_descendants_and_external_refs(idx):
    sm = extract_submodel(idx, ["sensor1"])
    assert "sensor1" in sm.element_ids and "t_s1" in sm.element_ids          # ses relations sont incluses
    ext = {(r["id"], r["cible_id"]) for r in sm.external_refs}
    assert ("t_s1", "sensorDef") in ext                                        # reference sortante signalee
    deep = extract_submodel(idx, ["sensor1"], referenced_depth=1)
    assert "sensorDef" in deep.element_ids and "sensorDef" in deep.referenced_ids
    assert not any(r["cible_id"] == "sensorDef" for r in deep.external_refs)


def test_submodel_is_reloadable_and_keeps_model_order(idx):
    sm = extract_submodel(idx, ["sys"], referenced_depth=1)
    elements = sm.elements(idx)
    again = ModelIndex(elements)
    assert [e["@id"] for e in elements] == [e["@id"] for e in idx.elements if e["@id"] in set(sm.element_ids)]
    assert again.by_id["sensor1"] is not None and len(again.elements) == len(sm.element_ids)


def test_submodel_edge_cases(idx):
    sm = extract_submodel(idx, ["absent", "ctrl", "ctrl"], include_descendants=False)
    assert sm.missing_roots == ["absent"] and sm.element_ids == ["ctrl"]
    with pytest.raises(ValueError):
        extract_submodel(idx, ["ctrl"], referenced_depth=9)
