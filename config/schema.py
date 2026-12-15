"""Schema des champs JSON SysML v2 utilises par les extracteurs (configurable).

Les valeurs par defaut viennent du metamodele SysML v2 ; elles n'ont pas encore ete validees
sur un export reel de SysON. Pour les adapter SANS toucher au code, creer
`config/schema_overrides.json` (ou pointer SYSON_SCHEMA_FILE vers un fichier) :

    {
      "connector_end_keys": ["connectorEnd", "ends"],      # remplace la liste
      "+connector_types": ["MyCustomConnector"]            # '+' = ajoute a la liste par defaut
    }
L'onglet Diagnostic indique quels champs/types sont reellement presents dans ton modele.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    # hierarchie
    "child_keys": ["ownedMember", "ownedFeature", "ownedElement", "ownedRelatedElement", "ownedEnd"],
    "relationship_keys": ["ownedRelationship"],
    "owner_keys": ["owner", "owningRelatedElement", "owningNamespace", "owningType",
                   "owningMembership", "owningFeatureMembership"],
    "relationship_suffixes": ["Membership", "Typing", "Subsetting", "Specialization", "Conjugation",
                              "Redefinition", "Relationship", "Chaining", "Import"],
    "name_keys": ["declaredName", "name", "shortName"],
    # typage
    "typing_container_keys": ["ownedTyping", "featureTyping", "ownedRelationship"],
    "typing_target_keys": ["type"],
    # connecteurs
    "connector_types": ["ConnectionUsage", "ConnectorAsUsage", "Connector", "InterfaceUsage",
                        "BindingConnectorAsUsage", "FlowConnectionUsage",
                        "SuccessionFlowConnectionUsage", "ItemFlow", "FlowUsage",
                        "SuccessionAsUsage", "Dependency"],
    "flow_types": ["FlowConnectionUsage", "SuccessionFlowConnectionUsage", "ItemFlow",
                   "FlowUsage", "SuccessionAsUsage", "Dependency"],
    "connector_end_keys": ["connectorEnd", "relatedFeature"],
    "connector_source_target_keys": ["sourceFeature", "targetFeature"],
    "connector_endpoint_groups": [["connectorEnd"], ["relatedFeature"],
                                   ["sourceFeature", "targetFeature"], ["source", "target"],
                                   ["client", "supplier"]],
    "reference_subsetting_keys": ["ownedReferenceSubsetting", "referenceSubsetting"],
    "referenced_feature_keys": ["referencedFeature", "subsettedFeature"],
    "endpoint_feature_keys": ["featureTarget", "endFeature", "sourceFeature", "targetFeature",
                               "sourceOutputFeature", "targetInputFeature", "directedFeature",
                               "feature", "input", "output"],
    "chaining_keys": ["chainingFeature"],
    "chaining_container_keys": ["ownedFeatureChaining", "ownedRelationship"],
    "item_keys": ["payloadType", "itemType", "payload", "flowItemType"],
    # ports / parts
    "direction_keys": ["direction"],
    "conjugated_keys": ["isConjugated"],
    "reference_flag_keys": ["isReference"],
    "part_types": {"PartUsage": "usage", "PartDefinition": "definition"},
    # jeux de donnees generiques (cle -> types @type)
    "generic_datasets": {
        "interfaces": ["InterfaceDefinition", "InterfaceUsage"],
        "item_definitions": ["ItemDefinition"],
        "requirements": ["RequirementDefinition", "RequirementUsage"],
        "actions": ["ActionDefinition", "ActionUsage"],
        "states": ["StateDefinition", "StateUsage"],
        "allocations": ["AllocationDefinition", "AllocationUsage"],
        "associations": ["AssociationStructure", "Association", "ConnectionDefinition"],
    },
}

_cache: dict[str, Any] | None = None


def load(path: str | os.PathLike | None = None) -> dict[str, Any]:
    cfg = json.loads(json.dumps(DEFAULTS))  # copie profonde
    p = path or os.getenv("SYSON_SCHEMA_FILE") or Path(__file__).with_name("schema_overrides.json")
    p = Path(p)
    if p.is_file():
        for key, value in json.loads(p.read_text(encoding="utf-8")).items():
            if key.startswith("+") and isinstance(cfg.get(key[1:]), list):
                cfg[key[1:]] = cfg[key[1:]] + [v for v in value if v not in cfg[key[1:]]]
            elif key.startswith("+") and isinstance(cfg.get(key[1:]), dict):
                cfg[key[1:]].update(value)
            else:
                cfg[key] = value
    return cfg


def get(name: str) -> Any:
    global _cache
    if _cache is None:
        _cache = load()
    return _cache[name]


def reload(path: str | os.PathLike | None = None) -> None:
    global _cache
    _cache = load(path)


def first(element: dict | None, key_names: str, default: Any = None) -> Any:
    """Valeur du premier champ present parmi la liste de cles `key_names` du schema."""
    if not element:
        return default
    for k in get(key_names):
        if k in element:
            return element[k]
    return default
