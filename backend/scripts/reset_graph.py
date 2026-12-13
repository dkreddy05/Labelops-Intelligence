"""Reset the synthetic development graph.

    uv run python scripts/reset_graph.py --list
    uv run python scripts/reset_graph.py --build "MAN-…/0.1.0"     # delete one build
    LABELOPS_ALLOW_RESET=1 uv run python scripts/reset_graph.py --all [--drop-schema]

``--all`` wipes every node in the database. It is refused unless
LABELOPS_ALLOW_RESET=1 and NEO4J_URI points at localhost, so it cannot be run
against a shared or remote database by accident.
"""

from __future__ import annotations

import argparse

from _common import BANNER

from app.config import Settings
from app.graph_loader.loader import delete_build, list_builds


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list", action="store_true", help="list builds")
    group.add_argument("--build", help="delete one build partition")
    group.add_argument("--all", action="store_true", help="delete everything (guarded)")
    parser.add_argument("--drop-schema", action="store_true", help="with --all: also drop constraints and indexes")
    args = parser.parse_args()

    settings = Settings.from_env()
    db = settings.neo4j_database
    print(BANNER)
    with settings.driver() as driver:
        driver.verify_connectivity()
        if args.list:
            for b in list_builds(driver, db):
                print(f"  {b['build_id']}  {b['state']}  nodes={b.get('node_count')} rels={b.get('rel_count')}")
            return 0
        if args.build:
            print(f"deleted {delete_build(driver, db, args.build)} nodes of build {args.build}")
            return 0
        if not (settings.allow_reset and settings.uri_is_local):
            print("refused: --all needs LABELOPS_ALLOW_RESET=1 and a localhost NEO4J_URI")
            return 2
        _, summary, _ = driver.execute_query("MATCH (n) DETACH DELETE n", database_=db)
        print(f"deleted {summary.counters.nodes_deleted} nodes")
        if args.drop_schema:
            for kind in ("CONSTRAINTS", "INDEXES"):
                records, _, _ = driver.execute_query(f"SHOW {kind} YIELD name, type RETURN name, type", database_=db)
                for r in records:
                    if r["type"] == "LOOKUP":
                        continue  # built-in token lookup indexes
                    statement = "DROP CONSTRAINT" if kind == "CONSTRAINTS" else "DROP INDEX"
                    driver.execute_query(f"{statement} `{r['name']}` IF EXISTS", database_=db)
            print("dropped constraints and indexes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
