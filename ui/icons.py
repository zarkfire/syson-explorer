"""Icones par type SysML v2 (presentation uniquement)."""
from __future__ import annotations

ICONS = {
    "Package": "📦", "LibraryPackage": "📚",
    "PartDefinition": "🔷", "PartUsage": "🧩",
    "PortDefinition": "🔶", "PortUsage": "🔌", "ConjugatedPortDefinition": "🔶",
    "ConnectionDefinition": "⛓️", "ConnectionUsage": "🔗", "ConnectorAsUsage": "🔗", "BindingConnectorAsUsage": "🔗",
    "FlowConnectionUsage": "➡️", "SuccessionFlowConnectionUsage": "➡️", "ItemFlow": "➡️",
    "InterfaceDefinition": "🔀", "InterfaceUsage": "🔀",
    "ItemDefinition": "📨", "ItemUsage": "📨",
    "AttributeDefinition": "🏷️", "AttributeUsage": "🏷️",
    "RequirementDefinition": "📋", "RequirementUsage": "📋", "SatisfyRequirementUsage": "✅",
    "ActionDefinition": "⚙️", "ActionUsage": "⚙️", "PerformActionUsage": "⚙️",
    "StateDefinition": "🔄", "StateUsage": "🔄", "TransitionUsage": "↪️",
    "AllocationDefinition": "🧭", "AllocationUsage": "🧭",
    "ConstraintDefinition": "📐", "ConstraintUsage": "📐",
    "ReferenceUsage": "🔸", "Feature": "◽",
}


def icon(type_name: str | None) -> str:
    """Icone du type ; repli par suffixe (…Usage / …Definition) puis point neutre."""
    t = type_name or ""
    if t in ICONS:
        return ICONS[t]
    if t.endswith("Definition"):
        return "◻️"
    if t.endswith("Usage"):
        return "▫️"
    return "•"
