"""Client HTTP pour l'API REST SysML v2 de SysON.

Endpoints utilises (documentes dans le cookbook SysON) :
  GET /projects
  GET /projects/{pid}/commits
  GET /projects/{pid}/commits/{cid}/elements
  GET /projects/{pid}/commits/{cid}/elements/{eid}
La pagination n'est pas documentee cote SysON : on suit un en-tete Link rel="next"
s'il existe, et on n'envoie page[size] que si configure.
"""
from __future__ import annotations

import logging
import re
import time
from urllib.parse import urljoin, urlsplit
from typing import Any

import requests

from api.errors import SysonConnectionError, SysonHttpError
from config.settings import Settings

log = logging.getLogger("syson.api")
_NEXT_RE = re.compile(r'<([^>]+)>\s*;\s*rel="?next"?')


class SysonClient:
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self.settings = settings
        self.session = session or requests.Session()
        self.session.headers["Accept"] = "application/json"
        if settings.auth_mode == "bearer" and settings.token:
            self.session.headers["Authorization"] = f"Bearer {settings.token}"
        elif settings.auth_mode == "basic" and settings.username:
            self.session.auth = (settings.username, settings.password or "")
        self._cache: dict[str, tuple[float, Any]] = {}

    # -- bas niveau ---------------------------------------------------
    def _get_raw(self, url: str, params: dict | None = None) -> requests.Response:
        log.debug("GET %s params=%s", url, params)
        try:
            resp = self.session.get(url, params=params, timeout=self.settings.timeout,
                                    verify=self.settings.verify_ssl)
        except requests.Timeout as e:
            raise SysonConnectionError(f"Timeout apres {self.settings.timeout}s sur {url}") from e
        except requests.ConnectionError as e:
            raise SysonConnectionError(f"Impossible de joindre {url}") from e
        if not resp.ok:
            raise SysonHttpError(resp.status_code, url, resp.text[:500])
        return resp

    def get(self, path: str, params: dict | None = None, use_cache: bool = True) -> Any:
        url = self.settings.api_root + path
        key = url + repr(sorted((params or {}).items()))
        hit = self._cache.get(key)
        if use_cache and hit and time.time() - hit[0] < self.settings.cache_ttl:
            return hit[1]
        data = self._get_raw(url, params).json()
        self._cache[key] = (time.time(), data)
        return data

    def get_all(self, path: str, use_cache: bool = True) -> list[dict]:
        """Recupere une liste complete en suivant Link rel=next si present."""
        key = "ALL:" + path
        hit = self._cache.get(key)
        if use_cache and hit and time.time() - hit[0] < self.settings.cache_ttl:
            return hit[1]
        params = {"page[size]": self.settings.page_size} if self.settings.page_size else None
        url, items = self.settings.api_root + path, []
        while url:
            resp = self._get_raw(url, params)
            body = resp.json()
            if not isinstance(body, list):
                raise SysonConnectionError(f"Reponse inattendue (liste attendue) sur {url}")
            items.extend(body)
            m = _NEXT_RE.search(resp.headers.get("Link", ""))
            if not m:
                url = None
            else:
                next_url = urljoin(resp.url, m.group(1))
                current, candidate = urlsplit(self.settings.api_root), urlsplit(next_url)
                root_path = current.path.rstrip("/")
                if (candidate.scheme, candidate.netloc) != (current.scheme, current.netloc) or not (
                    candidate.path == root_path or candidate.path.startswith(root_path + "/")
                ):
                    raise SysonConnectionError("Lien de pagination hors de la racine API refuse")
                url = next_url
            params = None
        log.info("GET %s -> %d element(s)", path, len(items))
        self._cache[key] = (time.time(), items)
        return items

    def clear_cache(self) -> None:
        self._cache.clear()

    # -- haut niveau --------------------------------------------------
    def check_availability(self) -> int:
        """Retourne le nombre de projets si l'API repond, sinon leve une SysonError."""
        return len(self.list_projects(use_cache=False))

    def list_projects(self, use_cache: bool = True) -> list[dict]:
        return self.get_all("/projects", use_cache)

    def list_commits(self, project_id: str) -> list[dict]:
        return self.get_all(f"/projects/{project_id}/commits")

    def last_commit_id(self, project_id: str) -> str:
        commits = self.list_commits(project_id)
        # Documente : un seul commit, d'id identique a celui du projet.
        return commits[-1]["@id"] if commits else project_id

    def list_elements(self, project_id: str, commit_id: str | None = None,
                      use_cache: bool = True) -> list[dict]:
        commit_id = commit_id or self.last_commit_id(project_id)
        return self.get_all(f"/projects/{project_id}/commits/{commit_id}/elements", use_cache)

    def get_element(self, project_id: str, element_id: str, commit_id: str | None = None) -> dict:
        commit_id = commit_id or self.last_commit_id(project_id)
        return self.get(f"/projects/{project_id}/commits/{commit_id}/elements/{element_id}")
