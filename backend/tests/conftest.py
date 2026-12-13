"""Test-session reporting.

Neo4j and PostgreSQL integration tests are deselected by default (pyproject ``addopts``).
This hook prints how many were NOT run, so a plain ``pytest`` run can never be
mistaken for a full run.
"""

from __future__ import annotations

from typing import Any

_deselected_neo4j: list[Any] = []
_deselected_postgres: list[Any] = []


def pytest_deselected(items: list[Any]) -> None:
    _deselected_neo4j.extend(i for i in items if i.get_closest_marker("neo4j"))
    _deselected_postgres.extend(i for i in items if i.get_closest_marker("postgres"))


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if _deselected_neo4j:
        terminalreporter.write_sep(
            "!", f"{len(_deselected_neo4j)} Neo4j integration tests NOT RUN (run: uv run pytest -m neo4j)",
            yellow=True,
        )
    if _deselected_postgres:
        terminalreporter.write_sep(
            "!", f"{len(_deselected_postgres)} PostgreSQL integration tests NOT RUN (run: uv run pytest -m postgres)",
            yellow=True,
        )
