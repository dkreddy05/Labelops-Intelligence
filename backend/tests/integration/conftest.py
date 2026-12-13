"""Neo4j fixtures for the integration tests (run with ``uv run pytest -m neo4j``).

- If Neo4j is unreachable the tests FAIL, they are never silently skipped.
- Each test session uses its own loader version (``0.1.0+test.<uuid>``), so
  its builds cannot collide with a developer's builds, and it deletes every
  build it created at the end.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from neo4j import Driver

from app.config import Settings
from app.graph_loader.loader import delete_build, list_builds
from app.graph_loader.schema import apply_schema


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings.from_env()


@pytest.fixture(scope="session")
def driver(settings: Settings) -> Iterator[Driver]:
    drv = settings.driver()
    try:
        drv.verify_connectivity()
    except Exception as exc:  # noqa: BLE001
        drv.close()
        pytest.fail(f"Neo4j is not reachable at {settings.neo4j_uri}: {exc}. "
                    "Start it with `docker compose up -d neo4j` (see .env.example).", pytrace=False)
    apply_schema(drv, settings.neo4j_database)
    yield drv
    drv.close()


@pytest.fixture(scope="session")
def database(settings: Settings) -> str:
    return settings.neo4j_database


@pytest.fixture(scope="session")
def loader_version(driver: Driver, database: str) -> Iterator[str]:
    version = f"0.1.0+test.{uuid.uuid4().hex[:12]}"
    yield version
    for build in list_builds(driver, database):
        if build["build_id"].endswith(f"/{version}"):
            delete_build(driver, database, build["build_id"])
