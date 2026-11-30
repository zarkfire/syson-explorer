"""Extracteur generique par @type : sert aux Interfaces, Requirements, Actions, States, etc."""
from __future__ import annotations

from config import schema
from extractors.base import NOT_SET, REGISTRY
from models.index import ModelIndex


class GenericExtractor:
    def __init__(self, key: str, types: list[str]):
        self.key, self.types = key, set(types)

    def extract(self, index: ModelIndex) -> list[dict]:
        rows = []
        for el in index.elements:
            if el.get("@type") not in self.types:
                continue
            parent = index.real_parent(el["@id"])
            typed = index.typed_by(el)
            rows.append({
                "id": el["@id"], "name": index.name(el) or NOT_SET, "@type": el["@type"],
                "path": index.path(el["@id"]),
                "owner_name": index.name(parent) if parent else None,
                "typed_by": "; ".join(index.name(t) or f"{i} (non resolu)" for i, t in typed) or NOT_SET,
                "n_members": len(index.children(el["@id"])),
            })
        return rows


def register_schema_datasets() -> None:
    for key, types in schema.get("generic_datasets").items():
        REGISTRY[key] = GenericExtractor(key, types)


register_schema_datasets()
