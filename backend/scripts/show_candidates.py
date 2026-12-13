"""Print the candidate dependencies of an ECO from a loaded build (JSON).

    uv run python scripts/show_candidates.py data/synthetic/manifests/MAN-….json --eco ECO-1042

Output is candidate dependencies, not an impact classification or a decision.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import _common  # noqa: F401  (must come first: puts backend/ on sys.path)

from app.config import Settings
from app.graph_loader.loader import build_id_for
from app.graph_query.candidates import find_candidates
from app.graph_query.repository import GraphRepository
from app.source_docs.manifest import load_document_set, read_manifest
from app.source_docs.validation.rules import validate_document_set


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--eco", default="ECO-1042")
    args = parser.parse_args()

    settings = Settings.from_env()
    manifest = read_manifest(args.manifest)
    report = validate_document_set(load_document_set(manifest, settings.data_root))
    gaps = [(f.gap_id, f.subject_keys) for f in report.gaps if f.gap_id]
    with settings.driver() as driver:
        repo = GraphRepository(driver, build_id_for(manifest.manifest_id), database=settings.neo4j_database)
        result = find_candidates(repo, args.eco, gaps)
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
