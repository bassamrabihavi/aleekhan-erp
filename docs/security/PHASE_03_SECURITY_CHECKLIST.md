# PHASE_03 security checklist (step 03.7)

Baseline: `handoff/05_SECURITY/SECURITY_BASELINE_FA.md` (OWASP ASVS 5.0.0 as review reference - **not a claim of
certification**). PHASE_03 scope: DXF artifacts and the sandboxed extraction (ENG-01, T12, T14), die candidates and
triage, the legacy die tracker and its links (DEC-007), dies / die codes / the die-code rule with its golden run
(DEC-008, DEC-069, DEC-071), cliches and cliche conflicts (DEC-009), jigs, skiving plans, engineering change
requests, technical packages (release locked until PHASE_04, DEC-063), tool fabrication (Supply) and the toolroom
(DEC-064), the tool location projection consumer (REV-0337), the server-side tracker / cliche imports (DEC-072),
the DXF extraction job runner and its retry (DEC-073); matrix v3.2 (DEC-062 + amendment, DEC-073); pages 7-14, 17.
No deployment server yet (DEC-045 A): deployment items stay OPEN with their owner named, as in the PHASE_01 /
PHASE_02 checklists.

Status values: **DONE** (evidence exists), **PARTIAL** (part done, rest named), **OPEN** (gap, listed in the
03.7 report), **CARRIED** (unchanged since `docs/security/PHASE_02_SECURITY_CHECKLIST.md`, which the employer
accepted with conditions on 2026-11-17), **PROVISIONAL** (rests on a DEC-068 default decision; a later employer
answer wins).

Evidence paths are repository files. `tests/` = `backend/platform_core/tests/`; `logs/` =
`reports/phase-03/step-7/logs/` (redacted; written by the 03.7 runs). The test runs, counts and measured numbers
are in the 03.7 report and its logs.

## 0. Threat analysis of the PHASE_03 surfaces (STRIDE, delta to `THREAT_MODEL_DELTA_00.6_00.7.md`)

| Surface | Threat | Control in place | Evidence | Residual |
|---|---|---|---|---|
| DXF upload + parse (page 7, `dxf.register_dxf_artifact`, `dxf_parse`) | malicious / oversized file, parser DoS (entity bomb), parser exploit, tampered stored bytes, guessing units | upload allow-list + content check (DEC-053), QUARANTINED until the scanner marks CLEAN, only CLEAN `dxf` revisions register; the parse is pure (no DB, no file write, no network, no legacy code), runs outside any transaction with T14 limits (64 MiB, 250 000 entities, 120 s wall time - TECHNICAL DEFAULT); the stored bytes are re-hashed against the artifact (`SOURCE_HASH_MISMATCH`), the parser version and the header unit are re-checked; a failure publishes nothing (T12) and stores a stable code only; `$INSUNITS` read, never assumed | `test_phase03_engine_pure.py::test_parser_limits_are_enforced`, `::test_parser_refuses_unreadable_bytes_with_a_stable_code`, `::test_parser_never_proposes_a_code_and_summary_is_counts_and_hashes_only`; `test_phase03_engine_services.py::test_dxf_register_refuses_unclean_or_other_upload_types`, `::test_extraction_run_publishes_candidates_only_on_success_and_never_a_code`; `test_phase03_integration_jobs.py::test_permanent_errors_are_not_retried` | the parse runs in the app process (thread time limit), not an OS-level sandbox (separate worker / container) - OPEN with the Celery worker of ADR-001 (6.4); ClamAV on the server: PHASE_01 checklist (CARRIED) |
| DXF job runner (`run_dxf_extractions`, job type `dxf_extraction`) | crashed runner leaves RUNNING forever, double execution, retry storm, information leak in errors | one job run per extraction run (task key `dxf_extraction:<run id>`, idempotent: a second runner skips); stale RUNNING -> `RUN_STALE` after the lease; loader retries only on transient I/O (3, backoff capped at 10 s); monitoring `DXF_RUN_STALE` / `DXF_QUEUE_BACKLOG`; counts and codes only in output; runs as the least-privilege DB role | `test_phase03_integration_jobs.py` (all), `test_phase03_step7_ops.py::test_queue_backlog_stale_running_failure_and_retry_are_monitored`; `ops/db/roles_check.sh` ("tracker import + DXF extraction run as the app role", `logs/12_ops.log` (roles check section)) | no scheduler in the app (systemd timer, 6.3 CARRIED) |
| DXF retry (DEC-073 (a) PROVISIONAL, `retryExtractionRun`) | unauthorised re-queue, unbounded re-runs, rewriting a failed run's evidence | `engineering.extraction_run.retry` = engineering_approver only (matrix v3.2), If-Match + Idempotency-Key, max 3 attempts (DB CHECK), one re-queue per failed run (unique `retry_of`), the FAILED run is never changed (guard trigger), audit + event `engineering.extraction_run.requeued`; reverse of 0038 refused once attempt 2 exists (no silent delete) | `test_phase03_dec071_dec073.py::TestRetryEngine` (4 tests), `::test_http_retry_extraction_run_matrix_if_match_replay_and_limit`; `test_phase03_step7_privacy.py` (retry walk); `test_phase03_step7_ops.py::test_rev0362_*`; rehearsal scenario E (`logs/12_ops.log` (rehearsal section)) | **open employer question: does the retry need fresh MFA?** Today: no MFA flag (the decision text says "audited"); one flag + matrix bump if yes (pinned by `test_phase03_step7_privacy.py::test_scope_covers_every_phase03_operation`) |
| Die-code rule writes (DEC-071 (b) PROVISIONAL: create / golden run / activate) | a rule activated without proof, the same person creating and activating, golden rows forged by the caller | three operations of `engineering.die_code.issue` (engineering_approver only) with fresh MFA; creator != activator (engine `ACTIVATOR_IS_MAKER` + DB CHECK); the golden run names an APPLIED tracker batch only (no caller rows, REV-0334) whose SHA-256 equals the rule's source hash; activation needs every formula row matched and nothing skipped (DB CHECK of 0037) | `test_phase03_dec071_dec073.py::test_http_die_code_rule_create_golden_activate_mfa_two_person_and_replay`; `test_api_phase03_contract.py::test_die_code_rule_writes_are_the_dec071_mfa_operations_and_never_take_golden_rows`; `test_phase03_schema.py::test_die_code_rule_activation_needs_full_golden_run_by_another_user`; `test_phase03_step7_privacy.py::test_mfa_operations_need_a_fresh_step_up_for_every_holder_role` | DEC-069 private golden evidence (1049/1049) has no committed log yet (REV-0361, Gate precondition, needs the work machine) |
| Tracker / cliche imports (DEC-072 (a) PROVISIONAL: console only) | path traversal / repo files, swapped file, macro execution, password leak, destructive overwrite, partial apply, reading person columns | path outside the repository, SHA-256 pinned before load and after the read, size cap 64 MiB, `read_only` / `data_only` / `keep_vba=False` / `keep_links=False` (macros never run), password only from `ALEEKHAN_SRC_PASSWORD` (never an argument, never printed), only the named columns are read («چک کننده» and «توضیحات» never), whole apply or nothing with retries, re-import = no-op, a different reading -> conflict item, never an overwrite | `test_phase03_integration_imports.py::test_tracker_file_guards`, `::test_tracker_dry_run_then_apply_is_idempotent_and_never_overwrites`, `::test_a_newer_tracker_never_overwrites_the_registry`, `::test_tracker_apply_failure_rolls_back_and_can_be_applied_again`, `::test_cliche_import_conflict_queue_and_no_destructive_overwrite`; `test_phase03_step7_pii.py::test_raw_private_content_never_leaves_its_place` (encrypted book, person / notes / image columns found nowhere) | no browser upload (by decision); operator rule "own account only" (`docs/ops/JOB_MONITORING.md` runbook) |
| Outbox dispatcher + projection consumer (REV-0337) | lost / duplicated delivery, poison event blocking an aggregate, read model drift, consumer writing another module's tables | claim with lease + recovery, exponential backoff + jitter, DEAD_LETTER + compensation record per consumer, inbox dedupe, per-aggregate ordering; the consumer only rebuilds `engineering_tool_location_projection` from toolroom copies (toolroom no longer writes it); `--rebuild-projection` repair; dead letters are `critical` in monitoring | `test_phase03_integration_jobs.py::test_dead_lettered_projection_event_records_compensation_and_rebuild_repairs`, `test_phase03_step7_ops.py::test_dead_lettered_projection_event_is_critical_counted_and_compensated`; `test_perf_phase03.py::test_perf_outbox_dispatcher_drain` (`logs/perf_phase03.json`) | in-process consumer until the broker / worker of ADR-001 |
| Job runner under least privilege | runtime role needing owner rights (pressure to run as owner) | every PHASE_03 command runs as the app role in the roles check; **03.7 fix**: the job lifecycle locked the reviewed `platform_job_definition` catalogue with `FOR UPDATE` (needs UPDATE, revoked from the app role) - every job start / finish, also the PHASE_01 housekeeping jobs, failed as the app role; `jobs.service._lock` now locks the job run row only | `ops/db/roles_check.sh` ("app: manage.py run_housekeeping", "tracker import + DXF extraction run as the app role"; failed before the fix, `logs/12_ops.log` (roles check section)) | - |

## 1. Identity, authorization, approvals

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Deny by default, every PHASE_03 operation x every seeded role, exactly per matrix v3.2 | DONE | `tests/test_phase03_step7_privacy.py::test_every_role_gets_exactly_the_operations_the_matrix_grants` (20 seeded roles x 112 operations: 403 `ACCESS_DENIED` without the grant, never 401 / `ACCESS_DENIED` with it, never 500, every response validated against the contract); the matrix comes from the seed: `::test_migrated_grants_equal_the_seed_constants` (migrated DB == 0033 + 0038 constants; 0036 pinned separately; every role's `matrix_version`); `test_api_phase03_contract.py::test_employee_has_no_phase03_access`, `::test_management_viewer_never_writes` |
| 1.2 | Permission matrix approved and equal to the seed (v3.0 DEC-062, v3.1 amendment 2026-12-15, v3.2 DEC-073 PROVISIONAL) | DONE / PROVISIONAL (v3.2) | `docs/security/PERMISSION_MATRIX_DRAFT.md` sections 9-11; `test_api_phase03_contract.py::test_seeded_phase03_permissions_equal_the_operations_and_mfa_flags`; `test_phase03_migrations.py` (0033 / 0036 / 0038 round trips) |
| 1.3 | Fresh MFA for every engineering business approval, the current-DXF approval, the die-code issue (incl. the DEC-071 rule writes) and the Commercial artwork approval | DONE | `test_phase03_step7_privacy.py::test_mfa_operations_need_a_fresh_step_up_for_every_holder_role` (26 operations x their holder roles = 43 cases, 3 holder roles -> 401 `MFA_REQUIRED`); `test_api_phase03_contract.py::test_business_approvals_require_fresh_mfa_and_permissions_share_the_flag` |
| 1.4 | DXF retry (DEC-073 (a)) without MFA - open question | PROVISIONAL / OPEN question | pinned by `test_phase03_step7_privacy.py::test_scope_covers_every_phase03_operation`; employer question "retry requires MFA?" (section 7) |
| 1.5 | Maker-checker on every PHASE_03 business approval (die / cliche / jig / skiving revisions, change decide, package approve, fabrication approve, die-code rule activation); DEC-029: the registrant may approve his own current DXF | DONE | DB CHECKs of 0031 + engine: `test_phase03_schema.py::test_revision_maker_checker_frozen_content_and_current_revision`, `::test_fabrication_request_names_an_approved_revision_and_is_decided_by_another_user`, `::test_die_code_rule_activation_needs_full_golden_run_by_another_user`, `::test_dec029_one_current_approved_per_style_revision_and_purpose_self_approval_allowed`; HTTP `test_api_phase03_flows.py::test_die_revision_maker_checker_owner_exception_and_412` |
| 1.6 | Admin != business approval; owner decides directly only on the 13 DEC-056 / 057 / 062 pairs; "only" answers of DEC-062 (issue, artwork approval, release have one holder each) | DONE | DB guard `ck_role_technical_no_business_approval` (0033: 13 pairs); `test_phase03_step7_privacy.py::test_migrated_grants_equal_the_seed_constants` (single holders) |
| 1.7 | Per-record scope (BOLA / IDOR): unknown / out-of-scope ids answer 404 | DONE | `test_api_phase03_contract.py::test_unknown_record_is_404_never_500`, `::test_every_phase03_operation_needs_session_and_a_decided_permission` (404 on every `{id}` operation); `test_api_phase03_flows.py::test_record_scope_outside_global_is_404_and_empty_lists` |
| 1.8 | Console commands: imports under the operator's own account; nothing approves from the console | DONE (CARRIED rule) | `import_die_tracker` / `import_cliche_book` write LEG evidence only, no approval path; die-code rule activation only over HTTP with MFA (DEC-071); runbook `docs/ops/JOB_MONITORING.md` "Runbook: PHASE_03 commands" |
| 1.9 | Emergency (break-glass) access | OPEN (CARRIED, before production, DEC-054 A) | PHASE_02 checklist 1.11 |

## 2. Personal data, confidentiality, redaction

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1 | Raw private content stays in its own columns; workbook password, file paths, person / notes columns never stored or printed; DXF / golden outputs are counts + hashes | DONE | `tests/test_phase03_step7_pii.py::test_raw_private_content_never_leaves_its_place` (encrypted synthetic tracker via the console, cliche book, two DXF runs, an HTTP retry with idempotent replay, list reads; then every row of every public table via `row_to_json`, every log record and every console output: password / private directory / person / notes / image markers found nowhere; die name, brand, DXF text and file names only in their evidence columns; none in audit, outbox, idempotency, job runs, conflict items; the parse summary has only count / hash keys) |
| 2.2 | Outbox payloads S1 only (ids, statuses, counts), schemas closed; audit values without file names | DONE | `engine/events.py` PHASE_03 specs; `tests/golden/event_catalogue.golden.json`; same PII test (no marker in `platform_outbox_event` / `platform_audit_event`) |
| 2.3 | No real factory data in the repository (DEC-060 / DEC-046, R-38); private golden runs print counts and hashes only | DONE | synthetic only («ساختگی», die prefix 9999, codes `SYN…`); `devtools/phase03_workbooks.py`, `devtools/phase03_drawings.py` write to temp dirs outside the repo; `test_phase03_golden_harness.py` / `test_phase03_golden_import.py` skip without `ALEEKHAN_PRIVATE_DIR` (never faked); secret scan `logs/11_security.log`, `logs/secret_scan.json` |
| 2.4 | Cliche counts never per brand (C-97) | DONE (CARRIED from 03.4) | `api/phase03/eng_views.py::ClicheCountsView` (generic counts only, contract schema `ClicheCounts`); `test_api_phase03_flows.py::test_cliche_conflict_keep_as_separate_and_customer_artwork_is_commercial_only` (page-11 counts) |
| 2.5 | HTTPS / TLS, CSP, encrypted backups | OPEN / PARTIAL (CARRIED) | PHASE_02 checklist 2.8 - staging server (DEC-042, DEC-045 A) |

## 3. Data integrity of PHASE_03 identifiers and evidence

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1 | 14-digit die codes are text (`varchar(14)` + regex), leading zeros kept, never numeric; cliche codes are not 14-digit codes | DONE | `test_phase03_schema.py::test_phase03_timestamps_are_timestamptz_and_codes_are_varchar14`; `test_phase03_engine_pure.py::test_build_and_parse_die_code_keep_leading_zeros_as_text`; `test_api_phase03_contract.py::test_die_codes_are_code14_and_cliche_codes_are_not`, `::test_no_phase03_schema_types_a_code_or_dimension_as_a_number` |
| 3.2 | Die code never auto-issued; issue only under an ACTIVE rule; one code per reuse key under concurrency; legacy codes never corrected | DONE | `test_phase03_schema.py::test_die_code_is_refused_without_an_active_rule_and_equals_its_segments`, `::test_legacy_codes_keep_their_exception_and_are_never_corrected`; races `test_phase03_engine_races.py::test_parallel_issues_for_one_reuse_key_give_exactly_one_code`, `::test_parallel_issues_with_one_idempotency_key_return_the_same_code`, `::test_parallel_raw_inserts_for_one_reuse_key_hit_the_unique_index` |
| 3.3 | Cliche conflict blocks (DEC-009): same code, different data -> DISPUTED variants + one conflict, never an overwrite | DONE | `test_phase03_schema.py::test_cliche_duplicates_are_kept_as_disputed_variants_and_only_active_codes_are_unique`; `test_api_phase03_flows.py::test_cliche_conflict_keep_as_separate_and_customer_artwork_is_commercial_only`; `test_phase03_integration_imports.py::test_cliche_import_conflict_queue_and_no_destructive_overwrite` |
| 3.4 | Toolroom quantities and sequences race-safe (receipts within the request, contiguous promise / movement seq) | DONE | `test_phase03_engine_races.py` (receipts, promises, movements: engine and raw DB) |
| 3.5 | Append-only evidence (variants, follow-ups, promises, receipts, movements, inspections, artwork decisions) and no hard delete | DONE | 0031 triggers + `ops/db/grants.sql`; **REV-0324**: `ops/db/roles_check.sh` PHASE_03 section (every table probed as the app role, consistency check trigger <-> privilege; `logs/12_ops.log` (roles check section), `logs/roles/roles_check.json`) |
| 3.6 | Package release locked until PHASE_04 (DEC-063) | DONE (CARRIED from 03.2 / 03.4) | `test_phase03_schema.py::test_package_release_is_refused_in_phase03_and_placeholders_name_phase04`; `test_api_phase03_flows.py::test_package_release_is_locked_and_change_impact_marks_at_risk_undecided` |
| 3.7 | Optimistic concurrency and idempotency on every PHASE_03 write; rate limits | DONE | `test_api_phase03_contract.py::test_every_write_requires_an_idempotency_key`, `::test_every_versioned_write_requires_if_match`; `test_api_phase03_flows.py::test_rate_limit_per_principal_on_phase03_endpoints` |
| 3.8 | Audit + outbox in the same unit of work for every PHASE_03 write; chain verifies after restore | DONE | engine `record(...)` helpers (`engineering/common.py`); `ops/backup/drill.sh` ("audit hash chain verifies after restore", `logs/12_ops.log` (drill section)) |

## 4. Import and parse safety

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | Workbook pinned by SHA-256, path outside the repository, size cap, macros never run | DONE | `test_phase03_integration_imports.py::test_tracker_file_guards`; `engineering/legacy_import.py` (`read_source_file`, `open_workbooks`: `read_only`, `data_only`, `keep_vba=False`, `keep_links=False`) |
| 4.2 | Never overwrite; re-import idempotent; whole apply or nothing; dry run keeps nothing | DONE | `test_phase03_integration_imports.py::test_tracker_dry_run_then_apply_is_idempotent_and_never_overwrites`, `::test_a_newer_tracker_never_overwrites_the_registry`, `::test_tracker_apply_failure_rolls_back_and_can_be_applied_again`; perf `test_perf_phase03.py::test_perf_tracker_import_dry_run_apply_and_die_counts` (dry run keeps no entry) |
| 4.3 | Golden run only from an APPLIED tracker batch with the rule's hash (REV-0334); the golden harness on private sources prints counts / hashes | DONE (synthetic) / OPEN (private evidence, REV-0361) | `test_phase03_integration_imports.py::test_golden_run_replays_the_imported_register_and_counts_invalid_formula_outputs`; private run on the work machine required before the Gate |
| 4.4 | DXF parse sandbox limits and all-or-nothing publication (T12, T14) | DONE / PARTIAL (process isolation) | section 0 "DXF upload + parse" |
| 4.5 | Watched-folder scanning stays refused (DEC-066 OPEN) | DONE | `dxf.scan_watched_folder` -> `RULE_NOT_APPROVED`; `test_phase03_engine_pure.py::test_open_decisions_are_rule_not_approved`; no watched-folder table: `test_phase03_schema.py::test_phase03_tables_exist_with_owning_module_prefix` |

## 5. Application / supply chain

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | SQL injection / XSS / CSRF | DONE (CARRIED) | ORM + parameterised / composed SQL, ruff `S` (`logs/01_lint.log`); React escaping; session auth with CSRF |
| 5.2 | SCA / dependency scan | DONE | `pip-audit` runtime lock: no known vulnerabilities (`logs/pip_audit_runtime.json`, security stage log); `npm audit --omit=dev`: 0. Django 5.2.18 -> 5.2.20 in 03.6 (9 CVEs, `86bce2e`); ezdxf 1.4.5 pinned (03.3). Dev/QA venv: pip 24.0 findings are informational (tooling, not shipped) |
| 5.3 | Repository rule: only versions released >= 14 days before the pin date | DONE (CARRIED from 03.6) | `reports/phase-03/step-6/REPORT.md` (Django 5.2.20 released 2026-12-02); `tools/lock_runtime.py --check` |
| 5.4 | Secret scan (tree + history) | DONE | `tools/secret_scan.py --history` -> findings 0 over the full history (303 commits at `e0db294`; `logs/11_security.log`, `logs/secret_scan.json`) |
| 5.5 | Artifact signing, container image scan | OPEN / N/A (CARRIED) | release pipeline with the staging server |

## 6. Operations

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 6.1 | Least-privilege DB role covers the PHASE_03 tables and runtime (REV-0324) | DONE | `ops/db/roles_check.sh` PHASE_03 section; `logs/12_ops.log` (roles check section), `logs/roles/roles_check.json`; `docs/ops/DB_ROLES.md` |
| 6.2 | Backup + restore drill incl. PHASE_03 tables, attempt chain, imports, active rule; invariants after restore | DONE (local, synthetic) | `ops/backup/drill.sh` + `drill_seed.py` (`seed_phase03`) + `drill_verify_phase03.py`; `logs/12_ops.log` (drill section), `logs/drill/phase03_before.json` / `phase03_after.json`; `docs/ops/BACKUP_RESTORE.md` section 8 |
| 6.3 | Rollback rehearsal of 0038 / 0037 on populated DBs; REV-0362 | DONE | `ops/backup/rollback_rehearsal.sh` scenarios E and F (`logs/12_ops.log` (rehearsal section), `logs/rollback/rehearsal_report.json`); pytest `test_phase03_step7_ops.py::test_rev0362_reversing_0038_is_refused_once_a_second_attempt_exists`, `::test_rev0362_reversing_0038_succeeds_with_first_attempts_only_and_keeps_the_rows`; `docs/ops/ROLLBACK.md` section 3c |
| 6.4 | Job monitoring of the DXF runner and the outbox consumer | DONE (commands) / OPEN (scheduler, worker isolation; CARRIED) | `ops.monitoring.dxf_extraction_health` in `outbox_status` / `job_status` (reasons `DXF_RUN_STALE`, `DXF_QUEUE_BACKLOG`), PHASE_03 event families, dead-letter compensation; `test_phase03_step7_ops.py` (3 monitoring tests); runbook `docs/ops/JOB_MONITORING.md` "03.7 additions" |
| 6.5 | Performance evidence (TECHNICAL DEFAULT budgets, not SLA), incl. the 03.4 risk 1 scans | DONE (evidence) | `tests/test_perf_phase03.py` (tracker import dry run / apply on ~2x the real tracker, `DieCountsView`, die list / search / `SimilarDiesView` on 5000 dies, cliche import / list / conflicts / counts, DXF runner throughput, dispatcher drain); `logs/perf_phase03.json` |
| 6.6 | RPO / RTO on staging | PARTIAL (CARRIED) | DEC-004 (1 h / 4 h); only the small synthetic drill is measured locally |

## 7. Decisions resting on a DEC-068 default and open questions

PROVISIONAL (DEC-068 default, applied 2026-12-16; asked 2026-12-15 16:46 UTC; `control/decisions/DEC-069_PACKET.md`,
`DECISION_LOG.csv`). Each must be listed in the PHASE_03 Gate packet; a later employer answer wins (rework):

| Decision | Applied option | Security / ops effect |
|---|---|---|
| DEC-069 (P0) | (a) the golden run checks the 1049 valid formula codes; the 12 invalid rows keep their sequence place and become `tracker_code_invalid` conflicts | activation evidence; private log missing (REV-0361) |
| DEC-070 (P1) | (a) tracker product type mapped by normalised label; duplicate labels stay unmapped and activation is refused | no guessed T digit |
| DEC-071 (P0) | (b) MFA-protected API for engineering_approver (creator != activator); no rule-admin page before the polish phase | section 0 "Die-code rule writes" |
| DEC-072 (P1) | (a) tracker / cliche import console-only by the system operator | no browser upload surface |
| DEC-073 (P1) | (a) engineering_approver may re-queue a FAILED DXF run (audited, new attempt, max 3) | section 0 "DXF retry"; matrix v3.2 |

Open employer questions carried to the Gate: **"Does the DXF retry need fresh MFA?"** (DEC-073 (a) has no MFA flag:
the decision text says "audited" only; the 03.6 report lists it as an open question - one permission flag + a
matrix version bump if the employer wants MFA; the recommended option is set by the orchestrator in the Gate
packet); REV-0322 (owner cells for `commercial.cliche_artwork.approve` /
`engineering.package.release`, deny by default today).

## 8. Gate evidence pack (SECURITY_BASELINE 5)

RBAC / ABAC: 1.1-1.8 | PII / redaction: 2.1-2.4 | threat analysis: section 0 | secret scan: 5.4 | SCA: 5.2, 5.3 |
import / parse safety: 4.1-4.5 | identifiers: 3.1-3.8 | DB roles: 6.1 | backup / rollback: 6.2, 6.3 |
monitoring: 6.4 | perf: 6.5 | sample redacted logs: `logs/`.

Known open items: 1.9 break-glass, 2.5 TLS / CSP / encrypted backups, 5.5 artifact signing, 6.4 scheduler and
worker-level isolation of the DXF parse, 6.6 RPO/RTO on staging (all CARRIED); 4.3 private golden evidence
(REV-0361, Gate precondition); the PROVISIONAL decisions and the open
questions of section 7. No P0/P1 identified by the implementer; the reviewer decides.

## Sign-off (each row is filled only from the signer's own statement at the Gate; the orchestrator records it)

| Role | Name | Decision (accept / reject / accept with conditions) | Date | Signature |
|---|---|---|---|---|
| Employer (کارفرما) | | | | |
| Security reviewer / auditor | | | | |
| IT (operations) | | | | |
