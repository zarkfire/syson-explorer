"""Stockage local des modeles : un fichier SQLite par modele, donnees brutes de l'API conservees.

Principes (l'integrite prime sur la vitesse) :
  * un modele = un fichier `<racine>/m_<empreinte>.sqlite3` ; la cle depend de l'instance ET du projet :
    deux modeles ne peuvent jamais s'ecraser ;
  * ecriture atomique : la copie est construite dans un fichier temporaire, verifiee, puis substituee d'un
    seul geste (`os.replace`) ; l'ancienne copie valide est conservee en `.bak` (retour arriere) ;
  * jamais de copie vide ni brutalement reduite sans confirmation explicite ;
  * aucun jeton, mot de passe ni information d'authentification n'entre dans le fichier ;
  * ce module n'effectue AUCUN appel reseau : supprimer une copie ne touche jamais SysON.

Les identifiants d'elements (`@id`, stables d'un commit a l'autre selon la specification OMG) sont les seules cles
d'identite. Le hash de contenu stocke par element sert uniquement a detecter un changement, jamais a identifier.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from config import schema

SCHEMA_VERSION = 1
# Migrations : MIGRATIONS[n] fait passer un fichier de la version n a la version n+1.
MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {}
LOCK_TIMEOUT = 5.0          # secondes d'attente d'un verrou
LOCK_STALE = 900.0          # un verrou plus ancien est considere abandonne
SHRINK_RATIO = 0.5          # une copie < 50 % de la precedente exige une confirmation

_DDL = """
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE elements (
    pos INTEGER PRIMARY KEY,           -- ordre d'origine (fidelite du rechargement)
    id TEXT, type TEXT, name TEXT,
    hash TEXT NOT NULL,                -- sha256 du JSON canonique : detection de changement uniquement
    json TEXT NOT NULL                 -- element brut tel que retourne par l'API
);
CREATE TABLE sync_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, kind TEXT NOT NULL, result TEXT NOT NULL,
    commit_before TEXT, commit_after TEXT, elements_before INTEGER, elements_after INTEGER,
    added INTEGER, modified INTEGER, deleted INTEGER, unchanged INTEGER,   -- NULL = non calcule
    duration_s REAL, error TEXT, note TEXT
);
"""
_INDEXES = ("CREATE INDEX idx_elements_id ON elements(id)", "CREATE INDEX idx_elements_type ON elements(type)")


class StoreError(Exception):
    """Erreur de stockage local (message destine a l'utilisateur)."""


class ModelLockedError(StoreError):
    """Une autre operation est en cours sur ce modele."""


class SuspiciousShrinkError(StoreError):
    """La nouvelle copie est beaucoup plus petite que l'ancienne : confirmation requise."""

    def __init__(self, before: int, after: int):
        self.before, self.after = before, after
        super().__init__(f"La nouvelle copie contient {after} element(s) contre {before} : "
                         "recuperation incomplete possible. Copie existante conservee.")


@dataclass(frozen=True)
class LocalModelInfo:
    key: str
    path: Path
    source_url: str
    project_id: str
    project_name: str | None
    commit_id: str | None
    version_semantics: str           # "synthetic" (id de commit = id du projet) | "commit-chain" | "unknown"
    remote_version: dict[str, Any]   # commit brut tel que retourne par l'API (sans secret)
    saved_at: str
    first_saved_at: str
    last_synced_at: str | None
    element_count: int
    size_bytes: int
    schema_version: int
    has_backup: bool = False
    error: str | None = None         # renseigne si le fichier est illisible
    outcome: str = ""                # resultat de la derniere sauvegarde : "created" | "replaced" | "unchanged"


def normalize_url(url: str) -> str:
    """URL canonique sans identifiants, requete ni fragment : seule l'instance est memorisee."""
    raw = url.strip()
    if "://" not in raw:
        raw = "http://" + raw
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower()
    try:
        port = f":{parts.port}" if parts.port else ""
    except ValueError:
        port = ""
    return urlunsplit((parts.scheme.lower(), host + port, parts.path.rstrip("/"), "", ""))


def model_key(source_url: str, project_id: str) -> str:
    digest = hashlib.sha256(f"{normalize_url(source_url)}\n{project_id}".encode()).hexdigest()
    return "m_" + digest[:16]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _canonical_hash(element: dict) -> str:
    text = json.dumps(element, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _element_name(element: dict) -> str | None:
    for k in schema.get("name_keys"):
        v = element.get(k)
        if isinstance(v, str) and v:
            return v
    return None


def _semantics(project_id: str, commit: dict | None) -> str:
    commit_id = (commit or {}).get("@id")
    if not commit_id:
        return "unknown"
    return "synthetic" if commit_id == project_id else "commit-chain"


def _prepare(elements: list[dict]) -> tuple[list[tuple], str]:
    rows, digest = [], hashlib.sha256()
    for pos, el in enumerate(elements):
        if not isinstance(el, dict):
            raise StoreError(f"Element #{pos} invalide (objet JSON attendu) : copie refusee.")
        h = _canonical_hash(el)
        digest.update(h.encode())
        eid = el.get("@id")
        etype = el.get("@type")
        rows.append((pos, eid if isinstance(eid, str) else None, etype if isinstance(etype, str) else None,
                     _element_name(el), h, json.dumps(el, ensure_ascii=False, separators=(",", ":"))))
    return rows, digest.hexdigest()


class LocalModelStore:
    def __init__(self, root: str | Path | None = None):
        base = Path(root) if root else Path(os.getenv("SYSON_LOCAL_DIR") or "local_data") / "models"
        self.root = base

    # ------------------------------------------------------------------ chemins
    def path_for(self, key: str) -> Path:
        return self.root / f"{key}.sqlite3"

    def _backup(self, key: str) -> Path:
        return self.root / f"{key}.sqlite3.bak"

    # ------------------------------------------------------------------ verrou
    @contextlib.contextmanager
    def _lock(self, key: str) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / f"{key}.lock"
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {time.time()}".encode())
                os.close(fd)
                break
            except FileExistsError:
                try:
                    stale = time.time() - path.stat().st_mtime > LOCK_STALE
                except FileNotFoundError:
                    continue
                if stale:
                    with contextlib.suppress(FileNotFoundError):
                        path.unlink()
                    continue
                if time.monotonic() > deadline:
                    raise ModelLockedError("Une autre operation est en cours sur ce modele local ; reessaie "
                                           "dans un instant.") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            with contextlib.suppress(FileNotFoundError):
                path.unlink()

    # ------------------------------------------------------------------ connexions
    @staticmethod
    def _open_ro(path: Path) -> sqlite3.Connection:
        if not path.exists():
            raise StoreError("Copie locale introuvable.")
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def _check_version(self, conn: sqlite3.Connection, path: Path) -> int:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise StoreError(f"Copie creee par une version plus recente de l'application (schema {version} > "
                             f"{SCHEMA_VERSION}) : mets l'application a jour.")
        return version

    def _migrate_if_needed(self, key: str) -> None:
        path = self.path_for(key)
        if not path.exists():
            return
        with contextlib.closing(self._open_ro(path)) as conn:
            version = self._check_version(conn, path)
        if version >= SCHEMA_VERSION:
            return
        with self._lock(key):
            shutil.copy2(path, path.with_name(f"{path.name}.pre-v{version}.bak"))
            with contextlib.closing(sqlite3.connect(path)) as conn:
                for v in range(version, SCHEMA_VERSION):
                    if v not in MIGRATIONS:
                        raise StoreError(f"Aucune migration du schema {v} vers {v + 1}.")
                    with conn:
                        MIGRATIONS[v](conn)
                        conn.execute(f"PRAGMA user_version = {v + 1}")

    # ------------------------------------------------------------------ lecture
    def _meta(self, conn: sqlite3.Connection) -> dict[str, str]:
        return {r["k"]: r["v"] for r in conn.execute("SELECT k, v FROM meta")}

    def get(self, key: str) -> LocalModelInfo | None:
        path = self.path_for(key)
        if not path.exists():
            return None
        try:
            self._migrate_if_needed(key)
            with contextlib.closing(self._open_ro(path)) as conn:
                version = self._check_version(conn, path)
                m = self._meta(conn)
                count = conn.execute("SELECT COUNT(*) FROM elements").fetchone()[0]
        except sqlite3.Error as e:
            raise StoreError(f"Copie locale illisible ({e}).") from e
        return LocalModelInfo(
            key=key, path=path, source_url=m.get("source_url", ""), project_id=m.get("project_id", ""),
            project_name=m.get("project_name") or None, commit_id=m.get("commit_id") or None,
            version_semantics=m.get("version_semantics", "unknown"),
            remote_version=json.loads(m.get("remote_version", "{}")), saved_at=m.get("saved_at", ""),
            first_saved_at=m.get("first_saved_at", ""), last_synced_at=m.get("last_synced_at") or None,
            element_count=count, size_bytes=path.stat().st_size, schema_version=version,
            has_backup=self._backup(key).exists())

    def find(self, source_url: str, project_id: str) -> LocalModelInfo | None:
        return self.get(model_key(source_url, project_id))

    def list_models(self) -> list[LocalModelInfo]:
        """Toutes les copies locales ; un fichier illisible est signale (champ `error`), jamais ignore en silence."""
        out: list[LocalModelInfo] = []
        for path in sorted(self.root.glob("m_*.sqlite3")) if self.root.exists() else []:
            key = path.name[: -len(".sqlite3")]
            try:
                info = self.get(key)
            except StoreError as e:
                info = LocalModelInfo(key, path, "", "", None, None, "unknown", {}, "", "", None, 0,
                                      path.stat().st_size, 0, self._backup(key).exists(), error=str(e))
            if info:
                out.append(info)
        return sorted(out, key=lambda i: i.saved_at, reverse=True)

    def load_elements(self, key: str) -> list[dict]:
        """Elements bruts, dans l'ordre d'origine, strictement tels qu'enregistres."""
        if self.get(key) is None:
            raise StoreError("Copie locale introuvable.")
        try:
            with contextlib.closing(self._open_ro(self.path_for(key))) as conn:
                return [json.loads(r[0]) for r in conn.execute("SELECT json FROM elements ORDER BY pos")]
        except (sqlite3.Error, json.JSONDecodeError) as e:
            raise StoreError(f"Copie locale corrompue ({e}). Utilise la verification ou la sauvegarde.") from e

    def history(self, key: str) -> list[dict]:
        with contextlib.closing(self._open_ro(self.path_for(key))) as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM sync_history ORDER BY id DESC")]

    # ------------------------------------------------------------------ verification
    def verify(self, key: str) -> list[str]:
        """Liste des problemes detectes (vide = copie saine). Recalcule chaque hash : operation complete."""
        path = self.path_for(key)
        if not path.exists():
            return ["copie introuvable"]
        problems: list[str] = []
        try:
            with contextlib.closing(self._open_ro(path)) as conn:
                result = conn.execute("PRAGMA integrity_check").fetchone()[0]
                if result != "ok":
                    return [f"integrite SQLite : {result}"]
                m = self._meta(conn)
                count, digest = 0, hashlib.sha256()
                for r in conn.execute("SELECT pos, id, hash, json FROM elements ORDER BY pos"):
                    count += 1
                    try:
                        el = json.loads(r["json"])
                    except json.JSONDecodeError:
                        problems.append(f"element #{r['pos']} : JSON illisible")
                        continue
                    if _canonical_hash(el) != r["hash"]:
                        problems.append(f"element #{r['pos']} : contenu different de son empreinte")
                    if (el.get("@id") if isinstance(el.get("@id"), str) else None) != r["id"]:
                        problems.append(f"element #{r['pos']} : identifiant incoherent")
                    digest.update(r["hash"].encode())
                if str(count) != m.get("element_count"):
                    problems.append(f"nombre d'elements {count} different de {m.get('element_count')} annonce")
                if digest.hexdigest() != m.get("content_digest"):
                    problems.append("empreinte globale differente de celle enregistree")
        except (sqlite3.Error, StoreError) as e:
            problems.append(f"copie illisible : {e}")
        return problems

    # ------------------------------------------------------------------ ecriture
    def save(self, source_url: str, project_id: str, elements: list[dict], *, project_name: str | None = None,
             commit: dict | None = None, kind: str | None = None, note: str | None = None,
             force: bool = False) -> LocalModelInfo:
        """Enregistre (ou remplace) la copie locale de maniere atomique. Retourne la fiche de la copie."""
        if not elements:
            raise StoreError("Aucun element a enregistrer : copie refusee (la copie existante est conservee).")
        key = model_key(source_url, project_id)
        started = time.perf_counter()
        rows, digest = _prepare(elements)
        with self._lock(key):
            previous = self._previous_state(key)
            if previous and previous["valid"] and previous["digest"] == digest:
                # Contenu identique (memes elements, memes empreintes, meme ordre) : rien a reecrire.
                return self._mark_unchanged(key, commit, len(rows), time.perf_counter() - started)
            if previous and not force and len(rows) < SHRINK_RATIO * previous["count"]:
                raise SuspiciousShrinkError(previous["count"], len(rows))
            tmp = self.root / f"{key}.sqlite3.tmp-{uuid.uuid4().hex[:8]}"
            try:
                self._build(tmp, key, source_url, project_id, project_name, commit, rows, digest, previous,
                            kind or ("replace" if previous else "initial"), note, time.perf_counter() - started)
                self._publish(key, tmp, previous is not None and previous["valid"])
            except BaseException as e:
                self._log_failure(key, e, len(rows), commit)
                raise
            finally:
                with contextlib.suppress(FileNotFoundError):
                    tmp.unlink()
        info = self.get(key)
        assert info is not None
        return replace(info, outcome="replaced" if previous else "created")

    def _mark_unchanged(self, key: str, commit: dict | None, count: int, elapsed: float) -> LocalModelInfo:
        """Contenu identique : seule la verification est consignee (date de synchro, commit distant, historique)."""
        now = _now()
        path = self.path_for(key)
        with contextlib.closing(sqlite3.connect(path)) as conn, conn:
            before = conn.execute("SELECT v FROM meta WHERE k = 'commit_id'").fetchone()
            pid = conn.execute("SELECT v FROM meta WHERE k = 'project_id'").fetchone()[0]
            new_meta = {"last_synced_at": now, "commit_id": (commit or {}).get("@id") or "",
                        "remote_version": json.dumps(commit or {}), "version_semantics": _semantics(pid, commit)}
            conn.executemany("INSERT OR REPLACE INTO meta(k, v) VALUES (?, ?)", new_meta.items())
            conn.execute("INSERT INTO sync_history(at, kind, result, commit_before, commit_after, elements_before, "
                         "elements_after, added, modified, deleted, unchanged, duration_s, note) "
                         "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (now, "unchanged", "ok", before[0] if before else None, new_meta["commit_id"] or None,
                          count, count, 0, 0, 0, count, round(elapsed, 3), "contenu identique : rien a reecrire"))
        info = self.get(key)
        assert info is not None
        return replace(info, outcome="unchanged")

    def _previous_state(self, key: str) -> dict | None:
        path = self.path_for(key)
        if not path.exists():
            return None
        state: dict[str, Any] = {"valid": False, "count": 0, "history": [], "first": None, "commit": None,
                                 "digest": None}
        try:
            with contextlib.closing(self._open_ro(path)) as conn:
                if conn.execute("PRAGMA quick_check").fetchone()[0] == "ok" \
                        and self._check_version(conn, path) == SCHEMA_VERSION:
                    m = self._meta(conn)
                    state.update(valid=True, first=m.get("first_saved_at"), commit=m.get("commit_id"),
                                 digest=m.get("content_digest"),
                                 count=conn.execute("SELECT COUNT(*) FROM elements").fetchone()[0],
                                 history=[tuple(r) for r in conn.execute(
                                     "SELECT at, kind, result, commit_before, commit_after, elements_before, "
                                     "elements_after, added, modified, deleted, unchanged, duration_s, error, note "
                                     "FROM sync_history ORDER BY id")])
        except (sqlite3.Error, StoreError):
            pass                       # copie existante illisible : elle sera remplacee, sans reprise d'historique
        return state

    def _build(self, tmp: Path, key: str, source_url: str, project_id: str, project_name: str | None,
               commit: dict | None, rows: list[tuple], digest: str, previous: dict | None, kind: str,
               note: str | None, elapsed: float) -> None:
        now = _now()
        meta = {
            "model_key": key, "source_url": normalize_url(source_url), "project_id": project_id,
            "project_name": project_name or "", "commit_id": (commit or {}).get("@id") or "",
            "version_semantics": _semantics(project_id, commit), "remote_version": json.dumps(commit or {}),
            "saved_at": now, "first_saved_at": (previous or {}).get("first") or now, "last_synced_at": now,
            "element_count": str(len(rows)), "content_digest": digest,
        }
        conn = sqlite3.connect(tmp)
        try:
            conn.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;")
            conn.executescript(_DDL)
            with conn:
                conn.executemany("INSERT INTO meta(k, v) VALUES (?, ?)", meta.items())
                conn.executemany("INSERT INTO elements(pos, id, type, name, hash, json) VALUES (?,?,?,?,?,?)", rows)
                for stmt in _INDEXES:
                    conn.execute(stmt)
                if previous and previous["history"]:
                    conn.executemany("INSERT INTO sync_history(at, kind, result, commit_before, commit_after, "
                                     "elements_before, elements_after, added, modified, deleted, unchanged, "
                                     "duration_s, error, note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                     previous["history"])
                conn.execute("INSERT INTO sync_history(at, kind, result, commit_before, commit_after, "
                             "elements_before, elements_after, duration_s, note) VALUES (?,?,?,?,?,?,?,?,?)",
                             (now, kind, "ok", (previous or {}).get("commit"), meta["commit_id"] or None,
                              (previous or {}).get("count"), len(rows), round(elapsed, 3), note))
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()
        finally:
            conn.close()
        self._check_built(tmp, len(rows), digest)

    def _check_built(self, tmp: Path, count: int, digest: str) -> None:
        with contextlib.closing(self._open_ro(tmp)) as conn:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise StoreError("La copie construite echoue au controle d'integrite : copie refusee.")
            n = conn.execute("SELECT COUNT(*) FROM elements").fetchone()[0]
            hashes = hashlib.sha256()
            for (h,) in conn.execute("SELECT hash FROM elements ORDER BY pos"):
                hashes.update(h.encode())
        if n != count or hashes.hexdigest() != digest:
            raise StoreError("La copie construite ne correspond pas aux donnees recues : copie refusee.")

    def _publish(self, key: str, tmp: Path, keep_backup: bool) -> None:
        final = self.path_for(key)
        if keep_backup:
            bak_tmp = self.root / f"{key}.sqlite3.bak-tmp"
            shutil.copy2(final, bak_tmp)
            os.replace(bak_tmp, self._backup(key))        # derniere copie valide, pour le retour arriere
        os.replace(tmp, final)                             # substitution atomique

    def _log_failure(self, key: str, error: BaseException, count: int, commit: dict | None) -> None:
        """Trace l'echec dans l'historique de la copie existante (au mieux ; ne masque jamais l'erreur)."""
        path = self.path_for(key)
        if not path.exists() or isinstance(error, (ModelLockedError, SuspiciousShrinkError)):
            return
        with contextlib.suppress(Exception), contextlib.closing(sqlite3.connect(path)) as conn, conn:
            conn.execute("INSERT INTO sync_history(at, kind, result, commit_after, elements_after, error) "
                         "VALUES (?,?,?,?,?,?)", (_now(), "replace", "echec", (commit or {}).get("@id"), count,
                                                  str(error)[:500]))

    # ------------------------------------------------------------------ retour arriere / suppression
    def restore_backup(self, key: str) -> LocalModelInfo:
        """Revient a la copie precedente (si elle existe et est saine)."""
        bak = self._backup(key)
        if not bak.exists():
            raise StoreError("Aucune sauvegarde precedente pour cette copie.")
        with self._lock(key):
            tmp = self.root / f"{key}.sqlite3.restore-{uuid.uuid4().hex[:8]}"
            try:
                shutil.copy2(bak, tmp)
                with contextlib.closing(self._open_ro(tmp)) as conn:
                    if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise StoreError("La sauvegarde est elle-meme corrompue : restauration refusee.")
                os.replace(tmp, self.path_for(key))
            finally:
                with contextlib.suppress(FileNotFoundError):
                    tmp.unlink()
        with contextlib.suppress(Exception), contextlib.closing(sqlite3.connect(self.path_for(key))) as conn, conn:
            conn.execute("INSERT INTO sync_history(at, kind, result, note) VALUES (?,?,?,?)",
                         (_now(), "restore", "ok", "retour a la copie precedente"))
        info = self.get(key)
        assert info is not None
        return info

    def delete(self, key: str) -> bool:
        """Supprime la copie LOCALE (fichier, sauvegarde, residus). Ne contacte jamais SysON."""
        existed = self.path_for(key).exists()
        with self._lock(key):
            for p in [self.path_for(key), self._backup(key), *self.root.glob(f"{key}.sqlite3.*")]:
                with contextlib.suppress(FileNotFoundError):
                    p.unlink()
        return existed
