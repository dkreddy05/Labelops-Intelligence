# Synthetic data — SYNTHETIC — NOT REAL DATA

Everything in this folder is an **illustrative prototype**. It does not describe
a real product, manufacturer, regulation or person. Requirements such as
`REQ-SYN-001` and sources such as `SRC-SYN-001` are synthetic placeholders,
not real regulatory text. No production data and no patient information are used.

## Contents

| Folder | What | Rules |
|---|---|---|
| `source-docs/` | The six released source documents for CF-3018 / ECO-1042 (specs in `docs/source-docs/`) | `RELEASED` files are never edited; a change is a new revision |
| `fixtures/defects/` | Intentional defects DEF-01..04, each an overlay file plus `defect.yaml` with the expected findings | Test-only; never copy next to the baseline |
| `manifests/` | Frozen manifests `MAN-<16 hex>.json` (ADR-0005) | Written once, never overwritten |
| `oracle/` | Expected candidate dependencies of ECO-1042 (integration test 10) | Candidates, not impact decisions |

Files are stored with LF line endings (`.gitattributes`): manifests pin each
file's SHA-256, so a line-ending change would break the hash check.

## Baseline validation (actual result, ruleset `SRC-RULES 1.0.0`)

- 0 ERROR
- 1 GAP: `GAP:V-13:LCM-CF3018@A#CFG-008` (EU/French label configuration outside
  the RTM language scope; planned in the LCM spec)
- 3 INFO: `LCM-08` translation notes for CFG-002, CFG-007, CFG-008
- Manifest: `MAN-ce8cb2aedaa7c8fa`

## Defect catalogue

| ID | Overlay | Defect | Expected result | Loadable |
|---|---|---|---|---|
| DEF-01 | `RTM-CF3018@A.yaml` | Trace row ROW-011 (REQ-SYN-004 / MKT-EU → LE-014) removed | GAP `GAP:V-11:RTM-CF3018@A#REQ-SYN-004/MKT-EU` (plus baseline V-13) | Yes |
| DEF-02 | `LCM-CF3018@A.yaml` | CFG-002 uses superseded revision CARTON-001/REV-B | ERROR `LCM-05` on `LCM-CF3018@A#CFG-002` | No |
| DEF-03 | `REF-LABELOPS@A.yaml` | Regulatory source SRC-SYN-001 defined twice | ERROR `REF-01` on `REF-LABELOPS@A#SRC-SYN-001` | No |
| DEF-04 | `LCM-CF3018@A.yaml` | CFG-010 has no `packaging` | ERROR `SCHEMA` (`configurations/CFG-010/packaging`) | No |

Run one: `cd backend && uv run python scripts/validate_docs.py --fixture DEF-02`.
