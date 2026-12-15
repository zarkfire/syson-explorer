"""Diagnostic d'un modele : quels types/champs sont reellement presents, et que n'a-t-on pas pu resoudre.

Sert a valider (ou ajuster via config/schema_overrides.json) les hypotheses de format
sans deviner : tout est calcule a partir des donnees recues.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable

from config import schema
from extractors.base import cached_rows
from models.index import ModelIndex, is_relationship

CONNECTOR_HINTS = ("Connect", "Flow", "Interface", "Binding", "Succession", "Allocation")


def _dangling(index: ModelIndex) -> Counter:
    """Compte les references {"@id": x} dont la cible est absente du modele, par (type, champ)."""
    out: Counter = Counter()

    def scan(value, owner_type, key):
        if isinstance(value, dict):
            if set(value) == {"@id"}:
                if value["@id"] not in index.by_id:
                    out[(owner_type, key)] += 1
            else:
                for v in value.values():
                    scan(v, owner_type, key)
        elif isinstance(value, list):
            for v in value:
                scan(v, owner_type, key)

    for el in index.elements:
        for k, v in el.items():
            if k not in ("@id", "@type"):
                scan(v, el.get("@type", "?"), k)
    return out


def _check_parts(types: Counter, add: Callable[[str, str], None]) -> int:
    part_types = schema.get("part_types")
    n_parts = sum(types.get(t, 0) for t in part_types)
    if n_parts == 0:
        add("error", "Aucune Part trouvee avec les types " + ", ".join(part_types) +
            ". Types presents : " + ", ".join(t for t, _ in types.most_common(10)) +
            ". Ajuste 'part_types' dans config/schema_overrides.json.")
    else:
        add("ok", f"{n_parts} Part(s) (usages + definitions) trouvee(s).")

    return n_parts


def _check_connectors(index: ModelIndex, types: Counter, add: Callable[[str, str], None]) -> None:
    conns = cached_rows(index, "connectors")
    ctypes = set(schema.get("connector_types"))
    extracted_types = {r.get("@type") for r in conns}
    endpoint_groups = schema.get("connector_endpoint_groups") or []
    endpoint_groups = list(endpoint_groups)
    endpoint_groups += [[key] for key in (schema.get("connector_end_keys") or [])]
    source_target = schema.get("connector_source_target_keys") or []
    if source_target:
        endpoint_groups.append(source_target)

    def has_endpoint_pair(element: dict) -> bool:
        return any(sum(len(index.ref_ids(element.get(key))) for key in group) >= 2
                   for group in endpoint_groups if isinstance(group, list) and group)

    candidates = sorted(t for t in types if t not in ctypes and t not in extracted_types
                        and t != "FlowEnd"
                        and not is_relationship(t)
                        and any(h in t for h in CONNECTOR_HINTS)
                        and any(e.get("@type") == t and has_endpoint_pair(e) for e in index.elements))
    if not conns:
        add("warning", "Aucun connecteur extrait."
            + (f" Types ressemblant a des connecteurs presents mais non reconnus : {', '.join(candidates)}"
               f" -> les ajouter a 'connector_types'." if candidates else ""))
    else:
        two = sum(1 for c in conns if c["n_ends"] >= 2)
        resolved = sum(1 for c in conns if c.get("end1_resolved") and c.get("end2_resolved"))
        lvl = "ok" if resolved == len(conns) else ("warning" if resolved else "error")
        add(lvl, f"{len(conns)} connecteur(s) : {two} avec >=2 extremites, {resolved} entierement resolu(s).")
        if two < len(conns):
            with_keys = sum(1 for e in index.elements if e.get("@type") in ctypes
                            and any(k in e for k in schema.get("connector_end_keys")
                                    + schema.get("connector_source_target_keys")))
            add("warning", f"{len(conns) - two} connecteur(s) avec moins de 2 extremites ; "
                f"{with_keys} portent un champ d'extremite connu. Verifie 'connector_end_keys' "
                f"avec les cles listees dans keys_by_type.")
        reasons = Counter(c.get(f"{s}_note") for c in conns for s in ("end1", "end2")
                          if c.get(f"{s}_note") and not c.get(f"{s}_resolved"))
        for r, k in reasons.most_common(3):
            add("info", f"{k} extremite(s) non resolue(s) : {r}")
    if candidates and conns:
        add("info", f"Types possiblement connecteurs non pris en compte : {', '.join(candidates)}.")



def _check_ports(index: ModelIndex, n_parts: int, add: Callable[[str, str], None]) -> None:
    ports = cached_rows(index, "ports")
    if n_parts and not ports:
        add("info", "Aucun port extrait (ou le modele n'en contient pas).")
    elif ports:
        no_dir = sum(1 for p in ports if p["direction"] == "non renseigne")
        add("info", f"{len(ports)} port(s) ; direction non renseignee pour {no_dir}.")


def _check_references(index: ModelIndex, add: Callable[[str, str], None]) -> Counter:
    dangling = _dangling(index)
    if dangling:
        total = sum(dangling.values())
        top = ", ".join(f"{t}.{k} x{c}" for (t, k), c in dangling.most_common(5))
        add("warning", f"{total} reference(s) vers des elements absents du modele (non resolues) : {top}.")
    else:
        add("ok", "Toutes les references {'@id': ...} pointent vers un element present.")

    return dangling


def diagnose(index: ModelIndex, include_samples: bool = False, total_input: int | None = None) -> dict:
    n = len(index.elements)
    types = Counter(e.get("@type", "?") for e in index.elements)
    keys_by_type: dict[str, Counter] = defaultdict(Counter)
    for e in index.elements:
        keys_by_type[e.get("@type", "?")].update(k for k in e if k not in ("@id", "@type"))
    findings: list[dict] = []

    def add(level: str, msg: str):
        findings.append({"level": level, "message": msg})

    if n == 0:
        add("error", "Aucun element recu : projet vide ou endpoint /elements inattendu.")
        return {"findings": findings, "n_elements": 0}
    missing = (total_input if total_input is not None else n) - sum(1 for e in index.elements if "@id" in e)
    if missing > 0:
        add("warning", f"{missing} element(s) sans '@id' (ignores).")
    if types.get("?"):
        add("warning", f"{types['?']} element(s) sans '@type'.")

    part_types = schema.get("part_types")
    n_parts = _check_parts(types, add)
    _check_connectors(index, types, add)
    ctypes = set(schema.get("connector_types"))
    _check_ports(index, n_parts, add)
    dangling = _check_references(index, add)

    report = {
        "n_elements": n,
        "findings": findings,
        "type_counts": dict(types.most_common()),
        "keys_by_type": {t: dict(c.most_common()) for t, c in keys_by_type.items()},
        "dangling_references": [{"owner_type": t, "field": k, "count": c}
                                for (t, k), c in dangling.most_common()],
        "schema_in_use": {k: schema.get(k) for k in
                          ("connector_types", "flow_types", "connector_end_keys",
                           "connector_source_target_keys", "connector_endpoint_groups",
                           "referenced_feature_keys", "endpoint_feature_keys",
                           "chaining_keys", "part_types")},
    }
    if include_samples:
        focus = set(part_types) | ctypes | {"PortUsage", "PortDefinition"}
        seen: set[str] = set()
        samples = []
        for e in index.elements:
            t = e.get("@type")
            if t in focus and t not in seen:
                seen.add(t)
                samples.append(e)
        report["samples"] = samples
        unresolved = [r for r in cached_rows(index, "connectors")
                      if not (r.get("end1_resolved") and r.get("end2_resolved"))]
        def resolve(rid: object) -> dict | None:
            return index.by_id.get(rid) if isinstance(rid, str) else None

        report["unresolved_connector_samples"] = [
            {"connector": resolve(r["id"]),
             "ends": [{"id": r.get(f"end{side}_id"),
                       "resolution_note": r.get(f"end{side}_note"),
                       "element": resolve(r.get(f"end{side}_id"))}
                      for side in (1, 2)]}
            for r in unresolved
        ]
    return report
