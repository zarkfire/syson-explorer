"""Client HTTP pour l'API REST SysML v2 de SysON.

Endpoints utilises (documentes dans le cookbook SysON) :
  GET /projects
  GET /projects/{pid}/commits
  GET /projects/{pid}/commits/{cid}/elements
  GET /projects/{pid}/commits/{cid}/elements/{eid}
La pagination n'est pas documentee cote SysON : on suit un en-tete Link rel="next"
s'il existe, et on n'envoie page[size] que si configure. Un lien hors de l'origine et du
chemin de l'API configuree est refuse (jamais d'envoi d'en-tete d'authentification ailleurs).
"""
from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests

from api.errors import SysonConnectionError, SysonHttpError
from config.settings import Settings

log = logging.getLogger("syson.api")
def explain_tls_error(detail: str) -> str:
    """Message actionnable pour une erreur de certificat TLS (jamais de conseil de desactiver la verification)."""
    low = detail.lower()
    if "doesn't match" in low or "hostname" in low or "ip address mismatch" in low:
        return ("Le certificat du serveur ne correspond pas au nom utilise dans l'URL. Utilisez dans l'URL exactement "
                "le nom (ou l'adresse) prevu par le certificat, ou demandez a l'administrateur de SysON.")
    if "expired" in low:
        return "Le certificat du serveur SysON a expire : prevenez l'administrateur de SysON."
    return ("Le certificat du serveur n'est pas reconnu par cet ordinateur (autorite inconnue : frequent avec un "
            "certificat d'entreprise ou auto-signe). Demandez a votre service informatique le fichier de certificat de "
            "l'autorite de certification (.pem), puis definissez la variable d'environnement REQUESTS_CA_BUNDLE avec "
            "son chemin et relancez. Ne desactivez pas la verification TLS.")


RETRY_STATUS = {429, 502, 503, 504}   # erreurs transitoires : seules ces reponses HTTP sont rejouees
_MAX_RETRY_AFTER = 30.0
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
        self.network_calls = 0            # nb de requetes HTTP reellement emises (cache exclu)
        self._sleep: Callable[[float], None] = time.sleep   # injectable pour les tests

    # -- bas niveau ---------------------------------------------------
    def _delay(self, attempt: int, resp: requests.Response | None) -> float:
        retry_after = resp.headers.get("Retry-After") if resp is not None else None
        if retry_after and retry_after.isdigit():
            return min(float(retry_after), _MAX_RETRY_AFTER)
        return min(self.settings.backoff * (2 ** attempt), _MAX_RETRY_AFTER)

    def _get_raw(self, url: str, params: dict | None = None, read_timeout: float | None = None,
                 retries: int | None = None) -> requests.Response:
        """GET avec nouvelles tentatives (reseau, timeout, 429/502/503/504). Jamais pour les autres erreurs.

        Delai de connexion court (`timeout`), delai de lecture eventuellement plus long (gros chargements).
        """
        read_timeout = read_timeout or self.settings.timeout
        attempts = (self.settings.retries if retries is None else retries) + 1
        for attempt in range(attempts):
            last = attempt == attempts - 1
            self.network_calls += 1
            log.debug("GET %s params=%s (tentative %d/%d)", url, params, attempt + 1, attempts)
            resp: requests.Response | None = None
            try:
                resp = self.session.get(url, params=params,
                                        timeout=(self.settings.timeout, read_timeout),
                                        verify=self.settings.verify_ssl)
            except requests.exceptions.SSLError as e:
                # Un certificat refuse ne se corrige pas en reessayant : echec immediat, message explicite.
                raise SysonConnectionError(f"Connexion securisee (TLS) refusee sur {url}. {explain_tls_error(str(e))}") from e
            except requests.Timeout as e:
                error: Exception = SysonConnectionError(
                    f"Timeout apres {read_timeout:g}s sur {url} ({attempt + 1} tentative(s))")
                error.__cause__ = e
            except requests.ConnectionError as e:
                error = SysonConnectionError(f"Impossible de joindre {url} ({attempt + 1} tentative(s))")
                error.__cause__ = e
            except requests.exceptions.RequestException as e:      # URL mal formee, schema inconnu...
                raise SysonConnectionError(f"Adresse ou requete invalide ({type(e).__name__}) : {e}. Verifiez l'URL "
                                           "de SysON (elle doit commencer par http:// ou https://).") from e
            except OSError as e:                                     # ex. chemin de certificat (REQUESTS_CA_BUNDLE) invalide
                raise SysonConnectionError(f"Configuration reseau invalide : {e}. Verifiez le chemin du certificat "
                                           "(REQUESTS_CA_BUNDLE) ou du proxy.") from e
            else:
                if resp.ok:
                    return resp
                error = SysonHttpError(resp.status_code, url, resp.text[:500])
                if resp.status_code not in RETRY_STATUS:
                    raise error
            if last:
                raise error
            delay = self._delay(attempt, resp)
            log.warning("Echec transitoire (%s) ; nouvelle tentative dans %.1fs", error, delay)
            self._sleep(delay)
        raise AssertionError("inatteignable")  # pragma: no cover

    def _is_api_url(self, url: str) -> bool:
        """Vrai si l'URL reste sur l'origine et sous le chemin de l'API configuree."""
        root = urlsplit(self.settings.api_root)
        target = urlsplit(url)
        root_path = root.path.rstrip("/")
        return (target.scheme.lower() == root.scheme.lower()
                and target.netloc.lower() == root.netloc.lower()
                and (target.path == root_path or target.path.startswith(root_path + "/")))

    @staticmethod
    def _json(resp: requests.Response, url: str) -> Any:
        try:
            return resp.json()
        except ValueError as e:   # page HTML de connexion/proxy, reponse tronquee...
            raise SysonConnectionError(
                f"Reponse non JSON sur {url} : authentification, proxy ou URL incorrecte ?") from e

    def get(self, path: str, params: dict | None = None, use_cache: bool = True) -> Any:
        url = self.settings.api_root + path
        key = url + repr(sorted((params or {}).items()))
        hit = self._cache.get(key)
        if use_cache and hit and time.time() - hit[0] < self.settings.cache_ttl:
            return hit[1]
        data = self._json(self._get_raw(url, params), url)
        self._cache[key] = (time.time(), data)
        return data

    def get_all(self, path: str, use_cache: bool = True, on_page: Callable[[int], None] | None = None,
                bulk: bool = False, retries: int | None = None) -> list[dict]:
        """Recupere une liste complete en suivant Link rel=next si present.

        `on_page(nb_elements_recus)` est appele apres chaque page (indicateur de progression).
        `bulk=True` : delai de lecture des gros chargements (`bulk_timeout`) ; `retries` surcharge le reglage.
        """
        key = "ALL:" + path
        hit = self._cache.get(key)
        if use_cache and hit and time.time() - hit[0] < self.settings.cache_ttl:
            return hit[1]
        params = {"page[size]": self.settings.page_size} if self.settings.page_size else None
        next_url: str | None = self.settings.api_root + path
        items: list[dict] = []
        read_timeout = max(self.settings.bulk_timeout, self.settings.timeout) if bulk else None
        while next_url:
            resp = self._get_raw(next_url, params, read_timeout, retries)
            body = self._json(resp, next_url)
            if not isinstance(body, list):
                raise SysonConnectionError(f"Reponse inattendue (liste attendue) sur {next_url}")
            items.extend(body)
            if on_page:
                on_page(len(items))
            m = _NEXT_RE.search(resp.headers.get("Link", ""))
            candidate = urljoin(next_url, m.group(1)) if m else None
            if candidate and not self._is_api_url(candidate):
                raise SysonConnectionError(
                    f"Lien de pagination refuse (hors de l'API SysON) : {candidate}")
            next_url, params = candidate, None
        log.info("GET %s -> %d element(s)", path, len(items))
        self._cache[key] = (time.time(), items)
        return items

    def clear_cache(self) -> None:
        self._cache.clear()

    def is_loaded(self, project_id: str) -> bool:
        """Vrai si les elements du projet sont en cache et encore valides (aucun appel reseau necessaire)."""
        prefix = f"ALL:/projects/{project_id}/commits/"
        now = time.time()
        return any(k.startswith(prefix) and k.endswith("/elements") and now - ts < self.settings.cache_ttl
                   for k, (ts, _) in self._cache.items())

    # -- haut niveau --------------------------------------------------
    def check_availability(self) -> int:
        """Retourne le nombre de projets si l'API repond, sinon leve une SysonError."""
        return len(self.get_all("/projects", use_cache=False, retries=0))   # echec rapide, sans nouvelle tentative

    def list_projects(self, use_cache: bool = True) -> list[dict]:
        return self.get_all("/projects", use_cache)

    def list_commits(self, project_id: str) -> list[dict]:
        return self.get_all(f"/projects/{project_id}/commits")

    def last_commit_id(self, project_id: str) -> str:
        commits = self.list_commits(project_id)
        # Documente : un seul commit, d'id identique a celui du projet.
        return commits[-1]["@id"] if commits else project_id

    def list_elements(self, project_id: str, commit_id: str | None = None, use_cache: bool = True,
                      on_page: Callable[[int], None] | None = None) -> list[dict]:
        commit_id = commit_id or self.last_commit_id(project_id)
        return self.get_all(f"/projects/{project_id}/commits/{commit_id}/elements", use_cache,
                            on_page=on_page, bulk=True)

    def get_element(self, project_id: str, element_id: str, commit_id: str | None = None) -> dict:
        commit_id = commit_id or self.last_commit_id(project_id)
        return self.get(f"/projects/{project_id}/commits/{commit_id}/elements/{element_id}")
