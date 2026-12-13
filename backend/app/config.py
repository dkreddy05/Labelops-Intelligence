"""Settings from environment variables only (CLAUDE.md: no secrets in code).

A local ``.env`` file at the repository root is read if present, but real
environment variables always win. ``.env`` is git-ignored; see ``.env.example``.
"""

from __future__ import annotations

import os
import ssl
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = REPO_ROOT / "data" / "synthetic"


def _read_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        values[name.strip()] = value.strip().strip('"').strip("'")
    return values


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Settings:
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str
    neo4j_database: str
    data_root: Path
    allow_reset: bool
    database_url: str | None = None

    @property
    def uri_is_local(self) -> bool:
        return urlparse(self.neo4j_uri).hostname in {"localhost", "127.0.0.1", "::1"}

    def require_database_url(self) -> str:
        if not self.database_url:
            raise ConfigError("missing DATABASE_URL (or POSTGRES_* environment variables; see .env.example)")
        return self.database_url

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        merged = {**_read_dotenv(REPO_ROOT / ".env"), **(env if env is not None else os.environ)}
        missing = [n for n in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD") if not merged.get(n)]
        if missing:
            raise ConfigError(f"missing environment variables: {', '.join(missing)} (see .env.example)")
        database_url = merged.get("DATABASE_URL") or None
        if database_url is None and merged.get("POSTGRES_PASSWORD"):
            pg_user = merged.get("POSTGRES_USER") or "labelops"
            pg_pass = merged["POSTGRES_PASSWORD"]
            pg_host = merged.get("POSTGRES_HOST") or "localhost"
            pg_port = merged.get("POSTGRES_PORT") or "5432"
            pg_db = merged.get("POSTGRES_DB") or "labelops"
            database_url = f"postgresql+psycopg://{pg_user}:{pg_pass}@{pg_host}:{pg_port}/{pg_db}"
        return cls(
            neo4j_uri=merged["NEO4J_URI"],
            neo4j_user=merged["NEO4J_USER"],
            neo4j_password=merged["NEO4J_PASSWORD"],
            neo4j_database=merged.get("NEO4J_DATABASE") or "neo4j",
            data_root=Path(merged.get("LABELOPS_DATA_ROOT") or DEFAULT_DATA_ROOT),
            allow_reset=merged.get("LABELOPS_ALLOW_RESET") == "1",
            database_url=database_url,
        )

    def driver(self):  # type: ignore[no-untyped-def]
        from neo4j import GraphDatabase

        if (
            self.neo4j_uri.startswith(("neo4j+s://", "bolt+s://"))
            and not os.environ.get("SSL_CERT_FILE")
            and not os.environ.get("SSL_CERT_DIR")
        ):
            verify_paths = ssl.get_default_verify_paths()
            if verify_paths.cafile is None and verify_paths.capath is None:
                try:
                    import certifi

                    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
                except ImportError:
                    pass

        return GraphDatabase.driver(self.neo4j_uri, auth=(self.neo4j_user, self.neo4j_password))
