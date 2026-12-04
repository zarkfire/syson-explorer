"""Operations ensemblistes sur des jeux d'elements (ordre conserve, sans doublon)."""
from __future__ import annotations

from collections.abc import Iterable

from models.index import ModelIndex


def union(a: Iterable[str], b: Iterable[str]) -> list[str]:
    return list(dict.fromkeys([*a, *b]))


def intersection(a: Iterable[str], b: Iterable[str]) -> list[str]:
    keep = set(b)
    return [i for i in dict.fromkeys(a) if i in keep]


def difference(a: Iterable[str], b: Iterable[str]) -> list[str]:
    drop = set(b)
    return [i for i in dict.fromkeys(a) if i not in drop]


def symmetric_difference(a: Iterable[str], b: Iterable[str]) -> list[str]:
    a, b = list(a), list(b)
    return union(difference(a, b), difference(b, a))


OPERATIONS = {"union": union, "intersection": intersection, "difference (A sans B)": difference,
              "difference symetrique": symmetric_difference}


def members(index: ModelIndex, ids: Iterable[str]) -> list[dict]:
    """Lignes affichables ; un identifiant absent du modele (ex. apres rafraichissement) reste visible."""
    rows = []
    for i in ids:
        el = index.by_id.get(i)
        rows.append({"nom": index.name(el) or "(sans nom)" if el else "(absent du modele)",
                     "@type": el.get("@type", "?") if el else "?", "id": i, "present": el is not None})
    return rows
