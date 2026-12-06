"""Stockage local : parcours utilisateur complets (sauvegarde optionnelle, hors-ligne, suppression, protections)."""
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from storage.local_client import LocalSourceClient
from storage.model_store import LocalModelStore, model_key
from tests.helpers import FakeClient, model

ROOT = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"
URL = "http://syson.test:8080"


class Remote(FakeClient):
    """Client SysON factice qui compte ses appels (pour prouver l'absence de reseau hors-ligne)."""

    def __init__(self, elements):
        super().__init__(elements)
        self.settings = SimpleNamespace(base_url=URL, cache_ttl=300)
        self.calls = 0
        self._loaded = False

    def is_loaded(self, pid):                  # comme SysonClient : un rechargement n'a lieu qu'apres vidage du cache
        return self._loaded

    def clear_cache(self):
        self._loaded = False

    def list_projects(self, use_cache=True):
        self.calls += 1
        return super().list_projects(use_cache)

    def list_elements(self, pid, commit_id=None, use_cache=True):
        self.calls += 1
        self._loaded = True
        return self.elements

    def list_commits(self, pid):
        self.calls += 1
        return [{"@id": pid, "@type": "Commit", "timestamp": "2026-01-01T00:00:00+00:00"}]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SYSON_LOCAL_DIR", str(tmp_path))
    return LocalModelStore(tmp_path / "models")


def start(client=None):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["client"] = client or Remote(json.loads(FIX.read_text()))
    return at.run()


def button(at, key):
    return next(b for b in at.button if b.key == key)


def tick(at, value=True):
    at.checkbox(key="keep_local:p1").set_value(value).run()


def test_nothing_is_written_unless_the_user_asks(home):
    at = start()
    assert not at.exception and at.checkbox(key="keep_local:p1").value is False
    assert home.list_models() == [] and not home.root.exists()


def test_ticking_the_box_saves_once_and_only_once(home):
    at = start()
    tick(at)
    assert not at.exception and any("Copie locale a jour" in s.value for s in at.success)
    [info] = home.list_models()
    assert (info.project_id, info.element_count, info.source_url) == ("p1", 26, URL)
    assert info.version_semantics == "synthetic" and home.verify(info.key) == []
    at.run()
    next(c for c in at.checkbox if c.label.startswith("Afficher uniquement")).check().run()
    assert len(home.history(info.key)) == 1                                  # pas de re-sauvegarde a chaque clic


def test_refresh_with_the_box_ticked_replaces_the_copy_and_keeps_a_backup(home):
    remote = Remote(json.loads(FIX.read_text()))
    at = start(remote)
    tick(at)
    remote.elements = remote.elements + [{"@id": "nouveau", "@type": "PartUsage", "declaredName": "Nouveau"}]
    next(b for b in at.button if b.label == "Rafraichir les donnees").click().run()
    [info] = home.list_models()
    assert info.element_count == 27 and info.has_backup
    assert [r["kind"] for r in home.history(info.key)] == ["replace", "initial"]


def test_open_offline_uses_no_network_and_every_tab_works(home):
    remote = Remote(json.loads(FIX.read_text()))
    at = start(remote)
    tick(at)
    at.run()
    button(at, "lm_open").click().run()
    assert not at.exception
    calls = remote.calls                         # apres bascule : plus aucun appel ne doit partir vers SysON
    at.run()
    client = at.session_state["client"]
    assert isinstance(client, LocalSourceClient) and at.session_state["remote_client"] is remote
    assert any("copie locale" in i.value and "aucune connexion" in i.value for i in at.info)
    assert at.session_state["fetch_info:p1"]["source"] == "copie locale"
    assert remote.calls == calls and client.network_calls == 0              # aucun appel a SysON
    assert at.get("graphviz_chart") or at.dataframe                          # onglets d'analyse alimentes
    assert button(at, "refresh_parts").disabled                              # actualiser exige SysON


def test_reopen_from_scratch_without_any_syson_connection(home):
    key = home.save(URL, "p1", json.loads(FIX.read_text()), project_name="Demo").key
    at = start(LocalSourceClient(home, key))                                 # session neuve : aucun client SysON
    assert not at.exception and at.session_state["fetch_info:p1"]["n"] == 26
    assert "remote_client" not in at.session_state


def test_back_to_syson_restores_the_live_connection(home):
    remote = Remote(json.loads(FIX.read_text()))
    at = start(remote)
    tick(at)
    at.run()
    button(at, "lm_open").click().run()
    button(at, "back_remote").click().run()
    assert at.session_state["client"] is remote and not at.exception
    assert not getattr(at.session_state["client"], "offline", False)


def test_deletion_needs_confirmation_and_never_touches_syson(home):
    remote = Remote(json.loads(FIX.read_text()))
    at = start(remote)
    tick(at)
    at.run()
    key = home.list_models()[0].key
    assert button(at, "lm_delete").disabled
    at.checkbox(key=f"lm_sure:{key}").check().run()
    calls = remote.calls
    button(at, "lm_delete").click().run()
    assert home.list_models() == [] and not at.exception
    assert remote.calls >= calls and remote.elements                          # SysON (fictif) intact


def test_deleting_the_open_local_copy_falls_back_cleanly(home):
    remote = Remote(json.loads(FIX.read_text()))
    at = start(remote)
    tick(at)
    at.run()
    button(at, "lm_open").click().run()
    key = home.list_models()[0].key
    at.checkbox(key=f"lm_sure:{key}").check().run()
    button(at, "lm_delete").click().run()
    assert home.list_models() == [] and not at.exception
    assert at.session_state["client"] is remote


def test_integrity_check_button_reports_tampering(home):
    key = home.save(URL, "p1", json.loads(FIX.read_text()), project_name="Demo").key
    at = start()
    button(at, "lm_verify").click().run()
    assert any("Copie saine" in s.value for s in at.success)
    with sqlite3.connect(home.path_for(key)) as conn:
        conn.execute("UPDATE elements SET json = replace(json, 'sensor1', 'X') WHERE id = 'sensor1'")
    button(at, "lm_verify").click().run()
    assert any("Problemes detectes" in e.value for e in at.error)


def test_truncated_download_cannot_silently_replace_a_good_copy(home):
    els = model([f"P{i}" for i in range(40)], [])
    remote = Remote(els)
    at = start(remote)
    tick(at)
    assert home.list_models()[0].element_count == len(els)
    remote.elements = els[:10]                                               # recuperation incomplete simulee
    next(b for b in at.button if b.label == "Rafraichir les donnees").click().run()
    assert any("Rien n'a ete remplace" in w.value for w in at.warning)
    assert home.list_models()[0].element_count == len(els)                   # copie saine conservee
    button(at, "force_save:p1").click().run()
    assert home.list_models()[0].element_count == 10                         # remplacement seulement si confirme


def test_unreadable_file_is_reported_and_does_not_break_the_tab(home):
    home.root.mkdir(parents=True)
    (home.root / "m_0123456789abcdef.sqlite3").write_bytes(b"pas du sqlite" * 20)
    at = start()
    assert not at.exception and any("illisible" in e.value.lower() for e in at.error)


def test_two_models_are_listed_independently(home):
    home.save(URL, "p1", json.loads(FIX.read_text()), project_name="A")
    home.save(URL, "p2", model(["X", "Y"], []), project_name="B")
    at = start()
    pick = next(s for s in at.selectbox if s.key == "lm_pick")
    assert len(pick.options) == 2 and not at.exception
    assert model_key(URL, "p1") != model_key(URL, "p2")
