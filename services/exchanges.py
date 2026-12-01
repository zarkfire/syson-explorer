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
        s, t = r.get("end1_part_id"), r.get("end2_part_id")
        if match(s, part_a) and match(t, part_b):
            orientation = "A->B"
        elif match(s, part_b) and match(t, part_a):
            orientation = "B->A"
        else:
            continue
        # Un sens n'existe que pour les flux ; sinon l'ordre des extremites ne signifie rien.
        out.append({**r, "orientation": orientation if r.get("directed") else "non oriente"})
    return out


def connectors_of_part(index: ModelIndex, part_id: str, include_descendants: bool = False) -> list[dict]:
    def m(pid):
        return bool(pid) and (index.is_within(pid, part_id) if include_descendants else pid == part_id)
    return [r for r in cached_rows(index, "connectors")
            if m(r.get("end1_part_id")) or m(r.get("end2_part_id"))]


def n2_matrix(rows: list[dict]):
    """Matrice N2 : valeur = nombre de connecteurs entre la Part de la ligne et celle de la colonne.

    Flux orientes : compte uniquement dans le sens defini (end1 -> end2).
    Connexions non orientees : comptees dans les deux sens (aucun sens n'est defini dans le modele).
    Seuls les connecteurs dont les deux Parts sont resolues sont comptes.
    """
    import pandas as pd

    pairs: list[tuple[str, str]] = []
    for r in rows:
        if not (r.get("end1_part_id") and r.get("end2_part_id")):
            continue
        a = r["end1_part_name"] or r["end1_part_id"]
        b = r["end2_part_name"] or r["end2_part_id"]
        pairs.append((a, b))
        if not r.get("directed") and a != b:
            pairs.append((b, a))
    if not pairs:
        return pd.DataFrame()
    df = pd.DataFrame(pairs, columns=["ligne", "colonne"])
    m = df.pivot_table(index="ligne", columns="colonne", aggfunc="size", fill_value=0)
    names = sorted(set(m.index) | set(m.columns))
    return m.reindex(index=names, columns=names, fill_value=0)
