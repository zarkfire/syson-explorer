"""Rafraichissement reel (bug confirme a l'audit) et distinction cache / donnees chargees."""
import json
import time
from pathlib import Path

import responses
from streamlit.testing.v1 import AppTest

from api.client import SysonClient
from config.settings import Settings

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"
ROOT = Path(__file__).resolve().parents[1]
API = "http://syson.test/api/rest"


def _mock(elements):
    responses.upsert(responses.GET, API + "/projects", json=[{"@id": "p1", "name": "Demo"}])
    responses.upsert(responses.GET, API + "/projects/p1/commits", json=[{"@id": "p1"}])
    responses.upsert(responses.GET, API + "/projects/p1/commits/p1/elements", json=elements)


def _app(client):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.session_state["client"] = client
    return at.run()


def _button(at, label):
    return next(b for b in at.button if b.label == label)


@responses.activate
def test_refresh_reloads_indexes_of_all_tabs():
    base = json.loads(FIX.read_text())
    _mock(base)
    client = SysonClient(Settings(base_url="http://syson.test"))
    at = _app(client)
    assert not at.exception and len(at.session_state["index:p1"].elements) == len(base)

    changed = base + [{"@id": "newpart", "@type": "PartUsage", "declaredName": "NouvellePart"}]
    _mock(changed)                                         # le modele change sur le serveur
    _button(at, "Rafraichir les donnees").click().run()
    assert not at.exception
    names = {e.get("declaredName") for e in at.session_state["index:p1"].elements}
    assert "NouvellePart" in names                          # AVANT correctif : index obsolete


@responses.activate
def test_cache_vs_network_is_visible_and_no_extra_calls():
    _mock(json.loads(FIX.read_text()))
    client = SysonClient(Settings(base_url="http://syson.test"))
    at = _app(client)
    info = at.session_state["fetch_info:p1"]
    assert info["from_cache"] is False and info["n"] == 26
    calls = client.network_calls
    next(c for c in at.checkbox if c.label.startswith("Afficher uniquement")).check().run()
    assert client.network_calls == calls                    # un simple clic ne rappelle pas SysON
    assert at.session_state["fetch_info:p1"]["from_cache"] is True
    assert any("cache du client" in c.value for c in at.caption)
    refresh = [b for b in at.button if b.key == "refresh_parts"][0]
    refresh.click().run()
    assert client.network_calls > calls                     # le rafraichissement recontacte SysON
    assert at.session_state["fetch_info:p1"]["from_cache"] is False


def _invalidate_script():
    from ui.state import invalidate_indexes
    invalidate_indexes()


def test_invalidate_indexes_keeps_connection_but_drops_data():
    at = AppTest.from_function(_invalidate_script)
    at.session_state["index:p1"] = object()
    at.session_state["fetch_info:p1"] = {}
    at.session_state["client"] = "garde"
    at.run()
    assert not at.exception
    assert "index:p1" not in at.session_state and "fetch_info:p1" not in at.session_state
    assert at.session_state["client"] == "garde"


def test_is_loaded_respects_ttl():
    c = SysonClient(Settings(base_url="http://syson.test", cache_ttl=60))
    assert not c.is_loaded("p1")
    c._cache["ALL:/projects/p1/commits/p1/elements"] = (time.time(), [])
    assert c.is_loaded("p1") and not c.is_loaded("p2")
    c._cache["ALL:/projects/p1/commits/p1/elements"] = (time.time() - 61, [])
    assert not c.is_loaded("p1")


@responses.activate
def test_progress_callback_is_used_for_paginated_loading():
    base = json.loads(FIX.read_text())
    responses.get(API + "/projects", json=[{"@id": "p1", "name": "Demo"}])
    responses.get(API + "/projects/p1/commits", json=[{"@id": "p1"}])
    responses.get(API + "/projects/p1/commits/p1/elements", json=base[:10],
                  headers={"Link": f'<{API}/projects/p1/commits/p1/elements?page=2>; rel="next"'})
    responses.get(API + "/projects/p1/commits/p1/elements?page=2", json=base[10:])
    at = _app(SysonClient(Settings(base_url="http://syson.test")))
    assert not at.exception and at.session_state["fetch_info:p1"]["n"] == 26
