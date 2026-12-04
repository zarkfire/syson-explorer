"""Constructeur de petits modeles SysML v2 (format JSON plat suppose) pour les tests des services."""
from __future__ import annotations


def R(i: str) -> dict:
    return {"@id": i}


def model(parts: list[str], links: list[tuple], package: str = "pkg") -> list[dict]:
    """Package > Part `sys` > Parts (chacune avec un port `p`) + connecteurs.

    links : (nom, partA, partB[, "flow"]) ; "flow" = FlowConnectionUsage (oriente A -> B), sinon ConnectionUsage.
    Les extremites utilisent des chaines de features [part, port] comme les exports SysML v2.
    """
    els: list[dict] = [
        {"@id": package, "@type": "Package", "declaredName": "Demo", "ownedMember": [R("sys")]},
        {"@id": "sys", "@type": "PartUsage", "declaredName": "system",
         "ownedMember": [R(p) for p in parts] + [R(f"c_{n[0]}") for n in links]},
    ]
    for p in parts:
        els += [{"@id": p, "@type": "PartUsage", "declaredName": p, "ownedMember": [R(f"{p}.p")]},
                {"@id": f"{p}.p", "@type": "PortUsage", "declaredName": "p", "direction": "inout"}]
    for n, a, b, *kind in links:
        cid = f"c_{n}"
        els.append({"@id": cid, "@type": "FlowConnectionUsage" if kind else "ConnectionUsage",
                    "declaredName": n, "connectorEnd": [R(f"{cid}.1"), R(f"{cid}.2")]})
        for k, part in ((1, a), (2, b)):
            els += [{"@id": f"{cid}.{k}", "@type": "ReferenceUsage", "ownedReferenceSubsetting": R(f"{cid}.{k}r")},
                    {"@id": f"{cid}.{k}r", "@type": "ReferenceSubsetting", "referencedFeature": R(f"{cid}.{k}f")},
                    {"@id": f"{cid}.{k}f", "@type": "Feature", "chainingFeature": [R(part), R(f"{part}.p")]}]
    return els


class FakeClient:
    """Client SysON factice : un seul projet `p1`, elements modifiables entre deux executions."""

    def __init__(self, elements: list[dict]):
        self.elements = elements

    def list_projects(self, use_cache=True):
        return [{"@id": "p1", "name": "Demo"}]

    def list_elements(self, pid, commit_id=None, use_cache=True):
        return self.elements

    def clear_cache(self):
        pass
