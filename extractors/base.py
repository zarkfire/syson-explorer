"""Base extensible : un extracteur = une classe avec `extract(index)` -> list[dict]."""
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
