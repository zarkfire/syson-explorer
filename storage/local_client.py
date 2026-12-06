"""Source de donnees locale : meme interface que SysonClient, sans aucun acces reseau.

Les pages de l'application n'ont pas a savoir si le modele vient de SysON ou d'une copie locale :
elles appellent `list_projects` / `list_elements` ; ici les donnees sont lues dans le fichier SQLite.
"""
from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from api.errors import SysonError
from storage.model_store import LocalModelInfo, LocalModelStore, StoreError


class LocalSourceClient:
    offline = True
    source_label = "copie locale"

    def __init__(self, store: LocalModelStore, key: str):
        info = store.get(key)
        if info is None:
            raise StoreError("Copie locale introuvable.")
        self.store, self.key, self.info = store, key, info
        self.network_calls = 0                                  # invariant : cette source n'utilise jamais le reseau
        self.settings = SimpleNamespace(base_url=info.source_url, cache_ttl=float("inf"))
        self._elements: list[dict] | None = None
        self._by_id: dict[str, dict] | None = None

    # -- interface commune avec SysonClient ------------------------------------------------------
    def check_availability(self) -> int:
        return 1

    def list_projects(self, use_cache: bool = True) -> list[dict]:
        label = self.info.project_name or self.info.project_id
        return [{"@id": self.info.project_id, "name": f"{label} (copie locale)"}]

    def list_commits(self, project_id: str) -> list[dict]:
        return [self.info.remote_version] if self.info.remote_version else [{"@id": self.info.commit_id or project_id}]

    def last_commit_id(self, project_id: str) -> str:
        return self.info.commit_id or project_id

    def is_loaded(self, project_id: str) -> bool:
        return self._elements is not None and project_id == self.info.project_id

    def list_elements(self, project_id: str, commit_id: str | None = None, use_cache: bool = True,
                      on_page: Callable[[int], None] | None = None) -> list[dict]:
        if project_id != self.info.project_id:
            raise SysonError(f"Cette copie locale ne contient pas le projet {project_id}.")
        if self._elements is None:
            try:
                self._elements = self.store.load_elements(self.key)
            except StoreError as e:
                raise SysonError(str(e)) from e
        if on_page:
            on_page(len(self._elements))
        return self._elements

    def get_element(self, project_id: str, element_id: str, commit_id: str | None = None) -> dict[str, Any]:
        if self._by_id is None:
            self._by_id = {e["@id"]: e for e in self.list_elements(project_id) if "@id" in e}
        if element_id not in self._by_id:
            raise SysonError(f"Element {element_id} absent de la copie locale.")
        return self._by_id[element_id]

    def clear_cache(self) -> None:
        """Releit le fichier a la prochaine demande (apres une restauration par exemple)."""
        self._elements = None
        self._by_id = None
        refreshed: LocalModelInfo | None = self.store.get(self.key)
        if refreshed:
            self.info = refreshed
