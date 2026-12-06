"""Integration avec un vrai client HTTP : charger, enregistrer, ARRETER le serveur, rouvrir hors-ligne."""
import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from api.client import SysonClient
from api.errors import SysonConnectionError
from config.settings import Settings
from storage.local_client import LocalSourceClient
from storage.model_store import LocalModelStore
from tests.conftest import FIXTURE, _Handler

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "TOK-ULTRA-SECRET-42"


@pytest.fixture
def server():
    _Handler.elements = json.loads(FIXTURE.read_text())
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.server_close()


def test_save_stop_server_reopen_offline_and_no_token_on_disk(server, tmp_path, monkeypatch):
    monkeypatch.setenv("SYSON_LOCAL_DIR", str(tmp_path))
    url = f"http://127.0.0.1:{server.server_address[1]}"
    store = LocalModelStore(tmp_path / "models")

    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    at.text_input[0].set_value(url)
    next(s for s in at.selectbox if s.label == "Authentification").select("bearer")
    next(t for t in at.text_input if t.label.startswith("Token")).set_value(TOKEN)
    next(b for b in at.button if b.label == "Se connecter").click().run()
    assert isinstance(at.session_state["client"], SysonClient)
    at.checkbox(key="keep_local:p1").check().run()                         # copie locale demandee
    assert not at.exception
    [info] = store.list_models()
    assert info.element_count == 26 and store.verify(info.key) == []
    assert TOKEN.encode() not in info.path.read_bytes()                    # jamais de jeton dans la copie
    assert not any(TOKEN.encode() in p.read_bytes() for p in store.root.iterdir() if p.is_file())

    server.shutdown()                                                      # SysON n'est plus joignable
    server.server_close()
    with pytest.raises(SysonConnectionError):
        SysonClient(Settings(base_url=url, retries=0, timeout=1)).check_availability()

    fresh = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)    # nouvelle session, aucune connexion
    fresh.session_state["client"] = LocalSourceClient(store, info.key)
    fresh.run()
    assert not fresh.exception and fresh.session_state["fetch_info:p1"]["n"] == 26
    assert fresh.session_state["client"].network_calls == 0
    # les analyses existantes tournent sur la copie, comme avec SysON
    from extractors.base import cached_rows
    from models.index import ModelIndex
    idx = ModelIndex(fresh.session_state["client"].list_elements("p1"))
    assert {r["name"] for r in cached_rows(idx, "parts") if r["kind"] == "usage"} == {"system", "sensor1", "ctrl"}
