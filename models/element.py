"""Representations minimales. Les champs inconnus sont conserves (extra=allow)."""
from __future__ import annotations

from collections import Counter
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class Project(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)
    id: str = Field(alias="@id")
    name: Optional[str] = None
    description: Optional[str] = None


class Element(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)
    id: str = Field(alias="@id")
    type: str = Field(alias="@type")
    name: Optional[str] = None
    declared_name: Optional[str] = Field(default=None, alias="declaredName")

    @property
    def label(self) -> str:
        # Le cookbook utilise tantot `name`, tantot `declaredName`.
        return self.name or self.declared_name or "(sans nom)"

    @property
    def raw(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True)


def type_counts(elements: list[dict]) -> Counter:
    return Counter(e.get("@type", "?") for e in elements)
