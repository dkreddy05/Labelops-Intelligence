"""Load a frozen manifest into Neo4j as one build.

    uv run python scripts/load_graph.py data/synthetic/manifests/MAN-….json

Re-running is safe: a COMPLETE build is verified and left unchanged.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from _common import BANNER

from app.config import Settings
from app.graph_loader.loader import load_build
from app.graph_loader.schema import apply_schema
from app.source_docs.manifest import read_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()

    settings = Settings.from_env()
    manifest = read_manifest(args.manifest)
    with settings.driver() as driver:
        driver.verify_connectivity()
        apply_schema(driver, settings.neo4j_database)
        result = load_build(driver, manifest, settings.data_root, database=settings.neo4j_database)
    print(BANNER)
    print(f"{result.outcome}: build {result.build_id}")
    print(f"  nodes {result.node_count}, relationships {result.rel_count}, checksum {result.checksum}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
