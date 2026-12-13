"""Read-only, build-scoped access to the graph (design §11 G-12, ADR-0004 §1, §13).

Beginner note: several builds (graph versions) can live in one database. A
query that forgets to filter on ``build_id`` would mix them. This repository
refuses such queries, injects the build ID itself, and runs everything in a
read-access session, so no query issued through it can write.
"""

from __future__ import annotations

from typing import Any

from neo4j import Driver, RoutingControl


class MissingBuildIdError(ValueError):
    """A query or repository was used without a build ID."""


class BuildNotCompleteError(RuntimeError):
    """The requested build does not exist or is not COMPLETE."""


class GraphRepository:
    def __init__(self, driver: Driver, build_id: str, *, database: str = "neo4j", verify: bool = True) -> None:
        if not build_id or not build_id.strip():
            raise MissingBuildIdError("a build_id is required for every graph query")
        self._driver = driver
        self.build_id = build_id
        self.database = database
        if verify:
            state = self.run("MATCH (b:GraphBuild {build_id: $build_id}) RETURN b.state AS state")
            if not state or state[0]["state"] != "COMPLETE":
                found = state[0]["state"] if state else "missing"
                raise BuildNotCompleteError(f"build {build_id} is {found}; queries run only on COMPLETE builds")

    def run(self, query: str, **params: Any) -> list[dict[str, Any]]:
        if "$build_id" not in query:
            raise MissingBuildIdError("query does not filter on $build_id")
        if "build_id" in params:
            raise ValueError("build_id is injected by the repository; do not pass it")
        records, _, _ = self._driver.execute_query(
            query, {**params, "build_id": self.build_id},
            database_=self.database, routing_=RoutingControl.READ,
        )
        return [record.data() for record in records]
