"""Database-free checks of the schema statements and the read-only repository guard (G-12)."""

from typing import Any

import pytest

from app.graph_loader.loader import build_id_for
from app.graph_loader.projection import NODE_LABELS, REL_TYPES
from app.graph_loader.schema import schema_statements
from app.graph_query.repository import BuildNotCompleteError, GraphRepository, MissingBuildIdError


class FakeRecord:
    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def data(self) -> dict[str, Any]:
        return self._data


class FakeDriver:
    """Records queries; answers the build-state check with a fixed state."""

    def __init__(self, state: str | None) -> None:
        self.state = state
        self.calls: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    def execute_query(self, query: str, params: dict[str, Any] | None = None, **kwargs: Any) -> tuple:
        self.calls.append((query, params or {}, kwargs))
        if "GraphBuild" in query:
            return ([FakeRecord({"state": self.state})] if self.state else []), None, None
        return [FakeRecord({"ok": 1})], None, None


def test_schema_has_one_constraint_per_label_and_type() -> None:
    statements = schema_statements()
    assert all("IF NOT EXISTS" in s for s in statements)
    node_c = [s for s in statements if "(n.build_id, n.key) IS UNIQUE" in s]
    rel_c = [s for s in statements if "(r.build_id, r.link_uid) IS UNIQUE" in s]
    assert len(node_c) == len(NODE_LABELS)
    assert len(rel_c) == len(REL_TYPES)
    assert len(statements) == len(set(statements))


def test_build_id_is_manifest_plus_loader_version() -> None:
    assert build_id_for("MAN-ce8cb2aedaa7c8fa", "0.1.0") == "MAN-ce8cb2aedaa7c8fa/0.1.0"


@pytest.mark.parametrize("bad", ["", "   "])
def test_repository_requires_a_build_id(bad: str) -> None:
    with pytest.raises(MissingBuildIdError):
        GraphRepository(FakeDriver("COMPLETE"), bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("state", [None, "LOADING", "FAILED"])
def test_repository_refuses_incomplete_builds(state: str | None) -> None:
    with pytest.raises(BuildNotCompleteError):
        GraphRepository(FakeDriver(state), "MAN-x/0.1.0")  # type: ignore[arg-type]


def test_repository_refuses_unscoped_queries_and_injects_build_id() -> None:
    driver = FakeDriver("COMPLETE")
    repo = GraphRepository(driver, "MAN-x/0.1.0")  # type: ignore[arg-type]
    with pytest.raises(MissingBuildIdError):
        repo.run("MATCH (n:LabelElement) RETURN n")
    with pytest.raises(ValueError, match="injected"):
        repo.run("MATCH (n {build_id: $build_id}) RETURN n", build_id="other")
    repo.run("MATCH (n:LabelElement {build_id: $build_id}) RETURN n.key AS k")
    query, params, kwargs = driver.calls[-1]
    assert params == {"build_id": "MAN-x/0.1.0"}
    assert str(kwargs["routing_"]).endswith("READ")
