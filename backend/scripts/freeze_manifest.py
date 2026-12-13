"""Freeze a document-set manifest (ADR-0001, file storage per ADR-0005).

    uv run python scripts/freeze_manifest.py                      # baseline → data/synthetic/manifests/
    uv run python scripts/freeze_manifest.py --fixture DEF-01 --out /tmp/manifests

Refuses to freeze a set with ERROR findings. Never overwrites a manifest file.
Fixture manifests must go to an explicit --out directory, never next to the
baseline manifests.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from _common import BANNER, MANIFESTS, SOURCE_DOCS, fixture_dir

from app.config import DEFAULT_DATA_ROOT
from app.source_docs.manifest import ManifestFreezeError, freeze, write_manifest
from app.source_docs.reader import collect_document_paths, read_document_set


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", help="defect fixture ID")
    parser.add_argument("--out", type=Path, help="output directory (required with --fixture)")
    parser.add_argument("--frozen-by", default="SYSTEM:freeze_manifest.py")
    args = parser.parse_args()
    if args.fixture and args.out is None:
        parser.error("--out is required with --fixture (fixture manifests never go into data/synthetic/manifests)")

    docs, findings = read_document_set(collect_document_paths(SOURCE_DOCS, fixture_dir(args.fixture)))
    if docs is None:
        for f in findings:
            print(f"  {f.severity} {f.rule} {f.subject} {f.message}")
        print("cannot freeze: documents do not parse")
        return 1
    try:
        manifest, report = freeze(docs, DEFAULT_DATA_ROOT, args.frozen_by)
    except ManifestFreezeError as exc:
        print(exc)
        return 1
    path = write_manifest(manifest, args.out or MANIFESTS)
    print(BANNER)
    print(f"manifest {manifest.manifest_id} → {path}")
    print(f"validation: {report.to_dict()['summary']}; gaps: {', '.join(report.gap_ids) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
