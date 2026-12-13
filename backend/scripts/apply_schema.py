"""Create the Neo4j constraints and indexes (repeatable: IF NOT EXISTS).

    uv run python scripts/apply_schema.py
"""

from __future__ import annotations

import argparse

from _common import BANNER

from app.config import Settings
from app.graph_loader.schema import apply_schema, list_constraints, list_indexes


def main() -> int:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    settings = Settings.from_env()
    with settings.driver() as driver:
        driver.verify_connectivity()
        apply_schema(driver, settings.neo4j_database)
        constraints = list_constraints(driver, settings.neo4j_database)
        indexes = list_indexes(driver, settings.neo4j_database)
    print(BANNER)
    print(f"{len(constraints)} constraints, {len(indexes)} indexes")
    for c in constraints:
        print(f"  {c['name']}: {c['type']} {c['labelsOrTypes']} {c['properties']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
