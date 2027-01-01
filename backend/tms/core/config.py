import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


def psycopg_url(url: str) -> str:
    """Neon and Render hand out postgres:// or postgresql:// URLs. Name our driver."""
    return re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", url)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: str
    auth_secret: SecretStr = Field(min_length=32)
    access_token_minutes: int = Field(default=60, ge=1, le=24 * 60)
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    pages_hostname: str | None = None
    max_body_bytes: int = Field(default=1024 * 1024, ge=1024)
    max_import_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    """For the text of an imported file. The request around it may have twice that."""
    backend_port: int = 8000

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, value: str) -> str:
        return psycopg_url(value)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def no_wildcards(cls, value: list[str]) -> list[str]:
        for origin in value:
            if "*" in origin or not re.match(r"^https?://[^/]+$", origin):
                raise ValueError("CORS_ORIGINS takes exact origins such as https://tms.example.com")
        return value

    @field_validator("pages_hostname")
    @classmethod
    def own_hostname_only(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower()
        # A bare "pages.dev" would let every Cloudflare Pages site call the API.
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?\.pages\.dev", value):
            raise ValueError("PAGES_HOSTNAME must look like my-project.pages.dev")
        return value

    @property
    def pages_origin_regex(self) -> str | None:
        """Matches the Pages site and its one-label preview subdomains."""
        if self.pages_hostname is None:
            return None
        return rf"https://([a-z0-9-]+\.)?{re.escape(self.pages_hostname)}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
