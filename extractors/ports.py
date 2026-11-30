from __future__ import annotations

from config import schema
from extractors.base import NOT_SET, register
from models.index import ModelIndex

PORT_TYPES = {"PortUsage", "PortDefinition"}
HOLDER_TYPES = {"PartUsage", "PartDefinition"}


def _conjugated(index: ModelIndex, port: dict, typed) -> object:
    flag = schema.first(port, "conjugated_keys")
    if flag is not None:
        return flag
    for _, t in typed:
        if t and (t.get("@type") == "ConjugatedPortDefinition" or str(index.name(t) or "").startswith("~")):
            return True
    return NOT_SET


@register
class PortExtractor:
    key = "ports"

    def ports_of(self, index: ModelIndex, owner_id: str, origin: str = "own") -> list[dict]:
        rows = []
        for c in index.children(owner_id):
            if c.get("@type") != "PortUsage":
                continue
            typed = index.typed_by(c)
            rows.append({
                "id": c["@id"], "name": index.name(c) or NOT_SET, "@type": c["@type"],
                "owner_id": owner_id, "origin": origin,
                "port_type": "; ".join(index.name(t) or f"{i} (non resolu)" for i, t in typed) or NOT_SET,
                "direction": schema.first(c, "direction_keys", NOT_SET),
                "conjugated": _conjugated(index, c, typed),
            })
        return rows

    def extract(self, index: ModelIndex) -> list[dict]:
        rows = []
        for el in index.elements:
            if el.get("@type") not in HOLDER_TYPES:
                continue
            owner_name = index.name(el) or NOT_SET
            own = self.ports_of(index, el["@id"])
            rows += [{**r, "owner_name": owner_name} for r in own]
            # Ports herites de la definition (usage type par une definition)
            if el["@type"] == "PartUsage":
                for tid, t in index.typed_by(el):
                    if t and t.get("@type") == "PartDefinition":
                        rows += [{**r, "owner_id": el["@id"], "owner_name": owner_name,
                                  "origin": f"definition:{index.name(t)}"}
                                 for r in self.ports_of(index, tid)]
        return rows
