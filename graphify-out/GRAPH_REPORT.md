# Graph Report - labelops  (2026-12-11)

## Corpus Check
- 151 files · ~95,784 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1569 nodes · 5153 edges · 132 communities (60 shown, 72 thin omitted)
- Extraction: 52% EXTRACTED · 48% INFERRED · 0% AMBIGUOUS · INFERRED: 2474 edges (avg confidence: 0.57)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Manifest & Build Stores
- PostgreSQL Row Models
- Source YAML Documents
- Document Validation Rules
- Pydantic Model Definitions
- PostgreSQL Store Tests
- API Lifecycle Tests
- API Contract & Auth Tests
- Core Module Import Hub
- Manifest Freeze & Baseline
- Database Schema & Migrations
- Config & Schema Scripts
- Impact Engine Models
- Graph Loader & Reconciler
- Test Helpers & Overlays
- Assessment Run Orchestration
- Resource Lifecycle Management
- Impact Classification Rules
- UI Shell & Badges
- Graph Guard Tests
- Source Document Architecture
- Projection Test Suite
- Candidates & Gaps Queries
- Label & Variant Entities
- Frontend Error Handling
- Governance & W-05 Tests
- Synthetic Document Set
- React App Providers
- Neo4j Loader Tests
- Domain Badge Components
- ADRs & Consistency Records
- EU Market Configuration
- Markets, Languages & Defects
- Neo4j Graph Design
- Manifest Freeze Helpers
- Assessment Orchestration Tests
- HWM & Concurrency Tests
- Readiness Health Client
- Defect Fixture Tests
- Finding Result Models
- Graph Model ADRs
- Architecture Principles ADRs
- Impact Engine Spec & ADRs
- Impact Report Contract
- Requirements & Trace Rows
- Baseline Content & Oracle
- Module View Queries
- Impact Engine Principles
- Axios Error Normalizers
- Manifest Persistence Tests
- Module View Types
- Readiness Query Hook
- Store Integration Tests
- Idempotency Key Pattern
- Sterilization Symbols & Labels
- REF RBAC & Workflow Gates
- Auth & Validation API Tests
- Idempotency Key Functions
- Public Env Guardrail
- Docker Compose Services
- Build Reconciliation API Tests
- Superseded Revision Defect
- Effective Status Resolver
- Migration Downgrades
- Module Name Enum
- Frontend Entry Shell
- Module View Projection
- Live DB Oracle Tests
- Async Panel Props
- AI Assists Principle
- Impact Run Idempotency
- Humans Authorize Principle
- Prototype Auth Boundary
- Traceable Evidence Principle
- CCB Decision Type
- ECO State Enum
- Finding Decision Type
- Synthetic Notice Constant
- Baseline Build Metrics
- Stage 1 Test Results
- Report Disclaimer
- Candidates Response
- Gaps Response
- Graph Build Response
- Manifest Type
- Governance Security Boundary
- Validate Docs Response
- Health Endpoint
- Module Card Props
- Strict Request Contracts
- Vitest Library Cleanup
- Source Docs Boundary
- Get Impact Run
- List Finding Decisions
- List Manifests
- List Manifests For Doc
- Advisory Lock Test
- Migration Transaction Test
- Idempotency Fencing Test
- SQLite FK Test
- W05 Store Gate Test
- Module Views Test
- Mutation Gap Test
- Alembic Head Test
- Alembic Migration Test
- pgvector Append-Only Test

## God Nodes (most connected - your core abstractions)
1. `Manifest` - 107 edges
2. `PostgresBuildStore` - 98 edges
3. `PostgresManifestStore` - 92 edges
4. `PostgresAuditStore` - 86 edges
5. `ValidationReport` - 85 edges
6. `frozen()` - 66 edges
7. `GovernanceConflictError` - 65 edges
8. `BuildFailedError` - 64 edges
9. `GraphBuildRow` - 60 edges
10. `_LifecycleCoordinator` - 58 edges

## Surprising Connections (you probably didn't know these)
- `Rule IE-08: Runtime Gap Join (G6, G8)` --semantically_similar_to--> `_coverage_gaps()`  [INFERRED] [semantically similar]
  docs/impact-engine/01-classification-rules.md → backend/app/source_docs/validation/rules.py
- `ECO-1042 10-Step Workflow Verification` --conceptually_related_to--> `test_api_end_to_end_contract_immutability_and_w02_gate()`  [INFERRED]
  docs/architecture/03-production-integration-readiness.md → backend/tests/unit/test_api.py
- `Missing Duplicate Change Event Idempotency on POST /impact-runs` --conceptually_related_to--> `ImpactRunRow`  [INFERRED]
  docs/architecture/03-production-integration-readiness.md → backend/app/db/models.py
- `ImpactFinding` --implements--> `ImpactFinding Item Shape`  [EXTRACTED]
  backend/app/impact_engine/models.py → docs/impact-engine/02-report-contract.md
- `run_impact_assessment()` --implements--> `Impact Engine Preconditions (Hard Gates)`  [EXTRACTED]
  backend/app/impact_engine/service.py → docs/impact-engine/01-classification-rules.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Environment Configuration, Secret Isolation & Dual-Store Infrastructure** — config_env_precedence_and_tls, schemas_strict_extra_forbid [INFERRED 0.90]
- **Batch 3: Manifest-Pinned REF Actor Identity & RBAC Enforcement** — governance_prototype_auth_boundary, governance_ref_actor_rbac, test_governance_rbac_w05_link_integrity_suite [EXTRACTED 1.00]
- **W-05 Implementing Product Specification Revision Gate (APPROVED -> IMPLEMENTED)** — governance_w05_ps_revision_gate, support_test_fixtures_and_ps_c_factory, test_governance_rbac_w05_link_integrity_suite [EXTRACTED 1.00]
- **Append-Only Persistence Enforcement (ADR-0002)** — db_engine_append_only_tables, db_engine_pg_trigger_fn, db_engine_ensure_append_only_triggers_on_conn, db_stores_postgresauditstore, versions_0001_initial_schema_downgrade, adr_0002 [EXTRACTED 1.00]
- **Advisory-Locked ECO Workflow & CCB/Finding Approval Gate** — main_transition_eco, main_create_ccb_decision, main_create_finding_decision, stores_postgresauditstore_record_eco_transition, stores_postgresauditstore_record_ccb_decision, stores_postgresauditstore_record_finding_decision, stores_valid_eco_transitions, stores_eco_advisory_lock_key [EXTRACTED 1.00]
- **Dual-Store Neo4j/PostgreSQL Build Verification & Reconciliation** — main_build_graph, main__prepare_verified_repo, loader_load_build, loader_reconcile_build_with_neo4j, loader_verify_build, stores_postgresbuildstore_reconcile_build, stores_build_advisory_lock_key, db_stores_verifiedbuildevidence [EXTRACTED 1.00]
- **Dual Coverage Gap Verification & Candidate Scope Join** — validation_rules_coverage_gaps, graph_query_gaps_find_gaps, graph_query_candidates_find_candidates, validation_result_finding, graph_query_gaps_graphgap [EXTRACTED 1.00]
- **Neo4j Build-Partition Isolation & Allow-List Guard** — graph_loader_schema_schema_statements, graph_loader_loader_check_label, graph_loader_loader_check_type, graph_query_repository_graphrepository [INFERRED 0.90]
- **Fenced Idempotent Impact Run Execution & Replay** — main_create_impact_run, service_run_impact_assessment, models_validatedchangeevent_canonical_request_hash, stores_postgresauditstore_acquire_impact_run_idempotency, stores_postgresauditstore_save_impact_run, stores_postgresauditstore_release_impact_run_idempotency, db_models_impactrunidempotencyrow, 0002_impact_run_idempotency_upgrade [EXTRACTED 1.00]
- **CLI Validation-Freeze-Load-Query Pipeline** — scripts_validate_docs_main, scripts_freeze_manifest_main, scripts_apply_schema_main, scripts_load_graph_main, scripts_show_candidates_main [INFERRED 0.85]
- **DEF-01..04 Defect Validation and Load Refusal Suite** — unit_test_defects_test_defect_produces_expected_findings, unit_test_defects_test_freeze_matches_loadability, integration_test_graph_neo4j_test_loader_refuses_documents_with_errors, integration_test_graph_neo4j_test_loader_refuses_unparseable_documents, integration_test_graph_neo4j_test_def01_loads_and_graph_reports_the_missing_link [EXTRACTED 1.00]
- **ECO-1042 Candidate Oracle Verification Triangle** — graph_query_candidates_find_candidates, unit_test_oracle_walk, integration_test_graph_neo4j_test_10_candidates_match_oracle, unit_test_oracle_test_oracle_matches_the_projected_graph [EXTRACTED 1.00]
- **DEF-01..04 Validation Ruleset SRC-RULES 1.0.0 Test Suite** — def01_defect_def_01, def02_defect_def_02, def03_defect_def_03, def04_defect_def_04, data_synthetic_readme_ruleset_src_rules_1_0_0 [INFERRED 0.85]
- **ECO-1042 Mutation Verification Suite (MUT-01..MUT-03)** — mutation_mut_01, mutation_mut_02, mutation_mut_03, unit_test_impact_engine_test_mutations_mut01_and_mut02_link_reviews, unit_test_impact_engine_test_mut03_missing_radiation_from_value_map_surfaces_ie06_gap [EXTRACTED 1.00]
- **ECO-1042 Sterilization Parameter-to-Requirement Impact Chain** — data_synthetic_source_docs_eco_1042_a_chg_01, data_synthetic_source_docs_ps_cf3018_b_param_steril_method, data_synthetic_source_docs_lcs_cf3018_b_le_010, data_synthetic_source_docs_lcs_cf3018_b_le_011, data_synthetic_source_docs_rtm_cf3018_a_req_syn_001 [EXTRACTED 1.00]
- **Planned V-13 Gap for EU French IFU Configuration CFG-008** — data_synthetic_source_docs_lcm_cf3018_a_cfg_008, data_synthetic_source_docs_lcm_cf3018_a_lbl_ifu_002_rev_a, data_synthetic_source_docs_ref_labelops_a_lang_fr, data_synthetic_source_docs_rtm_cf3018_a_doc, data_synthetic_readme_rule_v_13 [EXTRACTED 1.00]
- **Production Concurrency, HWM & Lifecycle Gate Gaps** — finding_sequence_gap_hwm_race, finding_concurrent_eco_lifecycle_race, finding_w05_gap_and_prechecks, finding_duplicate_run_idempotency, finding_unvalidated_ref_actors [EXTRACTED 1.00]
- **Live Database Integration Blockers (Phase G)** — finding_port_5432_collision, finding_neo4j_docker_blocked, finding_alembic_transaction_bug, concept_append_only_triggers_gap [EXTRACTED 1.00]
- **Reproducible Freeze-to-Graph Build Pipeline** — docs_decisions_adr_0001_revision_storage_and_baseline_manifest_document_set_manifest, 03_knowledge_graph_design_build_partitioned_graph, 03_knowledge_graph_design_graph_checksum, docs_architecture_04_synthetic_dataset_and_graph_loader_stage1_pipeline [EXTRACTED 1.00]
- **Impact Engine Classification & Overlay Pipeline (IMPACT-RULES 1.0.0)** — impact_engine_service_run_impact_assessment, impact_engine_overlay_resolve_effective_statuses, impact_engine_classifier_classify_impact, impact_engine_gap_eval_evaluate_runtime_gaps, impact_engine_models_project_view [EXTRACTED 1.00]
- **ECO-1042 End-to-End Traceability Chain** — docs_source_docs_01_product_specification_ps_cf3018_rev_b, docs_source_docs_02_engineering_change_order_change_lines, docs_source_docs_03_label_content_specification_lcs_cf3018_rev_b, docs_source_docs_04_regulatory_traceability_matrix_requirements_and_trace_rows, docs_source_docs_05_label_configuration_matrix_eco_1042_test_oracle [EXTRACTED 1.00]
- **LabelOps Foundational ADR Architecture** — docs_decisions_adr_0001_revision_storage_and_baseline_manifest_adr_0001, docs_decisions_adr_0002_human_decisions_and_eco_lifecycle_adr_0002, docs_decisions_adr_0003_identity_and_relationship_naming_adr_0003, docs_decisions_adr_0004_neo4j_graph_model_adr_0004 [EXTRACTED 1.00]
- **FastAPI Lifecycle & Active-Request Drain Orchestration** — main_create_app, api_main_lifecyclecoordinator, api_main_lifecycleguardmiddleware, main__release_and_finalize, main_health_ready, api_main_shutdownstatus [EXTRACTED 1.00]
- **Cross-Tier /api/health/ready Proxy & 503 Shutdown Telemetry Contract** — vite_config_api_proxy, main_health_ready, main__shutting_down_ready_response, queryprovider_createappqueryclient, appshell_test_msw_health_ready [INFERRED 0.88]
- **Scope 5.1 Non-Auth In-Memory Actor Attribution & Backend RBAC Boundary** — actorprovider_actorprovider, actorprovider_actorattribution, appshell_appshell, main__check_basic_actor, main__authorize_actor, eslint_config_browser_storage_ban [INFERRED 0.85]
- **Shared HTTP client and normalized ApiError/Readiness transport pipeline** — frontend_src_shared_api_http_createapiclient, frontend_src_shared_api_http_apiclient, frontend_src_shared_api_errors_normalizeaxioserror, api_errors_apierror, frontend_src_shared_api_errors_parseretryafterseconds, frontend_src_shared_api_errors_parsereadinesspayload, frontend_src_shared_api_health_fetchreadiness [INFERRED 0.90]
- **Scope 5.1 modular view placeholders aligned with impactRunView query keys** — frontend_src_modules_artwork_verification_pages_artworkplaceholderpage_artworkplaceholderpage, frontend_src_modules_authoring_pages_authoringplaceholderpage_authoringplaceholderpage, frontend_src_modules_compliance_pages_complianceplaceholderpage_complianceplaceholderpage, frontend_src_modules_impact_engine_pages_impactengineplaceholderpage_impactengineplaceholderpage, frontend_src_modules_translation_pages_translationplaceholderpage_translationplaceholderpage, frontend_src_modules_workflow_pages_workflowplaceholderpage_workflowplaceholderpage, frontend_src_shared_api_querykeys_impactrunview [INFERRED 0.85]
- **Idempotency-Key generation and validation subsystem matching backend ASCII regex** — frontend_src_shared_api_idempotency_idempotencykeypattern, frontend_src_shared_api_idempotency_isvalididempotencykey, frontend_src_shared_api_idempotency_assertvalididempotencykey, frontend_src_shared_api_idempotency_sanitizeprefix, frontend_src_shared_api_idempotency_createidempotencykey, frontend_src_shared_api_idempotency_backend_key_parity, frontend_src_shared_api_idempotency_test_suite [INFERRED 0.90]
- **Domain Presentation Invariants (D12 / SYNTHETIC_PLACEHOLDER / AI_SUGGESTED / UNMAPPED_GAP)** — disclaimerbanner_disclaimerbanner, sourcestatusbadge_sourcestatusbadge, verificationbadge_verificationbadge, classificationbadge_classificationbadge, domainbadges_test_accessible_badges_suite [INFERRED 0.88]
- **ImpactRun & Module View Projection Contract Boundary (Pydantic <-> TypeScript)** — impactrun_impactrun, impact_engine_models_impactrun, views_moduleview, models_project_view, common_classification [INFERRED 0.90]
- **Governance & Decision API Request Schema Boundary** — governance_freezemanifestrequest, governance_buildgraphrequest, governance_linkreviewrequest, governance_findingdecisionrequest, governance_ccbdecisionrequest, governance_ecotransitionrequest, api_schemas_freezemanifestrequest, api_schemas_linkreviewrequest, api_schemas_ecotransitionrequest [INFERRED 0.90]

## Communities (132 total, 72 thin omitted)

### Community 0 - "Manifest & Build Stores"
Cohesion: 0.08
Nodes (66): _AppDeps, AppShutdownError, AppShutdownTimeoutError, _CloseTarget, _LifecycleCoordinator, _LifecycleGuardMiddleware, _release_and_finalize(), ShutdownStatus (+58 more)

### Community 1 - "PostgreSQL Row Models"
Cohesion: 0.13
Nodes (52): 0001_initial_schema.upgrade, 0002_impact_run_idempotency.upgrade, GovernanceConflictError, Effective-Status Overlay & High-Water Mark (G8, G7), AuditEventRow, Base, CcbDecisionRow, EcoLifecycleRow (+44 more)

### Community 2 - "Source YAML Documents"
Cohesion: 0.08
Nodes (40): _resolve_pinned_ref(), load_pinned_ref_model(), parse_link_review_ref(), _parse_manifest_pinned_doc(), resolve_pinned_link_status(), fixture_dir(), main(), main() (+32 more)

### Community 3 - "Document Validation Rules"
Cohesion: 0.06
Nodes (42): ADR-0003 Global Keys & Relationship Identity, change_line_key(), eco_key(), link_uid(), parse(), product_key(), product_token(), ref_key() (+34 more)

### Community 4 - "Pydantic Model Definitions"
Cohesion: 0.07
Nodes (46): _reject_whitespace_or_control(), Approval, Assessment, Baseline, _canonical_keys(), canonical_value(), ChangeHistoryEntry, ChangeLine (+38 more)

### Community 5 - "PostgreSQL Store Tests"
Cohesion: 0.08
Nodes (32): create_db_engine(), _set_sqlite_pragma(), PostgresAuditStore, test_impact_engine_end_to_end_live_dbs(), _isolated_pg_db(), _safe_url(), test_alembic_upgrade_head_on_clean_db_and_all_triggers(), test_pg_alembic_0001_upgrade_to_0002_and_check() (+24 more)

### Community 6 - "API Lifecycle Tests"
Cohesion: 0.08
Nodes (40): _setup_lifecycle_harness(), test_api_active_websocket_delays_shutdown_until_closed(), test_api_background_task_keeps_resources_alive_until_completion(), test_api_concurrent_shutdown_waiter_wakes_and_completes_when_primary_shutdown_fails(), test_api_create_app_rejects_contradictory_ownership_flags(), test_api_deferred_cleanup_dispatch_failure_and_cancellation_no_double_disposal_and_preserve_exc(), test_api_deferred_cleanup_does_not_block_event_loop(), test_api_deferred_cleanup_pre_entry_race_runs_exactly_once_and_preserves_exc() (+32 more)

### Community 7 - "API Contract & Auth Tests"
Cohesion: 0.06
Nodes (41): ActorAttribution / Non-Auth Contract, ActorProvider, useActorAttribution, App, AppShell, NAV_ITEMS, MSW /api/health/ready Mock Server, AppShell and Scope 5.1 Navigation Tests (+33 more)

### Community 8 - "Core Module Import Hub"
Cohesion: 0.07
Nodes (11): _check_basic_actor(), check_basic_human_actor(), _resolve_implementing_ps_path(), _canonical_props(), _clean(), _external_refs(), _json(), _prop() (+3 more)

### Community 9 - "Manifest Freeze & Baseline"
Cohesion: 0.23
Nodes (35): create_app(), init_schema(), Stage 1 Synthetic Dataset and Loader Pipeline, graph_checksum(), project(), traversal_data_from_projection(), baseline(), frozen() (+27 more)

### Community 11 - "Database Schema & Migrations"
Cohesion: 0.08
Nodes (15): ADR-0002: Append-Only Audit & Immutability Triggers, Append-Only Triggers (SQLite Verified, PostgreSQL Unverified), Docker Compose Services (neo4j, neo4j-test, postgres, postgres-test), ECO-1042 10-Step Workflow Verification, APPEND_ONLY_TABLES, ensure_append_only_triggers(), ensure_append_only_triggers_on_conn(), init_schema_on_conn() (+7 more)

### Community 12 - "Config & Schema Scripts"
Cohesion: 0.09
Nodes (19): _get_url(), run_migrations_offline(), run_migrations_online(), ConfigError, from_env(), _read_dotenv(), uri_is_local(), Environment Precedence (.env Fallback), PG URL Synthesis, Local Reset Guard & Neo4j TLS Fallback (+11 more)

### Community 13 - "Impact Engine Models"
Cohesion: 0.26
Nodes (18): fetch_traversal_data(), TraversalData, ArtworkRef, ChangeLineSummary, DeclaredVsComputed, ExcludedLink, ImpactFinding, ImpactRun (+10 more)

### Community 14 - "Graph Loader & Reconciler"
Cohesion: 0.15
Nodes (23): Build Lifecycle (LOADING / COMPLETE / FAILED), _batches(), build_id_for(), _check_label(), check_loader_version_compatible(), _check_type(), delete_build(), get_build() (+15 more)

### Community 15 - "Test Helpers & Overlays"
Cohesion: 0.17
Nodes (4): Six-Document Synthetic Source Contract, DocumentSet, Finding, Severity

### Community 16 - "Assessment Run Orchestration"
Cohesion: 0.13
Nodes (25): build_id_for, check_loader_version_compatible, delete_build, get_build_checked, load_build, read_back, reconcile_build_with_neo4j, verify_build (+17 more)

### Community 17 - "Resource Lifecycle Management"
Cohesion: 0.09
Nodes (6): _close_one(), _close_owned(), _get_lifecycle_limiter(), _http_scope_path(), shutdown_status(), _shutting_down_ready_response()

### Community 18 - "Impact Classification Rules"
Cohesion: 0.12
Nodes (24): Declared Impacts vs Computed Comparison, Impact Engine Preconditions (Hard Gates), Market Scope Disagreement (APPLIES_IN vs FOR_MARKET, MA-15), Active Label & Current Revision Scope Expansion, classify_impact(), _classify_link(), collect_judgement_links(), evaluate_runtime_gaps() (+16 more)

### Community 20 - "Graph Guard Tests"
Cohesion: 0.18
Nodes (9): BuildNotCompleteError, MissingBuildIdError, repo(), FakeDriver, FakeRecord, test_repository_refuses_incomplete_builds(), test_repository_refuses_unscoped_queries_and_injects_build_id(), test_repository_requires_a_build_id() (+1 more)

### Community 21 - "Source Document Architecture"
Cohesion: 0.12
Nodes (20): Document-Set Manifest, Per-Variant Parameter Values (D13), Product Specification (PS-CF3018), PS Validation Rules (PS-01 to PS-08), Validated Change Event Contract, ECO Validation Rules (ECO-01 to ECO-09) and Negative Cases, Engineering Change Order (ECO-1042), LCS Derivation Types (DIRECT_VALUE, CONDITIONAL, INDIRECT) (+12 more)

### Community 22 - "Projection Test Suite"
Cohesion: 0.15
Nodes (12): rels(), test_1_product_variant_parameter_chain(), test_2_eco_proposes_change_to_sterilization_method(), test_3_label_elements_derived_from_sterilization(), test_4_requirements_satisfied_by_elements_per_market(), test_5_revisions_contain_elements_and_supersede(), test_6_configurations_are_fully_linked(), test_7_every_node_and_relationship_carries_evidence() (+4 more)

### Community 23 - "Candidates & Gaps Queries"
Cohesion: 0.15
Nodes (11): Stage 1 Non-Classification Boundary (No Impact Engine), ADR-0002 Human Decision Authority, SRC-RULES 1.0.0 Stage 1 Validation Ruleset, Candidate, CandidateReport, find_candidates(), _proposed_content(), find_gaps() (+3 more)

### Community 24 - "Label & Variant Entities"
Cohesion: 0.20
Nodes (19): ECO-1042 CHG-01 (PARAM-STERIL-METHOD: EO -> RADIATION), LBL-CARTON-001/REV-C (CURRENT EU Unit Carton, ART-SYN-0101), LBL-IFU-001/REV-D (CURRENT IFU EN/DE, ART-SYN-0301), LBL-IFU-002/REV-A (CURRENT IFU FR, ART-SYN-0302), LBL-IFU-003/REV-B (CURRENT IFU US EN, ART-SYN-0303), LE-011 (Sterilization statement), LE-012 (Single-use statement), LE-013 (Expiry date) (+11 more)

### Community 25 - "Frontend Error Handling"
Cohesion: 0.16
Nodes (17): ApiError, AsyncStatePanel, ApiErrorKind, extractMessagesAndValidation, isApiError, isReadinessChecks, isRecord, normalizeAxiosError (+9 more)

### Community 26 - "Governance & W-05 Tests"
Cohesion: 0.24
Nodes (16): _authorize_actor(), verify_ref_actor(), verify_w05_implementation(), copy_data_root(), ps_c_payload(), test_store_record_eco_transition_enforces_w05_directly(), _pinned_ref(), test_load_pinned_ref_model_ignores_newer_ref_files_on_disk() (+8 more)

### Community 27 - "Synthetic Document Set"
Cohesion: 0.26
Nodes (17): Baseline Manifest MAN-ce8cb2aedaa7c8fa, Validation Ruleset SRC-RULES 1.0.0, Synthetic Data Overview (README), ECO-1042@A (Change sterilization method of CF-3018 from EO to radiation), LCM-CF3018@A (Label Configuration Matrix), LCS-CF3018@B (Label Content Specification), CF-3018 (CardioFlow Coronary Stent), PS-CF3018@B (Product Specification) (+9 more)

### Community 29 - "Neo4j Loader Tests"
Cohesion: 0.23
Nodes (13): baseline_build(), q(), test_1_product_variant_parameter(), test_2_eco_change_line(), test_3_derived_from_with_statuses(), test_4_satisfied_by_per_market(), test_5_current_revisions_and_supersession(), test_6_configurations_fully_linked() (+5 more)

### Community 30 - "Domain Badge Components"
Cohesion: 0.17
Nodes (15): CLASSIFICATION_STYLES, ClassificationBadge, cn, Classification, EffectiveStatus, isAiSuggestedOrigin, RequirementSourceStatus, ReviewStatusBasis (+7 more)

### Community 31 - "ADRs & Consistency Records"
Cohesion: 0.17
Nodes (15): Source Document Consistency Report (70081dc), CR-01 Unpinned Impact Run Inputs, CR-02 Revision Cascade Invalidation, CR-03 Mutable State in Immutable Revisions, Unresolved Human Decisions D1–D13, MA-15 Partial Classification Resolution, MA-17 Deferred Impact Report Contract, Consistency Report Resolution Record (+7 more)

### Community 32 - "EU Market Configuration"
Cohesion: 0.20
Nodes (14): Info Rule LCM-08 (Translation Notes), Validation Rule V-11 (GAP:V-11:RTM-CF3018@A#REQ-SYN-004/MKT-EU), Validation Rule V-13 (GAP:V-13:LCM-CF3018@A#CFG-008), CFG-001 (EU EN Carton), CFG-002 (EU DE Carton), CFG-007 (EU DE IFU), CFG-008 (EU FR IFU, planned V-13 gap), LANG-de (German) (+6 more)

### Community 33 - "Markets, Languages & Defects"
Cohesion: 0.19
Nodes (14): Validation Rule SCHEMA (Missing Packaging Error), CFG-004 (EU EN Pouch), CFG-005 (US EN Pouch), CFG-006 (EU EN IFU), CFG-009 (US EN IFU), LBL-POUCH-001/REV-B (CURRENT Pouch Label, ART-SYN-0201), LANG-en (English), MKT-US (United States) (+6 more)

### Community 34 - "Neo4j Graph Design"
Cohesion: 0.17
Nodes (13): ADR-0004 (Neo4j Graph Model), Build-Partitioned Graph (Decision G1), PostgreSQL / Neo4j Build Reconciler, Neo4j Unique Constraints and Indexes (Decision G2), DocumentRevision Node (Decision G4), Graph Checksum, Graph Validation Suite (G-01 to G-12), GraphBuild Marker Node (+5 more)

### Community 36 - "Manifest Freeze Helpers"
Cohesion: 0.18
Nodes (7): compute_manifest_id(), freeze(), defect_spec(), read_set(), unchecked_manifest(), test_def01_missing_trace_row_is_absent_from_the_projection(), test_freeze_matches_loadability()

### Community 37 - "Assessment Orchestration Tests"
Cohesion: 0.22
Nodes (11): _FakeNeo4jDriver, db_engine, test_ma15_unverified_trace_row_and_market_mismatch_warnings, test_mutations_mut01_and_mut02_link_reviews, test_run_impact_assessment_idempotency_replay_conflict_and_failure_release, test_run_impact_assessment_reconciles_loading_and_preserves_complete_on_outage, test_run_impact_assessment_rejects_eco_cancelled_during_neo4j_traversal, test_run_impact_assessment_rejects_incompatible_and_corrupted_complete_build (+3 more)

### Community 38 - "HWM & Concurrency Tests"
Cohesion: 0.20
Nodes (12): Effective Status Overlay & High-Water Mark (Decision G8), test_concurrent_sqlite_eco_transitions_exactly_one_wins, test_record_link_review_isolates_latest_status_per_canonical_link, test_runtime_gap_opens_when_trace_row_is_rejected_by_review, _isolated_pg_db, test_pg_concurrent_build_reconciliation_and_complete_protection, test_pg_concurrent_decision_operations_preserve_lifecycle_invariants, test_pg_concurrent_duplicate_link_review_rejected_under_hwm_lock (+4 more)

### Community 40 - "Defect Fixture Tests"
Cohesion: 0.18
Nodes (4): defect_ids(), test_all_four_defects_exist(), test_defect_produces_expected_findings(), walk()

### Community 42 - "Finding Result Models"
Cohesion: 0.20
Nodes (6): gap_id(), _gap_finding_from_runtime(), errors(), gap_id(), gaps(), infos()

### Community 43 - "Graph Model ADRs"
Cohesion: 0.17
Nodes (12): CR-04 Unmodeled Label, Revision, and Configuration, ADR-0003 Entity Identity and Relationship Naming, Canonical 17 Graph Relationships, Product-Scoped Global Keys and External Refs, Separated Label, LabelRevision, and LabelConfiguration Model (D5), Unique Link Identity Tuple, ADR-0004 Neo4j Graph Model, GraphBuild and DocumentRevision Build Metadata Nodes (+4 more)

### Community 44 - "Architecture Principles ADRs"
Cohesion: 0.18
Nodes (11): ADR-0001, ADR-0002, ADR-0003, Modular Monolith Module Boundaries, Neo4j Dependency Graph, PostgreSQL System of Record, Revision Carry-Over Policy (Decision G7), Sourced Relationships Catalogue (+3 more)

### Community 45 - "Impact Engine Spec & ADRs"
Cohesion: 0.22
Nodes (11): ADR-0001: Revision Storage and Baseline Manifest, ADR-0002: Human Authorization and Append-Only Audit, ADR-0004: Neo4j Graph Model, ADR-0005: Interim File-Based Manifest and Build Record, Immutable Content-Derived JSON Manifest (MAN-<hash>.json), Decision G10: Impact Ruleset Versioning, Decision G9: Build Retention Policy, Decision S7: Graph Checksum Scope (+3 more)

### Community 46 - "Impact Report Contract"
Cohesion: 0.27
Nodes (10): ImpactFinding Item Shape, ImpactRun Canonical Schema (MA-17), Decision D12: Mandatory Impact Report Disclaimer, project_view(), Module View: Artwork Verification, Module View: Authoring, Module View: Compliance, Module View: Translation (+2 more)

### Community 49 - "Requirements & Trace Rows"
Cohesion: 0.20
Nodes (10): Validation Rule REF-01 (Duplicate Source Error), SRC-SYN-001 (Synthetic Regulatory Source), USR-SYN-06 (REGULATORY_AFFAIRS_SPECIALIST), REQ-SYN-001 (STERILITY: indicate sterilization method), REQ-SYN-002 (SINGLE_USE: indicate single use), REQ-SYN-003 (EXPIRY: show expiry date), Trace Rows ROW-001..ROW-004 (REQ-SYN-001 -> LE-010, LE-011), Trace Rows ROW-009..ROW-010 (REQ-SYN-003 -> LE-013) (+2 more)

### Community 50 - "Baseline Content & Oracle"
Cohesion: 0.22
Nodes (10): Effective Link Status vs Document Release, PS-CF3018 Revision B Baseline Content, ECO Change Lines and Declared Impacts, LCS-CF3018 Revision B Demo Content, RTM Market Language Scope, Regulatory Traceability Matrix (RTM-CF3018), Requirements and Market-Scoped Trace Rows (SATISFIED_BY), ECO-1042 Expected Impact Test Oracle (+2 more)

### Community 51 - "Module View Queries"
Cohesion: 0.24
Nodes (10): artwork-verification module barrel, ArtworkPlaceholderPage, authoring module barrel, AuthoringPlaceholderPage, translation module barrel, TranslationPlaceholderPage, workflow module barrel, WorkflowPlaceholderPage (+2 more)

### Community 52 - "Impact Engine Principles"
Cohesion: 0.22
Nodes (9): Decision G5: Proposed Graph Additions, ECO-1042 Impact Traversal Pipeline, Missing-Link Handling & Validation Gaps, Domain Node Catalogue, CODE Decides Scope Principle, Immutable Impact Runs Principle, Impact Engine (O-4), No Silent Gaps Principle (+1 more)

### Community 53 - "Axios Error Normalizers"
Cohesion: 0.53
Nodes (8): extractMessagesAndValidation(), isApiError(), isReadinessChecks(), isRecord(), normalizeAxiosError(), parseReadinessPayload(), parseRetryAfterSeconds(), readHeaderCaseInsensitive()

### Community 54 - "Manifest Persistence Tests"
Cohesion: 0.31
Nodes (6): read_manifest(), write_manifest(), test_baseline_manifest_id_is_content_derived_and_stable(), test_manifest_paths_are_relative_posix(), test_tampered_manifest_id_is_rejected(), test_write_never_overwrites_with_different_content()

### Community 55 - "Module View Types"
Cohesion: 0.22
Nodes (9): D12 Verbatim Disclaimer Invariant (renders exact backend disclaimer only when provided), DisclaimerBanner, ImpactRun, ArtworkView, AuthoringView, ComplianceView, ModuleViewBase, TranslationView (+1 more)

### Community 56 - "Readiness Query Hook"
Cohesion: 0.25
Nodes (8): Backend 503 readiness and graceful shutdown contract, fetchReadiness, mapResponseToSnapshot, ReadinessSnapshot, useReadinessQuery, 503 readiness mapping test, queryKeys, queryKeys.readiness

### Community 57 - "Store Integration Tests"
Cohesion: 0.25
Nodes (8): db_engine, test_append_only_triggers_block_update_and_delete, test_build_reconciler_repairs_loading_state, test_build_reconciliation_invariants_active_protection_and_verified_evidence, test_build_store_pins_loader_version_strictly, test_decisions_and_required_impact_run_enforce_under_impact_assessment, test_eco_workflow_enforces_w01_and_w02_gates, test_manifest_import_and_roundtrip

### Community 59 - "Idempotency Key Pattern"
Cohesion: 0.48
Nodes (7): assertValidIdempotencyKey, Backend _IDEMPOTENCY_KEY_RE printable ASCII parity rationale, createIdempotencyKey, IDEMPOTENCY_KEY_PATTERN, isValidIdempotencyKey, sanitizePrefix, idempotency.test.ts key constraint suite

### Community 60 - "Sterilization Symbols & Labels"
Cohesion: 0.33
Nodes (6): ECO-1042 Declared Impact on LE-010, CFG-003 (US EN Carton), LBL-CARTON-002/REV-B (CURRENT US Unit Carton, ART-SYN-0102), LE-010 (Sterilization symbol), SYM-SYN-STERILE-EO (Ethylene oxide symbol), SYM-SYN-STERILE-R (Irradiation symbol)

### Community 61 - "REF RBAC & Workflow Gates"
Cohesion: 0.33
Nodes (6): ECO Approval Gate (D9), ECO Workflow Rules (W-01 to W-05), Manifest-Pinned REF Actor Identity, human_only Flag, Whitespace Guard & Operation RBAC, W-05 Implementing Product Specification Gate (APPROVED -> IMPLEMENTED), Shared Test Fixtures, Unchecked Manifest Builder & PS-CF3018@C Payload Factory, Unit Suite: REF Actor RBAC, W-05 Implementing PS & Link Review Integrity

### Community 62 - "Auth & Validation API Tests"
Cohesion: 0.33
Nodes (6): compliance module barrel, CompliancePlaceholderPage, impact-engine module barrel, ImpactEnginePlaceholderPage, FastAPI 422 validation detail contract, 403 AI actor and 422 Pydantic validation test

### Community 63 - "Idempotency Key Functions"
Cohesion: 0.70
Nodes (4): assertValidIdempotencyKey(), createIdempotencyKey(), isValidIdempotencyKey(), sanitizePrefix()

### Community 65 - "Public Env Guardrail"
Cohesion: 0.40
Nodes (5): env, parsePublicEnv, PUBLIC_ENV_SCHEMA, Public Env Secret Guardrail (blocks sensitive VITE_* secret leakage), parsePublicEnv test suite

### Community 66 - "Docker Compose Services"
Cohesion: 0.40
Nodes (5): Docker Compose Services Configuration, Neo4j 5.26 Community Service (neo4j), Neo4j Test Service (neo4j-test), PostgreSQL + pgvector Service (postgres), PostgreSQL + pgvector Test Service (postgres-test)

### Community 67 - "Build Reconciliation API Tests"
Cohesion: 0.50
Nodes (5): _prepare_verified_repo, POST /graph/builds, GET /graph/builds/{build_id}/candidates, GET /graph/builds/{build_id}/gaps, test_api_build_reconciliation_on_builds_impact_candidates_and_gaps

### Community 69 - "Superseded Revision Defect"
Cohesion: 0.50
Nodes (4): Validation Rule LCM-05 (Superseded Revision Error), LBL-CARTON-001/REV-B (SUPERSEDED, ART-SYN-0101), DEF-02 (Outdated revision reference: CFG-002 -> REV-B), DEF-02 Overlay LCM-CF3018@A.yaml (CFG-002 uses SUPERSEDED REV-B)

### Community 71 - "Effective Status Resolver"
Cohesion: 0.67
Nodes (3): StatusBasisEntry, resolve_effective_statuses(), StatusBasisEntry

## Ambiguous Edges - Review These
- `LE-014 (Storage statement)` → `PARAM-STERIL-METHOD (Sterilization method: EO, DHF-SYN-0007)`  [AMBIGUOUS]
  data/synthetic/source-docs/LCS-CF3018@B.yaml · relation: conceptually_related_to

## Knowledge Gaps
- **202 isolated node(s):** `0001_initial_schema.downgrade`, `0002_impact_run_idempotency.downgrade`, `Governance Module Prototype Security Boundary`, `Stage 1 Non-Classification Boundary (No Impact Engine)`, `Strict Frozen Pydantic v2 Request Contracts (extra=forbid & MAN-Hash Regex)` (+197 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 396 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **72 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Scope 3 Manifest-Pinned Link Review EvidenceRef & Initial Status Resolution` connect `Synthetic Document Set` to `Source YAML Documents`, `REF RBAC & Workflow Gates`?**
  _High betweenness centrality (0.090) - this node is a cross-community bridge._
- **Are the 103 inferred relationships involving `Manifest` (e.g. with `_AppDeps` and `AppShutdownError`) actually correct?**
  _`Manifest` has 103 INFERRED edges - model-reasoned connections that need verification._
- **What connects `0001_initial_schema.downgrade`, `0002_impact_run_idempotency.downgrade`, `Governance Module Prototype Security Boundary` to the rest of the system?**
  _202 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Manifest & Build Stores` be split into smaller, more focused modules?**
  _Cohesion score 0.07770419426048565 - nodes in this community are weakly interconnected._
- **Why does `EvidenceRef` connect `Source YAML Documents` to `Manifest & Build Stores`, `PostgreSQL Row Models`, `Document Validation Rules`, `Manifest Freeze & Baseline`, `Synthetic Document Set`?**
  _High betweenness centrality (0.084) - this node is a cross-community bridge._
- **Are the 85 inferred relationships involving `PostgresBuildStore` (e.g. with `_AppDeps` and `AppShutdownError`) actually correct?**
  _`PostgresBuildStore` has 85 INFERRED edges - model-reasoned connections that need verification._

### Low-confidence Hints
_AMBIGUOUS edges — the extractor was unsure. Verify before acting on these._

- **What is the exact relationship between `LE-014 (Storage statement)` and `PARAM-STERIL-METHOD (Sterilization method: EO, DHF-SYN-0007)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._