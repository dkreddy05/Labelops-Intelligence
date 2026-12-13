"""Cross-document and per-document validation rules (``SRC-RULES 1.0.0``).

Implemented in Stage 1 (decision S9):

- cross-document: V-03, V-04, V-06, V-07, V-08 (reviewer holds role), V-16, V-17;
- coverage gaps: V-10, V-11, V-12, V-13, V-14, V-15;
- per-document: PS-01, PS-03, PS-06, PS-07, PS-08; ECO-03 to ECO-06, ECO-09;
  LCS-02, LCS-06, LCS-07; RTM-02, RTM-04, RTM-05, RTM-06; LCM-02 to LCM-08;
  REF-01, REF-03, REF-04.

V-01, V-02 (patterns), V-05, V-08 (block completeness), PS-02, PS-04, PS-05,
ECO-04, ECO-07, LCS-03 (partly), RTM-03 (partly) and LCM-07 are enforced by the
models when a file is parsed.

Deferred (documented in docs/architecture/04): V-09 (no field marks an element
as "uses product data"), V-18 (needs multi-revision history), LCS-04, LCS-05,
ECO-08 as a separate rule (V-03 already resolves declared impacts), and the
workflow rules W-01 to W-05.

Coverage uses each link's status **at release**. There is no link-review store
yet (ADR-0005), so the effective status equals the document status.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from app.source_docs import ids
from app.source_docs.models import canonical_value, value_matches
from app.source_docs.reader import DocumentSet
from app.source_docs.validation.result import Finding, Severity, ValidationReport

RULESET_VERSION = "SRC-RULES 1.0.0"

E, G, I = Severity.ERROR, Severity.GAP, Severity.INFO


@dataclass
class _Context:
    """Indexes over a document set, built once and shared by all rules."""

    docs: DocumentSet
    findings: list[Finding] = field(default_factory=list)

    def __post_init__(self) -> None:
        d = self.docs
        self.token = ids.product_token(d.ps_model.product_ref)
        self.ps_ref, self.eco_ref = d.ps.doc_ref, d.eco.doc_ref
        self.lcs_ref, self.rtm_ref = d.lcs.doc_ref, d.rtm.doc_ref
        self.lcm_ref, self.ref_ref = d.lcm.doc_ref, d.ref.doc_ref

        self.variants = {v.variant_id: v for v in d.ps_model.variants}
        self.params = {p.param_id: p for p in d.ps_model.parameters}
        self.elements = {e.element_id: e for e in d.lcs_model.label_elements}
        self.requirements = {r.req_id: r for r in d.rtm_model.requirements}
        self.labels = {lbl.label_id: lbl for lbl in d.lcm_model.labels}
        self.revisions = {(r.label_id, r.revision_id): r for r in d.lcm_model.label_revisions}

        ref = d.ref_model
        self.markets = {m.market_id for m in ref.markets}
        self.languages = {lang.language_id for lang in ref.languages}
        self.packaging = {p.packaging_id for p in ref.packaging}
        self.symbols = {s.symbol_id for s in ref.symbols}
        self.sources = {s.source_id for s in ref.regulatory_sources}
        self.roles = {r.role_id for r in ref.roles}
        self.users = {u.user_id: set(u.roles) for u in ref.users}

    # -- helpers ------------------------------------------------------------

    def add(self, rule: str, severity: Severity, subject: str, message: str, keys: tuple[str, ...] = ()) -> None:
        self.findings.append(Finding(rule, severity, subject, message, keys))

    def key(self, local_path: str) -> str:
        return ids.scoped_key(self.token, local_path)

    def check_user_role(self, rule: str, subject: str, user_id: str, role: str, what: str) -> None:
        if role not in self.roles:
            self.add("V-17", E, subject, f"{what}: role {role} is not defined in {self.ref_ref}")
        if user_id not in self.users:
            self.add("V-17", E, subject, f"{what}: user {user_id} is not defined in {self.ref_ref}")
        elif role not in self.users[user_id]:
            self.add(rule, E, subject, f"{what}: user {user_id} does not hold role {role}")

    def resolve(self, subject: str, reference: str, kind: str) -> str | None:
        """V-03: resolve an item reference to a PS parameter or an LCS element.

        Returns the local ID, or ``None`` after recording an ERROR.
        """
        parsed = ids.EvidenceRef.parse(reference)
        if parsed.doc_ref not in self.docs.doc_refs:
            self.add("V-03", E, subject, f"{reference}: document revision {parsed.doc_ref} is not in the set")
            return None
        if kind == "parameter":
            ok = parsed.doc_ref == self.ps_ref and parsed.locator in self.params
        else:
            ok = parsed.doc_ref == self.lcs_ref and parsed.locator in self.elements
        if not ok:
            self.add("V-03", E, subject, f"{reference}: no {kind} {parsed.locator} in {parsed.doc_ref}")
            return None
        return parsed.locator


def _duplicates(values: list[str]) -> list[str]:
    return sorted(value for value, count in Counter(values).items() if count > 1)


# --- document status and alignment ---------------------------------------------


def _rule_v04_released(c: _Context) -> None:
    for doc in c.docs.documents:
        if doc.model.status != "RELEASED":
            c.add("V-04", E, doc.doc_ref, f"status is {doc.model.status}; every revision in a manifest must be RELEASED")


def _rule_v16_alignment(c: _Context) -> None:
    d = c.docs
    expected = {
        (c.eco_ref, "baseline.product_spec", "ECO-01"): (d.eco_model.baseline.product_spec, c.ps_ref),
        (c.lcs_ref, "product_spec", "LCS-01"): (d.lcs_model.product_spec, c.ps_ref),
        (c.rtm_ref, "sources.label_content", "RTM-01"): (d.rtm_model.sources.label_content, c.lcs_ref),
        (c.rtm_ref, "sources.reference_data", "RTM-01"): (d.rtm_model.sources.reference_data, c.ref_ref),
        (c.lcm_ref, "sources.product_spec", "LCM-01"): (d.lcm_model.sources.product_spec, c.ps_ref),
        (c.lcm_ref, "sources.label_content", "LCM-01"): (d.lcm_model.sources.label_content, c.lcs_ref),
        (c.lcm_ref, "sources.traceability", "LCM-01"): (d.lcm_model.sources.traceability, c.rtm_ref),
        (c.lcm_ref, "sources.reference_data", "LCM-01"): (d.lcm_model.sources.reference_data, c.ref_ref),
    }
    for (subject, field_name, doc_rule), (actual, wanted) in expected.items():
        if actual != wanted:
            c.add("V-16", E, subject, f"{field_name} is {actual} but the set contains {wanted} ({doc_rule})")
    for doc in (d.eco, d.lcs, d.rtm, d.lcm):
        if doc.model.product_ref != d.ps_model.product_ref:
            c.add("V-16", E, doc.doc_ref, f"product_ref {doc.model.product_ref} differs from {d.ps_model.product_ref}")


def _rule_headers(c: _Context) -> None:
    """V-17 / V-08 for header owners and approvers."""
    for doc in c.docs.documents:
        header = doc.model
        if header.owner_role not in c.roles:
            c.add("V-17", E, doc.doc_ref, f"owner_role {header.owner_role} is not defined in {c.ref_ref}")
        for approval in header.approvals:
            c.check_user_role("V-17", f"{doc.doc_ref}#{approval.approval_id}", approval.approver_id,
                              approval.role, "approval")


# --- PS -----------------------------------------------------------------------


def _rules_ps(c: _Context) -> None:
    ps = c.docs.ps_model
    if ps.product.product_ref != ps.product_ref:
        c.add("PS-01", E, c.ps_ref, "product.product_ref differs from the header product_ref")
    for dup in _duplicates([v.variant_id for v in ps.variants]):
        c.add("V-02", E, f"{c.ps_ref}#{dup}", f"variant_id {dup} is not unique")
    for dup in _duplicates([p.param_id for p in ps.parameters]):
        c.add("PS-03", E, f"{c.ps_ref}#{dup}", f"param_id {dup} is not unique")
    active = {v for v, var in c.variants.items() if var.status == "ACTIVE"}
    if not active:
        c.add("PS-08", E, c.ps_ref, "no ACTIVE variant")
    for param in ps.parameters:
        subject = f"{c.ps_ref}#{param.param_id}"
        for dup in _duplicates([v.value_id for v in param.values]):
            c.add("PS-03", E, f"{subject}/{dup}", f"value_id {dup} is not unique within the parameter")
        per_variant = Counter(v.variant for v in param.values)
        for entry in param.values:
            if entry.variant not in c.variants:
                c.add("PS-06", E, f"{subject}/{entry.value_id}", f"variant {entry.variant} is not in variants[]")
        for variant_id in sorted(active):
            if per_variant[variant_id] != 1:
                c.add("PS-07", E, subject, f"{per_variant[variant_id]} values for ACTIVE variant {variant_id}; exactly one required")


# --- ECO ------------------------------------------------------------------------


def _baseline_value(c: _Context, param_id: str, variant_id: str) -> object:
    for entry in c.params[param_id].values:
        if entry.variant == variant_id:
            return entry.value
    return None


def _same_value(left: object, right: object) -> bool:
    return type(left) is type(right) and left == right


def resolved_variants(c_variants: dict, change) -> list[str]:  # type: ignore[no-untyped-def]
    """D13: expand ``ALL_ACTIVE`` against the baseline; ``LISTED`` as given."""
    if change.variant_scope == "ALL_ACTIVE":
        return sorted(v for v, var in c_variants.items() if var.status == "ACTIVE")
    return list(change.variants or ())


def _rules_eco(c: _Context) -> None:
    eco = c.docs.eco_model
    request = eco.request
    c.check_user_role("ECO-09", f"{c.eco_ref}", request.requested_by_id, request.requested_by_role, "requested_by")
    for dup in _duplicates([ch.change_id for ch in eco.changes]):
        c.add("V-02", E, f"{c.eco_ref}#{dup}", f"change_id {dup} is not unique")
    for change in eco.changes:
        subject = f"{c.eco_ref}#{change.change_id}"
        param_id = c.resolve(subject, change.parameter, "parameter")
        if param_id is None:
            c.add("ECO-03", E, subject, f"parameter {change.parameter} does not resolve in the baseline")
            continue
        param = c.params[param_id]
        scope = resolved_variants(c.variants, change)
        for variant_id in scope:
            variant = c.variants.get(variant_id)
            if variant is None or variant.status != "ACTIVE":
                c.add("V-07", E, subject, f"variant {variant_id} is not an ACTIVE baseline variant")
                continue
            baseline = _baseline_value(c, param_id, variant_id)
            if not _same_value(baseline, change.old_value):
                c.add("V-06", E, subject,
                      f"old_value {change.old_value!r} differs from the baseline value {baseline!r} of {variant_id} (ECO-05)")
        if _same_value(change.old_value, change.new_value):
            c.add("ECO-06", E, subject, "new_value equals old_value; no actual change")
        if not value_matches(param.data_type, param.allowed_values, change.new_value):
            c.add("ECO-06", E, subject, f"new_value {change.new_value!r} is not valid for {param_id} ({param.data_type})")
    for impact in eco.declared_impacts:
        c.resolve(f"{c.eco_ref}#declared_impacts", impact.element_ref, "element")
        if impact.label_ref is not None and impact.label_ref not in c.labels:
            c.add("V-03", E, f"{c.eco_ref}#declared_impacts", f"label_ref {impact.label_ref} is not in {c.lcm_ref}")


# --- LCS ------------------------------------------------------------------------


def _rules_lcs(c: _Context) -> None:
    lcs = c.docs.lcs_model
    for dup in _duplicates([e.element_id for e in lcs.label_elements]):
        c.add("LCS-02", E, f"{c.lcs_ref}#{dup}", f"element_id {dup} is not unique")
    covered: set[str] = set()
    for element in lcs.label_elements:
        for dup in _duplicates([link.link_id for link in element.derived_from]):
            c.add("LCS-02", E, f"{c.lcs_ref}#{element.element_id}/{dup}", f"link_id {dup} is not unique within the element")
        for link in element.derived_from:
            subject = f"{c.lcs_ref}#{element.element_id}/{link.link_id}"
            param_id = c.resolve(subject, link.parameter, "parameter")
            v = link.verification
            if v.reviewer_id is not None and v.reviewer_role is not None:
                c.check_user_role("V-08", subject, v.reviewer_id, v.reviewer_role, "verification")
            if param_id is not None and v.status != "REJECTED":
                covered.add(param_id)
            if element.element_type == "SYMBOL" and link.value_map:
                for when_value, target in link.value_map.items():
                    if target not in c.symbols:
                        c.add("LCS-07", E, subject, f"value_map[{when_value}] → {target} is not a symbol in {c.ref_ref}")
        if element.no_requirement is not None:
            a = element.no_requirement
            c.check_user_role("V-17", f"{c.lcs_ref}#{element.element_id}", a.assessed_by_id, a.assessed_by_role, "assessment")
    for entry in lcs.non_label_parameters:
        subject = f"{c.lcs_ref}#non_label_parameters"
        param_id = c.resolve(subject, entry.parameter, "parameter")
        a = entry.assessment
        c.check_user_role("V-17", subject, a.assessed_by_id, a.assessed_by_role, "assessment")
        if param_id is not None and param_id in covered:
            c.add("LCS-06", E, f"{c.ps_ref}#{param_id}", f"{param_id} is both linked and listed in non_label_parameters")


# --- RTM ------------------------------------------------------------------------


def _rules_rtm(c: _Context) -> None:
    rtm = c.docs.rtm_model
    for dup in _duplicates([r.req_id for r in rtm.requirements]):
        c.add("RTM-02", E, f"{c.rtm_ref}#{dup}", f"req_id {dup} is not unique")
    for dup in _duplicates([r.row_id for r in rtm.trace_rows]):
        c.add("RTM-02", E, f"{c.rtm_ref}#{dup}", f"row_id {dup} is not unique")
    scoped_markets = [s.market for s in rtm.market_language_scope]
    for dup in _duplicates(scoped_markets):
        c.add("RTM-06", E, f"{c.rtm_ref}#{dup}", f"market {dup} has more than one market_language_scope entry")
    for scope in rtm.market_language_scope:
        if scope.market not in c.markets:
            c.add("V-17", E, f"{c.rtm_ref}#{scope.market}", f"market {scope.market} is not defined in {c.ref_ref}")
        for language in scope.languages:
            if language not in c.languages:
                c.add("V-17", E, f"{c.rtm_ref}#{scope.market}", f"language {language} is not defined in {c.ref_ref}")
    for req in rtm.requirements:
        subject = f"{c.rtm_ref}#{req.req_id}"
        if req.source_ref not in c.sources:
            c.add("V-17", E, subject, f"source_ref {req.source_ref} is not defined in {c.ref_ref}")
        for market in req.applies_in:
            if market not in c.markets:
                c.add("V-17", E, subject, f"market {market} is not defined in {c.ref_ref}")
            if market not in scoped_markets:
                c.add("RTM-06", E, subject, f"market {market} has no market_language_scope entry")
        if req.confirmed_by_id is not None and req.confirmed_by_role is not None:
            c.check_user_role("V-17", subject, req.confirmed_by_id, req.confirmed_by_role, "confirmation")
    seen: Counter[tuple[str, str, str]] = Counter()
    for row in rtm.trace_rows:
        subject = f"{c.rtm_ref}#{row.row_id}"
        element_id = c.resolve(subject, row.element, "element")
        req = c.requirements.get(row.req_id)
        if req is None:
            c.add("RTM-04", E, subject, f"requirement {row.req_id} is not in the RTM")
        elif row.market not in req.applies_in:
            c.add("RTM-04", E, subject, f"market {row.market} is not in {row.req_id} applies_in")
        v = row.verification
        if v.reviewer_id is not None and v.reviewer_role is not None:
            c.check_user_role("V-08", subject, v.reviewer_id, v.reviewer_role, "verification")
        seen[(row.req_id, row.market, element_id or row.element)] += 1
    for (req_id, market, element), count in sorted(seen.items()):
        if count > 1:
            c.add("RTM-05", E, f"{c.rtm_ref}#{req_id}/{market}/{element}",
                  f"{count} trace rows share ({req_id}, {market}, {element})")


# --- LCM ------------------------------------------------------------------------


def _rules_lcm(c: _Context) -> None:
    lcm = c.docs.lcm_model
    for dup in _duplicates([lbl.label_id for lbl in lcm.labels]):
        c.add("LCM-02", E, f"{c.lcm_ref}#{dup}", f"label_id {dup} is not unique")
    for dup in _duplicates([r.locator for r in lcm.label_revisions]):
        c.add("LCM-02", E, f"{c.lcm_ref}#{dup}", f"revision {dup} is not unique within its label")
    for dup in _duplicates([cfg.config_id for cfg in lcm.configurations]):
        c.add("LCM-02", E, f"{c.lcm_ref}#{dup}", f"config_id {dup} is not unique")

    for rev in lcm.label_revisions:
        subject = f"{c.lcm_ref}#{rev.locator}"
        if rev.label_id not in c.labels:
            c.add("LCM-03", E, subject, f"label {rev.label_id} is not in labels[]")
        if rev.renders_content_of not in c.docs.doc_refs:
            c.add("V-03", E, subject, f"renders_content_of {rev.renders_content_of} is not in the set")
        for element in rev.elements:
            c.resolve(subject, element, "element")
        if rev.supersedes is not None:
            older = c.revisions.get((rev.label_id, rev.supersedes))
            if older is None:
                c.add("LCM-04", E, subject, f"supersedes {rev.label_id}/{rev.supersedes}, which does not exist")
            elif older.status != "SUPERSEDED":
                c.add("LCM-04", E, subject, f"supersedes {older.locator}, which is not SUPERSEDED")

    for label in lcm.labels:
        if label.status != "ACTIVE":
            continue
        current = [r for r in lcm.label_revisions if r.label_id == label.label_id and r.status == "CURRENT"]
        if len(current) != 1:
            c.add("LCM-04", E, f"{c.lcm_ref}#{label.label_id}", f"{len(current)} CURRENT revisions; exactly one required")

    tuples: Counter[tuple[str, str, str, str, str]] = Counter()
    for cfg in lcm.configurations:
        subject = f"{c.lcm_ref}#{cfg.config_id}"
        if cfg.variant not in c.variants:
            c.add("LCM-03", E, subject, f"variant {cfg.variant} is not in {c.ps_ref}")
        for value, known, what in ((cfg.market, c.markets, "market"), (cfg.language, c.languages, "language"),
                                   (cfg.packaging, c.packaging, "packaging")):
            if value not in known:
                c.add("V-17", E, subject, f"{what} {value} is not defined in {c.ref_ref}")
        label_id, revision_id = cfg.label_revision.split("/")
        rev = c.revisions.get((label_id, revision_id))
        if rev is None:
            c.add("LCM-03", E, subject, f"label revision {cfg.label_revision} is not in label_revisions[]")
        elif cfg.status == "ACTIVE":
            label = c.labels.get(label_id)
            if rev.status != "CURRENT":
                c.add("LCM-05", E, subject,
                      f"ACTIVE configuration uses {cfg.label_revision}, which is {rev.status}; it must use the CURRENT revision")
            if label is None or label.status != "ACTIVE":
                c.add("LCM-05", E, subject, f"ACTIVE configuration uses a revision of inactive label {label_id}")
        tuples[(cfg.variant, cfg.market, cfg.language, cfg.packaging, label_id)] += 1
    for combo, count in sorted(tuples.items()):
        if count > 1:
            c.add("LCM-06", E, f"{c.lcm_ref}#{'/'.join(combo)}", f"{count} configurations share {combo}")


# --- REF ------------------------------------------------------------------------


def _rules_ref(c: _Context) -> None:
    ref = c.docs.ref_model
    lists = {
        "markets": [m.market_id for m in ref.markets],
        "languages": [lang.language_id for lang in ref.languages],
        "packaging": [p.packaging_id for p in ref.packaging],
        "symbols": [s.symbol_id for s in ref.symbols],
        "regulatory_sources": [s.source_id for s in ref.regulatory_sources],
        "roles": [r.role_id for r in ref.roles],
        "users": [u.user_id for u in ref.users],
    }
    for list_name, values in lists.items():
        for dup in _duplicates(values):
            c.add("REF-01", E, f"{c.ref_ref}#{dup}", f"{list_name}: ID {dup} is defined more than once")
    for user in ref.users:
        for role in user.roles:
            if role not in c.roles:
                c.add("REF-03", E, f"{c.ref_ref}#{user.user_id}", f"role {role} is not in roles[]")
    ra_lead_approval = any(a.role == "REGULATORY_AFFAIRS_LEAD" for a in ref.approvals)
    for source in ref.regulatory_sources:
        if source.source_status != "SYNTHETIC_PLACEHOLDER" and not ra_lead_approval:
            c.add("REF-04", E, f"{c.ref_ref}#{source.source_id}",
                  "a non-placeholder source needs a REGULATORY_AFFAIRS_LEAD approval on this revision")


# --- coverage gaps ----------------------------------------------------------------


def _coverage_gaps(c: _Context) -> None:
    d = c.docs
    # V-10: element covered by a non-REJECTED trace row, or assessed as having no requirement.
    traced: set[str] = set()
    for row in d.rtm_model.trace_rows:
        if row.verification.status != "REJECTED":
            parsed = ids.EvidenceRef.parse(row.element)
            if parsed.locator:
                traced.add(parsed.locator)
    for element in d.lcs_model.label_elements:
        if element.element_id not in traced and element.no_requirement is None:
            c.add("V-10", G, f"{c.lcs_ref}#{element.element_id}",
                  f"{element.element_id} is not covered by any non-REJECTED trace row",
                  (c.key(element.element_id),))

    # V-11: every requirement × market in applies_in has a non-REJECTED row.
    for req in d.rtm_model.requirements:
        for market in req.applies_in:
            rows = [r for r in d.rtm_model.trace_rows
                    if r.req_id == req.req_id and r.market == market and r.verification.status != "REJECTED"]
            if not rows:
                c.add("V-11", G, f"{c.rtm_ref}#{req.req_id}/{market}",
                      f"{req.req_id} has no non-REJECTED trace row for {market}",
                      (c.key(req.req_id), ids.ref_key(market)))

    # V-12: every element in a CURRENT revision of an ACTIVE label.
    contained: set[str] = set()
    for rev in d.lcm_model.label_revisions:
        label = c.labels.get(rev.label_id)
        if rev.status == "CURRENT" and label is not None and label.status == "ACTIVE":
            contained.update(ids.EvidenceRef.parse(e).locator or "" for e in rev.elements)
    for element in d.lcs_model.label_elements:
        if element.element_id not in contained:
            c.add("V-12", G, f"{c.lcs_ref}#{element.element_id}",
                  f"{element.element_id} is not in any CURRENT revision of an ACTIVE label",
                  (c.key(element.element_id),))

    # V-13: ACTIVE configuration's (market, language) traced in the RTM.
    scope = {(s.market, lang) for s in d.rtm_model.market_language_scope for lang in s.languages}
    for cfg in d.lcm_model.configurations:
        if cfg.status == "ACTIVE" and (cfg.market, cfg.language) not in scope:
            c.add("V-13", G, f"{c.lcm_ref}#{cfg.config_id}",
                  f"({cfg.market}, {cfg.language}) is not in the RTM market_language_scope",
                  (c.key(cfg.config_id),))

    # V-14: every ACTIVE variant has an ACTIVE configuration.
    configured = {cfg.variant for cfg in d.lcm_model.configurations if cfg.status == "ACTIVE"}
    for variant_id, variant in sorted(c.variants.items()):
        if variant.status == "ACTIVE" and variant_id not in configured:
            c.add("V-14", G, f"{c.ps_ref}#{variant_id}", f"{variant_id} has no ACTIVE configuration",
                  (c.key(variant_id),))

    # V-15: every parameter linked by a non-REJECTED derived_from or listed as non-label.
    linked: set[str] = set()
    for element in d.lcs_model.label_elements:
        for link in element.derived_from:
            if link.verification.status != "REJECTED":
                linked.add(ids.EvidenceRef.parse(link.parameter).locator or "")
    non_label = {ids.EvidenceRef.parse(n.parameter).locator for n in d.lcs_model.non_label_parameters}
    for param_id in sorted(c.params):
        if param_id not in linked and param_id not in non_label:
            c.add("V-15", G, f"{c.ps_ref}#{param_id}",
                  f"{param_id} has no non-REJECTED derived_from link and is not in non_label_parameters",
                  (c.key(param_id),))


def _info_translations(c: _Context) -> None:
    """LCM-08: translatable elements in non-English configurations need translations."""
    d = c.docs
    for cfg in d.lcm_model.configurations:
        if cfg.status != "ACTIVE" or cfg.language == "LANG-en":
            continue
        rev = c.revisions.get(tuple(cfg.label_revision.split("/")))  # type: ignore[arg-type]
        if rev is None:
            continue
        needs = sorted(
            loc for loc in (ids.EvidenceRef.parse(e).locator for e in rev.elements)
            if loc in c.elements and c.elements[loc].translatable
        )
        if needs:
            c.add("LCM-08", I, f"{c.lcm_ref}#{cfg.config_id}",
                  f"{cfg.language}: translations needed for {', '.join(needs)}", (c.key(cfg.config_id),))


def _value_map_targets_text(c: _Context) -> None:
    """Defensive: a TEXT value_map key must be a value of the parameter (canonical form)."""
    for element in c.docs.lcs_model.label_elements:
        for link in element.derived_from:
            if not link.value_map:
                continue
            param_id = ids.EvidenceRef.parse(link.parameter).locator
            param = c.params.get(param_id or "")
            if param is None:
                continue
            valid = ({"true", "false"} if param.data_type == "BOOLEAN"
                     else set(param.allowed_values or ()) if param.data_type == "ENUM" else None)
            if valid is None:
                continue
            for when_value in link.value_map:
                if when_value not in valid:
                    c.add("V-05", E, f"{c.lcs_ref}#{element.element_id}/{link.link_id}",
                          f"value_map key {when_value!r} is not a value of {param_id}")


_RULES = (
    _rule_v04_released,
    _rule_v16_alignment,
    _rule_headers,
    _rules_ps,
    _rules_eco,
    _rules_lcs,
    _rules_rtm,
    _rules_lcm,
    _rules_ref,
    _value_map_targets_text,
    _coverage_gaps,
    _info_translations,
)


def validate_document_set(docs: DocumentSet) -> ValidationReport:
    """Run every Stage 1 rule over a parsed document set."""
    context = _Context(docs)
    for rule in _RULES:
        rule(context)
    return ValidationReport.from_findings(RULESET_VERSION, context.findings)


__all__ = ["RULESET_VERSION", "canonical_value", "resolved_variants", "validate_document_set"]
