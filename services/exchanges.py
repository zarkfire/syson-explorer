"""Echanges entre Parts, reconstitues a partir des connecteurs extraits."""
from __future__ import annotations

import extractors.connectors  # noqa: F401
from extractors.base import cached_rows
from models.index import ModelIndex


def exchanges_between(index: ModelIndex, part_a: str, part_b: str,
                      include_descendants: bool = True) -> list[dict]:
    def match(pid: str | None, target: str) -> bool:
        if not pid:
            return False
        return index.is_within(pid, target) if include_descendants else pid == target

    out = []
    for r in cached_rows(index, "connectors"):
        if not r.get("is_flow") or r.get("n_ends") != 2:
            continue
        s, t = r.get("source_part_id"), r.get("target_part_id")
        if match(s, part_a) and match(t, part_b):
            out.append({**r, "orientation": "A->B"})
        elif match(s, part_b) and match(t, part_a):
            out.append({**r, "orientation": "B->A"})
    return out


def connectors_of_part(index: ModelIndex, part_id: str, include_descendants: bool = False) -> list[dict]:
    def m(pid):
        return bool(pid) and (index.is_within(pid, part_id) if include_descendants else pid == part_id)
    return [r for r in cached_rows(index, "connectors")
            if m(r.get("source_part_id")) or m(r.get("target_part_id"))]


def n2_matrix(rows: list[dict]):
    """Matrice N2 : lignes = Part source, colonnes = Part destination, valeur = nb de connecteurs.

    Seuls les connecteurs dont les deux Parts sont resolues sont comptes.
    """
    import pandas as pd

    pairs = [(r["source_part_name"] or r["source_part_id"], r["target_part_name"] or r["target_part_id"])
             for r in rows if r.get("is_flow") and r.get("n_ends") == 2
             and r.get("source_resolved") and r.get("target_resolved")
             and r.get("source_part_id") and r.get("target_part_id")]
    if not pairs:
        return pd.DataFrame()
    df = pd.DataFrame(pairs, columns=["source", "destination"])
    m = df.pivot_table(index="source", columns="destination", aggfunc="size", fill_value=0)
    names = sorted(set(m.index) | set(m.columns))
    return m.reindex(index=names, columns=names, fill_value=0)
