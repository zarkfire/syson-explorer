from __future__ import annotations

from extractors.base import NOT_SET, register
from models.index import ModelIndex


@register
class PackageExtractor:
    key = "packages"

    def extract(self, index: ModelIndex) -> list[dict]:
        rows = []
        for el in index.elements:
            if el.get("@type") not in ("Package", "LibraryPackage"):
                continue
            parent = index.real_parent(el["@id"])
            rows.append({"id": el["@id"], "name": index.name(el) or NOT_SET, "@type": el["@type"],
                         "path": index.path(el["@id"]),
                         "owner_name": index.name(parent) if parent else None,
                         "n_members": len(index.children(el["@id"]))})
        return rows
