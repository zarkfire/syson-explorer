"""Emplacements : separation programme / donnees utilisateur, surcharges, migration sans perte, surveillance."""
import dataclasses
import json
import os
import shutil
from pathlib import Path

import pytest

from config import paths, watchdog
from config.paths import AppDirs, StorageLocationError, ensure_dirs, migrate_legacy, resolve_dirs
from config.version import __version__

PROGRAM = Path("/opt/syson-explorer-prog")


def dirs_for(env=None, platform="linux", home=Path("/home/u"), program=PROGRAM):
    return resolve_dirs(env or {}, platform, home, program)


# ------------------------------------------------------------------ emplacements par systeme
def test_windows_uses_localappdata_not_the_install_folder():
    d = dirs_for({"LOCALAPPDATA": r"C:\Users\Ing\AppData\Local"}, "win32", Path(r"C:\Users\Ing"),
                 Path(r"C:\Program Files\SysON Explorer"))
    assert d.root.name == "SysON Explorer" and "Local" in str(d.root) and "Program Files" not in str(d.root)
    assert {p.name for p in (d.config, d.data, d.logs, d.exports, d.backups, d.run)} == \
           {"config", "data", "logs", "exports", "backups", "run"}
    assert d.models == d.data / "models"


def test_windows_without_localappdata_falls_back_to_home():
    d = dirs_for({}, "win32", Path("/h"))
    assert str(d.root).replace("\\", "/").endswith("h/AppData/Local/SysON Explorer")


def test_linux_xdg_and_default_and_macos():
    assert dirs_for({"XDG_DATA_HOME": "/x/share"}).root == Path("/x/share/syson-explorer")
    assert dirs_for().root == Path("/home/u/.local/share/syson-explorer")
    assert dirs_for({}, "darwin").root == Path("/home/u/Library/Application Support/SysON Explorer")


def test_user_data_is_never_inside_the_program_folder_by_default():
    for platform in ("win32", "linux", "darwin"):
        d = dirs_for({}, platform)
        assert PROGRAM not in d.root.parents and d.root != PROGRAM


def test_explicit_overrides_and_portable_mode(tmp_path):
    d = dirs_for({"SYSON_HOME": "/data", "SYSON_LOG_DIR": "/var/log/s", "SYSON_LOCAL_DIR": "/mnt/models"})
    assert (d.root, d.logs, d.data) == (Path("/data"), Path("/var/log/s"), Path("/mnt/models"))
    (tmp_path / "portable.flag").write_text("")
    p = dirs_for({}, program=tmp_path)
    assert p.portable and p.root == tmp_path / "portable-data"
    assert not dirs_for({"SYSON_HOME": "/data"}, program=tmp_path).portable      # SYSON_HOME l'emporte


# ------------------------------------------------------------------ creation et droits
def test_ensure_dirs_creates_everything_and_is_idempotent(tmp_path):
    d = dirs_for({"SYSON_HOME": str(tmp_path / "home")})
    assert ensure_dirs(d) == [] and ensure_dirs(d) == []
    assert all(p.is_dir() for p in (d.config, d.data, d.logs, d.exports, d.backups, d.run))
    assert not list(d.root.rglob(".ecriture-*"))                                   # aucune trace du test d'ecriture


def test_unusable_folder_gives_an_actionable_message(tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "config").write_text("je suis un fichier")               # un fichier bloque le dossier
    with pytest.raises(StorageLocationError) as e:
        ensure_dirs(dirs_for({"SYSON_HOME": str(tmp_path / "home")}))
    assert "SYSON_HOME" in str(e.value) and "config" in str(e.value)


def test_low_disk_space_is_a_warning_not_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10**9, 10**9 - 5 * 2**20, 5 * 2**20))
    warnings = ensure_dirs(dirs_for({"SYSON_HOME": str(tmp_path)}))
    assert len(warnings) == 1 and "Espace disque faible" in warnings[0]


# ------------------------------------------------------------------ migration depuis ./local_data
def _legacy(cwd: Path) -> Path:
    legacy = cwd / "local_data"
    (legacy / "models").mkdir(parents=True)
    (legacy / "models" / "m_abc.sqlite3").write_bytes(b"donnees utilisateur")
    (legacy / "proj1").mkdir()
    (legacy / "proj1" / "annotations.json").write_text('{"a": 1}')
    return legacy


def test_legacy_data_is_copied_once_and_never_removed(tmp_path):
    cwd = tmp_path / "ancien-dossier"
    legacy = _legacy(cwd)
    d = dirs_for({"SYSON_HOME": str(tmp_path / "home")})
    ensure_dirs(d)
    notes = migrate_legacy(d, cwd)
    assert len(notes) == 1 and (d.data / "models" / "m_abc.sqlite3").read_bytes() == b"donnees utilisateur"
    assert (d.data / "proj1" / "annotations.json").exists()
    assert (legacy / "models" / "m_abc.sqlite3").exists()                         # l'original est intact
    assert json.loads((d.run / "legacy-migrated.json").read_text())["from"] == str(legacy)
    (d.data / "models" / "m_abc.sqlite3").write_bytes(b"modifie depuis")
    assert migrate_legacy(d, cwd) == []                                           # une seule fois
    assert (d.data / "models" / "m_abc.sqlite3").read_bytes() == b"modifie depuis"


def test_legacy_migration_never_overwrites_existing_data(tmp_path):
    cwd = tmp_path / "c"
    _legacy(cwd)
    d = dirs_for({"SYSON_HOME": str(tmp_path / "home")})
    ensure_dirs(d)
    (d.data / "models").mkdir()
    (d.data / "models" / "m_nouveau.sqlite3").write_bytes(b"deja la")
    assert migrate_legacy(d, cwd) == []
    assert [p.name for p in (d.data / "models").iterdir()] == ["m_nouveau.sqlite3"]


def test_no_migration_when_legacy_dir_is_absent_or_is_the_data_dir(tmp_path):
    d = dirs_for({"SYSON_HOME": str(tmp_path / "home")})
    ensure_dirs(d)
    assert migrate_legacy(d, tmp_path / "vide") == []                              # rien a migrer
    same = dirs_for({"SYSON_HOME": str(tmp_path / "h2"), "SYSON_LOCAL_DIR": str(tmp_path / "w" / "local_data")})
    ensure_dirs(same)
    (same.data / "models").mkdir()
    (same.data / "models" / "m.sqlite3").write_bytes(b"x")
    assert migrate_legacy(same, tmp_path / "w") == []                              # l'ancien dossier EST le dossier courant
    assert (same.data / "models" / "m.sqlite3").read_bytes() == b"x"


def test_prepare_runtime_is_idempotent_and_reports_notes(tmp_path, monkeypatch):
    monkeypatch.setenv("SYSON_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(_legacy(tmp_path / "w").parent)
    paths._prepared.clear()
    d1 = paths.prepare_runtime()
    assert paths.startup_notes(d1) and paths.prepare_runtime() == d1
    assert paths.data_dir() == d1.data


# ------------------------------------------------------------------ mise a jour : le programme change, les donnees non
def test_replacing_the_program_folder_leaves_user_data_untouched(tmp_path):
    program = tmp_path / "Program Files" / "SysON Explorer"
    program.mkdir(parents=True)
    (program / "VERSION").write_text("1.3.0")
    d = resolve_dirs({"SYSON_HOME": str(tmp_path / "user")}, "linux", tmp_path, program)
    ensure_dirs(d)
    (d.data / "models").mkdir()
    (d.data / "models" / "m.sqlite3").write_bytes(b"precieux")
    (d.config / ".env").write_text("SYSON_BASE_URL=http://x")
    shutil.rmtree(program)                                                        # desinstallation / mise a jour
    program.mkdir(parents=True)
    (program / "VERSION").write_text("1.4.0")
    assert (d.data / "models" / "m.sqlite3").read_bytes() == b"precieux" and (d.config / ".env").exists()


def test_dirs_are_a_frozen_value_object():
    d = dirs_for()
    assert isinstance(d, AppDirs)
    with pytest.raises(dataclasses.FrozenInstanceError):
        d.root = Path("/autre")                                                   # type: ignore[misc]


# ------------------------------------------------------------------ surveillance anti-orphelin
def test_pid_alive():
    assert watchdog.pid_alive(os.getpid()) and not watchdog.pid_alive(2**22 + 12345) and not watchdog.pid_alive(0)


def test_watchdog_stops_the_server_when_the_launcher_disappears():
    states = iter([True, True, False])
    exited: list[int] = []
    watchdog.watch(4242, exit_fn=exited.append, interval=0, alive=lambda pid: next(states))
    assert exited == [0]


def test_watchdog_only_starts_when_a_parent_is_declared(monkeypatch):
    monkeypatch.setattr(watchdog, "_started", False)
    monkeypatch.delenv("SYSON_PARENT_PID", raising=False)
    assert watchdog.ensure_parent_watchdog() is False
    monkeypatch.setenv("SYSON_PARENT_PID", "pas-un-nombre")
    assert watchdog.ensure_parent_watchdog() is False


def test_version_comes_from_the_version_file():
    assert __version__ == (Path(__file__).resolve().parents[1] / "VERSION").read_text().strip()
