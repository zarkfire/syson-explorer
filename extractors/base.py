"""Base extensible : un extracteur = une classe avec `extract(index) -> list[dict]`."""
from __future__ import annotations

from typing import Protocol

from models.index import ModelIndex

NOT_SET = "non renseigne"
UNRESOLVED = "non resolu"

REGISTRY: dict[str, "Extractor"] = {}


class Extractor(Protocol):
    key: str

    def extract(self, index: ModelIndex) -> list[dict]: ...


def register(cls):
    REGISTRY[cls.key] = cls()
    return cls


def get_extractor(key: str) -> "Extractor":
    """Extracteur par cle ; 'type:<@type>' construit un extracteur generique a la volee."""
    if key.startswith("type:"):
        from extractors.generic import GenericExtractor
        return GenericExtractor(key, [key[5:]])
    if key not in REGISTRY:
        _load_builtin_extractors()
    return REGISTRY[key]


def _load_builtin_extractors() -> None:
    """Importe les extracteurs integres (leur decorateur @register remplit REGISTRY).

    Evite qu'un appel a `cached_rows` echoue selon l'ordre dans lequel les modules ont ete importes.
    """
    import extractors.connectors  # noqa: F401
    import extractors.generic  # noqa: F401
    import extractors.packages  # noqa: F401
    import extractors.parts  # noqa: F401
    import extractors.ports  # noqa: F401


def cached_rows(index: ModelIndex, key: str) -> list[dict]:
    """Resultat d'un extracteur memorise sur l'index (evite de tout recalculer a chaque clic)."""
    if key not in index.memo:
        index.memo[key] = get_extractor(key).extract(index)
    return index.memo[key]
