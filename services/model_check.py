"""Controle de coherence du modele (lecture seule : le modele SysON n'est jamais modifie).

Gravites :
  erreur        incoherence CERTAINE des donnees recues (id duplique, type absent, possession cyclique) ;
  avertissement anomalie probable mais pouvant avoir une cause externe (reference vers un element absent de
                l'export, par exemple un element de bibliotheque ; connecteur incomplet) ;
  a verifier    situation que SysML v2 autorise mais qui merite un controle humain (port non connecte...) ;
  info          constat sans jugement.
Une absence d'information n'est jamais presentee comme une erreur si le langage l'autorise.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass

from extractors.base import NOT_SET, cached_rows
from models.index import ModelIndex, is_relationship
from models.relations import relation_graph

SEVERITIES = ("erreur", "avertissement", "a verifier", "info")
NAMED_TYPES = ("PartUsage", "PartDefinition", "PortUsage", "PortDefinition", "Package", "RequirementUsage",
               "RequirementDefinition", "ActionUsage", "ActionDefinition", "StateUsage", "StateDefinition",
               "ItemDefinition", "InterfaceDefinition", "AttributeDefinition")
MAX_SAMPLES = 3


@dataclass(frozen=True)
class Finding:
    severity: str
    rule: str
    element_id: str
    element_name: str
    element_type: str
    description: str
    suggestion: str

    def to_row(self) -> dict:
        d = asdict(self)
        return {"gravite": d["severity"], "regle": d["rule"], "element": d["element_name"],
                "@type": d["element_type"], "id": d["element_id"], "description": d["description"],
                "suggestion": d["suggestion"]}


def _f(index: ModelIndex, sev: str, rule: str, el_id: str, desc: str, hint: str) -> Finding:
    el = index.by_id.get(el_id)
    return Finding(sev, rule, el_id, (index.name(el) or "(sans nom)") if el else "(absent du modele)",
                   str(el.get("@type", "?")) if el else "?", desc, hint)


def _integrity(index: ModelIndex, raw: list[dict]) -> list[Finding]:
    out: list[Finding] = []
    ids = Counter(e["@id"] for e in raw if isinstance(e, dict) and "@id" in e)
    for i, n in ids.items():
        if n > 1:
            out.append(Finding("erreur", "R01", i, "(identifiant duplique)", "?",
                               f"L'identifiant apparait {n} fois dans les donnees recues ; un seul exemplaire est analyse.",
                               "Verifier l'export / l'endpoint interroge : un identifiant doit etre unique."))
    for e in raw:
        if isinstance(e, dict) and "@id" in e and not e.get("@type"):
            out.append(Finding("erreur", "R02", e["@id"], str(index.name(e) or "(sans nom)"), "?",
                               "Element sans '@type' : il ne peut pas etre interprete.",
                               "Verifier la reponse brute de l'API pour cet identifiant."))
    for el in index.elements:
        seen, cur = {el["@id"]}, index.real_parent(el["@id"])
        while cur:
            if cur["@id"] in seen:
                out.append(_f(index, "erreur", "R03", el["@id"], "Chaine de possession cyclique : l'element est "
                              "son propre ancetre.", "Corriger la possession dans le modele (donnees malformees)."))
                break
            seen.add(cur["@id"])
            cur = index.real_parent(cur["@id"])
    return out


def _unresolved_references(index: ModelIndex) -> list[Finding]:
    """Une constatation par cible absente (et non une par reference) : evite le bruit des bibliotheques."""
    graph = relation_graph(index)
    by_target: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for el in index.elements:
        eid = el.get("@id")
        if not eid:
            continue
        for e in graph.outgoing(eid, technical=True):
            if not e.resolved:
                by_target[e.dst].append((eid, e.label))
    out = []
    for target, refs in sorted(by_target.items()):
        fields = sorted({lbl for _, lbl in refs})
        sample = ", ".join(index.label(s) for s, _ in refs[:MAX_SAMPLES])
        out.append(Finding(
            "avertissement", "R10", target, "(absent du modele)", "?",
            f"Cible referencee par {len(refs)} champ(s) ({', '.join(fields[:4])}) mais absente des elements recus. "
            f"Ex. : {sample}.",
            "Peut etre un element de bibliotheque non inclus dans l'export ; sinon, verifier le modele dans SysON."))
    return out


def _connectors(index: ModelIndex) -> list[Finding]:
    out: list[Finding] = []
    for r in cached_rows(index, "connectors"):
        cid, kind = r["id"], r["@type"]
        flow = bool(r.get("directed"))
        if r["n_ends"] < 2:
            out.append(_f(index, "avertissement", "R21", cid,
                          f"Connecteur avec {r['n_ends']} extremite(s) trouvee(s) (au moins 2 attendues).",
                          "Verifier ses extremites dans SysON ; l'API peut aussi ne pas les exposer sous le champ attendu "
                          "(voir config/schema_overrides.json)."))
        for side in ("end1", "end2"):
            if r["n_ends"] >= 2 and not r.get(f"{side}_resolved"):
                note = r.get(f"{side}_note") or "extremite non resolue"
                if flow:
                    out.append(_f(index, "a verifier", "R31", cid,
                                  f"Flux ({kind}) sans connexion exploitable : extremite {side[-1]} non resolue ({note}).",
                                  "Verifier que le flux relie bien deux Ports/Parts du modele."))
                else:
                    out.append(_f(index, "avertissement", "R20", cid,
                                  f"Extremite {side[-1]} non resolue : {note}.",
                                  "Verifier la reference de cette extremite dans SysON."))
        if r["n_ends"] > 2:
            out.append(_f(index, "info", "R22", cid, f"{r['n_ends']} extremites : seules les 2 premieres sont analysees.",
                          "Analyse partielle de ce connecteur n-aire."))
        out.extend(_port_direction(index, r, flow))
    return out


def _port_direction(index: ModelIndex, r: dict, flow: bool) -> list[Finding]:
    """Flux oriente dont le sens contredit les directions de ports definies (hors delegation parent/enfant)."""
    if not flow or not (r.get("end1_resolved") and r.get("end2_resolved")):
        return []
    p1, p2 = r.get("end1_part_id"), r.get("end2_part_id")
    if p1 and p2 and (index.is_within(p1, p2) or index.is_within(p2, p1)):
        return []                                   # delegation vers/depuis une Part contenante : sens legitime
    d1, d2 = r.get("end1_port_direction"), r.get("end2_port_direction")
    bad = []
    if d1 == "in":
        bad.append(f"depart sur un port 'in' ({r.get('end1_port_name')})")
    if d2 == "out":
        bad.append(f"arrivee sur un port 'out' ({r.get('end2_port_name')})")
    if not bad:
        return []
    return [_f(index, "a verifier", "R60", r["id"],
               "Sens du flux (extremite 1 -> 2) possiblement contraire aux directions de ports : " + " ; ".join(bad) + ".",
               "Verifier le sens du flux ou la direction des ports (conjugaison comprise).")]


def _ports_and_parts(index: ModelIndex) -> list[Finding]:
    out: list[Finding] = []
    used = {(r.get(f"{s}_part_id"), r.get(f"{s}_port_id")) for r in cached_rows(index, "connectors")
            for s in ("end1", "end2")}
    for p in cached_rows(index, "ports"):
        owner = index.by_id.get(p["owner_id"])
        if not owner or owner.get("@type") != "PartUsage" or owner.get("isReference") is True:
            continue                                # un port de definition se connecte dans le contexte d'un usage
        if (p["owner_id"], p["id"]) not in used:
            out.append(_f(index, "a verifier", "R30", p["id"],
                          f"Port '{p['name']}' de la Part '{p['owner_name']}' sans connecteur.",
                          "Normal si le port reste volontairement libre ; sinon, le relier dans le modele."))
    for r in cached_rows(index, "parts"):
        if r["kind"] == "usage" and r["typed_by"] == NOT_SET and r["is_reference"] is not True:
            out.append(_f(index, "a verifier", "R40", r["id"],
                          "Usage de Part sans definition identifiable (aucun typage trouve).",
                          "SysML v2 l'autorise ; verifier si une definition est attendue (ou si le champ de typage "
                          "est different dans votre export, voir schema_overrides.json)."))
    return out


def _names_and_isolation(index: ModelIndex) -> list[Finding]:
    out: list[Finding] = []
    graph = relation_graph(index)
    for el in index.elements:
        eid, etype = el.get("@id"), str(el.get("@type", ""))
        if not eid or is_relationship(etype):
            continue
        if etype in NAMED_TYPES and not index.name(el):
            out.append(_f(index, "a verifier", "R41", eid, f"Element {etype} sans nom.",
                          "Un nom facilite l'exploitation ; l'anonymat reste licite."))
        if (index.real_parent(eid) is None and not index.children(eid)
                and not graph.outgoing(eid) and not graph.incoming(eid)):
            out.append(_f(index, "info", "R50", eid, "Element isole : sans proprietaire, sans contenu ni relation.",
                          "Possiblement un reliquat ; sans consequence si volontaire."))
    return out


def check_model(index: ModelIndex, raw_elements: list[dict] | None = None) -> list[Finding]:
    """Toutes les constatations, triees par gravite puis regle (memorisees sur l'index)."""
    if raw_elements is None and "model_check" in index.memo:
        return index.memo["model_check"]
    findings = (_integrity(index, raw_elements if raw_elements is not None else index.elements)
                + _unresolved_references(index) + _connectors(index) + _ports_and_parts(index)
                + _names_and_isolation(index))
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    result = sorted(findings, key=lambda f: (rank[f.severity], f.rule, f.element_name, f.element_id))
    if raw_elements is None:
        index.memo["model_check"] = result
    return result


def summarize(findings: list[Finding]) -> dict[str, int]:
    c = Counter(f.severity for f in findings)
    return {s: c.get(s, 0) for s in SEVERITIES}


RULES = {
    "R01": "Identifiant duplique", "R02": "Type absent", "R03": "Possession cyclique",
    "R10": "Reference vers un element absent", "R20": "Extremite de connecteur non resolue",
    "R21": "Connecteur incomplet", "R22": "Connecteur n-aire (analyse partielle)",
    "R30": "Port non connecte", "R31": "Flux sans connexion exploitable",
    "R40": "Usage de Part sans definition", "R41": "Element sans nom", "R50": "Element isole",
    "R60": "Sens de flux / direction de ports",
}
