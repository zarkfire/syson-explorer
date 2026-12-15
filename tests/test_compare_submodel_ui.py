"""Onglets 9. Comparaison et 10. Sous-modele : parcours utilisateur de bout en bout."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from storage.model_store import LocalModelStore
from tests.helpers import FakeClient

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"


def start(elements=None):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["client"] = FakeClient(elements if elements is not None else json.loads(FIX.read_text()))
    return at.run()


def _option(selectbox, eid: str) -> str:
    return next(o for o in selectbox.options if o.endswith(f"[{eid}]"))


def _metric(at, label: str) -> str | None:
    return next((str(m.value) for m in at.metric if m.label == label), None)


def test_compare_elements_tab_shows_differences():
    at = start()
    assert not at.exception
    assert {"9. Comparaison", "10. Sous-modele"} <= {t.label for t in at.tabs}
    a = next(s for s in at.selectbox if s.key == "cmp_a")
    a.select(_option(a, "dataIn")).run()
    b = next(s for s in at.selectbox if s.key == "cmp_b")
    b.select(_option(b, "dataOut")).run()
    assert not at.exception
    assert any("difference(s)" in c.value for c in at.caption)


def test_compare_sets_tab_reports_common_and_missing_elements():
    at = start()
    next(r for r in at.radio if r.key == "cmp_mode").set_value("Deux jeux d'identifiants").run()
    at.text_area(key="cmp_ids_a").set_value("sensor1\nctrl\nabsent").run()
    at.text_area(key="cmp_ids_b").set_value("ctrl\nsys").run()
    assert not at.exception
    assert (_metric(at, "Communs"), _metric(at, "Seulement A"), _metric(at, "Seulement B")) == ("1", "2", "1")
    assert any("absent (non resolu)" in str(df.value) for df in at.dataframe)


def test_compare_snapshots_tab_lists_changes_between_local_copy_and_current(tmp_path, monkeypatch):
    monkeypatch.setenv("SYSON_LOCAL_DIR", str(tmp_path))
    old = json.loads(FIX.read_text())
    LocalModelStore().save("http://x", "p0", old, project_name="Ancien")
    current = json.loads(FIX.read_text())
    for el in current:
        if el.get("@id") == "sensor1":
            el["declaredName"] = "sensor1_modifie"
    current.append({"@id": "nouveau", "@type": "PartUsage", "declaredName": "Nouveau"})
    at = start(current)
    next(r for r in at.radio if r.key == "cmp_mode").set_value("Deux instantanés").run()
    assert not at.exception
    a = next(s for s in at.selectbox if s.key == "cmp_snap_a")
    a.select(next(o for o in a.options if "Ancien" in o)).run()
    b = next(s for s in at.selectbox if s.key == "cmp_snap_b")
    b.select(next(o for o in b.options if "Modele courant" in o)).run()
    assert not at.exception
    assert (_metric(at, "Ajoutes"), _metric(at, "Supprimes"), _metric(at, "Modifies"),
            _metric(at, "Inchanges")) == ("1", "0", "1", "25")
    assert any("sensor1_modifie" in str(df.value) for df in at.dataframe)


def test_submodel_tab_lists_included_elements_and_external_refs():
    at = start()
    root = next(s for s in at.selectbox if s.key == "sm_root")
    root.select(_option(root, "sensor1")).run()
    assert not at.exception
    assert (_metric(at, "Elements inclus"), _metric(at, "References sortantes")) == ("2", "1")
    slider = next(s for s in at.slider if s.key == "sm_depth")
    slider.set_value(1).run()
    assert not at.exception
    assert (_metric(at, "Elements inclus"), _metric(at, "Ajoutes pour referencement"),
            _metric(at, "References sortantes")) == ("3", "1", "1")
