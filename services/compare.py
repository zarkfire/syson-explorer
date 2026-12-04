"""Comparaison de deux elements ou de deux jeux d'elements (lecture seule)."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from models.index import ModelIndex
from models.relations import RelationGraph
from services.element_view import describe_element


def compare_elements(index: ModelIndex, graph: RelationGraph, a_id: str, b_id: str) -> dict:
    """Proprietes et relations cote a cote ; les identifiants (differents par nature) sont ignores."""
    a, b = describe_element(index, graph, a_id), describe_element(index, graph, b_id)
    if a is None or b is None:
        raise KeyError("element absent du modele")
    props_a = {p["champ"]: p["valeur"] for p in a["properties"]}
    props_b = {p["champ"]: p["valeur"] for p in b["properties"]}
    prop_rows = []
    for key in sorted(set(props_a) | set(props_b)):
        va, vb = props_a.get(key), props_b.get(key)
        status = ("seulement A" if key not in props_b else "seulement B" if key not in props_a
                  else "identique" if va == vb else "different")
        prop_rows.append({"champ": key, "A": va, "B": vb, "statut": status})
    prop_rows.insert(0, {"champ": "@type", "A": a["type"], "B": b["type"],
                         "statut": "identique" if a["type"] == b["type"] else "different"})

    def rels(d: dict) -> Counter:
        return Counter((r["sens"], r["relation"], r["element"]) for r in d["outgoing"] + d["incoming"])
    ra, rb = rels(a), rels(b)
    rel_rows = []
    for key in sorted(set(ra) | set(rb)):
        status = ("identique" if ra[key] == rb[key] else "seulement A" if not rb[key]
                  else "seulement B" if not ra[key] else "different")
        rel_rows.append({"sens": key[0], "relation": key[1], "element lie": key[2],
                         "occurrences A": ra[key], "occurrences B": rb[key], "statut": status})
    return {"a": a["name"], "b": b["name"], "properties": prop_rows, "relations": rel_rows,
            "n_differences": sum(1 for r in prop_rows + rel_rows if r["statut"] != "identique")}


def compare_sets(index: ModelIndex, a_ids: Iterable[str], b_ids: Iterable[str]) -> dict:
    a, b = list(dict.fromkeys(a_ids)), list(dict.fromkeys(b_ids))
    sa, sb = set(a), set(b)

    def types(ids: Iterable[str]) -> dict[str, int]:
        return dict(Counter(str(index.by_id[i].get("@type")) if i in index.by_id else "(absent)" for i in ids))
    return {"n_a": len(a), "n_b": len(b), "common": [i for i in a if i in sb],
            "only_a": [i for i in a if i not in sb], "only_b": [i for i in b if i not in sa],
            "types_a": types(a), "types_b": types(b)}
