"""Stockage local SQLite : fidelite, atomicite, isolation, corruption, verrou, migration, secrets."""
import json
import sqlite3
import time
from pathlib import Path

import pytest

import storage.model_store as ms
from storage.local_client import LocalSourceClient
from storage.model_store import (LocalModelStore, ModelLockedError, StoreError, SuspiciousShrinkError,
                                 model_key, normalize_url)
from tests.helpers import model

FIX = Path(__file__).parent / "fixtures" / "sample_model_synthetic.json"
URL = "http://syson.test:8080"


@pytest.fixture
def store(tmp_path):
    return LocalModelStore(tmp_path / "models")


@pytest.fixture
def elements():
    return json.loads(FIX.read_text())


def commit(cid="c-1"):
    return {"@id": cid, "@type": "Commit", "timestamp": "2026-01-01T10:00:00+00:00"}


# ------------------------------------------------------------------ fidelite
def test_roundtrip_is_exact_including_order_unicode_duplicates_and_odd_values(store):
    els = [{"@id": "b", "@type": "PartUsage", "declaredName": "Éléments « spéciaux » — ü", "n": 1, "f": 2.5,
            "t": True, "nul": None, "nested": {"x": [1, {"y": "z"}], "@id": "ref"}},
           {"@id": "a", "@type": "Package"},
           {"@id": "a", "@type": "Package", "declaredName": "doublon d'identifiant"},   # doublon conserve
           {"@type": "Feature", "name": "sans id"}]                                       # sans @id
    info = store.save(URL, "p1", els, project_name="P")
    back = store.load_elements(info.key)
    assert back == els and [list(e) for e in back] == [list(e) for e in els]            # ordre des cles aussi
    assert info.element_count == 4 and store.verify(info.key) == []


def test_fixture_roundtrip_and_info(store, elements):
    info = store.save(URL, "p1", elements, project_name="Demo", commit=commit("p1"))
    assert store.load_elements(info.key) == elements
    assert (info.project_id, info.project_name, info.element_count) == ("p1", "Demo", len(elements))
    assert info.source_url == URL and info.size_bytes > 0 and info.schema_version == ms.SCHEMA_VERSION
    assert info.version_semantics == "synthetic"                                          # commit = projet (SysON)
    assert info.remote_version["@id"] == "p1"
    other = store.save(URL, "p2", elements, commit=commit("c-9"))
    assert other.version_semantics == "commit-chain"


def test_local_source_client_reads_without_network(store, elements):
    info = store.save(URL, "p1", elements, project_name="Demo", commit=commit("p1"))
    c = LocalSourceClient(store, info.key)
    assert c.offline and c.network_calls == 0
    assert c.list_projects() == [{"@id": "p1", "name": "Demo (copie locale)"}]
    assert c.list_elements("p1") == elements and c.is_loaded("p1")
    assert c.get_element("p1", "sensor1")["@type"] == "PartUsage"
    with pytest.raises(Exception, match="ne contient pas"):
        c.list_elements("autre")
    assert c.network_calls == 0


# ------------------------------------------------------------------ isolation
def test_models_never_overwrite_each_other(store, elements):
    a = store.save(URL, "p1", elements)
    b = store.save(URL, "p2", elements[:10])
    c = store.save("http://autre-instance:8080", "p1", elements[:5])          # meme projet, autre instance
    assert len({a.key, b.key, c.key}) == 3
    assert [i.element_count for i in (store.get(a.key), store.get(b.key), store.get(c.key))] == [len(elements), 10, 5]
    assert {i.key for i in store.list_models()} == {a.key, b.key, c.key}
    store.delete(b.key)
    assert store.get(b.key) is None and store.get(a.key).element_count == len(elements)


def test_key_ignores_credentials_query_case_and_trailing_slash():
    assert model_key("HTTP://User:Secret@Syson.Test:8080/?token=abc#x", "p") == model_key("http://syson.test:8080", "p")
    assert normalize_url("syson.test:8080/") == "http://syson.test:8080"
    assert "secret" not in normalize_url("http://u:secret@h/").lower()


def test_no_secret_ever_reaches_the_file(store, elements, tmp_path):
    info = store.save("http://admin:SuperSecret123@syson.test:8080/api?token=TOK456", "p1", elements)
    raw = info.path.read_bytes()
    assert b"SuperSecret123" not in raw and b"TOK456" not in raw and b"admin" not in raw


# ------------------------------------------------------------------ atomicite et securite des donnees
def test_failure_during_build_keeps_previous_copy_and_logs_it(store, elements, monkeypatch):
    info = store.save(URL, "p1", elements, commit=commit("c-1"))
    monkeypatch.setattr(ms.LocalModelStore, "_check_built",
                        lambda *a, **k: (_ for _ in ()).throw(StoreError("panne simulee")))
    with pytest.raises(StoreError, match="panne simulee"):
        store.save(URL, "p1", elements + [{"@id": "nouveau", "@type": "PartUsage"}], commit=commit("c-2"))
    monkeypatch.undo()
    assert store.load_elements(info.key) == elements                      # derniere copie valide intacte
    assert not list(store.root.glob("*.tmp-*"))                           # aucun residu
    last = store.history(info.key)[0]
    assert (last["result"], last["error"]) == ("echec", "panne simulee")


def test_failure_during_final_replace_keeps_previous_copy(store, elements, monkeypatch):
    info = store.save(URL, "p1", elements)
    real = ms.os.replace

    def flaky(src, dst):
        if str(dst).endswith(".sqlite3") and ".bak" not in str(dst):
            raise OSError("disque plein")
        return real(src, dst)
    monkeypatch.setattr(ms.os, "replace", flaky)
    with pytest.raises(OSError):
        store.save(URL, "p1", elements + [{"@id": "x", "@type": "Package"}])
    monkeypatch.undo()
    assert store.load_elements(info.key) == elements and store.verify(info.key) == []
    assert not list(store.root.glob("*.tmp-*"))


def test_backup_and_restore_previous_copy(store, elements):
    v1 = store.save(URL, "p1", elements, commit=commit("c-1"))
    assert not v1.has_backup
    v2 = store.save(URL, "p1", elements + [{"@id": "n", "@type": "Package"}], commit=commit("c-2"))
    assert v2.has_backup and v2.element_count == len(elements) + 1
    restored = store.restore_backup(v1.key)
    assert restored.element_count == len(elements) and restored.commit_id == "c-1"
    assert store.history(v1.key)[0]["kind"] == "restore"
    with pytest.raises(StoreError, match="sauvegarde"):
        store.restore_backup(model_key(URL, "inconnu"))


def test_empty_input_and_invalid_elements_are_refused(store, elements):
    info = store.save(URL, "p1", elements)
    with pytest.raises(StoreError, match="Aucun element"):
        store.save(URL, "p1", [])
    with pytest.raises(StoreError, match="invalide"):
        store.save(URL, "p1", elements + ["pas un objet"])
    assert store.get(info.key).element_count == len(elements)


def test_big_shrink_needs_explicit_confirmation(store):
    els = model([f"P{i}" for i in range(40)], [])
    info = store.save(URL, "p1", els)
    with pytest.raises(SuspiciousShrinkError) as e:
        store.save(URL, "p1", els[:10])
    assert (e.value.before, e.value.after) == (len(els), 10)
    assert store.get(info.key).element_count == len(els)                  # intacte
    assert store.save(URL, "p1", els[:10], force=True).element_count == 10
    assert store.save(URL, "p1", els[:9]).element_count == 9               # reduction faible : acceptee


# ------------------------------------------------------------------ corruption
def test_verify_detects_tampering_and_list_reports_unreadable_files(store, elements):
    info = store.save(URL, "p1", elements)
    good = store.save(URL, "p2", elements[:8])
    with sqlite3.connect(info.path) as conn:
        conn.execute("UPDATE elements SET json = replace(json, 'sensor1', 'HACKED') WHERE id = 'sensor1'")
    assert any("empreinte" in p for p in store.verify(info.key))
    garbage = store.root / "m_deadbeefdeadbeef.sqlite3"
    garbage.write_bytes(b"ceci n'est pas une base sqlite" * 50)
    listed = {i.key: i for i in store.list_models()}
    assert listed["m_deadbeefdeadbeef"].error and listed[good.key].error is None   # signale, sans faire tomber la liste
    assert store.verify("m_deadbeefdeadbeef")


def test_corrupted_file_is_replaceable_without_losing_a_valid_backup(store, elements):
    v1 = store.save(URL, "p1", elements, commit=commit("c-1"))
    v2 = store.save(URL, "p1", elements + [{"@id": "n", "@type": "Package"}], commit=commit("c-2"))
    v2.path.write_bytes(b"\x00corrompu" * 100)
    store.save(URL, "p1", elements, commit=commit("c-3"))                 # re-telechargement apres corruption
    assert store.verify(v1.key) == [] and store.get(v1.key).commit_id == "c-3"
    assert LocalModelStore(store.root).history(v1.key)[0]["kind"] == "replace"


# ------------------------------------------------------------------ historique
def test_history_is_kept_across_saves_newest_first(store, elements):
    k = store.save(URL, "p1", elements, commit=commit("c-1"), note="premier").key
    store.save(URL, "p1", elements[:-1], commit=commit("c-2"))
    h = store.history(k)
    assert [r["kind"] for r in h] == ["replace", "initial"]
    assert (h[0]["commit_before"], h[0]["commit_after"]) == ("c-1", "c-2")
    assert (h[0]["elements_before"], h[0]["elements_after"]) == (len(elements), len(elements) - 1)
    assert h[1]["note"] == "premier" and h[0]["added"] is None            # compteurs de diff : NULL = non calcule
    assert store.get(k).first_saved_at == h[1]["at"]


# ------------------------------------------------------------------ verrou
def test_concurrent_operation_is_blocked_then_stale_lock_is_recovered(store, elements, monkeypatch):
    key = model_key(URL, "p1")
    store.root.mkdir(parents=True)
    lock = store.root / f"{key}.lock"
    lock.write_text("autre processus")
    monkeypatch.setattr(ms, "LOCK_TIMEOUT", 0.2)
    with pytest.raises(ModelLockedError):
        store.save(URL, "p1", elements)
    assert not (store.root / f"{key}.sqlite3").exists()
    old = time.time() - ms.LOCK_STALE - 5
    import os
    os.utime(lock, (old, old))                                            # verrou abandonne
    assert store.save(URL, "p1", elements).element_count == len(elements)
    assert not lock.exists()                                              # libere apres usage


# ------------------------------------------------------------------ schema
def test_schema_version_is_recorded_newer_files_refused_and_migrations_run(store, elements, monkeypatch):
    info = store.save(URL, "p1", elements)
    with sqlite3.connect(info.path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        conn.execute("PRAGMA user_version = 99")
    with pytest.raises(StoreError, match="plus recente"):
        store.get(info.key)
    with sqlite3.connect(info.path) as conn:
        conn.execute("PRAGMA user_version = 1")

    def v1_to_v2(conn):
        conn.execute("ALTER TABLE elements ADD COLUMN extra TEXT")
    monkeypatch.setattr(ms, "SCHEMA_VERSION", 2)
    monkeypatch.setitem(ms.MIGRATIONS, 1, v1_to_v2)
    migrated = store.get(info.key)
    assert migrated.schema_version == 2 and migrated.element_count == len(elements)
    assert store.load_elements(info.key) == elements                      # donnees intactes apres migration
    assert list(store.root.glob("*.pre-v1.bak"))                          # sauvegarde avant migration


def test_missing_migration_is_an_explicit_error(store, elements, monkeypatch):
    info = store.save(URL, "p1", elements)
    monkeypatch.setattr(ms, "SCHEMA_VERSION", 2)
    with pytest.raises(StoreError, match="Aucune migration"):
        store.get(info.key)


# ------------------------------------------------------------------ suppression locale
def test_delete_removes_only_local_files_and_never_uses_the_network(store, elements, monkeypatch):
    import socket
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("reseau !")))
    k = store.save(URL, "p1", elements).key
    store.save(URL, "p1", elements)                                       # cree aussi une sauvegarde
    assert store.delete(k) is True and store.delete(k) is False
    assert store.get(k) is None and not list(store.root.glob(f"{k}*"))


def test_scales_to_tens_of_thousands_of_elements(store):
    els = model([f"P{i}" for i in range(4000)], [(f"c{i}", f"P{i}", f"P{i+1}") for i in range(3999)])
    t = time.perf_counter()
    info = store.save(URL, "big", els)
    back = store.load_elements(info.key)
    assert back == els and len(els) > 35000 and time.perf_counter() - t < 20


# ------------------------------------------------------------------ contenu identique
def test_identical_download_rewrites_nothing_and_is_recorded(store, elements):
    first = store.save(URL, "p1", elements, commit=commit("c-1"))
    assert first.outcome == "created"
    mtime = first.path.stat().st_mtime_ns
    again = store.save(URL, "p1", elements, commit=commit("c-2"))         # meme contenu, commit different
    assert again.outcome == "unchanged" and not again.has_backup          # ni remplacement ni sauvegarde
    assert again.saved_at == first.saved_at and again.commit_id == "c-2"  # la version distante connue est mise a jour
    h = store.history(first.key)
    assert [r["kind"] for r in h] == ["unchanged", "initial"]
    assert (h[0]["added"], h[0]["modified"], h[0]["deleted"], h[0]["unchanged"]) == (0, 0, 0, len(elements))
    assert store.verify(first.key) == [] and store.load_elements(first.key) == elements
    assert first.path.stat().st_mtime_ns >= mtime


def test_changed_content_is_replaced_not_marked_unchanged(store, elements):
    store.save(URL, "p1", elements)
    changed = [dict(e) for e in elements]
    changed[3]["declaredName"] = "RENOMME"
    out = store.save(URL, "p1", changed)
    assert out.outcome == "replaced" and out.has_backup
    assert store.load_elements(out.key)[3]["declaredName"] == "RENOMME"
