"""Formulaire de connexion : reglages reseau transmis au client, nouvelle connexion = donnees oubliees."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def _submit(at):
    next(b for b in at.button if b.label == "Se connecter").click().run()


def test_form_connects_and_passes_network_options(fake_syson):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    at.text_input[0].set_value(fake_syson)
    next(n for n in at.number_input if n.label.startswith("Nouvelles tentatives")).set_value(5)
    next(n for n in at.number_input if n.label.startswith("Delai de chargement")).set_value(300.0)
    _submit(at)
    assert not at.exception
    client = at.session_state["client"]
    assert (client.settings.retries, client.settings.bulk_timeout) == (5, 300.0)
    assert any("Connecte" in s.value for s in at.success)


def test_form_reports_unreachable_server_without_crashing():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    at.text_input[0].set_value("http://127.0.0.1:1")
    _submit(at)
    assert not at.exception and any("Connexion impossible" in e.value for e in at.error)
    assert "client" not in at.session_state


def test_new_connection_discards_previous_model_data(fake_syson):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    stale = object()                                   # donnees d'une instance precedente
    at.session_state["index:p1"] = stale
    at.session_state["fetch_info:p1"] = {"ts": 0, "stale": True}
    at.text_input[0].set_value(fake_syson)
    _submit(at)
    assert not at.exception
    assert "index:p1" not in at.session_state or at.session_state["index:p1"] is not stale
    info = at.session_state["fetch_info:p1"] if "fetch_info:p1" in at.session_state else {}
    assert not info.get("stale")
