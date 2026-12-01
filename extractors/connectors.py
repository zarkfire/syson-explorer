"""Connecteurs et extremites.

Chaine de resolution d'une extremite (a valider sur du JSON SysON reel) :
  end --ReferenceSubsetting.referencedFeature--> feature
  feature [--chainingFeature--> (part, port)]   ou   feature = PortUsage / PartUsage
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from config import schema
from extractors.base import NOT_SET, register
from models.index import ModelIndex



SENS_FLOW = "end1 -> end2 (flux : ordre des extremites)"
SENS_UNDEFINED = "non defini"


@dataclass
class Endpoint:
    part_id: str | None = None
    part_name: str | None = None
    port_id: str | None = None
    port_name: str | None = None
    port_direction: str | None = None   # tel que defini dans le modele ("non renseigne" sinon)
    resolved: bool = False
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _end_refs(index: ModelIndex, conn: dict) -> list[str]:
    for key in schema.get("connector_end_keys"):
        ids = index.ref_ids(conn.get(key))
        if ids:
            return ids
    return [i for k in schema.get("connector_source_target_keys") for i in index.ref_ids(conn.get(k))]


def _referenced_feature(index: ModelIndex, end: dict) -> tuple[str | None, str]:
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
                    return t[0], ""
    for k in schema.get("referenced_feature_keys"):
        direct = index.ref_ids(end.get(k))
        if direct:
            return direct[0], ""
    return None, "aucune reference (ReferenceSubsetting) trouvee sur l'extremite"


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
    ref_id, note = _referenced_feature(index, end)
    feat = index.by_id.get(ref_id) if ref_id else (end if end.get("@type") in
                                                    ("PortUsage", "PartUsage") else None)
    if feat is None:
        return Endpoint(note=note or f"feature {ref_id} introuvable")
    chain = _chain(index, feat)
    if len(chain) >= 2:
        port, part = index.by_id.get(chain[-1]), index.by_id.get(chain[-2])
    else:
        port, part = feat, None
    if port is None:
        return Endpoint(note="chaine de features non resolue")
    if port.get("@type") == "PortUsage":
        if part is None:
            part = index.real_parent(port["@id"])
            if part and part.get("@type") not in ("PartUsage", "PartDefinition"):
                part = None
        ep = Endpoint(port_id=port["@id"], port_name=index.name(port),
                      port_direction=schema.first(port, "direction_keys", NOT_SET),
                      resolved=part is not None)
        if part:
            ep.part_id, ep.part_name = part["@id"], index.name(part)
        else:
            ep.note = "part proprietaire du port non determinee"
        return ep
    if port.get("@type") == "PartUsage":
        return Endpoint(part_id=port["@id"], part_name=index.name(port), resolved=True,
                        note="connexion directe sur la part (pas de port)")
    return Endpoint(note=f"type d'extremite non gere : {port.get('@type')}")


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
            row = {"id": conn["@id"], "name": index.name(conn) or NOT_SET, "@type": conn["@type"],
                   "directed": conn["@type"] in ftypes, "n_ends": len(ends),
                   "sens": SENS_FLOW if conn["@type"] in ftypes else SENS_UNDEFINED,
                   "item": _item(index, conn)}
            # end1/end2 = ordre des extremites dans le modele ; ce n'est un SENS que pour les flux.
            for label, ep in zip(("end1", "end2"), eps[:2], strict=False):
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
