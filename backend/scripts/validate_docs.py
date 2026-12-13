"""Validate the synthetic source documents (optionally with a defect fixture overlaid).

    uv run python scripts/validate_docs.py
    uv run python scripts/validate_docs.py --fixture DEF-02 --json

Exit code 1 if there is any ERROR finding.
"""

from __future__ import annotations

import argparse
import json

from _common import BANNER, SOURCE_DOCS, fixture_dir

from app.source_docs.reader import collect_document_paths, read_document_set
from app.source_docs.validation.result import ValidationReport
from app.source_docs.validation.rules import RULESET_VERSION, validate_document_set


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", help="defect fixture ID, e.g. DEF-01")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args()

    docs, parse_findings = read_document_set(collect_document_paths(SOURCE_DOCS, fixture_dir(args.fixture)))
    report = (validate_document_set(docs) if docs is not None
              else ValidationReport.from_findings(RULESET_VERSION, parse_findings))
    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(BANNER)
        print(f"{report.ruleset_version}: {report.to_dict()['summary']}")
        for f in report.findings:
            print(f"  {f.severity:<5} {f.rule:<7} {f.subject}  {f.message}" + (f"  [{f.gap_id}]" if f.gap_id else ""))
    return 1 if report.has_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
