"""Configuration centralisee, lue depuis l'environnement / .env."""
from __future__ import annotations

import os
from typing import Literal, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

API_PREFIX = "/api/rest"


class Settings(BaseModel):
    base_url: str = "http://localhost:8080"
    auth_mode: Literal["none", "bearer", "basic"] = "none"
    token: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    timeout: float = Field(default=15.0, gt=0)
    verify_ssl: bool = True
    page_size: Optional[int] = None  # None = ne pas envoyer de parametre de pagination
    cache_ttl: float = 300.0

    @property
    def api_root(self) -> str:
        return self.base_url.rstrip("/") + API_PREFIX

    @classmethod
    def from_env(cls) -> "Settings":
        def get(name: str) -> Optional[str]:
            v = os.getenv(name)
            return v if v not in (None, "") else None

        data: dict = {}
        if get("SYSON_BASE_URL"):
            data["base_url"] = get("SYSON_BASE_URL")
        if get("SYSON_AUTH_MODE"):
            data["auth_mode"] = get("SYSON_AUTH_MODE")
        for key, env in (("token", "SYSON_TOKEN"), ("username", "SYSON_USERNAME"),
                         ("password", "SYSON_PASSWORD")):
            data[key] = get(env)
        if get("SYSON_TIMEOUT"):
            data["timeout"] = float(get("SYSON_TIMEOUT"))
        if get("SYSON_VERIFY_SSL"):
            data["verify_ssl"] = get("SYSON_VERIFY_SSL").lower() != "false"
        if get("SYSON_PAGE_SIZE"):
            data["page_size"] = int(get("SYSON_PAGE_SIZE"))
        return cls(**data)
