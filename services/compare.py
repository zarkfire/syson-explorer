"""Comparaison de deux elements ou de deux jeux d'elements (lecture seule)."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable

from config import schema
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


def _canonical(element: dict) -> str:
    text = json.dumps(element, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _snapshot(elements: Iterable[dict]) -> tuple[dict[str, dict], int]:
    """Elements indexes par @id ; ceux sans @id exploitable ou a @id duplique sont comptes comme ignores."""
    by_id: dict[str, dict] = {}
    ignored = 0
    for element in elements:
        eid = element.get("@id") if isinstance(element, dict) else None
        if not isinstance(eid, str) or not eid or eid in by_id:
            ignored += 1
            continue
        by_id[eid] = element
    return by_id, ignored


def _snapshot_name(element: dict) -> str:
    for key in schema.get("name_keys"):
        value = element.get(key)
        if isinstance(value, str) and value:
            return value
    return "(sans nom)"


def compare_snapshots(a_elements: Iterable[dict], b_elements: Iterable[dict]) -> dict:
    """Compare deux instantanes par identifiant stable (@id) et empreinte du contenu JSON de chaque element.

    Un element present dans les deux instantanes mais dont le JSON canonique differe est `modifie` ;
    la liste de ses champs modifies est fournie. Les identifiants stables ne sont jamais compares
    comme des changements.
    """
    a, ignored_a = _snapshot(a_elements)
    b, ignored_b = _snapshot(b_elements)
    counts = {"ajoute": 0, "supprime": 0, "modifie": 0, "inchange": 0}
    rows: list[dict] = []
    for eid in sorted(set(a) | set(b)):
        old, new = a.get(eid), b.get(eid)
        changed_fields: list[str] = []
        if old is None:
            assert new is not None
            status, ref = "ajoute", new
        elif new is None:
            status, ref = "supprime", old
        elif _canonical(old) == _canonical(new):
            status, ref = "inchange", new
        else:
            status, ref = "modifie", new
            changed_fields = sorted(k for k in set(old) | set(new)
                                    if k not in old or k not in new or _canonical(old[k]) != _canonical(new[k]))
        counts[status] += 1
        if status == "inchange":
            continue
        rows.append({"id": eid, "nom": _snapshot_name(ref), "@type": str(ref.get("@type", "?")) if ref else "?",
                     "statut": status, "champs_modifies": ", ".join(changed_fields)})
    order = {"ajoute": 0, "supprime": 1, "modifie": 2}
    rows.sort(key=lambda r: (order[r["statut"]], r["@type"], r["nom"].lower(), r["id"]))
    return {"n_a": len(a), "n_b": len(b), "ignored_a": ignored_a, "ignored_b": ignored_b,
            "added": counts["ajoute"], "deleted": counts["supprime"], "modified": counts["modifie"],
            "unchanged": counts["inchange"], "changes": rows}


def compare_sets(index: ModelIndex, a_ids: Iterable[str], b_ids: Iterable[str]) -> dict:
    a, b = list(dict.fromkeys(a_ids)), list(dict.fromkeys(b_ids))
    sa, sb = set(a), set(b)

    def types(ids: Iterable[str]) -> dict[str, int]:
        return dict(Counter(str(index.by_id[i].get("@type")) if i in index.by_id else "(absent)" for i in ids))
    return {"n_a": len(a), "n_b": len(b), "common": [i for i in a if i in sb],
            "only_a": [i for i in a if i not in sb], "only_b": [i for i in b if i not in sa],
            "types_a": types(a), "types_b": types(b)}
