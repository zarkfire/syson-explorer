"""Explorateur, chemins indirects et controle de coherence : parcours utilisateur de bout en bout."""
import json
import time
from pathlib import Path

from streamlit.testing.v1 import AppTest

from tests.helpers import FakeClient, model

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


def start(elements=None):
    fake = FakeClient(elements if elements is not None else json.loads(FIX.read_text()))
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["client"] = fake
    return at.run(), fake


def btn(at, key):
    return next(b for b in at.button if b.key == key)


def keys(at, prefix):
    return [b.key for b in at.button if b.key and b.key.startswith(prefix)]


def current(at):
    return at.session_state["nav:p1"].current


def test_explorer_tab_renders_with_roots_overview():
    at, _ = start()
    assert not at.exception and "7. Explorateur" in {t.label for t in at.tabs}
    assert current(at) is None and keys(at, "tr:")                      # arbre + racines affiches


def test_tree_expand_select_and_context_is_kept():
    at, _ = start()
    assert "tr:sys" not in keys(at, "tr:")                              # branche repliee
    btn(at, "tg:pkg").click().run()
    assert "tr:sys" in keys(at, "tr:")
    btn(at, "tr:sys").click().run()
    assert current(at) == "sys" and not at.exception
    at.run()                                                             # une autre interaction : contexte conserve
    assert current(at) == "sys" and "tr:sys" in keys(at, "tr:")


def test_search_then_relation_navigation_with_back_and_forward():
    at, _ = start()
    at.text_input(key="xp_q").set_value("sensor1").run()
    btn(at, "sr:sensor1").click().run()
    assert current(at) == "sensor1"
    out = keys(at, "rl:out:")
    assert out, "les relations sortantes doivent etre navigables"
    btn(at, out[0]).click().run()
    assert current(at) == "sensorDef"                                    # relation de typage suivie
    assert btn(at, "xp_back").disabled is False
    btn(at, "xp_back").click().run()
    assert current(at) == "sensor1"
    btn(at, "xp_fwd").click().run()
    assert current(at) == "sensorDef"
    btn(at, "xp_up").click().run()                                       # sensorDef n'a pas de proprietaire dans la fixture
    assert current(at) is None and not at.exception                      # -> retour aux racines, sans erreur


def test_up_goes_to_real_owner_through_transparent_membership():
    at, _ = start()
    at.session_state["nav:p1"].goto("sensor1")
    at.run()
    btn(at, "xp_up").click().run()
    assert current(at) == "sys"


def test_incoming_relations_show_usages():
    at, _ = start()
    at.session_state["nav:p1"].goto("sensorDef")
    at.run()
    inc = keys(at, "rl:in:")
    assert inc and any(b.label.endswith("sensor1") or "sensor1" in b.label for b in at.button if b.key in inc)


def test_unresolved_reference_is_visible_but_not_clickable():
    at, _ = start()
    at.session_state["nav:p1"].goto("c2e2")                               # son typage de reference vise « ghost », absent
    at.run()
    dead = [b for b in at.button if b.key and b.key.startswith("rl:") and b.disabled]
    assert dead and "non résolu" in dead[0].label and not at.exception


def test_type_filter_keeps_only_matching_branches():
    at, _ = start()
    at.multiselect(key="xp_types").set_value(["ConnectionUsage"]).run()
    rows = keys(at, "tr:")
    assert "tr:c1" in rows and "tr:ctrl" not in rows and not at.exception
    assert "tr:sys" in rows                                              # les proprietaires restent affiches


def test_graph_tab_renders_neighborhood():
    at, _ = start()
    at.session_state["nav:p1"].goto("sensor1")
    at.run()
    assert not at.exception and at.get("graphviz_chart")


def test_navigation_survives_refresh_and_resets_if_element_disappears():
    at, fake = start()
    at.session_state["nav:p1"].goto("sensor1")
    at.run()
    next(b for b in at.button if b.label == "Rafraichir les donnees").click().run()
    assert current(at) == "sensor1"                                      # toujours present : contexte conserve
    fake.elements = [e for e in json.loads(FIX.read_text()) if e["@id"] != "sensor1"]
    next(b for b in at.button if b.label == "Rafraichir les donnees").click().run()
    assert current(at) is None and not at.exception                      # disparu : retour aux racines


def test_model_check_section_and_bridge_to_explorer():
    at, _ = start()
    assert any("Contrôle de cohérence" in s.value for s in at.subheader)
    pick = next(s for s in at.selectbox if s.key == "mc_pick")
    target = next(o for o in pick.options if o.startswith("R31"))
    pick.select(target).run()
    assert current(at) == "c2" and not at.exception                      # le flux non resolu est ouvert dans l'Explorateur


def test_indirect_paths_mode():
    els = model(["A", "B", "C", "D"], [("c1", "A", "B"), ("c2", "B", "C", "flow"), ("c3", "C", "D")])
    at, _ = start(els)
    next(r for r in at.radio if r.label == "Vue").set_value("Chemins indirects").run()
    assert not at.exception
    sa, sb = (next(s for s in at.selectbox if s.key == k) for k in ("pa_a", "pa_b"))
    sa.select(next(o for o in sa.options if o.endswith("::A"))).run()
    sb = next(s for s in at.selectbox if s.key == "pa_b")
    sb.select(next(o for o in sb.options if o.endswith("::D"))).run()
    assert not at.exception and any("1 chemin" in s.value for s in at.success)
    assert at.get("graphviz_chart")


def test_explorer_stays_responsive_on_a_larger_model():
    els = model([f"P{i}" for i in range(2000)], [(f"c{i}", f"P{i}", f"P{i+1}") for i in range(1999)])
    t = time.perf_counter()
    at, _ = start(els)
    first = time.perf_counter() - t
    assert not at.exception and first < 60
    t = time.perf_counter()
    btn(at, "tg:pkg").click().run()
    assert time.perf_counter() - t < 30 and len(keys(at, "tr:")) <= 301     # arbre plafonne a 300 lignes
