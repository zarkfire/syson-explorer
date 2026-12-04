"""Arborescence, dependances, fiche adaptative et chemins de communication (logique pure)."""
import json
from pathlib import Path

import pytest

from extractors.base import cached_rows
from models.index import ModelIndex
from models.relations import relation_graph
from services.dependencies import neighborhood, reachable
from services.inspector import specific_info
from services.paths import (build_adjacency, communicating_parts, find_paths,
                            reachable_parts)
from services.tree import ancestors, expand_to, tree_rows, visible_ids
from tests.helpers import R, model

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


@pytest.fixture
def synth():
    return ModelIndex(json.loads(FIX.read_text()))


def rows(idx):
    return cached_rows(idx, "connectors")


# ---------------------------------------------------------------- arborescence
def test_tree_collapsed_then_expanded():
    idx = ModelIndex(model(["A", "B"], []))
    r, tr = tree_rows(idx, set())
    assert [(x.name, x.level, x.expanded, x.n_children) for x in r] == [("Demo", 0, False, 1)] and not tr
    exp: set[str] = set()
    expand_to(idx, "A", exp)
    assert exp == {"pkg", "sys"}
    r, _ = tree_rows(idx, exp)
    assert [(x.name, x.level) for x in r] == [("Demo", 0), ("system", 1), ("A", 2), ("B", 2)]
    assert [x.expanded for x in r] == [True, True, False, False]


def test_tree_hides_relation_elements_and_sorts_by_name():
    els = model(["zeta", "Alpha"], [("c", "zeta", "Alpha")])
    r, _ = tree_rows(ModelIndex(els), {"pkg", "sys"})
    names = [x.name for x in r]
    assert names.index("Alpha") < names.index("zeta")                  # tri par nom
    assert not any(x.type.endswith(("Membership", "Subsetting")) for x in r)


def test_tree_type_filter_keeps_ancestors_and_expands_automatically():
    idx = ModelIndex(model(["A", "B"], [("c", "A", "B")]))
    vis = visible_ids(idx, types={"ConnectionUsage"})
    r, _ = tree_rows(idx, set(), vis)
    assert [(x.name, x.level) for x in r] == [("Demo", 0), ("system", 1), ("c", 2)]
    assert visible_ids(idx) is None
    assert {"A"} <= visible_ids(idx, text="a")  # recherche textuelle dans le nom


def test_tree_truncates_and_reports_it():
    idx = ModelIndex(model([f"P{i}" for i in range(50)], []))
    r, truncated = tree_rows(idx, {"pkg", "sys"}, max_rows=10)
    assert len(r) == 10 and truncated


def test_tree_cuts_ownership_cycles():
    els = [{"@id": "a", "@type": "Package", "declaredName": "a", "ownedMember": [R("b")]},
           {"@id": "b", "@type": "Package", "declaredName": "b", "ownedMember": [R("a")]}]
    idx = ModelIndex(els)
    r, truncated = tree_rows(idx, {"a", "b"})
    assert len(r) <= 4 and not truncated           # pas de boucle infinie
    assert ancestors(idx, "a") != [] or ancestors(idx, "b") != []   # la possession cyclique ne boucle pas non plus


def test_ancestors_order_root_first():
    idx = ModelIndex(model(["A"], []))
    assert ancestors(idx, "A") == ["pkg", "sys"] and ancestors(idx, "pkg") == []


# ---------------------------------------------------------------- dependances
def test_reachable_out_in_and_depth(synth):
    g = relation_graph(synth)
    assert reachable(g, "sensor1", "out", 1) == {"sensorDef": 1}
    assert reachable(g, "sensorDef", "in", 1) == {"sensor1": 1}          # qui designe la definition
    two = reachable(g, "sensor1", "out", 2)
    assert two["sensorDef"] == 1 and all(d <= 2 for d in two.values())
    assert "sensor1" not in two


def test_reachable_ignores_structure_unless_asked(synth):
    g = relation_graph(synth)
    assert "sys" not in reachable(g, "sensor1", "in", 1)
    assert "sys" in reachable(g, "sensor1", "in", 1, kinds=("structure",))


def test_neighborhood_limits_nodes_and_flags_truncation(synth):
    g = relation_graph(synth)
    edges, nodes, trunc = neighborhood(g, "c1", depth=1, max_nodes=50)
    assert nodes >= {"c1", "itemTemp"} and not trunc and edges
    _, small, trunc2 = neighborhood(g, "c1", depth=1, max_nodes=2)
    assert len(small) == 2 and trunc2


def test_dangling_edges_are_never_followed(synth):
    g = relation_graph(synth)
    assert "ghost" not in reachable(g, "rs4", "out", 3)          # reference vers un id absent du modele
    _, nodes, _ = neighborhood(g, "rs4", depth=3)
    assert "ghost" not in nodes


# ---------------------------------------------------------------- fiche adaptative
def info(idx, el_id):
    return {r["champ"]: r["valeur"] for r in specific_info(idx, idx.by_id[el_id])}


def test_part_port_connector_package_info(synth):
    part = info(synth, "sensor1")
    assert part["nature"] == "usage" and part["type (definition)"] == "Sensor" and part["connecteurs"] == 1
    assert part["ports"] == 1                                      # port herite de la definition
    port = info(synth, "dataIn")
    assert port["direction"] == "in" and port["conjugue"] is True
    conn = info(synth, "c1")
    assert conn["extremite 1"] == "sensor1 . dataOut" and conn["sens"] == "non defini"
    assert info(synth, "c2")["extremite 2"].startswith("non resolu")
    assert info(synth, "pkg")["membres"] == 2
    assert specific_info(synth, synth.by_id["itemTemp"]) == []     # pas de fiche dediee : liste vide


# ---------------------------------------------------------------- chemins
def idx_chain():
    # A -c1- B (non oriente) ; B -c2-> C (flux) ; C -c3- D ; A -c4- D (raccourci)
    return ModelIndex(model(["A", "B", "C", "D"], [("c1", "A", "B"), ("c2", "B", "C", "flow"),
                                                   ("c3", "C", "D"), ("c4", "A", "D")]))


def test_paths_shortest_first_and_description():
    paths, trunc = find_paths(rows(idx_chain()), "A", "D")
    assert not trunc and [p.length for p in paths] == [1, 3]
    assert paths[0].describe() == "A -c4- D"
    assert paths[1].describe() == "A -c1- B -c2-> C -c3- D"
    assert paths[1].parts == ["A", "B", "C", "D"] and not paths[1].all_directed


def test_directed_connector_is_not_traversed_backwards():
    r = rows(ModelIndex(model(["A", "B", "C"], [("c1", "A", "B"), ("c2", "B", "C", "flow")])))
    assert [p.describe() for p in find_paths(r, "A", "C")[0]] == ["A -c1- B -c2-> C"]
    assert find_paths(r, "C", "A")[0] == []                        # le flux B->C ne se remonte pas


def test_undirected_connector_is_traversed_both_ways():
    r = rows(ModelIndex(model(["A", "B"], [("c1", "A", "B")])))
    assert len(find_paths(r, "A", "B")[0]) == 1 and len(find_paths(r, "B", "A")[0]) == 1


def test_max_hops_and_no_repeated_part():
    r = rows(idx_chain())
    assert [p.length for p in find_paths(r, "A", "D", max_hops=1)[0]] == [1]
    ring = rows(ModelIndex(model(["A", "B", "C"], [("x", "A", "B"), ("y", "B", "C"), ("z", "C", "A")])))
    for p in find_paths(ring, "A", "C", max_hops=6)[0]:
        assert len(set(p.parts)) == len(p.parts)                   # jamais deux fois la meme Part


def test_max_paths_truncation_is_reported():
    names = [f"M{i}" for i in range(6)]
    links = [(f"a{i}", "S", m) for i, m in enumerate(names)] + [(f"b{i}", m, "T") for i, m in enumerate(names)]
    r = rows(ModelIndex(model(["S", "T"] + names, links)))
    found, trunc = find_paths(r, "S", "T", max_paths=4)
    assert len(found) == 4 and trunc
    assert len(find_paths(r, "S", "T", max_paths=50)[0]) == 6 and not find_paths(r, "S", "T", max_paths=50)[1]


def test_unresolved_and_self_loops_are_ignored(synth):
    adj = build_adjacency(rows(synth))                              # c2 : extremite non resolue
    assert {h.connector_name for hops in adj.values() for h in hops} == {"c1"}
    loop = rows(ModelIndex(model(["A"], [("l", "A", "A")])))
    assert build_adjacency(loop) == {}


def test_reachable_and_communicating_parts():
    r = rows(idx_chain())
    assert reachable_parts(r, "A", 1) == {"B": 1, "D": 1}
    assert reachable_parts(r, "A", 3) == {"B": 1, "D": 1, "C": 2}
    assert reachable_parts(r, "C", 3)["D"] == 1 and "B" not in reachable_parts(r, "C", 1)   # c2 ne se remonte pas
    comm = communicating_parts(r, "B")
    assert [(c["part"], c["oriente"]) for c in comm] == [("A", False), ("C", True)]
