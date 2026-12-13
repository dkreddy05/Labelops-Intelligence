"""Validation findings (README §7.2).

Beginner note: a *finding* is one problem (or note) found by one rule. Its
severity decides what happens next: an ``ERROR`` blocks the manifest freeze, a
``GAP`` is recorded and reported but never dropped, an ``INFO`` is a note for
downstream modules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Severity(StrEnum):
    ERROR = "ERROR"
    GAP = "GAP"
    INFO = "INFO"


@dataclass(frozen=True, slots=True, order=True)
class Finding:
    """One rule result.

    ``subject`` is the evidence reference of the item the finding is about.
    ``subject_keys`` are the graph keys of the entities involved, used to join a
    gap with the scope of a graph traversal.
    """

    rule: str
    severity: Severity
    subject: str
    message: str = field(compare=False)
    subject_keys: tuple[str, ...] = field(default=(), compare=False)

    @property
    def gap_id(self) -> str | None:
        """Stable gap ID ``GAP:<rule>:<subject>`` (05 §5), for GAP findings only."""
        return f"GAP:{self.rule}:{self.subject}" if self.severity is Severity.GAP else None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "rule": self.rule,
            "severity": str(self.severity),
            "subject": self.subject,
            "message": self.message,
            "subject_keys": list(self.subject_keys),
        }
        if self.gap_id is not None:
            data["gap_id"] = self.gap_id
        return data


@dataclass(frozen=True, slots=True)
class ValidationReport:
    ruleset_version: str
    findings: tuple[Finding, ...]

    @classmethod
    def from_findings(cls, ruleset_version: str, findings: list[Finding]) -> ValidationReport:
        # Deduplicate and sort, so the same input always gives the same report.
        return cls(ruleset_version, tuple(sorted(set(findings))))

    def by_severity(self, severity: Severity) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity is severity)

    @property
    def errors(self) -> tuple[Finding, ...]:
        return self.by_severity(Severity.ERROR)

    @property
    def gaps(self) -> tuple[Finding, ...]:
        return self.by_severity(Severity.GAP)

    @property
    def infos(self) -> tuple[Finding, ...]:
        return self.by_severity(Severity.INFO)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)

    @property
    def gap_ids(self) -> tuple[str, ...]:
        return tuple(f.gap_id for f in self.gaps if f.gap_id is not None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ruleset_version": self.ruleset_version,
            "summary": {
                "ERROR": len(self.errors),
                "GAP": len(self.gaps),
                "INFO": len(self.infos),
            },
            "findings": [f.to_dict() for f in self.findings],
        }
