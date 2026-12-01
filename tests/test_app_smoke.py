"""Test de bout en bout de l'interface avec un faux client (aucun serveur requis)."""
import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"
ROOT = Path(__file__).resolve().parents[1]


class FakeClient:
    def __init__(self, elements):
        self.elements = elements

    def list_projects(self, use_cache=True):
        return [{"@id": "p1", "name": "Demo"}]

    def list_elements(self, pid, commit_id=None, use_cache=True):
        return self.elements

    def clear_cache(self):
        pass


def _app():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.session_state["client"] = FakeClient(json.loads(FIX.read_text()))
    return at.run()


def test_all_tabs_render_without_exception():
    at = _app()
    assert not at.exception
    labels = {t.label for t in at.tabs}
    assert {"1. Connexion", "2. Exploration", "3. Analyse des Parts", "4. Echanges",
            "5. Extraction", "6. Diagnostic"} <= labels


def test_exchange_graph_modes():
    at = _app()
    for mode in ("Entre deux Parts", "Voisinage d'une Part", "Vue d'ensemble"):
        radio = next(r for r in at.radio if r.label == "Vue")
        radio.set_value(mode).run()
        assert not at.exception, mode
        if mode == "Entre deux Parts":
            assert len(at.get("graphviz_chart")) >= 1, mode
        else:
            assert not at.exception, mode


def test_extraction_with_free_type_and_scope():
    at = _app()
    free = next(m for m in at.multiselect if m.label.startswith("Autres types"))
    free.set_value(["type:ItemDefinition"]).run()
    assert not at.exception
    next(r for r in at.radio if r.label == "Perimetre").set_value("Package").run()
    assert not at.exception
