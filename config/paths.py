"""Emplacements des fichiers : programme, configuration, donnees, logs, exports, sauvegardes.

Principe : le dossier du PROGRAMME (remplace a chaque mise a jour) est strictement separe des dossiers de
l'UTILISATEUR (jamais touches par une mise a jour ni une reinstallation).

  Windows : %LOCALAPPDATA%\\SysON Explorer\\{config,data,logs,exports,backups,run}
  Linux   : $XDG_DATA_HOME ou ~/.local/share/syson-explorer/...
  macOS   : ~/Library/Application Support/SysON Explorer/...
  Docker  : SYSON_HOME=/data (volume)
  Portable: un fichier `portable.flag` a cote du programme -> <programme>/portable-data

Surcharges : SYSON_HOME (racine), SYSON_LOCAL_DIR (donnees), SYSON_LOG_DIR (logs).
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

MIN_FREE_BYTES = 200 * 1024 * 1024


class StorageLocationError(Exception):
    """Un dossier de travail est inutilisable ; le message explique quoi faire."""


@dataclass(frozen=True)
class AppDirs:
    root: Path
    config: Path
    data: Path
    logs: Path
    exports: Path
    backups: Path
    run: Path
    portable: bool = False

    @property
    def models(self) -> Path:
        return self.data / "models"


def program_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def _default_root(platform: str, env: Mapping[str, str], home: Path) -> Path:
    if platform.startswith("win"):
        return Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local") / "SysON Explorer"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "SysON Explorer"
    return Path(env.get("XDG_DATA_HOME") or home / ".local" / "share") / "syson-explorer"


def resolve_dirs(env: Mapping[str, str] | None = None, platform: str | None = None, home: Path | None = None,
                 program: Path | None = None) -> AppDirs:
    """Calcule les emplacements (fonction pure : ne cree rien)."""
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    home = Path.home() if home is None else home
    program = program_dir() if program is None else program
    portable = (program / "portable.flag").exists()
    if env.get("SYSON_HOME"):
        root = Path(env["SYSON_HOME"]).expanduser()
    elif portable:
        root = program / "portable-data"
    else:
        root = _default_root(platform, env, home)
    data = Path(env["SYSON_LOCAL_DIR"]).expanduser() if env.get("SYSON_LOCAL_DIR") else root / "data"
    logs = Path(env["SYSON_LOG_DIR"]).expanduser() if env.get("SYSON_LOG_DIR") else root / "logs"
    return AppDirs(root=root, config=root / "config", data=data, logs=logs, exports=root / "exports",
                   backups=root / "backups", run=root / "run", portable=portable and not env.get("SYSON_HOME"))


def _check_writable(path: Path) -> None:
    probe = path / f".ecriture-{os.getpid()}.tmp"
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe.write_text("ok", encoding="utf-8")
    except OSError as e:
        raise StorageLocationError(
            f"Le dossier « {path} » n'est pas utilisable ({e.strerror or e}). Choisissez un autre emplacement "
            "en definissant la variable d'environnement SYSON_HOME (dossier ou vous avez le droit d'ecrire), "
            "ou verifiez les droits d'acces / l'antivirus.") from e
    finally:
        try:
            probe.unlink()
        except OSError:
            pass


def ensure_dirs(dirs: AppDirs) -> list[str]:
    """Cree les dossiers, verifie qu'on peut y ecrire ; retourne des avertissements (ex. espace disque faible)."""
    warnings: list[str] = []
    for p in (dirs.config, dirs.data, dirs.logs, dirs.exports, dirs.backups, dirs.run):
        _check_writable(p)
    free = shutil.disk_usage(dirs.data).free
    if free < MIN_FREE_BYTES:
        warnings.append(f"Espace disque faible sur « {dirs.data} » : {free // (1024 * 1024)} Mo disponibles.")
    return warnings


def migrate_legacy(dirs: AppDirs, cwd: Path | None = None) -> list[str]:
    """Anciennes versions : donnees dans ./local_data (relatif au dossier de lancement).

    Les donnees sont COPIEES vers le nouvel emplacement (jamais deplacees ni supprimees) une seule fois,
    et seulement si le nouvel emplacement ne contient encore aucune donnee.
    """
    cwd = Path.cwd() if cwd is None else cwd
    legacy = cwd / "local_data"
    marker = dirs.run / "legacy-migrated.json"
    if (not legacy.is_dir() or marker.exists() or legacy.resolve() == dirs.data.resolve()
            or any(dirs.data.iterdir())):
        return []
    shutil.copytree(legacy, dirs.data, dirs_exist_ok=True)
    marker.write_text(json.dumps({"from": str(legacy), "to": str(dirs.data),
                                  "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}), encoding="utf-8")
    return [f"Donnees locales d'une ancienne version copiees depuis « {legacy} » vers « {dirs.data} ». "
            "L'ancien dossier n'a pas ete modifie."]


_prepared: dict[Path, list[str]] = {}


def prepare_runtime(dirs: AppDirs | None = None) -> AppDirs:
    """Resout, cree et migre une fois par emplacement (idempotent). Leve StorageLocationError si inutilisable."""
    dirs = dirs or resolve_dirs()
    if dirs.root not in _prepared or not dirs.data.exists():
        notes = ensure_dirs(dirs)
        notes += migrate_legacy(dirs)
        _prepared[dirs.root] = notes
    return dirs


def startup_notes(dirs: AppDirs | None = None) -> list[str]:
    return _prepared.get((dirs or resolve_dirs()).root, [])


def data_dir() -> Path:
    return prepare_runtime().data
