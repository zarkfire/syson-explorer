"""Configuration centralisee, lue depuis l'environnement / .env."""
from __future__ import annotations

import os
from typing import Literal, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from config.paths import resolve_dirs

load_dotenv()                                              # ./.env (developpement, Docker)
try:
    load_dotenv(resolve_dirs().config / ".env", override=False)   # <configuration utilisateur>/.env
except OSError:
    pass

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
    cache_ttl: float = Field(default=300.0, ge=0)
    retries: int = Field(default=3, ge=0, le=10)             # nouvelles tentatives (GET uniquement)
    backoff: float = Field(default=0.5, ge=0)                # delai initial, double a chaque tentative
    bulk_timeout: float = Field(default=120.0, gt=0)         # timeout des gros chargements (/elements)

    @property
    def api_root(self) -> str:
        return self.base_url.rstrip("/") + API_PREFIX

    @classmethod
    def from_env(cls) -> "Settings":
        def get(name: str) -> Optional[str]:
            v = os.getenv(name)
            return v if v not in (None, "") else None

        data: dict = {}
        for key, env in (("base_url", "SYSON_BASE_URL"), ("auth_mode", "SYSON_AUTH_MODE"),
                         ("token", "SYSON_TOKEN"), ("username", "SYSON_USERNAME"),
                         ("password", "SYSON_PASSWORD")):
            value = get(env)
            if value is not None:
                data[key] = value
        for key, env, cast in (("timeout", "SYSON_TIMEOUT", float), ("page_size", "SYSON_PAGE_SIZE", int),
                               ("cache_ttl", "SYSON_CACHE_TTL", float), ("retries", "SYSON_RETRIES", int),
                               ("backoff", "SYSON_BACKOFF", float), ("bulk_timeout", "SYSON_BULK_TIMEOUT", float)):
            value = get(env)
            if value is not None:
                data[key] = cast(value)
        verify = get("SYSON_VERIFY_SSL")
        if verify is not None:
            data["verify_ssl"] = verify.lower() != "false"
        return cls(**data)
