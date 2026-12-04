"""Controle de coherence : gravites, regles, absence de faux positifs sur les cas licites."""
import copy
import json
from pathlib import Path

import pytest

from models.index import ModelIndex
from services.model_check import RULES, SEVERITIES, check_model, summarize
from tests.helpers import R, model

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


def by_rule(findings, rule):
    return [f for f in findings if f.rule == rule]


def test_every_rule_code_is_documented_and_severities_ordered():
    findings = check_model(ModelIndex(json.loads(FIX.read_text())))
    assert {f.rule for f in findings} <= set(RULES)
    ranks = [SEVERITIES.index(f.severity) for f in findings]
    assert ranks == sorted(ranks)


def test_fixture_findings_are_the_expected_ones():
    fs = check_model(ModelIndex(json.loads(FIX.read_text())))
    assert [f.rule for f in fs] == ["R10", "R31", "R40", "R40"]
    r10 = by_rule(fs, "R10")[0]
    assert r10.element_id == "ghost" and r10.severity == "avertissement"
    assert "bibliotheque" in r10.suggestion                     # cause externe possible signalee
    assert by_rule(fs, "R31")[0].element_name == "c2"            # flux -> R31, pas R20
    assert summarize(fs) == {"erreur": 0, "avertissement": 1, "a verifier": 3, "info": 0}


def test_unconnected_port_is_a_check_not_an_error():
    els = model(["A", "B", "C"], [("c1", "A", "B")])
    fs = by_rule(check_model(ModelIndex(els)), "R30")
    assert [(f.element_id, f.severity) for f in fs] == [("C.p", "a verifier")]


def test_connected_ports_and_definition_ports_are_not_flagged():
    els = model(["A", "B"], [("c1", "A", "B")])
    assert by_rule(check_model(ModelIndex(els)), "R30") == []
    els.append({"@id": "D", "@type": "PartDefinition", "declaredName": "D", "ownedMember": [R("D.p")]})
    els.append({"@id": "D.p", "@type": "PortUsage", "declaredName": "p"})
    assert by_rule(check_model(ModelIndex(els)), "R30") == []   # port de definition : hors perimetre


def test_unresolved_references_are_grouped_by_missing_target():
    els = model(["A"], [])
    for i in range(5):
        els.append({"@id": f"u{i}", "@type": "AttributeUsage", "declaredName": f"u{i}", "type": R("lib::Real")})
    fs = by_rule(check_model(ModelIndex(els)), "R10")
    assert len(fs) == 1 and fs[0].element_id == "lib::Real" and "5 champ(s)" in fs[0].description


def test_certain_errors_only_for_inconsistent_data():
    els = model(["A"], [])
    els.append({"@id": "A", "@type": "PartUsage", "declaredName": "dup"})          # id duplique
    els.append({"@id": "notype", "declaredName": "x"})                              # sans @type
    els += [{"@id": "p1", "@type": "Package", "declaredName": "p1", "ownedMember": [R("p2")]},
            {"@id": "p2", "@type": "Package", "declaredName": "p2", "ownedMember": [R("p1")]}]
    fs = check_model(ModelIndex(els))
    assert {f.rule for f in fs if f.severity == "erreur"} == {"R01", "R02", "R03"}
    assert not [f for f in fs if f.severity == "erreur" and f.rule not in ("R01", "R02", "R03")]


def test_incomplete_connector():
    els = model(["A", "B"], [("c1", "A", "B")])
    for e in els:
        if e["@id"] == "c_c1":
            e["connectorEnd"] = [R("c_c1.1")]
    fs = check_model(ModelIndex(els))
    assert [f.severity for f in by_rule(fs, "R21")] == ["avertissement"]


def test_port_direction_inconsistency_and_delegation_exemption():
    els = model(["A", "B"], [("f", "A", "B", "flow")])
    for e in els:
        if e["@id"] == "A.p":
            e["direction"] = "in"                      # depart du flux sur un port 'in'
    fs = by_rule(check_model(ModelIndex(els)), "R60")
    assert len(fs) == 1 and fs[0].severity == "a verifier" and "port 'in'" in fs[0].description
    nested = copy.deepcopy(els)                        # B contenue dans A : delegation, sens licite
    for e in nested:
        if e["@id"] == "sys":
            e["ownedMember"] = [x for x in e["ownedMember"] if x["@id"] != "B"]
        if e["@id"] == "A":
            e["ownedMember"].append(R("B"))
    assert by_rule(check_model(ModelIndex(nested)), "R60") == []
    inout = copy.deepcopy(els)
    for e in inout:
        e["direction"] = "inout" if e.get("direction") else None
        if e.get("direction") is None:
            e.pop("direction", None)
    assert by_rule(check_model(ModelIndex(inout)), "R60") == []


def test_unnamed_named_types_and_isolated_elements():
    els = model(["A"], [])
    els += [{"@id": "anon", "@type": "PartUsage"}, {"@id": "lonely", "@type": "ItemDefinition", "declaredName": "L"}]
    fs = check_model(ModelIndex(els))
    assert [f.element_id for f in by_rule(fs, "R41")] == ["anon"]
    assert {"anon", "lonely"} <= {f.element_id for f in by_rule(fs, "R50")}
    assert all(f.severity == "info" for f in by_rule(fs, "R50"))


def test_checker_never_modifies_the_model():
    els = json.loads(FIX.read_text())
    before = copy.deepcopy(els)
    check_model(ModelIndex(els))
    assert els == before


def test_rows_are_ready_for_display():
    row = check_model(ModelIndex(json.loads(FIX.read_text())))[0].to_row()
    assert set(row) == {"gravite", "regle", "element", "@type", "id", "description", "suggestion"}


@pytest.mark.parametrize("n", [3000])
def test_checker_scales(n):
    import time
    idx = ModelIndex(model([f"P{i}" for i in range(n)], [(f"c{i}", f"P{i}", f"P{i+1}") for i in range(n - 1)]))
    t = time.perf_counter()
    check_model(idx)
    assert time.perf_counter() - t < 5


def test_result_is_memoized_on_the_index_and_refresh_recomputes():
    els = json.loads(FIX.read_text())
    idx = ModelIndex(els)
    first = check_model(idx)
    assert check_model(idx) is first                       # pas de recalcul a chaque interaction
    assert check_model(ModelIndex(els)) is not first       # nouvel index (apres rafraichissement) = nouveau calcul
