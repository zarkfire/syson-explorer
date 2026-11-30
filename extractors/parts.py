from __future__ import annotations

from config import schema
from extractors.base import NOT_SET, register
from models.index import ModelIndex


@register
class PartExtractor:
    key = "parts"

    def extract(self, index: ModelIndex) -> list[dict]:
        rows = []
        part_types = schema.get("part_types")
        for el in index.elements:
            kind = part_types.get(el.get("@type"))
            if not kind:
                continue
            parent = index.real_parent(el["@id"])
            typed = index.typed_by(el)
            children = [c for c in index.children(el["@id"]) if c.get("@type") in part_types]
            rows.append({
                "id": el["@id"],
                "name": index.name(el) or NOT_SET,
                "@type": el["@type"],
                "kind": kind,  # usage != definition
                "is_reference": schema.first(el, "reference_flag_keys", NOT_SET) if kind == "usage" else "",
                "owner_id": parent["@id"] if parent else None,
                "owner_name": index.name(parent) if parent else None,
                "path": index.path(el["@id"]),
                "typed_by": "; ".join(index.name(t) or f"{i} (non resolu)" for i, t in typed)
                            or NOT_SET,
                "typed_by_ids": [i for i, _ in typed],
                "children": "; ".join(index.name(c) or c["@id"] for c in children),
            })
        return rows
