"""Validation of a document set under ruleset ``SRC-RULES 1.0.0`` (README §7).

Import the rules from ``app.source_docs.validation.rules``. This package
``__init__`` only exposes the result types, because the YAML reader needs them
and the rules need the reader (importing the rules here would be circular).
"""

from app.source_docs.validation.result import Finding, Severity, ValidationReport

__all__ = ["Finding", "Severity", "ValidationReport"]
