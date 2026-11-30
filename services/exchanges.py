"""Echanges entre Parts, reconstitues a partir des connecteurs extraits."""
from __future__ import annotations

from extractors.connectors import ConnectorExtractor
from models.index import ModelIndex


def exchanges_between(index: ModelIndex, part_a: str, part_b: str,
                      include_descendants: bool = True) -> list[dict]:
    def match(pid: str | None, target: str) -> bool:
        if not pid:
            return False
        return index.is_within(pid, target) if include_descendants else pid == target

    out = []
    for r in ConnectorExtractor().extract(index):
        s, t = r.get("source_part_id"), r.get("target_part_id")
        if match(s, part_a) and match(t, part_b):
            out.append({**r, "orientation": "A->B"})
        elif match(s, part_b) and match(t, part_a):
            out.append({**r, "orientation": "B->A"})
    return out


def connectors_of_part(index: ModelIndex, part_id: str, include_descendants: bool = False) -> list[dict]:
    def m(pid):
        return bool(pid) and (index.is_within(pid, part_id) if include_descendants else pid == part_id)
    return [r for r in ConnectorExtractor().extract(index)
            if m(r.get("source_part_id")) or m(r.get("target_part_id"))]
