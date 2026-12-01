"""Connecteurs et extremites.

Chaine de resolution d'une extremite (a valider sur du JSON SysON reel) :
  end --ReferenceSubsetting.referencedFeature--> feature
  feature [--chainingFeature--> (part, port)]   ou   feature = PortUsage / PartUsage
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from config import schema
from extractors.base import NOT_SET, register
from models.index import ModelIndex



@dataclass
class Endpoint:
    part_id: str | None = None
    part_name: str | None = None
    port_id: str | None = None
    port_name: str | None = None
    resolved: bool = False
    note: str = ""
    provenance: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _end_refs(index: ModelIndex, conn: dict) -> list[str]:
    for key in schema.get("connector_end_keys"):
        ids = index.ref_ids(conn.get(key))
        if ids:
            return ids
    return [i for k in schema.get("connector_source_target_keys") for i in index.ref_ids(conn.get(k))]


def _referenced_feature(index: ModelIndex, end: dict) -> tuple[str | None, str, list[dict]]:
    cand: list[str] = []
    for key in schema.get("reference_subsetting_keys"):
        cand += index.ref_ids(end.get(key))
    for rid in index.ref_ids(end.get("ownedRelationship")):
        r = index.by_id.get(rid)
        if r and r.get("@type") == "ReferenceSubsetting":
            cand.append(rid)
    for rid in cand:
        r = index.by_id.get(rid)
        if r:
            for k in schema.get("referenced_feature_keys"):
                t = index.ref_ids(r.get(k))
                if t:
                    return t[0], "", [{"relationship_id": rid, "relationship_type": r.get("@type"),
                                       "field": k, "target_id": t[0]}]
    for k in schema.get("referenced_feature_keys"):
        direct = index.ref_ids(end.get(k))
        if direct:
            return direct[0], "", [{"relationship_id": end.get("@id"), "relationship_type": end.get("@type"),
                                     "field": k, "target_id": direct[0]}]
    return None, "aucune reference (ReferenceSubsetting) trouvee sur l'extremite", []


def _chain(index: ModelIndex, feat: dict) -> list[str]:
    ck = schema.get("chaining_keys")
    ids = [i for k in ck for i in index.ref_ids(feat.get(k))]
    for key in schema.get("chaining_container_keys"):
        for rid in index.ref_ids(feat.get(key)):
            r = index.by_id.get(rid)
            if r and r.get("@type") == "FeatureChaining":
                ids += [i for k in ck for i in index.ref_ids(r.get(k))]
    return ids


def resolve_endpoint(index: ModelIndex, end_id: str) -> Endpoint:
    end = index.by_id.get(end_id)
    if end is None:
        return Endpoint(note=f"extremite {end_id} introuvable dans le modele")
    ref_id, note, provenance = _referenced_feature(index, end)
    if not provenance and end.get("@type") in ("PortUsage", "PartUsage"):
        provenance = [{"relationship_id": end_id, "relationship_type": end.get("@type"),
                       "field": "endpoint_self", "target_id": end_id}]
    feat = index.by_id.get(ref_id) if ref_id else (end if end.get("@type") in
                                                    ("PortUsage", "PartUsage") else None)
    if feat is None:
        return Endpoint(note=note or f"feature {ref_id} introuvable", provenance=provenance)
    chain = _chain(index, feat)
    if len(chain) >= 2:
        port, part = index.by_id.get(chain[-1]), index.by_id.get(chain[-2])
        provenance.append({"relationship_id": feat.get("@id"), "relationship_type": feat.get("@type"),
                           "field": "chainingFeature", "target_ids": chain})
    else:
        port, part = feat, None
    if port is None:
        return Endpoint(note="chaine de features non resolue", provenance=provenance)
    if port.get("@type") == "PortUsage":
        if part is None:
            part = index.real_parent(port["@id"])
            if part and part.get("@type") not in ("PartUsage", "PartDefinition"):
                part = None
        ep = Endpoint(port_id=port["@id"], port_name=index.name(port), resolved=part is not None,
                      provenance=provenance)
        if part:
            ep.part_id, ep.part_name = part["@id"], index.name(part)
        else:
            ep.note = "part proprietaire du port non determinee"
        return ep
    if port.get("@type") == "PartUsage":
        return Endpoint(part_id=port["@id"], part_name=index.name(port), resolved=True,
                        note="connexion directe sur la part (pas de port)", provenance=provenance)
    return Endpoint(note=f"type d'extremite non gere : {port.get('@type')}", provenance=provenance)


def _ends(index: ModelIndex, end_ids: list[str]) -> list[dict]:
    """Keep every connector end; source/target are meaningful only for binary links."""
    result = []
    for ordinal, end_id in enumerate(end_ids, 1):
        endpoint = resolve_endpoint(index, end_id).to_dict()
        result.append({"ordinal": ordinal, "end_id": end_id, **endpoint})
    return result


@register
class ConnectorExtractor:
    key = "connectors"

    def extract(self, index: ModelIndex) -> list[dict]:
        rows = []
        ctypes, ftypes = set(schema.get("connector_types")), set(schema.get("flow_types"))
        for conn in index.elements:
            if conn.get("@type") not in ctypes:
                continue
            ends = _end_refs(index, conn)
            eps = [resolve_endpoint(index, e) for e in ends]
            is_flow = conn["@type"] in ftypes
            row = {"id": conn["@id"], "name": index.name(conn) or NOT_SET, "@type": conn["@type"],
                   "semantic_kind": "flow" if is_flow else "connection",
                   "is_flow": is_flow, "directed": is_flow, "n_ends": len(ends),
                   "ends": _ends(index, ends), "item": _item(index, conn)}
            # A >2 end connector is not a binary source/target exchange.
            for label, ep in zip(("source", "target"), eps[:2] if len(eps) == 2 else []):
                for k, v in ep.to_dict().items():
                    row[f"{label}_{k}"] = v
            if len(eps) < 2:
                row["note"] = f"{len(eps)} extremite(s) seulement"
            elif len(eps) > 2:
                row["note"] = f"{len(eps)} extremites : seules les 2 premieres sont affichees"
            rows.append(row)
        return rows


def _item(index: ModelIndex, conn: dict) -> str:
    for key in schema.get("item_keys"):
        ids = index.resolve_all(conn.get(key))
        if ids:
            return "; ".join(index.name(t) or f"{i} (non resolu)" for i, t in ids)
    return NOT_SET
