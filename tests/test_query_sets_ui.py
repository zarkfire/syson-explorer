"""Onglet 11. Requetes et jeux : requetes enregistrees, jeux d'elements, operations et annotations locales."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from services.local_store import LocalStore
from tests.helpers import FakeClient

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SYSON_LOCAL_DIR", str(tmp_path))
    return tmp_path


def start():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["client"] = FakeClient(json.loads(FIX.read_text()))
    return at.run()


def _metric(at, label: str) -> str | None:
    return next((str(m.value) for m in at.metric if m.label == label), None)


def _option(selectbox, suffix: str) -> str:
    return next(o for o in selectbox.options if o.endswith(suffix))


def test_query_editor_runs_and_saves_a_combinable_query(home):
    at = start()
    assert not at.exception
    assert "11. Requetes et jeux" in {t.label for t in at.tabs}
    field = next(s for s in at.selectbox if s.key == "qs_field_0")
    field.select("property:direction").run()
    at.text_input(key="qs_val_0").set_value("out").run()
    assert not at.exception
    assert _metric(at, "Elements trouves") == "1"
    assert any("dataOut" in str(df.value) for df in at.dataframe)

    at.text_input(key="qs_save_name").set_value("Sorties").run()
    next(b for b in at.button if b.key == "qs_save").click().run()
    stored = LocalStore("p1", home).queries["Sorties"]
    assert stored["criteria"] == [{"field": "property:direction", "op": "=", "value": "out"}]

    at.run()
    saved = next(s for s in at.selectbox if s.key == "qs_saved")
    saved.select("Sorties").run()
    next(b for b in at.button if b.key == "qs_load").click().run()
    assert not at.exception
    assert next(s for s in at.selectbox if s.key == "qs_field_0").value == "property:direction"
    assert at.text_input(key="qs_val_0").value == "out"
    assert _metric(at, "Elements trouves") == "1"


def test_query_results_can_be_added_to_a_local_set_and_sets_combined(home):
    store = LocalStore("p1", home)
    store.put_set("A", ["sensor1", "ctrl"])
    store.put_set("B", ["ctrl", "sys"])
    at = start()
    next(s for s in at.selectbox if s.key == "qs_field_0").select("property:direction").run()
    at.text_input(key="qs_val_0").set_value("out").run()
    at.text_input(key="qs_set_name").set_value("Sorties").run()
    next(b for b in at.button if b.key == "qs_set_add_result").click().run()
    assert LocalStore("p1", home).set_ids("Sorties") == ["dataOut"]

    next(s for s in at.selectbox if s.key == "qs_set_a").select("A").run()
    next(s for s in at.selectbox if s.key == "qs_set_b").select("B").run()
    operation = next(s for s in at.selectbox if s.key == "qs_set_op")
    operation.select("intersection").run()
    assert any("Resultat : 1 element(s)" in c.value for c in at.caption)
    at.text_input(key="qs_set_op_name").set_value("Inter").run()
    next(b for b in at.button if b.key == "qs_set_op_save").click().run()
    assert LocalStore("p1", home).set_ids("Inter") == ["ctrl"]


def test_annotation_is_saved_locally_and_never_sent_to_syson(home):
    at = start()
    elem = next(s for s in at.selectbox if s.key == "qs_ann_elem")
    elem.select(_option(elem, "[sensor1]")).run()
    at.selectbox(key="qs_ann_status").select("anomalie").run()
    at.text_input(key="qs_ann_tags").set_value("urgent, a revoir").run()
    at.text_input(key="qs_ann_comment").set_value("verifier le typage").run()
    next(b for b in at.button if b.key == "qs_ann_save").click().run()
    assert not at.exception
    annotation = LocalStore("p1", home).annotation("sensor1")
    assert annotation["status"] == "anomalie"
    assert annotation["tags"] == ["urgent", "a revoir"]
    assert annotation["comment"] == "verifier le typage"
