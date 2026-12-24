# Changelog

All changes are recorded per phase and step. Format: step -> what changed -> commits (full SHA from `git log`).
Implementation commit = the commit the step was reviewed on (`control/PROJECT_STATUS.json` `steps.<id>.commit`).
Review verdicts are in `reports/phase-00/step-N/REVIEW.md`. No version number is released yet (no Gate accepted).

## PHASE_00 - Baseline & Architecture Lock (Gate-0 pending employer acceptance)

### Setup and kickoff
- Control kit, handoff v1.0 copy without `09_PRIVATE`, repo setup script, PHASE_00 start and handoff checksum
  intake (`reports/phase-00/KICKOFF_INTAKE.md`).
- Commits: `2ad2885f6f4db1f27767937c930b01f625c5aa5d`, `1cecd8119f958636b31a3b11d9a6219de1dc6c42`,
  `ebcbee55953b4b2e2be82051b8da98e35a28446a`; tooling (read-only employer analyst subagent)
  `2f9aff6bba66211237cfd37bfdccf480fb6099d2`.

### 00.1 Discovery & Contract
- Added: discovery docs (`docs/discovery/CONFLICTS.md`, `DATA_TABLE.md`, `STATE_TRANSITIONS.md`,
  `MOCK_UI_BINDING.md`, `RISKS.md`), OpenAPI draft (`docs/api/openapi-draft.yaml`), EOL-aware handoff verifier
  (`tools/verify_handoff.py`), decision packets DEC-044 / DEC-045; `status.py add-decision`.
- DEC-044 option B: original CRLF bytes of 13 handoff CSVs restored (employer-authorised exception).
- Implementation `57f4500e87bb936c1b8a622faaee5bb4a657e1d6`; report `cdc3e76e6a93465d639f9ab22796baa52ad755a5`;
  status `3a992ab6cf996cfdbbbd24c4983ac7bba061fa03`; decisions `f97040fab4b0ef86bb6a6f47b0bbeacb9feed63f`,
  `d35b3d8ae97bb528dd5e0630d5a065f2eae50bea`; review PASS `fd85969541ee2f25e167688652f1d82d59285f5c`.

### 00.2 Database
- Added: Django 5.2 project `backend/aleekhan`, app `platform_core`; migrations `0001_initial`,
  `0002_db_triggers`, `0003_seed_schema_meta` (audit append-only, outbox, idempotency, schema meta); `Code14Field`
  (format only); migration round-trip script `backend/scripts/db_roundtrip.sh`; `docs/db/README.md`.
- Fixed: REV-0003 (Windows drive paths in `verify_handoff.py`), REV-0004 (unused noqa).
- Implementation `7cf1f10066aec4c7cda8e6794eab43e748af644e`; report + DEC-045 option A
  `f694ff906025622ab5d0ee9791b5ea63510aed08`; status `a7428fdb16a23782d0cccfc55d98df9a60391ebe`; review PASS
  `013f6053dc87554aa3adfdc8fc9e32e17bba9941`.

### 00.3 Domain Engine
- Added: error catalogue (`docs/engine/ERROR_CODES.md`), unit of work (audit + outbox in one transaction),
  idempotency protocol, optimistic concurrency, outbox dispatcher, rule gate (`RULE_NOT_APPROVED`); Python 3.12.
- Fixed: REV-0005 (Python 3.12 target), REV-0006 (ruff lint scope; `control/` excluded explicitly), REV-0007 (platform-table exemption doc).
- Implementation `a6efb53cff09aefdacb50ef48e092ec0041ced6f`; report `9d3b6c6757403dfa859e4d00c0b1c344c8eb6226`;
  status `b31f1d5df1d938980689172f78e0de9f9dd8203c`; review PASS `588a57ffecdb6377d569894c11b35c63165ed762`.

### 00.4 Backend/API
- Added: DRF `/api/v1` platform endpoints (health live/ready, version, access-gate check), RFC 9457 problem
  errors, request id, throttling, cursor pagination, ETag, deny-by-default permissions, OpenAPI contract tests
  (`docs/api/API_RUNTIME.md`).
- Fixed: REV-0001 (OpenAPI security declaration), REV-0008..REV-0012.
- Implementation `bd332cbb85cf6269533c63c33a0e85f8489b90bd`; report `8f53ce580454b419b4531b677ce45ebbb5bd262d`;
  status `c32db1324fd886c5c371262d6ad3bc3836526456`; review PASS `e7b008f515bf29c731f989e9232119bd28129e27`.

### 00.5 UI
- Added: React/TypeScript smoke UI "system status" page on the real `/api/v1` endpoints, RTL design tokens
  (`docs/ui/DESIGN_TOKENS.md`), loading/error/empty/stale states, keyboard/a11y, Playwright E2E and screenshots
  1440/1180/768/390 (`reports/phase-00/step-5/screenshots/`).
- Implementation `fbd4218e8330226d3677583a054a42e9d1f20fff`; evidence `08086d87f079a7abcf8b97ac13bd6c666fbd4592`;
  status `485662685891decdfad1491f1f25b71868a90e2c`; review PASS `efb32ef5d60ba3c2bfef773d5e41ee5333d64de2`;
  employer UAT T-001 PASS `bb627c731563de0be8ec160c03e197e657e7aacd`.
- Brand: employer-supplied logo with provenance `2b2648f85f38f5cb982f1edcb7ddc0d322618a3b`; palette choice
  `83090340cba357ac80217519d5f0db65278f37bb`.

### 00.6 Integration
- Added: migrations `0004_integration`, `0005_integration_triggers`, `0006_seed_integration_sources`; read-only
  source registry, import batch + staging state machine (sha256 provenance, idempotent receive), outbox
  retries/backoff, consumer inbox + compensation, freshness, conflict queue (`docs/integration/README.md`);
  logo + logo-green palette in the UI.
- Fixed: REV-0501, REV-0503, REV-0504 (UI).
- Implementation `d7b444a8f2e907b8bb6c730faf15a5b455dc5e9e`; evidence `033dceac5293fb0326459c72de42ec0e825bdf13`;
  status `f186209e0f3e5959652fe57ad15ab0e4896e70fd`; review PASS `a5aae58cc4592c0d4ff4bf34ffc243543f643a43`;
  employer UAT T-002 PASS `7a20c8f9181cde0e7ea9dc3caffd2ff99ceb0b24`.

### 00.7 Security & Ops
- Added: GitHub Actions workflow `.github/workflows/ci.yml` + local runner `tools/ci_local.sh` (13 stages),
  secret scan (`tools/secret_scan.py`, tree + history), dependency scans (pip-audit, npm audit), SBOMs,
  deny-by-default route parity tests, Persian redaction, monotonic freshness, least-privilege DB roles
  (`ops/db/`), backup/restore drill (`ops/backup/drill.sh`), outbox monitoring (`outbox_status`), perf smoke,
  `docs/ops/*`, `docs/security/PHASE_00_SECURITY_CHECKLIST.md`, `docs/security/THREAT_MODEL_DELTA_00.6_00.7.md`.
- Fixed: REV-0601, REV-0602, REV-0603, REV-0015, REV-0016; REV-0502 mitigated for new logs.
- Decision: DEC-046 (repository stays public; DEC-041 data rule unchanged) resolved REV-0701.
- Implementation `5f3f5c3aca572a8d0575d8cd98444e78cc82a8e7`, fix `d6b6de96784d8d4d715e5978a2552c3531798faa`;
  evidence `128abdf25be4394d653328f8d2bda511934d1799`; status `b5397b6b5e00f9d5567de8e1b318b65e1b29041a`;
  review BLOCKED `b312dc8e9f62680d869bda3f8c0d00c344b51fe9`; DEC-046 `513153b4641d956d8f7ae3c4b15d5bb718625732`;
  re-review PASS `a45973c407208b66cc3ea4ced11f45a214f3eb31`.

### 00.8 Report & Review
- Commit `3c0ea1c03e0582d4a5e0d3e5e0fa76e151a659ed`; orchestrator CI 13/13 PASS (`reports/phase-00/step-8/logs/ci/summary.md`).
- Fixed REV-0702 [P2]: `tools/secret_scan.py` treats a value as a placeholder only when the WHOLE value is a
  placeholder form (`fullmatch`); regression tests in `tools/tests/test_secret_scan.py`.
- Fixed REV-0703 [P3]: threat model and security checklist updated for the public repository (DEC-046): T-67
  re-assessed, T-75..T-78 added, checklist 2.1 / 3.13.
- Fixed REV-0704 [P3]: GitHub Actions pinned to full commit SHAs with version comments
  (`reports/phase-00/step-8/logs/rev0704_action_shas.log`).
- Added: `CHANGELOG.md`, `docs/db/ERD.md` (all platform tables, migrations 0001-0006),
  `reports/phase-00/TRACE_MAP.md`, `reports/phase-00/PHASE_REPORT.md` + `PHASE_REPORT.json`, `docs/adr/ADR-001.md` (PROPOSED, for signature); CONFLICTS C-02/C-14/C-15 refreshed.
- No migration, no API or UI change in 00.8.

## PHASE_01 - Platform & Identity (started by the employer 2026-11-04)

### 01.1 Discovery & Contract
- Added: PHASE_01 sections in `docs/discovery/CONFLICTS.md` (C-26..C-46), `DATA_TABLE.md`, `STATE_TRANSITIONS.md`
  (section 4), `MOCK_UI_BINDING.md` (section 6: pages 36/39/40/42/46 + org tree), `RISKS.md` (R-21..R-35);
  `docs/security/PERMISSION_MATRIX_DRAFT.md` (PROPOSED v0.1); decision packets DEC-032, DEC-048..DEC-054 and
  addendum rows DEC-048..DEC-054.
- Changed: OpenAPI `0.4.0-draft` -> `0.5.0-draft` (additive: 97 planned operations, not served);
  `CONTRACT_VERSION`; contract tests compare route parity with implemented paths only; new
  `test_api_contract_planned.py`.
- No migration, no business code, no real data.
- Implementation: 89e5f0d.

### 01.2 Database
- Added: migrations `0007_phase01_platform_schema` (33 platform tables + 5 audit columns),
  `0008_phase01_db_guards` (btree_gist, 5 exclusion constraints, row-version / append-only / terminal-state /
  invariant triggers, parameter lookup functions), `0009_phase01_constraint_names` (conventional FK/unique/index
  names, exactly reversible), `0010_seed_phase01_catalogue` (permission matrix v1.0: 43 permissions, 11 roles,
  111 grants; unit types; upload allow-list; protected job types; 32 DEC-provenanced parameters). Model modules
  `platform_core/{identity,org,workflow,documents,params,jobs}`; `schema_common.py`.
- Decisions reflected: DEC-003, DEC-032, DEC-048..DEC-054 (APPROVED 2026-11-04). Permission matrix promoted to
  APPROVED v1.0 (`docs/security/PERMISSION_MATRIX_DRAFT.md`).
- Changed: OpenAPI `0.5.0-draft` -> `0.5.1-draft` (`CONTRACT_VERSION`): `x-aleekhan-decided-by` for approved
  decisions, enums aligned with the schema; `ops/db/grants.sql` + `roles_check.sh` (PHASE_01 privileges);
  `backend/scripts/db_roundtrip.sh` (extension check, partial rollback to 0006); `docs/db/ERD.md` sections 4-6,
  `DATA_TABLE.md`, `STATE_TRANSITIONS.md` (DECIDED markers, open questions Q-0101..Q-0106), `CONFLICTS.md`.
- Fixed: REV-0101 (MFA step-up on `rejectDocumentRevision` + regression test), REV-0103 (host name redaction in
  `tools/redact_paths.py`, junit xml redacted in place by `tools/ci_local.sh`, unit tests), REV-0104 (Notification
  retention labelled TECHNICAL DEFAULT in `DATA_TABLE.md`).
- Employer answers 2026-11-05 seeded as DEC-051 parameters: Q-0101 `session_limit_exceeded_action`,
  Q-0102 `session_operator_absolute_hours`, Q-0105 `password_history_reuse_depth`.
- Fixed (orchestrator verification): deadlock between concurrent role/position assignment inserts during the
  GiST exclusion check - per-user advisory transaction lock in the guard triggers.
- Rework after review REWORK (REV-0105..0107; migrations 0007/0008/0010 amended in place, nothing deployed):
  role lifecycle DRAFT->ACTIVE->RETIRED enforced in the DB (closes the re-DRAFT bypass); OWNER_POLICY values
  only by an owner_admin holder with reason (Q-0103); org changes never back-dated (60 s tolerance);
  upload limit 26 214 400 bytes (Q-0104); `platform_position.primary_capacity` with per-position locking
  (Q-0106). Employer answers 2026-11-05.
- No API endpoint, engine rule or UI added; no user, org or network data seeded.
- Implementation: PENDING.

### 01.3 Domain Engine
- Added (services only, no HTTP views): `platform_core/authz/policy.py` (RBAC over role assignments: GLOBAL /
  ORG_UNIT / ORG_UNIT_SUBTREE, own / own-unit, sensitivity caps, TECHNICAL != business approval, MFA step-up,
  field redaction, `RbacPolicy` adapter for 01.4), identity (`passwords`, `totp` RFC 6238, `crypto` AES-256-GCM,
  `network` zones, `sessions`, `auth` login/MFA/step-up/lockout/password change, `mfa` enrolment/recovery
  codes/admin reset, `users`, `roles`), `org/service.py`, workflow (`approvals` maker-checker, `tasks`,
  `instances` cancellation), documents (`filetypes` allow-list/magic/macro check, `scanner` ClamAV adapter + test
  double, `storage` encrypted, `service` quarantine/review/download/purge), `params` (`values`, `service`), jobs
  (`service`, `retention`), engine (`audit_chain`, `dbrules`, `commands`), `manage.py bootstrap_owner`.
- Changed: unit of work takes the audit chain lock first and fills `session_id`, `network_zone` and the hash
  chain; error catalogue + golden + OpenAPI `0.5.2-draft` (`INVALID_CREDENTIALS`, `NETWORK_POLICY_DENIED`,
  `PASSWORD_CHANGE_REQUIRED`, `SELF_APPROVAL_FORBIDDEN`, `PASSWORD_POLICY_VIOLATION`, `FILE_TYPE_NOT_ALLOWED`,
  `FILE_NOT_RELEASED`, `JOB_PROTECTED`); settings for CIDR lists, data keys, document storage, clamd.
- Migration `0011_phase01_engine`: REV-0109 (no back-dating of person-to-position assignments), session end
  reason `CONCURRENT_LIMIT` (Q-0101), housekeeping job types.
- New runtime dependency: `cryptography==50.0.2` (+ `cffi==2.0.0`, `pycparser==2.23`).
- Production API unchanged: `ACCESS_POLICY` stays deny-all until 01.4 wires authentication.
- Implementation: PENDING.
- Rework 1 (REV-0111..0115): operator document access limited to the current approved revision of documents
  linked to own tasks (object + list scoping); `scope_q` fixed for GLOBAL grants and sensitivity caps (fail
  closed); migration `0012_phase01_engine_rework` (`platform_param_value_at`, superseded future values never
  apply; login outcome `MFA_ENROLMENT_REQUIRED`); purge deletes bytes after commit.
- DEC-055 option B (employer 2026-11-05): owner bootstrap self-approval of the first holder of each
  business-approval role (`approvals.bootstrap_self_approve`), migration `0013_dec055_bootstrap_self_approval`
  (flag column, CHECKs, per-role-locked trigger, role-assignment guard).

### 01.4 Backend/API
- Added: HTTP endpoints for every PHASE_01 operation (`backend/platform_core/api/phase01/`: auth, me,
  admin-identity, org, workflow, audit, jobs, documents, parameters) over the 01.3 services; session-cookie
  authentication with CSRF (`api/session_auth.py`); login throttles per IP / per username
  (`ALEEKHAN_RATE_LOGIN_IP`, `ALEEKHAN_RATE_LOGIN_USER`, technical defaults); request-body validation mirrored
  from the OpenAPI schemas; keyset pagination with per-record scope check for task / approval inboxes.
- Changed: production `ACCESS_POLICY` = `RbacPolicy` (approved matrix v1.0) instead of `DenyAllPolicy`
  (deny by default kept: unknown action -> 403, out of scope -> 404); `ScopedPermission` enforces the MFA
  step-up of the permission; public operations = probes + `getLoginContext` / `login` (C-26).
- Contract `0.6.0-draft` (= `CONTRACT_VERSION`): planned markers removed (route parity covers all 88 paths);
  new `stepUpMfa` and `bootstrapSelfApproveRequest` (DEC-055); `UserCreated` (one-time password shown once,
  never stored for idempotent replay); `requestJobCancel` text aligned with STATE_TRANSITIONS 4.7 (QUEUED ->
  CANCELLED); nullable actor references for system/console rows; see `info.description` 0.6.0.
- Engine additions for contract operations without a 01.3 service: `users.update_user`, `roles.update_role`,
  `org.update_unit`, `update_position` (title / unit head), `documents.update_document` / `record_download`
  (audited download), `params.define_parameter` / `create_dynamic_field` / `update_dynamic_field`, task notes and
  `due_at`, `approvals.can_decide` / `makers_of`; `StoredResponse.secret_free_body`.
- Fixed: `mfa.reset_factors` wrote no outbox event for a user without factors/sessions (500); REV-0118 (test
  assertion that was always true for the download branch).
- No migration.

### 01.5 UI
- Added (frontend): PHASE_01 shell bound to the real API - login ceremony (password -> MFA code -> forced
  password change -> TOTP enrolment with 10 recovery codes shown once), session-ended handling (401 -> login
  with notice), logout, role-aware navigation from `GET /me/permissions` (cosmetic; server re-checks), MFA
  step-up dialog on `401 MFA_REQUIRED` (one retry with a new Idempotency-Key), hash router; pages 46 (users with
  server-generated one-time password shown once, lock/unlock, reset password/MFA, sessions, effective
  permissions; roles; role assignments with explicit self-assignment and DEC-032 pending notice), org tree
  (WAI-ARIA tree, keyboard, create unit / unit-head position / holder from now on only), 39 (approval inbox,
  approve / reject / withdraw with reason, DEC-055 bootstrap approval; task inbox start / complete / block /
  unblock), 40 (documents, quarantine upload with parent check, download only CLEAN, submit / approve / reject),
  42 (parameters by classification, OWNER_POLICY one step, RULE_NOT_APPROVED shown with its DEC id), 36 (health
  counters, audit integrity, job definitions, safe cancel; protected jobs not cancellable); my sessions.
  Loading / error (code + request id) / forbidden / empty / stale states on every query; RTL; responsive
  1440/1180/768/390. Vitest unit tests (`src/phase01.test.tsx`) and Playwright E2E against the real backend
  (`e2e/phase01.spec.ts`, console-bootstrapped synthetic owner in `e2e/global-setup.ts`).
- DEC-056 (APPROVED 2026-11-06): permission matrix v1.1 - `owner_admin` holds `platform.workflow.approval.read`
  and `platform.workflow.approval.decide`; engine + DB guard exception for exactly that pair; maker != checker
  unchanged; owner decisions audited with `scope.via_role`. Migration `0014_dec056_owner_approval_rights`
  (reversible; also fixes `requires_second_approval` at grant time and exempts the console bootstrap of the
  owner from the DEC-032 second approval).
- Fixed: REV-0120 (upload parent check under the document row lock), REV-0121 (withdraw reason stored in the
  closing note and audit), REV-0122 (publish note -> audit reason), REV-0123 (CSRF token rotated on login and
  MFA verify).
- Contract `0.6.1-draft`: optional `ParameterValueRevision.row_version` (If-Match of `publishParameterValue`).
- Dev: Vite proxy keeps the browser Host (`changeOrigin: false`) so the CSRF Origin check matches; `/` is the
  login / dashboard, the PHASE_00 smoke page moved to `#/status`.

### 01.6 Integration
- Added: event catalogue `backend/platform_core/engine/events.py` (52 platform event types of PHASE_00 + PHASE_01:
  producer module, aggregate type, versions, payload JSON Schema, sensitivity S1; golden
  `tests/golden/event_catalogue.golden.json`; `docs/integration/EVENT_CATALOGUE.md`). `UnitOfWork.emit` enforces
  it (unknown type / wrong aggregate / non-current version / payload mismatch -> `EngineContractError`, write rolled
  back) and stamps provenance (`producer`, `build_commit`, `schema_migration`).
- Consumer pipeline: catalogue admission in `RegistryPublisher` (accepts N and N-1 with upcast; older / invalid ->
  dead letter at once via `PublishError(permanent=True)`; newer -> backoff), per-aggregate delivery order in
  `claim_batch` (`OutboxPolicy.per_aggregate_order`), integration freshness (`ops.monitoring.integration_health`:
  lag, stale flag, blocked aggregates, held events, open conflicts, open compensations) in `outbox_status`,
  `GET /admin/health` (`integration`, contract `0.6.2-draft`, additive) and page 36.
- Migrations: `0015_dec056_matrix_v12` (DEC-056 extension 2026-11-10: owner_admin `document.approve` +
  `config.parameter.publish`, DB guard exception widened to exactly three pairs; reversible),
  `0016_outbox_provenance_and_order` (three provenance columns + format CHECKs + partial index; reversible).
- DEC-056 extension (matrix v1.2, REV-0125): the owner decides document revisions and BUSINESS_RULE publish
  directly; TECHNICAL values still need a config approver; never his own request / upload / proposal. HTTP + E2E
  coverage of the owner deciding another person's request (REV-0128); UAT steps added.
- Fixed: REV-0126 (page 46 subtitle reflects DEC-056).


### 01.7 Security & Ops
- Security & ops evidence: `docs/security/PHASE_01_SECURITY_CHECKLIST.md` (status per item with evidence;
  signature rows open), secret scan (tree + history), dependency scan (pip-audit / npm audit), logs in
  `reports/phase-01/step-7/logs/`.
- Privacy / permission tests `tests/test_phase01_step7_privacy.py`: every role x every PHASE_01 operation the
  matrix does not grant -> 403; every MFA-flagged operation -> 401 `MFA_REQUIRED` without a fresh step-up;
  document sensitivity caps (EMP S1, MGR/MGT S2) -> 404 above the cap; no never-exposed field or value in any GET
  response; no plaintext password / one-time password / TOTP secret / OTP / recovery code / session token in any
  row of any `platform_*` table or any log record after a full ceremony.
- Perf (`pytest -m perf`, `tests/test_perf_phase01.py`): inboxes at the 1000-row per-record check limit, audit
  chain lock throughput with 1 / 4 / 8 writers, outbox dispatch lag with 1 / 4 dispatchers (TECHNICAL DEFAULT
  budgets). Fix found by it: `authz.policy.request_cache` (grants / scope facts read once per list request).
- Ops: housekeeping job monitoring (`ops.monitoring.housekeeping_health`, `manage.py job_status`,
  `manage.py run_housekeeping`, page 36 block, `GET /admin/health` `jobs.housekeeping`, contract
  `0.6.3-draft`, additive); orphan upload cleanup job `document_orphan_cleanup` (audited, idempotent, 24 h
  grace); upload size limit before parsing (`api/upload_limit.py`, REV-0124) + proxy limits
  (`docs/ops/DEPLOYMENT_LIMITS.md`); backup drill covers PHASE_01 tables, migrations 0011-0018 and the audit
  chain; rollback rehearsal to 0010 (`ops/backup/rollback_rehearsal.sh`, docs/ops/ROLLBACK.md section 3a).
- Migrations: `0017_dec056_matrix_v13` (owner_admin `document.read` + `document.download`, not business
  approval, guard unchanged; reversible), `0018_outbox_discard_and_orphan_job` (delivery state DISCARDED +
  `discarded_at` + CHECK + ordering index without settled rows; orphan cleanup job type; reversible).
- DEC-056 extension 2 (matrix v1.3): the owner opens and downloads the documents he decides (service, HTTP, E2E,
  UAT step 3.11).
- Fixed: REV-0129 (owner-only discard of dead letters, console, audited, reason required), REV-0130
  (`blocked_aggregates` = aggregates with events waiting behind a dead letter), REV-0131 (page 36 in Farsi), the
  Parameters page hides the publish button for the owner on TECHNICAL values.

### 01.8 Report & Review (this step; commit SHA added by the orchestrator when committed)
- Phase report set: `reports/phase-01/PHASE_REPORT.md` + `.json`, `reports/phase-01/TRACE_MAP.md`,
  `reports/phase-01/step-8/REPORT.md` + `.json`; full local CI evidence on the final tree in
  `reports/phase-01/step-8/logs/ci/`; all PHASE_01 screenshots regenerated from the final tree at
  1440/1180/768/390 in `reports/phase-01/step-8/screenshots/` (REV-0127, REV-0135).
- Fixed REV-0132 [P2]: direct unit tests of `authz.policy.request_cache`
  (`tests/test_authz_request_cache.py`: nothing cached outside the block, memo gone after the block and after an
  exception, nested blocks, two users in one block, a revoked / new grant seen by the next request).
- REV-0133 (employer decision 2026-11-10): `manage.py outbox_dead_letter replay` is allowed for an ACTIVE
  `owner_admin` or `it_ops` holder; `discard` stays `owner_admin` only; both need a reason and are audited
  (`ops/dead_letters.ALLOWED_ROLES`; `--user`, `--owner` kept as alias); tests for both roles and refusal of
  others; docs (integration README, JOB_MONITORING, STATE_TRANSITIONS, security checklist 4.5).
- REV-0134: `tools/ci_local.sh` logs start with the stage's exact commands and end with `# exit code: N`;
  `summary.md` has an exit-code column, the worktree state and the git tree id of every code directory as
  tested. The contract stage validates `docs/api/openapi-draft.yaml`; the perf stage runs the PHASE_01 perf
  suite too; the ops stage runs the rollback rehearsal; `makemigrations --check` uses `aleekhan.settings_test`;
  E2E artefact folders can be redirected (`CI_E2E_*`). `docs/ops/CI.md` updated.
- `docs/db/ERD.md`: migration rows 0014-0018.

## PHASE_02 - Order & Product Identity (started by the employer 2026-11-11)

### 02.1 Discovery & Contract (commit SHA added by the orchestrator when committed)
- Discovery: `docs/discovery/CONFLICTS.md` C-47..C-76; `DATA_TABLE.md` PHASE_02 logical model (identity +
  commercial tables, source provenance block, invariants INV-02-01..09); `STATE_TRANSITIONS.md` section 5 (order,
  line, code rule revision, serial, change request, product code registry; blocked guards name their decision);
  `MOCK_UI_BINDING.md` section 7 (pages 1, 2, 4, 29, 33); `RISKS.md` R-36..R-47.
- Decision packets (Persian, for the orchestrator to move to `control/decisions/`): DEC-005, DEC-006, DEC-027 and
  new DEC-057 (PHASE_02 permission matrix, P0), DEC-058 (customer/order master data, P1), DEC-059 (order changes
  after confirmation, P0), DEC-060 (real-looking customer names in `handoff/`, P1) in `control/decisions/`.
- Contract `docs/api/openapi-draft.yaml` 0.7.0-draft: 63 PLANNED operations on 48 paths (`/identity/...`,
  `/commercial/...`, step 02.4, not routed), 14 blocked by DEC-005/006/057/059; four planned error codes;
  `side_effect_free_operations`; additive (all previous paths/components unchanged). `CONTRACT_VERSION` follows.
- Tests: new `test_api_contract_planned_phase02.py`; `test_api_contract_planned.py` allows planned PHASE_02 paths
  only; the permission-seed test compares implemented operations only.
- No migration, no business code, no real data; no private source read (not available on this machine).

### 02.2 Database (commit SHA added by the orchestrator when committed)
- Migrations `0019_phase02_identity_commercial_schema` (21 tables `identity_*` / `commercial_*`),
  `0020_phase02_db_guards` (triggers, 6 deferred constraint triggers, FK/index names), `0021_phase02_seed_catalogue`
  (units, order types, external reference types, serial counter at 63001), `0022_dec057_matrix_v20` (DEC-057 matrix
  v2.0: 22 permissions, 5 BUSINESS roles, owner exception six pairs). All reversible; round trip + schema diff.
- Engine primitive `platform_core/product_identity/serials.py` (gapless allocation under the counter row lock, snapshot
  v1, audit, outbox `identity.serial.allocated`, idempotent by allocation key); event catalogue + golden updated;
  `authz.policy.OWNER_BA_ACTIONS` = six pairs.
- REV-0201: Identity owns serial + snapshot, the line holds the UNIQUE FK (ERD 7.1); REV-0202: blocked-by markers
  must exist in the decision register; REV-0203: untagged change-request rules marked PROPOSED and not enforced.
- Tests: `test_phase02_schema.py`, `test_phase02_serial_allocation.py` (ID-01/02/03/04 against PostgreSQL),
  updated PHASE_01 matrix/table tests; `ops/db/grants.sql` + `roles_check.sh` PHASE_02 privileges;
  `docs/security/PERMISSION_MATRIX_DRAFT.md` v2.0 (section 7); `docs/db/ERD.md` section 7.
- No real type, category, code, customer or serial in the repository (synthetic test data only).


### 02.3 Domain Engine (commit SHA added by the orchestrator when committed)
- Engine (no HTTP): `product_identity/coderule.py` (DEC-005 code rule as pure functions, `RULE_SPEC_V1`),
  `product_identity/codes.py` (code rule revision lifecycle with >= 20 golden cases per family, maker != checker,
  fresh MFA; side-effect-free preview; issue RESERVED / ERP_PENDING only under an ACTIVE revision, else
  `RULE_NOT_APPROVED`; ERP match by the import), `product_identity/master.py` (customers, brands, products with
  max + 1 / buckle + width numbers, styles with count + 1 numbers, style revisions), `commercial/orders.py` (draft,
  validate, confirm with one serial per line in the same unit of work, release; PII masking + read audit; PO
  duplicate warning), `commercial/changes.py` (7 change kinds, decide / planning approval / apply, new order
  version + serial snapshots), `product_identity/refusals.py` (stable `errors[].code` reasons, golden),
  `product_identity/usecase.py` (shared helpers, technical number sequences).
- REV-0220: `allocate_serial` refuses the same key with another payload (`IDEMPOTENCY_KEY_REUSED` /
  `IDEMPOTENCY_PAYLOAD_MISMATCH`); `add_snapshot`, `cancel_serial` added.
- Migrations `0023_phase02_engine` (cancel from ON_HOLD when the stored state is CONFIRMED - DEC-059 amendment,
  REV-0222; `ck_commercial_cr_planner_not_decider`; number sequences) and `0024_dec057_dec059_matrix_v21` (matrix
  v2.1: owner PHASE_02 reads, `commercial.change.planning_approve` for planning_officer). Both reversible.
- Events: 36 new catalogued types (`identity.*`, `commercial.*`); golden + `docs/integration/EVENT_CATALOGUE.md`.
- Tests: `test_phase02_coderule.py` (unit + hypothesis), `test_phase02_golden_harness.py` (real data via
  `ALEEKHAN_GOLDEN_FILE` outside the repo, skipped without it; synthetic self-test), `test_phase02_engine_identity.py`,
  `test_phase02_engine_orders.py`, `test_phase02_engine_changes.py`, `test_phase02_engine_race.py`; PHASE_01/02
  matrix tests moved to v2.1; `roles_check.sh` sequence checks.
- Docs: STATE_TRANSITIONS 5.10, DATA_TABLE "02.3 result" (number format PROPOSED), ERD 7.5, PERMISSION_MATRIX v2.1,
  ERROR_CODES "PHASE_02 refusal reasons". OpenAPI unchanged (02.4).
- DEC-005 amendment 2026-11-13 (style `0000` legacy only): `coderule.validate_legacy_code` /
  `parse_code(..., legacy=True)` accept it with exact segments; `build_code` / issue refuse it
  (`STYLE_0000_LEGACY_ONLY`); golden harness and DB golden check count such cases in their family as legacy-only
  (build refused + legacy parse exact) and report them separately; migration 0023 extended
  (`ck_identity_style_no_fmt` allows 0000 for IMP/LEG only; `ck_identity_product_code_sys_no_style_0000`).

### 02.4 Backend/API (commit SHA added by the orchestrator when committed)
- API: all 66 PHASE_02 operations served (`backend/platform_core/api/phase02/`: `bodies.py`, `serializers.py`,
  `identity_views.py`, `commercial_views.py`, `urls.py`) over the 02.3 use cases - session cookie, permission per
  action (DEC-057 matrix v2.1), GLOBAL record scope (404), fresh MFA on issue / code-rule decisions / confirm /
  decide / planning decision, rate limits, ETag + If-Match, cursor pagination, request id, Idempotency-Key on every
  mutation (except the two side-effect free POSTs), refusal reasons in `errors[].code`.
- Contract `0.8.0-draft` (`docs/api/openapi-draft.yaml`): planned markers removed, `x-aleekhan-blocked-by`
  (DEC-005/006/057/059) replaced by `x-aleekhan-decided-by`; added `updateCustomerBrand`,
  `addCodeRuleGoldenCases`, `decidePlanningChangeRequest`; `SerialNumber` pattern `^[1-9][0-9]*$`;
  `TechnicalNumber`; PHASE_02 schemas aligned with the engine (enums without PAUSED / SERIAL_ALLOCATED, type /
  category levels, `Style.category_id`, masked `customer_representative_name`, historical match fields, change
  request items); `phase02_refusal_reasons`; planned error codes dropped (reasons instead). `/version` reports
  0.8.0-draft. API_RUNTIME section 14.
- Employer amendments of 2026-11-14: numbers `CU-`/`SO-`/`CR-` + Jalali year (Asia/Tehran) + 6+ digits, restart
  every year (`product_identity/jalali.py`, `platform_number_counter`); style collision -> first free number
  after count + 1, audited (REV-0232; `coderule.first_free_style_no`, `STYLE_NO_COLLISION` removed); planning
  may approve or reject a due-date change (`changes.planning_decide_change_request`, reject closes REJECTED);
  held order: only resume or cancel (decided, unchanged).
- Golden (REV-0230 / REV-0231): harness counts `c77_checked` / `c77_disagree` (any disagreement fails),
  `belt_checked` per belt family (>= 20, belt families inferred or declared with `ALEEKHAN_GOLDEN_BELT_FAMILIES`),
  `legacy_disputed` reported only; `codes.golden_report` refuses belt-type cases without both segments
  (`BELT_SEGMENTS_REQUIRED`) and a C-77 disagreement.
- Engine: external references (`product_identity/external.py`), `remove_line` / `activate_rule_revision`
  reasons, snapshot image `order_version` = the version it represents; refusal reasons `EXTERNAL_REF_EXISTS`,
  `SERIAL_ALLOCATED_AT_CONFIRM`, `RULE_REVISION_NOT_ACTIVE`; events `commercial.change_request.planning_rejected`,
  `identity.external_ref.created` / `.ended`.
- Migration `0025_phase02_api_numbers` (reversible): number counter + forward-only guard (replaces the 0023
  sequences), planning-reject columns + CHECKs + one more change-request lifecycle edge. `grants.sql` /
  `roles_check.sh` updated.
- Tests: `test_api_phase02_contract.py` (replaces `test_api_contract_planned_phase02.py`), `test_api_phase02_flows.py`,
  `test_phase02_jalali.py`, harness / engine additions.

### 02.4 rework 1 (REV-0240 / REV-0242 / REV-0243)
- REV-0240 [P1]: the server code-rule gate never skips a stored golden case (`codes.golden_report`: the
  `legacy_disputed` skip is removed; any non-reproducing case blocks submit and approve). Harness-only inputs
  (`legacy_disputed`, `belt_width_source`) and unknown input keys are refused at input (API and engine:
  400 `GOLDEN_FIELD_NOT_ALLOWED`, new refusal reason). `CodeRuleRevision.golden_summary` (total, per family,
  belt-checked, legacy-only 0000, not reproduced, families below minimum) is shown on every revision read. The
  offline pytest harness keeps reporting `legacy_disputed` separately as evidence only (docstrings say so).
- REV-0242: style / serial tracking check each block's own read permission (`identity.serial.read`,
  `commercial.order.read`, `commercial.change.read`); withheld blocks are empty / null and named in
  `withheld_sections`.
- REV-0243: HTTP stale-MFA 401 tests for rejectCodeRuleRevision, activateCodeRuleRevision,
  decidePlanningChangeRequest.
- Contract 0.8.1-draft (GoldenCaseInputs without the harness fields, GoldenSummary, withheld_sections, nullable
  style tracking counts, GOLDEN_FIELD_NOT_ALLOWED).
- Employer decisions 2026-11-14 (contract 0.8.2-draft): `allocateSerial` removed (route, view, body,
  `SERIAL_ALLOCATED_AT_CONFIRM`; contract and route-parity tests 65 operations; matrix row
  `identity.serial.allocate` stays seeded, unused). Belt products take the typed 2-digit width with the buckle
  code (existing columns and guards; missing segment named in `BELT_SEGMENTS_REQUIRED`). DATA_TABLE: the legacy
  belt import rule (14-digit code authoritative, order buckle column kept as a note).

### 02.5 UI (commit SHA added by the orchestrator when committed)
- Pages (Farsi RTL, responsive 1440/1180/768/390, loading / error / empty / stale / forbidden states, keyboard):
  1/2 serial control center `#/serials` (DEC-027 P-A: «خلاصه» = page 1, «سفارش» = page 2; later-phase sections
  show «در دست ساخت — به داده واقعی متصل نیست» without numbers), 4 product / style 360 `#/products`, 29 order
  wizard + order detail `#/orders` with customers `#/customers` and code rules `#/code-rules`, 33 change
  requests `#/changes` (PHASE_02 part). Page 39 gets the tab «تصمیم‌های سفارش و کد».
- Shared: `api/phase02.ts` (types, guards, 14-digit codes as strings), `lib/jalali.ts` (Jalali input/output,
  ISO on the wire, today in Asia/Tehran), LTR code / serial display, masked representative (DEC-058), duplicate
  PO / customer-name acknowledgement, belt buckle + 2-digit width fields, fresh MFA via the PHASE_01 step-up,
  Idempotency-Key (kept across retries of the same wizard body) and If-Match on every edit; 412
  VERSION_CONFLICT shows «این داده در این فاصله تغییر کرده است» with a reload; page-level error boundary.
- Backend (contract 0.8.3-draft, additive): `listMyDecisionInbox` `GET /me/decision-inbox` - PHASE_02 decisions
  waiting for the caller (order confirm, change decide, planning decision, code-rule approve), per deciding
  permission and maker-checker (employer decision 2026-11-15). No migration.
- Fixed during E2E: the serial page crashed after the order page (react-query cache key shared by two value
  shapes; `[..., "one", id]` now always caches the ApiResponse and views use `select`).
- Tests: `tests/test_api_phase02_inbox.py`; vitest `src/phase02.test.tsx`, `src/lib/jalali.test.ts`; Playwright
  `e2e/phase02.spec.ts` (synthetic console seed `e2e/phase02-helpers.ts`).

### 02.6 Integration (commit SHA added by the orchestrator when committed)
- Planning workbook import, server commands only (no UI, no API change, contract stays 0.8.3-draft):
  `import_planning_catalogue` (product types `Sorce!E`→`O`, categories `Sorce!BE..BI`→`O` per type, units per
  DEC-058, legacy 14-digit codes from `NOrder!FZ` + optional `Codding` column as LEG `RESERVED / ERP_PENDING`),
  `load_code_rule_golden` (golden cases from a JSON file outside the repo into a new DRAFT rule revision via the
  02.3 engine), `legacy_serial_guard` (read-only counts of `NOrder!B` serials >= 63000, DEC-006). Every command
  refuses paths inside the repository; the workbook commands refuse a file whose SHA-256 is not the operator's
  `--expected-sha256` (DEC-037); `ALEEKHAN_SRC_PASSWORD` decrypts in memory; macros never run.
- Integration framework: `SOURCE_APPLY_POLICIES` + `apply_batch(applier=)` (one transaction, compensation =
  rollback with staging kept), `apply_batch_with_retry` (transient SQLSTATE retry with the outbox backoff),
  failure record; unknown / unapproved sources still `RULE_NOT_APPROVED`.
- Migration `0026_phase02_planning_catalogue_source` (seed of source `planning_catalogue_xlsm`, policy DEC-005;
  reversible). Events (catalogue + golden): `platform.integration.batch_applied`,
  `platform.integration.batch_apply_failed`, `identity.product_class.imported`,
  `identity.product_code.legacy_registered`.
- Dependencies: `openpyxl==3.1.5`, `msoffcrypto-tool==6.1.0` (+ `et_xmlfile`, `olefile` in the lock).
- 02.5 review items: REV-0251 (serial header collapses to one column <= 900 px, chips column bounded with
  `fit-content(40%)`; E2E assertion at 768), REV-0252 (distinct titles «ارجاع‌های بیرونی سریال» / «… سفارش» +
  vitest), REV-0255 (backend test: no deciding permission -> empty inbox).
- Fixes after the first real runs: fix1 - Planning size limit 128 MiB (TECHNICAL DEFAULT; generic 50 MiB upload
  limit unchanged), streamed hash then one load; fix2 - `Sorce` has 2 header rows (`--sorce-header-rows`,
  default 2) and the product types are only the first contiguous block of column E; fix3 - matrix v2.2
  (migration `0027_dec057_matrix_v22`, DEC-057 amendment 2026-11-15): integration freshness / conflict
  permissions for product_data_steward + owner_admin (management_viewer freshness + counts only), session
  authentication on the integration views, `SourceFreshness.open_conflicts` (contract 0.8.4-draft, additive),
  resolve refuses the user who raised the item; imported types / categories ACTIVE is now DECIDED.
- Tests: `tests/test_phase02_planning_import.py` (synthetic workbooks generated in tmp; idempotency, conflicts,
  compensation, retry / backoff, SHA mismatch, path refusal, encryption, golden loader, serial guard).

### 02.7 Security & Ops (commit SHA added by the orchestrator when committed)
- Security checklist `docs/security/PHASE_02_SECURITY_CHECKLIST.md` (evidence per item; sign-off rows empty
  for the Gate).
- Privacy / permission tests: `tests/test_phase02_step7_privacy.py` (16 seeded roles x 69 PHASE_02 + integration
  operations, allow / deny exactly per the seeded matrix v2.2; fresh MFA per holder role),
  `tests/test_phase02_step7_pii.py` (representative name only in its column: all application tables + logs).
- Performance: `tests/test_perf_phase02.py` (marker `perf`; TECHNICAL DEFAULT budgets).
- REV-0244: migration `0028_phase02_golden_summary` (reversible) - the counts-only golden summary is stored at
  golden-add / submit / approve; lists and write responses read it, the single GET recomputes it.
- REV-0261: one `legacy_code_disputed` item per sheet + distinct value with `row_count` / `cell_refs`
  (duplicate order rows counted); counters `legacy_rows_disputed`, `legacy_duplicate_rows_counted`.
- REV-0262 / REV-0266: `load_code_rule_golden` - maker must be an ACTIVE holder of `identity.code_rule.manage`
  (`MAKER_NOT_FOUND` / `MAKER_NOT_ACTIVE` / `ACCESS_DENIED`), audit row `identity.code_rule.console_load`;
  `--source-sha256` must be an APPLIED Planning batch (`SOURCE_BATCH_NOT_APPLIED`).
- REV-0265: freshness of an applied source advances only at APPLIED (audit `freshness_deferred_to_apply`).
- Job monitoring: `ops.monitoring.import_health` / `event_families`; `outbox_status` and `job_status` gain
  `imports` (reason `IMPORT_APPLY_FAILED`) and `outbox_status` gains `event_families`.
- Backup / rollback: drill seeds PHASE_02 rows and checks them with `ops/backup/drill_verify_phase02.py`;
  rehearsal scenarios C (0028 -> 0027 -> 0018 -> head) and D (PHASE_02 data: refused at 0022 by design,
  forward + invariants). **Fix found by the rehearsal:** migration 0025's forward re-positions
  `platform_number_counter` at the highest issued CU- / SO- / CR- number (a rollback past 0025 + forward used to
  restart the counters at 1).
- REV-0223: `db_roundtrip.sh` fails on any `platform_%` / `identity_%` / `commercial_%` / `phase02_%` function
  left after the rollback. REV-0264: `frontend/scripts/e2e.sh` `E2E_STEP=phase-XX/step-Y` -> that step's
  screenshot folder; a folder with committed screenshots is refused unless `E2E_SCREENSHOT_OVERWRITE=1`.
- Event envelope `schema_migration` = `platform_core.0028_phase02_golden_summary`.
- msoffcrypto-tool re-pinned 6.0.0 by the orchestrator (6.1.0 broke the >= 14-day rule).
- Implementation `859b95178512b473f44b336ffd0d1076d8525746`; report `c55b1316b3c2e14c971592dafc7e9bfdefc6e597`;
  review PASS (advisory) `e6355c8fb2e76d65047768af235bdad3aa549153`.

### 02.8 Report & Review
- Employer decision 2026-11-16 (DEC-005 Q-D follow-up): a resolved disputed legacy value carries over to later
  Planning imports (`d1d2f577aa117a2ae9fddaae24c958e6de22cc11`).
- Pre-gate review fixes `68b33622f92f1486c8a317e5d4f7394da59bc377`: REV-0271 carry-over (new counts
  `legacy_values_disputed_reused` / `legacy_rows_disputed_reused`, audit `identity.product_code.legacy_disputed_reused`);
  REV-0272 one disputed item per value across NOrder and Codding (key `value:<sha256[:24]>`, sheet-qualified
  cell refs); REV-0273 0028 docstring; REV-0275 synthetic factories moved to `platform_core/devtools/`.
- E2E seed import follow-up `91b921ab3d23603abb93ce9916196a00e3e85631`; CI perf stage runs the PHASE_02 perf
  tests `b3597158ecb4e5bb56759d7a082210e3cdaf1fae`.
- Phase report, Trace Map, Gate packet, UAT how-to; full local CI on `b3597158` (13/13 stages PASS).

## PHASE_03 - Engineering Tools & DXF (started by the employer 2026-12-03)

### 03.1 Discovery & Contract (commit SHAs added by the orchestrator)
- Carried PHASE_02 items (employer, PHASE_02 Gate): G-1 centre alignment of table headers/cells and KPI / summary
  counters on all built pages; page 33 «درخواست‌های باز» = SUBMITTED + APPROVED-not-applied, DRAFT counted
  separately (`ChangeRequestCounts.draft`, contract 0.8.6-draft).
- Discovery: `docs/discovery/PHASE_03_DISCOVERY.md` (scope per entity, C-77 … C-103, decided vs open, ownership per
  unit, acceptance trace), `PHASE_03_DECISION_INPUTS.md` (DEC-007/008/009/029 + new proposals N-1 … N-6, private-source
  fact list), DATA_TABLE / STATE_TRANSITIONS §6 / ERD §8 / MOCK_UI_BINDING §8 / RISKS R-48 … R-60,
  PERMISSION_MATRIX_DRAFT §9 (PROPOSED).
- Contract 0.9.0-draft: 85 planned PHASE_03 operations on 71 paths (tags engineering / supply / toolroom, step 03.4);
  new contract test `test_api_contract_planned_phase03.py`. No migration, no engine code.

### 03.2 Database (added in 03.8 from `reports/phase-03/step-2/REPORT.md`; commits `6dc6b2e`..`ab40ec3`)
- Migrations `0030_phase03_engineering_schema` (33 `engineering_*` / `supply_*` / `toolroom_*` tables +
  `commercial_cliche_artwork_approval`), `0031_phase03_db_guards` (state edges, frozen content, append-only,
  die-code / cliche / toolroom guards), `0032_phase03_seed_sources` (two read-only legacy sources, no data),
  `0033_dec062_matrix_v30` (4 roles, 38 permissions, matrix v3.0); all reversible (round trip to 0029, empty diff).
- Docs: ERD section 8, DATA_TABLE, STATE_TRANSITIONS 6.11, PERMISSION_MATRIX_DRAFT section 9 (APPROVED v3.0),
  `ops/db/grants.sql`, OpenAPI 0.9.1-draft, API_RUNTIME section 16.

### 03.3 Domain Engine (commit SHAs added by the orchestrator)
- Engine use cases in `backend/platform_core/engineering/` (+ `toolroom/services.py`), PHASE_02 service style
  (permission -> MFA -> row lock -> version -> maker-checker -> state -> rules; one audit row + one outbox event per
  state change; transactional; idempotency keys for die-code issue, fabrication request, receipt, movement,
  inspection):
  - `dxf_parse.py`: pure, read-only, deterministic DXF parser (ezdxf 1.4.5, pinned; font cache off) - red ACI 1
    seeds with the historical LEGACY_ACI1_V1 grouping (texts by insertion point, contained contours, groups > 2),
    geometry warnings, SHA-256 of the source, units from `$INSUNITS` (never assumed mm), T14 limits as technical
    defaults. Never proposes a code (ENG-02). `dxf.py`: register (same bytes -> alias), approve (DEC-029, previous
    current SUPERSEDED, new PATTERN puts ACTIVE jigs / skiving plans under review), reject, extraction run (one per
    artifact/rule/parser; candidates only in the final SUCCEEDED transaction, stable error codes otherwise).
  - `candidates.py`: triage (PROPOSE_NEW creates a DRAFT die, no code), register in the system register (DEC-007 C),
    tracker links (deterministic suggestions + confirm / reject / revoke). `mirror.py`: later candidate states follow
    the die.
  - `diecode.py` (pure) + `die_codes.py`: DEC-008 B rule revisions (create, golden replay of the tracker register,
    activate by another user, retire) and the die-code issue (explicit `engineering.die_code.issue`, idempotent,
    reuse key -> one code, per-product advisory lock, never a duplicate), confirm (confirmer != issuer), cancel.
    The sequence follows the live tracker formula (REV-0332, spec_version 2): 1 + earlier first occurrences of the
    product number (any T / material; a count, not max + 1); first occurrence per (product, material, name) for issued
    codes and per (product, name) for imported legacy codes; reuse takes the first row's sequence. REV-0333 (spec_version
    3): die names are keyed as Excel COUNTIFS / MATCH (`diecode.excel_name_key`: exact text, case-insensitive, no ي/ی,
    ZWNJ or space folding) in the issue, the register state, the golden replay and the harness - one key everywhere.
  - `tools.py`: dies, cliches, jigs, skiving plans and their revisions (approve supersedes the previous one, which is
    never changed - ENG-03; ECR implemented on approval; skiving F label / thickness never converted - DEC-065).
  - `cliches.py`: conflict raise (DISPUTED variants + one item, ENG-04) and KEEP_AS_SEPARATE resolution (DEC-009 A);
    Commercial artwork decision (C-88).
  - `changes.py` (ECR with frozen impact counts; at-risk = DEC-067 blocked), `packages.py` (up to APPROVED; release
    always `RULE_NOT_APPROVED` «در دست ساخت — فاز ۴», DEC-063), `fabrication.py` (six stages; Supply never receives),
    `toolroom/services.py` (receipt, move / issue / return, inspection; projection refresh).
  - Blocked stubs for OPEN decisions: DEC-065 (`tools.f_label_to_thickness`), DEC-066 (`dxf.scan_watched_folder`),
    DEC-067 (`changes.at_risk_count`); ONE_IS_CORRECT / DATA_ERROR / dismissal of a cliche conflict (DEC-009).
- Migration `0034_phase03_engine_numbers` (reversible): counter kinds `eng_change` (EC-), `tech_package` (TP-),
  `fab_request` (TF-).
- Error catalogue `engineering/refusals.py` + golden `phase03_refusals.golden.json`; docs/engine/ERROR_CODES.md.
- Event catalogue +82 PHASE_03 event types (golden + docs/integration/EVENT_CATALOGUE.md); schema head 0034.
- Tests: `test_phase03_engine_pure.py` (parser on synthetic drawings, die-code unit + property, tracker rules,
  machines = 0031 edges, refusal golden), `test_phase03_engine_services.py`, `test_phase03_engine_races.py`
  (REV-0323: parallel receipts, parallel die-code issue for one reuse key, contiguous promise / movement seq -
  through the engine and as raw DB inserts), `test_phase03_golden_harness.py` (private sources at test time; skipped
  without `ALEEKHAN_PRIVATE_DIR`; counts / hashes only).

### 03.4 Backend/API (commit SHAs added by the orchestrator)
- Contract 0.10.0-draft: all 106 PHASE_03 operations on 92 paths implemented and routed
  (`backend/platform_core/api/phase03/`); the planned 0.9.x drafts aligned with the 03.3 engine (schemas = served
  bodies; tracker links replace link / reconcile; `reserveDieCode` + confirm / cancel replace `issueDieCode`;
  `updateDie` / `updateCliche` removed; reject DXF, run list, candidate register, die-code list / detail,
  compatibility reject / withdraw, cliche reject / conflict detail, change withdraw, package items, fabrication
  start, toolroom locations and inspection, KPI counts of pages 7, 8, 10, 11, 13 added). `x-aleekhan-conventions`:
  `implemented_phase03` + `phase03_refusal_reasons`. `CONTRACT_VERSION` = `0.10.0-draft`.
- Every write: matrix v3.0 permission + fresh MFA where flagged, engine SoD, If-Match / ETag, Idempotency-Key (the
  HTTP key is the engine key for die codes, fabrication requests, receipts, movements, inspections), audit + outbox
  via the engine in the idempotent transaction; refusals as problem+json with stable `errors[0].code`.
- Read models never fabricate: KPI counts of stored rows, `unavailable` later-phase sections, DEC-067 at-risk
  marker, DEC-008 die-code marker, DEC-063 `release_lock`.
- REV-0334: no die-code rule write / golden-run / activation path over HTTP. REV-0339:
  `die_codes.near_duplicate_codes` + non-blocking `NEAR_DUPLICATE_DIE_NAME` warning on `reserveDieCode`. REV-0340:
  `str.casefold` kept, documented in `diecode.excel_name_key` and pinned in `test_phase03_name_key.py`. REV-0335:
  see below.
- Tests: `test_api_phase03_contract.py` (replaces `test_api_contract_planned_phase03.py`), `test_api_phase03_flows.py`,
  `test_phase03_name_key.py`. Docs: API_RUNTIME section 17, ERROR_CODES (03.4 note).
- REV-0335 / DEC-008 amendment 2026-12-08: `reissueDieCode` (`POST /engineering/die-codes/{die_code_id}/reissue`,
  107 operations on 93 paths) and engine `die_codes.reissue_die_code`: only engineering_approver
  (`engineering.die_code.issue`, MFA), mandatory reason, If-Match of the cancelled row, Idempotency-Key = issue key;
  a new RESERVED row with the same code linked by `reissue_of` (the cancelled row stays CANCELLED); audit
  `engineering.die_code.reissue` + outbox `engineering.die_code.reissued` (event catalogue +1, schema head 0035);
  refusals `DIE_CODE_NOT_CANCELLED`, `DIE_CODE_ALREADY_REISSUED`, `REISSUE_CODE_CHANGED` (golden updated);
  `reserveDieCode` keeps `DIE_CODE_IN_REGISTRY`. `DieCode` body + `reissue_of`, `reissue_reason`; `validateDieCode`
  reports the live row of a re-issued code. Migration `0035_dec008_die_code_reissue` (reversible): columns
  `reissue_of_id` (one-to-one, PROTECT) / `reissue_reason` (CHECK non-blank with the link), unique code only among
  non-cancelled rows, die-code guard extended (a repeated code only as the linked re-issue of the same die and key),
  immutable trigger, 0031 constraint naming. `test_unknown_record_is_404_never_500` parametrizes record writes only
  (no collection-create skips).

### 03.5 UI (added in 03.8 from `reports/phase-03/step-5/REPORT.md`; commits `b467785`..`40db586`)
- Pages 7, 8, 9, 10, 11, 12, 13, 14 and 17 over the 03.4 API (`frontend/src/api/phase03.ts`,
  `pages/DiesPage.tsx`, `DieDetailPage.tsx`, `FabricationPage.tsx`, `ClichesPage.tsx`, `ToolsPage.tsx`), RTL,
  1440 / 1180 / 768 / 390, keyboard, axe AA; later-phase data shown as unavailable; package release locked (DEC-063).
- REV-0344 cursor paging and server-searched pickers; PHASE_03 E2E suite `frontend/e2e/phase03.spec.ts`; fidelity
  harness specs for PHASE_03 pages (DEC-061; page 08 at 390 px exception, UIP-005).
- Migration `0036_dec062_engineering_read_rights` (matrix v3.1: engineering roles read documents up to S2 and
  products; reversible).

### 03.6 Integration (commit SHAs added by the orchestrator)
- Server-side legacy readers on the PHASE_01 import framework (receive with hash + provenance, stage, validate,
  rolled-back dry run, apply with retries + backoff, compensation by rollback, idempotent re-import, freshness at
  apply): `engineering/tracker_import.py` (`legacy_die_tracker_xlsx`, DEC-007) and `engineering/cliche_import.py`
  (`legacy_cliche_xlsx`, DEC-009); shared guards in `engineering/legacy_import.py`; apply policies registered in
  `integration/imports.py`; console commands `import_die_tracker` / `import_cliche_book` (`--expected-sha256`,
  `--dry-run`, password only from `ALEEKHAN_SRC_PASSWORD`, counts only).
- Tracker: every row -> LEG `DieTrackerEntry` (Sheet3 with row order, formula flag and register keys, REV-0336;
  Sheet1 supply log; Rahkaran export as evidence); distinct valid codes -> LEGACY / DISPUTED registry rows, never
  overwritten (`legacy_die_code_conflicting_rows`, `legacy_die_code_already_registered`, `tracker_code_invalid`,
  `value_too_long` conflict items). Cliche book: IMPORTED_UNVERIFIED rows, same code with different data ->
  DISPUTED variants + one system-raised cliche conflict (ENG-04); invalid / missing codes and bad dimensions ->
  conflict items; an earlier imported row is never touched again (`unchanged`).
- REV-0334: `die_codes.record_golden_run(caller, rule_id, *, batch_id, expected_version)` replays ONLY the code
  register of an APPLIED tracker batch whose SHA-256 equals the revision's `source_workbook_sha256`; stores
  `golden_batch`, `golden_source_sha256`, `golden_formula_rows`, `golden_invalid_code_rows`, `golden_skipped`;
  activation needs it (engine `GOLDEN_SOURCE_MISMATCH` / `GOLDEN_BATCH_NOT_APPLIED` + DB CHECK). Formula rows whose
  cell is not a 14-digit code feed the sequence but are not formula-built codes (counted, never checked).
  REV-0336: `_used` replays the golden batch's register in source row order. Still no HTTP write path.
- REV-0337: the toolroom no longer writes `engineering_tool_location_projection`; the consumer
  `engineering.tool_location_projection` (`engineering/projection.py`) rebuilds it from `toolroom.receipt.posted` /
  `toolroom.instance.moved` (inbox dedupe, state rebuild, `source_event_id` / `as_of`); production wiring
  `integration/dispatcher.py` + `run_outbox_dispatcher [--drain|--loop] [--rebuild-projection]`.
- DXF job runner `engineering/dxf_jobs.py` + `run_dxf_extractions [--status]`: one job run (`dxf_extraction`, seeded
  by 0037) per queued run, loader retries with backoff on transient I/O, all-or-nothing publication, stale RUNNING
  runs -> `RUN_STALE`, queue health counts.
- Migration `0037_phase03_integration` (reversible): rule golden source columns + CHECKs, tracker register columns +
  CHECKs + index, job definition seed. Event catalogue unchanged except the schema head (0037).
- UI: page 8 tracker KPI shows the last import time (counts of the newest applied tracker batch); page 11 import
  button explains the server-side import, KPI shows the last import time. API: optional `last_import`
  (`LegacyImportStamp`) on `getDieCounts.tracker` and `getClicheCounts`.
- Tests: `test_phase03_integration_imports.py`, `test_phase03_integration_jobs.py`, private
  `test_phase03_golden_import.py` (skips without `ALEEKHAN_PRIVATE_DIR`); synthetic workbooks
  `devtools/phase03_workbooks.py`.
- DEC-071 (b) PROVISIONAL (DEC-068 default, 2026-12-16): die-code rule create / golden run / activate over HTTP as
  MFA-protected `engineering.die_code.issue` operations (engineering_approver; creator != activator, engine
  `ACTIVATOR_IS_MAKER` + DB CHECK): `createDieCodeRule`, `getDieCodeRule`, `recordDieCodeRuleGoldenRun` (names an
  APPLIED tracker batch only, REV-0334), `activateDieCodeRule`; Idempotency-Key, ETag / If-Match, default rate
  limit, audit + outbox of the engine. Reuses the existing MFA step-up (`authz.policy`, permission flag
  `mfa_step_up`); no new page. `DieCodeRule` gains golden counts, batch id, `created_by`, `activated_by`.
- DEC-073 (a) PROVISIONAL (DEC-068 default, 2026-12-16): `dxf.retry_extraction` + `retryExtractionRun`
  (`POST /engineering/extraction-runs/{id}/retry`): engineering_approver re-queues a FAILED run as a new run
  (`attempt_no` + 1, `retry_of`), max 3 attempts; refusals `RUN_NOT_FAILED`, `RUN_ALREADY_RETRIED`,
  `EXTRACTION_ATTEMPTS_EXHAUSTED`, `RETRY_PARSER_CHANGED` (refusal golden updated); event
  `engineering.extraction_run.requeued` (catalogue golden + EVENT_CATALOGUE.md, schema head 0038).
- Migration `0038_dec073_dxf_run_retry` (reversible): `attempt_no` / `retry_of` on `engineering_dxf_extraction_run`,
  input key widened by the attempt, CHECKs + attempt guard trigger; matrix v3.2: permission
  `engineering.extraction_run.retry` (DEC-073, no MFA / BA / SoD flag) granted to `engineering_approver` only
  (3.1 -> 3.2); `docs/security/PERMISSION_MATRIX_DRAFT.md` section 11.
- Tests: `test_phase03_dec071_dec073.py` (engine, DB guard, HTTP: wrong role, missing MFA, same person activating,
  4th attempt, replayed idempotency key, stale If-Match); 0038 round trip in `test_phase03_migrations.py`; contract
  test pins updated (112 PHASE_03 operations, `x-aleekhan-provisional-by`).

### 03.7 Security & Ops (commit SHAs added by the orchestrator)
- Security checklist `docs/security/PHASE_03_SECURITY_CHECKLIST.md` (PHASE_02 format; threat analysis of the DXF
  upload / parse sandbox, the job runner, the DEC-073 retry, the DEC-071 rule API, the tracker / cliche imports and
  the outbox consumer; PROVISIONAL DEC-069..073 and the open question "does the DXF retry need MFA?"; sign-off rows
  blank for the Gate).
- Permission / privacy: `test_phase03_step7_privacy.py` (matrix from the 0033 + 0038 constants == migrated DB,
  every role's matrix version; 20 roles x 112 PHASE_03 operations over HTTP; fresh MFA for 26 operations x their 3
  holder roles); `test_phase03_step7_pii.py` (encrypted synthetic tracker via the console, cliche book, DXF runs, an
  HTTP retry; password / paths / person / notes columns found nowhere; raw values only in their evidence columns;
  parse summary counts + hashes).
- Perf: `test_perf_phase03.py` (tracker import dry run / apply on ~2x the real tracker, `DieCountsView`, die list /
  search and `SimilarDiesView` on 5000 dies - 03.4 risk 1, cliche import / list / conflicts / counts, DXF runner
  throughput, outbox dispatcher drain); `tools/ci_local.sh` perf stage writes `perf_phase03.json`.
- Job monitoring: `ops.monitoring.dxf_extraction_health` in `outbox_status` / `job_status` (`dxf_extraction`;
  reasons `DXF_RUN_STALE`, `DXF_QUEUE_BACKLOG`); `test_phase03_step7_ops.py`; runbook for `run_outbox_dispatcher`,
  `run_dxf_extractions`, `import_die_tracker`, `import_cliche_book` in `docs/ops/JOB_MONITORING.md`.
- REV-0324: `ops/db/roles_check.sh` PHASE_03 section (DELETE refused on every Engineering / toolroom table, UPDATE +
  DELETE on the append-only evidence, guard triggers, trigger <-> privilege consistency, PHASE_03 runtime as the
  app role). REV-0362: `test_phase03_step7_ops.py::test_rev0362_*` (0038 reverse refused with an attempt 2, succeeds
  and keeps the rows otherwise).
- Fixed (found by the roles check): `jobs.service._lock` locked `platform_job_definition` with `FOR UPDATE` (needs
  UPDATE, revoked from the runtime role) - every job start / finish, also the PHASE_01 housekeeping jobs, failed
  under least privilege; it now locks the job run row only (`select_for_update(of=("self",))`).
- Backup / rollback: `drill_seed.py` `seed_phase03` + `ops/backup/drill_verify_phase03.py` (before dump / after
  restore); `rollback_rehearsal.sh` scenarios E (0038 reverse refused with an attempt 2) and F (0038 reversed, 0037
  refused with executed runs, forward clean); `docs/ops/BACKUP_RESTORE.md` section 8, `ROLLBACK.md` section 3c,
  `DB_ROLES.md`, `CI.md`.
- Dev tools: `devtools/phase03_drawings.py` (synthetic DXF drawings for the drill / perf, no test-package import).
- No migration.

### 03.8 Report & Review
- Pre-gate review fixes `519913dade91d223465fa0425df6dcb2ff02d565`: REV-0371 `workflow.instances._lock` locks the
  instance row only (`select_for_update(of=("self",))`; the app role has no UPDATE on `platform_workflow_definition`)
  + `ops/db/roles_check.sh` probe "workflow step completion + cancel as the app role" (failed before the fix, passes
  after); REV-0372 evidence paths of `docs/security/PHASE_03_SECURITY_CHECKLIST.md` point to existing logs;
  REV-0373 `tools/ci_local.sh` redacts files written into stage sub-folders, committed 03.6 / 03.7 rollback logs
  re-redacted.
- ERD section 8.1: rows for migrations 0035-0038 (from the migration docstrings).
- Phase report, Trace Map, Gate packet, UAT how-to (`reports/phase-03/`).
- `d04983b`: fidelity re-measure on `5cf5daa` (`reports/phase-03/step-8/fidelity/`; page 08 @390 90.0%, pages 10/12 @390 94.8% on Linux Chromium); PHASE_00 `e2e/system-status.spec.ts` request-id race fixed (GitHub CI flake).
- Step commits: 03.1 `82d991b`, 03.2 `ab40ec3`, 03.3 `24746aa`, 03.4 `a93ae95`, 03.5 `40db586`, 03.6 `86bce2e`,
  03.7 `e0db294`, 03.8 `519913d`.

## PHASE_04 - BOM, OPC & Time Study (started by the employer 2026-12-17)

### 04.1 Discovery & Contract (commit SHAs added by the orchestrator)
- Written on machine `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`: no private source (BOM / consumption workbooks,
  Planning PRD.Form / listGH, AutoJ-BoM.py, PSD.py, time-study sheets) was read; the questions that need them are in
  `PHASE_04_DECISION_INPUTS.md` §7 for the work machine.
- Discovery: `docs/discovery/PHASE_04_DISCOVERY.md` (scope per entity, C-104 … C-145, decided vs open, ownership per
  unit, interfaces to PHASE_02 / PHASE_03, Gate trace), `PHASE_04_DECISION_INPUTS.md` (DEC-010 / DEC-011 / DEC-031 +
  new proposals N-1 … N-7, private-source questions), `PHASE_04_DECISION_PACKET_DRAFT.md` (packet text for the
  orchestrator), DATA_TABLE (INV-04-01 … INV-04-16) / STATE_TRANSITIONS §7 / ERD §9 / MOCK_UI_BINDING §9 (pages 5, 6,
  15, 16) / RISKS R-61 … R-76, PERMISSION_MATRIX_DRAFT §12 (PROPOSED v4.0), API_RUNTIME §18.
- Contract 0.11.0-draft: 100 planned PHASE_04 operations on 79 paths (tags materials / bom / opc / time-study /
  production-sheet, step 04.4), additive only; `CONTRACT_VERSION` bumped; new contract test
  `test_api_contract_planned_phase04.py`; `test_api_phase03_contract.py` now asserts that no PHASE_03 path is planned
  (instead of "nothing is planned") and the new version. No migration, no engine code.

### 04.2 Database (commit SHAs added by the orchestrator)
- Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (no private source read; nothing real seeded). All PHASE_04
  decisions still OPEN; the schema follows the packet recommendations DEC-011 (a), DEC-031 (a), DEC-076 (a),
  DEC-078, DEC-079, DEC-080 (reversible).
- Added: modules `platform_core/material/` and `platform_core/engineering/{bom,opc,time,sheet}_models.py`; migrations
  `0039_phase04_schema` (26 tables: material master / UOM / conversions / aliases, material roles, colour / finish /
  print lists, waste rules + revisions, BOM import / revision / node / line, resource classes, operation templates,
  OPC revision / operation / dependency / resource requirement, time policy / study / observation / correction /
  standard, production sheet), `0040_phase04_db_guards` (`phase04_*` triggers: draft-only children, BOM tree,
  OPC self-loop + cycle guard with advisory lock, output unit = product-type unit, unit-group copy, observation
  append-only + exclusion lifecycle, corrections contiguous, standards only from CLOSED studies and approved only
  under an APPROVED time policy, publish needs an APPROVED OPC, production sheet frozen + needs a RELEASED package;
  `fk_` / `uq_` / `ix_` renaming), `0041_phase04_seed_catalogue` (seven handoff role codes, two disabled read-only
  sources; reverse refused while PHASE_04 rows exist). No PHASE_04 permission / role (DEC-074).
- Tests: `test_phase04_schema.py`, `test_phase04_migrations.py`; factories `devtools/phase04_factories.py`;
  `ensure_catalogue()` re-creates the 0041 seed.
- Changed: `SCHEMA_MIGRATION_HEAD` -> `0041_phase04_seed_catalogue` (+ event catalogue golden);
  `test_phase03_migrations.py` leaf; `ops/db/grants.sql` + `ops/db/roles_check.sh` PHASE_04 sections (PHASE_03
  consistency queries exclude PHASE_04 tables); `backend/scripts/db_roundtrip.sh` counts `phase04_%` /
  `material_%` functions; `ruff.toml` per-file ignores for the new model files.
- Docs: `docs/db/ERD.md` §9 (built schema, migrations, guards, privileges, not-in-04.2), `DATA_TABLE.md` "04.2
  result" + invariant trace.

### 04.3 Domain Engine (commit SHAs added by the orchestrator)
- Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (no private source read). Decisions applied (first as
  DEC-068 defaults, APPROVED by the employer 2026-12-17 10:56 UTC; cited in code): DEC-010 (a), DEC-011 (a),
  DEC-031 (a), DEC-074 (a), DEC-075 (a), DEC-076 (a), DEC-077 (a, comparator only), DEC-078 (a), DEC-079 (a),
  DEC-080 (b). The approved options keep standard / policy approval and publication closed until the DEC-011 method
  sheet is signed, template and waste-rule approval and BOM-import apply closed, reconciliation outside release.
- Review follow-up: REV-0421 (wording "OPEN" / "PROVISIONAL" -> APPROVED; refusal reason
  `TEMPLATE_APPROVAL_NOT_DECIDED` renamed `TEMPLATE_APPROVAL_CLOSED`, refusal details state why the action is
  closed); REV-0422 (exclusion request / decision refused after the study is CLOSED: `STUDY_CLOSED`; standard
  approval refused when the live included sample set no longer matches `sample_set_hash`: `STANDARD_SAMPLE_STALE`;
  STATE_TRANSITIONS §7.5 note); service tests for every catalogued PHASE_04 event; PHASE_04 role x permission grid
  (`test_phase04_privacy_grid.py`) and the two new roles in the PHASE_03 HTTP grid; DATA_TABLE INV-04 04.3 trace.
- Added (engine, no HTTP): `material/units.py` (unit groups, approved factors only, no inverse / chain, PIECE vs
  PAIR), `material/aliases.py` (fold, deterministic resolution, CONFLICT never auto-resolved, steward aliases),
  `material/items.py`; `engineering/bom.py` + `bom_aggregate.py` (BOM-01 / BOM-02, waste source RULE / LINE /
  UNKNOWN, SoD, copy lineage), `opc.py` + `opc_graph.py` (DAG, parallel levels, wait without persons, resource
  requirements, shoe route confirmation), `time_study.py` + `time_standards.py` (append-only observations,
  corrections, exclusions, five separate durations, draft -> approve -> publish, `NO_APPROVED_STANDARD`),
  `release.py` (N-2 release rule set, Gate a), `production_sheets.py` (RELEASED package only, snapshot + hash,
  supersede), `reconciliation.py` (BOM / DXF comparator), `phase04_refusals.py` / `phase04_common.py` /
  `phase04_machines.py`.
- Migrations: `0042_dec074_matrix_v40` (25 permissions, two roles, owner exception 13 -> 19 pairs; reverse refused
  while a v4.0 role is assigned), `0043_phase04_engine_guards` (package release guard: APPROVED BOM + OPC and a
  named releaser; counter kinds BM / OP / TS / ST / PS).
- Events: 45 PHASE_04 event types (`material.*`, `engineering.bom_revision.*`, `opc_revision.*`,
  `resource_class.created`, `time_study.*`, `time_observation.*`, `time_policy.*`, `time_standard.*`,
  `package.released` / `superseded`, `production_sheet.*`); `SCHEMA_MIGRATION_HEAD` ->
  `0043_phase04_engine_guards`; golden + `docs/integration/EVENT_CATALOGUE.md` regenerated.
- Tests: `test_phase04_engine_pure.py` (hypothesis properties: OPC cycle vs transitive closure, aggregate vs
  occurrence walk), `test_phase04_engine_services.py` (incl. a race test), `test_phase04_gate_b_golden.py` (SKIPPED
  without private sources), `test_phase04_migrations.py` (0042 / 0043 round trip, refusal); matrix-version pins of
  earlier phases moved to v4.0.
- Docs: `docs/engine/ERROR_CODES.md` (PHASE_04 reasons), `docs/db/ERD.md` §9.1, `PERMISSION_MATRIX_DRAFT.md` §12
  status; `backend/scripts/db_roundtrip.sh` rollback-to-0041 check.

### 04.3 rework 2 (REV-0431, REV-0434, REV-0435; commit SHAs added by the orchestrator)
- REV-0431 [P1]: a RELEASED technical package pins the exact BOM / OPC revision its release check covered.
  Migration `0044_package_release_pins` (columns `released_bom_revision` / `released_opc_revision`, three CHECKs,
  write-once package guard, sheet guard on the pins, frozen trigger widened; backfill from the release event;
  reversible). `release.release_technical_package` locks the checked BOM / OPC rows (FOR UPDATE) and sets the pins;
  `production_sheets.build_sheet_content` uses exactly the pins (`PACKAGE_NOT_RELEASED` without them). A newer
  approved BOM / OPC revision does not change the released package: the employer's recommended option (a new
  revision requires a new release; DEC-068 default) - production sheets keep the pinned revisions until a new
  package revision is released. `SCHEMA_MIGRATION_HEAD` -> `0044_package_release_pins` (event golden and
  `docs/integration/EVENT_CATALOGUE.md` header updated; catalogue unchanged).
- API (additive): `TechnicalPackage.released_bom_revision_id` / `released_opc_revision_id` (contract schema +
  serializer); engine read model `release.check_release` / `released_revisions`.
- Tests: reviewer scenario (release with b1 / o1, approve b2 / o2 -> package still pins b1 / o1, sheet from b1 / o1,
  a new release moves to b2 / o2), DB guard tests, row-lock test, 0044 round trip + backfill
  (`test_phase04_migrations.py`), leaf updates; `backend/scripts/db_roundtrip.sh` rollback-to-0043 check.
- REV-0434: `frontend/src/phase02.test.tsx` code-preview test waits for the loaded style list (deterministic).
- REV-0435: `PERMISSION_MATRIX_DRAFT.md` OPC approval note reflects DEC-010 (a) APPROVED.

### 04.4 Backend / API (commit SHAs added by the orchestrator)
- Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`. Contract `0.12.0-draft` (`CONTRACT_VERSION`): the 100
  PHASE_04 operations (79 paths) are implemented and routed (`platform_core/api/phase04/`: material, BOM, OPC, time,
  sheet views; `bodies.py` generated from the contract; read models in `serializers.py`), with permission per action
  (matrix v4.0), fresh MFA, GLOBAL record scope, ETag / If-Match, Idempotency-Key replay, cursor pagination, request
  id, throttling and problem+json as in 03.4 (`docs/api/API_RUNTIME.md` §19).
- Decisions applied: DEC-077 (reconciliation = comparator report, outside release), DEC-079 (sheet issue for a
  RELEASED package only), DEC-075 (`releaseTechnicalPackage` routed to `release.release_technical_package`;
  `PACKAGE_RELEASE_BLOCKED` refusal and the DEC-063 lock text removed from the API). Closed by the approved options
  (409 `RULE_NOT_APPROVED` + engine reason): `approveTimePolicy`, `approveTimeStandard`, `publishTimeStandard`
  (DEC-011), `approveOperationTemplate` (DEC-010 (a)), `approveWasteRule`, `applyBomImport` (DEC-031 (a)).
- Engine additions for the routed reference / draft-edit operations: `engineering/phase04_reference.py`
  (material roles, BOM attribute values, resource class edits, operation templates, waste rule drafts, BOM import
  staging, DRAFT edits, time study edits) and `engineering/phase04_read.py`; 11 new event types (237 catalogued;
  golden + `docs/integration/EVENT_CATALOGUE.md` regenerated). `time_standards` closes approval / publication until
  the DEC-011 method sheet is signed (`TIME_METHOD_NOT_APPROVED`).
- Contract changes: planned markers removed; `x-aleekhan-closed-by` on the six closed operations;
  `implemented_phase04` + `phase04_refusal_reasons` conventions; schemas aligned with the engine (reconciliation,
  production sheet, time study evaluation, observations, OPC operation children); `PackageReleaseLock` reason
  `RELEASE_RULE_SET`. No migration.
- Tests: `test_api_phase04_contract.py` (replaces `test_api_contract_planned_phase04.py`), `test_api_phase04_flows.py`,
  release flow in `test_api_phase03_flows.py`, `test_api_phase03_contract.py` / `test_api_phase02_contract.py`
  (version, `ts` / `map` body kinds), engine event test for the 04.4 services in `test_phase04_engine_services.py`.

### PHASE_04 speed pass - migration layout (test/CI speed; commit SHAs added by the orchestrator)
- Changed: `0004_integration`, `0007_phase01_platform_schema`, `0019_phase02_identity_commercial_schema`,
  `0030_phase03_engineering_schema` restructured like `0039` in 04.2: indexes/constraints in `CreateModel.options`,
  non-circular AddFields folded into their CreateModel; only circular FKs, ops on earlier tables and the items that
  use those columns stay separate, right after the CreateModels they need. Operations 53/478/305/486 -> 9/46/21/52.
- Same names, dependencies, column order and database schema (pg_dump diff empty at 0003/0004/0007/0019/0030/head,
  reverse head -> 0003 and forward again identical; `makemigrations --check` clean): `reports/phase-04/speed/`.
  Applied databases are unaffected (applied migrations are not re-run). No new migration.

### 04.5 UI (added in 04.8 from `reports/phase-04/step-5/REPORT.md`; commits `3085eb0`, `664b273`)
- Pages `BomPage` (15), `OpcPage` (16), `TimeStudyPage` (16 sub-view), `MaterialsPage`, `ProductionSheetPage` (5 / 6)
  with PHASE_04 api / queries / labels; routes `#/engineering/{bom,opc,time-studies,materials,production-sheets}`; nav
  gated by permissions. Page 17: the DEC-075 rule set replaces the old lock text; real release (If-Match + MFA); the
  pinned BOM / OPC revisions are shown.
- Closed actions show their reason, never a fake success: standard approve / publish and policy approve (DEC-011),
  template approve (DEC-010), waste-rule approve and import apply (DEC-031); sheet PDF disabled («no PDF», REV-0443).
- `664b273` E2E fixes (real UI bugs): wide tables scroll on phones, dialog Escape after a refused submit, resource
  classes paged (page_size 200 refused), chip contrast, sheet header at 390, sheet totals show the material.
- Tests: `frontend/e2e/phase04.spec.ts` (7 tests), `frontend/src/phase04.test.tsx`; 40 screenshots
  (`reports/phase-04/step-5/screenshots/`). No migration.

### 04.6 Integration (added in 04.8 from `reports/phase-04/step-6/REPORT.md`; commit `ba8bf83`)
- `material/rahkaran_import.py` + command `import_rahkaran_items` (DEC-076 (a): read-only, hash-pinned file, operator
  layout JSON outside the repository, never guessed; staging -> validation -> dry run / apply; transient DB errors
  retried with backoff; failed apply compensated (`IMPORT_APPLY_FAILED`); freshness only on success; renamed code ->
  DISPUTED, never merged; numeric code cells never padded; retirement of missing items deferred to DEC-016).
- `engineering/bom_workbook_import.py` + command `bom_import_dry_run` (DEC-031 (a): staged rows, proposed column map
  on exact label matches only, unmapped cells kept; `decide_column_map()` with MFA / SoD / If-Match, final; apply
  stays `RULE_NOT_APPROVED` even after a CONFIRMED map).
- `engineering/gate_b_extract.py` + `tests/test_phase04_gate_b_golden.py` (SKIPPED without `ALEEKHAN_PRIVATE_DIR`,
  FAILS on an invalid extract) and `docs/integration/GATE_B_AIO_PROG.md`.
- Migration `0045_phase04_integration` (column-map table, both sources enabled, job type; reverse refused while a
  column map exists). 4 new events; `SCHEMA_MIGRATION_HEAD` -> 0045. `docs/integration/README.md` section 12.

### 04.7 Security & Ops (commit SHAs added by the orchestrator)
- Added: `docs/security/PHASE_04_SECURITY_CHECKLIST.md` (threat table, evidence paths, sign-off rows blank).
- Added: privacy / permission tests `test_phase04_step7_privacy.py` (matrix v4.0 == seed for 22 roles, HTTP grid
  for the 12 roles the 04.4 grid does not walk, fresh MFA over HTTP, observer A vs B, append-only observations /
  corrections / audit, no cost / salary column or property, no export), `test_phase04_step7_pii.py` (encrypted
  synthetic Rahkaran export + BOM dry run: raw content only in its evidence columns, never in logs / audit /
  outbox / console).
- Added: `test_perf_phase04.py` (BOM aggregate on 521 nodes / 1000 lines, OPC validation on 300 ops / 580 edges,
  material / observation lists, Rahkaran import 5000 rows; TECHNICAL DEFAULT budgets); ci_local perf stage writes
  `perf_phase04.json`.
- Added: `ops.monitoring.bom_dry_run_health` in `job_status` / `outbox_status` (reasons `BOM_DRY_RUN_STALE`,
  `BOM_DRY_RUN_RETRY_NEEDED`); `dry_run_bom_import` finishes stale RUNNING dry-run job runs of the import FAILED
  `RUN_STALE` before a new run.
- Added: roles check for the 0042-0045 objects and the PHASE_04 runtime as the app role; `grants.sql` revokes
  DELETE on `engineering_bom_import_column_map` (04.6 gap); drill PHASE_04 seed + `drill_verify_phase04.py`;
  rollback rehearsal scenarios G / H.
- Fixed: test-order fragility with `--reuse-db` after transactional flushes: `devtools.engine_fixtures
  .ensure_migration_seeds` re-creates the migration seed rows (identical to a fresh migrate) from a session fixture.
- Changed: OpenAPI `BomImport` description text (counts filled after the dry run); contract version unchanged.

### 04.8 Report & Review (commits `85e5b6f`, `715eb72`, `7df109b`; report / docs commit by the orchestrator)
- REV-0452: DEC-061 fidelity specs and fit CSS for pages 5 / 6 / 15 / 16 (`frontend/e2e/fidelity/specs/page-0{5,6}.json`,
  `page-1{5,6}.json`, `tools/p04_hand_specs.py`, `tools/p04_fit_css.py`, `src/styles/phase04.css`,
  `src/styles/phase04-fit.css`; production sheet layout); final 18-page baseline
  `reports/phase-04/step-8/fidelity/BASELINE.md` (05 / 06 / 16 and 15 @1180 below 95 %: PROPOSED exceptions
  UIP-008..010, employer card pending; page 08 @390 87.7 % below the accepted 90.0 %).
- REV-0461: the 0045 reverse is also refused while a `bom_import_dry_run` job run exists (job history never deleted);
  `test_0045_reverse_is_refused_while_a_dry_run_job_run_exists`. Only the reverse function of 0045 changed.
- REV-0462: `test_column_map_decision_is_refused_without_a_fresh_mfa`. REV-0453: OPC row actions at 768.
  REV-0454: no If-Match fallback to 0 on pages 15 / 16 / time study / 17 (vitest).
- REV-0471: race-safe stale dry-run sweep (`jobs.service.finish_stale` / `finish_if_open`); the VALIDATED edge and the
  job run SUCCEEDED commit together; a slow run swept meanwhile returns STAGED / `RUN_STALE` without an error
  (`tests/test_phase04_step8_stale_sweep.py`, 5 tests; docs/ops/JOB_MONITORING.md, BACKUP_RESTORE.md section 9).
- E2E infrastructure: `runserver_e2e` closes the DB connection after every request (long fidelity runs exhausted
  `max_connections`); `tests/test_runserver_e2e.py`. Page 17 mockup structure restored.
- Docs: ERD 9.1 row 0045; ROLLBACK 3d (REV-0461); CHANGELOG 04.5 / 04.6 entries (missing before); phase report,
  Trace Map, Gate packet and UAT how-to (`reports/phase-04/`).
- Step commits: 04.1 `04a77e6`, 04.2 `538826f`, 04.3 `f19f40f`, 04.4 `15c1f6a` + `4d18ecd`, speed pass `cd53bc0`,
  04.5 `664b273`, 04.6 `ba8bf83`, 04.7 `8e0afd0`, 04.8 `7df109b`.

## PHASE_05 - Planning & Finite Capacity (started 2026-12-19, PROVISIONAL DEC-068 default)

### 05.1 Discovery & Contract (commit SHAs added by the orchestrator)
- Written on machine `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`: no private source was read; the factory's calendar,
  shift and staffing data were never supplied (register DEC-013 / DEC-034). Questions for the employer and the work
  machine: `PHASE_05_DECISION_INPUTS.md` §6.
- Discovery: `docs/discovery/PHASE_05_DISCOVERY.md` (scope per entity, C-146 … C-200, decided vs open, ownership per
  unit, interfaces to PHASE_02 / PHASE_03 / PHASE_04, Gate trace, out of scope), `PHASE_05_DECISION_INPUTS.md`
  (DEC-012, DEC-013, DEC-034, DEC-014, later-phase DEC-015 / 016 / 017 / 033, DEC-011 method-sheet follow-up, new
  proposals N5-1 … N5-10, blocking table), `PHASE_05_DECISION_PACKET_DRAFT.md` (packet text for the orchestrator),
  DATA_TABLE (INV-05-01 … INV-05-20) / STATE_TRANSITIONS §8 / MOCK_UI_BINDING §10 (pages 3, 30, 31, 32, 33, 51) /
  RISKS R-77 … R-94 / CONFLICTS pointer, PERMISSION_MATRIX_DRAFT §13 (PROPOSED v5.0), API_RUNTIME §20.
- Contract 0.13.0-draft: 99 planned PHASE_05 operations on 76 paths (tags planning-program / planning-capacity /
  planning-schedule / resources / maintenance, step 05.4), additive only; `CONTRACT_VERSION` bumped; new contract test
  `test_api_contract_planned_phase05.py`; `test_api_phase04_contract.py` now asserts that no PHASE_04 path is planned
  (instead of "nothing is planned"); version assertions of the PHASE_03 / PHASE_04 contract tests updated. No
  migration, no engine code.

### 05.2 Database (commit SHAs added by the orchestrator)
- Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (no private source read; nothing real seeded). Decisions
  applied PROVISIONAL (DEC-068 default): DEC-084 … DEC-093 (N5-1 … N5-10 (a)), DEC-013 / 014 / 034 (a), DEC-012 (b).
- Added: modules `platform_core/{planning,resources,workforce,maintenance}/`; migrations `0046_phase05_schema` (33
  tables, constraints / indexes inside CreateModel options), `0047_phase05_db_guards` (`phase05_*` triggers, six
  btree_gist exclusion constraints, `planning_demand_v`, `fk_` / `uq_` / `ix_` renaming), `0048_phase05_seed_catalogue`
  (job type `capacity_solve`; reverse refused while PHASE_05 data exists), `0049_dec084_matrix_v50` (matrix v5.0:
  29 permissions, three BUSINESS roles without users, owner exception 19 -> 26 pairs; reverse refused while a v5.0
  role is held); `devtools/phase05_factories.py`; tests `test_phase05_schema.py`, `test_phase05_migrations.py`.
- Changed: `authz/policy.py` OWNER_BA_ACTIONS (+7), schema head 0049 (`engine/events.py`, event catalogue golden),
  matrix-version expectations of the PHASE_01 … PHASE_04 tests, `ops/db/grants.sql` / `ops/db/roles_check.sh`
  PHASE_05 sections (PHASE_04 draft-only count limited to `engineering_*`), `backend/scripts/db_roundtrip.sh`
  (`phase05_%` family, rollback to 0045), `docs/db/ERD.md` §10, `ruff.toml` per-file ignores.
- Rework 1 (REV-0521 / 0522 / 0523): machine allocations bounded by the approved parallel slots
  (`slot_no <= coalesce(slots_approved, 1)`, C-179) in both allocation guards through the new
  `phase05_allocation_resource_check` (machine row read `FOR SHARE`); approved slots never drop below a slot of a
  future committed allocation; CHECK `ck_*_slot_machine_only` (replaces `ck_*_person_one_slot`: a person, tool copy
  or rack place is one unit); race test `test_phase05_db_races.py` (retire vs committed allocation, both orders);
  `PERMISSION_MATRIX_DRAFT.md` §13 records DEC-084 (a) PROVISIONAL seeded by 0049. REV-0524 (event catalogue)
  deferred to 05.3.

### 05.3 Domain Engine (commit SHAs added by the orchestrator)
- Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (no private source read; every test value SYNTHETIC).
  Decisions applied PROVISIONAL (DEC-068 default): DEC-084 … DEC-093 (a), DEC-013 / 014 / 034 (a), DEC-012 (b).
- Added: engine services `planning/{programs,scenarios,runs,apply,fasttrack,capacity,snapshot,solver,
  calendar_windows,machines,refusals,p5common}.py` and `resources/calendars.py` (programs / forecast lines /
  DEC-089 (a) consumption preview + apply + demand buckets; calendar revisions with shifts, breaks, week pattern,
  crew rotation, exceptions; capacity read model from APPROVED calendars only; scenarios, scope, schedule repair,
  resource transfers (DEC-091 (a)), planning estimates; solver runs through the `capacity_solve` job with
  idempotent start, cancel QUEUED / RUNNING, time limit, stale lease, single short result transaction with a
  bounded lock wait (REV-0525); OR-Tools CP-SAT model (single worker, fixed seed) + independent checker;
  approve run (creator never decides, warnings acknowledged); apply -> COMMITTED schedule version (stale-input
  and frozen-window checks, TENTATIVE commitments while the rule set is the TECHNICAL DEFAULT); FastTrack
  (WHAT_IF only, approval `RULE_NOT_APPROVED` DEC-014)); 42 PHASE_05 event types in `engine/events.py`
  (REV-0524) + golden + `docs/integration/EVENT_CATALOGUE.md`; refusal golden `phase05_refusals.golden.json`,
  solver golden `phase05_solver_syn.golden.json`; `jobs.service.cancel_for_owner`; tests
  `test_phase05_engine_pure.py`, `test_phase05_engine_services.py`, `test_phase05_engine_races.py`, helper
  `tests/phase05_world.py`; `docs/engine/ERROR_CODES.md` PHASE_05 section.
- Dependency: `ortools==9.15.6755` (ADR-001 solver; transitive absl-py, immutabledict, pandas, protobuf,
  python-dateutil pinned in `requirements.lock`; `tzdata` now unconditional).
- Rework 1 (REV-0531..0534): forecast lines of a program version may not overlap (same product / unit,
  overlapping period, overlapping style / customer scope, NULL = every one) - refused `FORECAST_LINE_OVERLAP`
  on add / change / submit / preview, so an order line matches one line and its excess counts once as firm
  (PLAN-01, no double count); apply of a scoped committable run refused `APPLY_SCOPE_INCOMPLETE` while an order
  line outside the scope holds a current commitment; a cancel between the job start and QUEUED -> RUNNING now
  closes the `capacity_solve` job; refusal golden 40 reasons. No migration.

### 05.4 Backend/API (added in 05.8 from `reports/phase-05/step-4/REPORT.md`; commit `0a0b87a`)
- Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (every value SYNTHETIC). No migration.
- Added: `api/phase05/` (97 routes over the 05.3 engine: permission per action, fresh MFA on the 9 approval
  permissions, line record scope, ETag / If-Match, Idempotency-Key, cursor pagination, request id, rate limit,
  problem+json); engine services `resources/lines.py`, `workforce/roster.py`, `maintenance/register.py`,
  `resources/calendars.replace_calendar_content`, `planning/capacity.compute_available`, `planning/read_models.py`;
  `management/commands/run_capacity_solves.py` (worker without Celery: stale leases, queued runs, `--status`);
  20 event types (catalogue 283 -> 303); refusal reasons `MACHINE_IN_COMMITTED_SCHEDULE`, `PERIOD_OVERLAP` (42);
  tests `test_api_phase05_contract.py`, `test_api_phase05_flows.py`.
- Contract 0.14.0-draft: 97 of 99 PHASE_05 operations routed; `getProgramMaterialRequirements` and `screenCapacity`
  stay PLANNED with a reason; planned 0.13.0 schemas reshaped to the engine (not purely additive; no client before).
- REV-0536: aggregate `firm` = every matching firm order; `consumption_pending` / WARNING `CONSUMPTION_NOT_APPLIED`.

### 05.5 UI (added in 05.8 from `reports/phase-05/step-5/REPORT.md`; commit `816ff6e`)
- Frontend only. Pages 3 (`PlanningTowerPage`), 30 (`ProgramsPage`), 31 (`SchedulePage`, accessible Gantt), 32
  (`ScenariosPage`), 51 (`MachinesPage`, PHASE_05 part) and the calendar editor (`CalendarsPage`); WHAT_IF output in
  its own zone «تعهد نمی‌سازد»; TENTATIVE / FIRM chips; unknown = «نامشخص»; closed actions disabled with the reason
  (DEC-014 / DEC-015 / C-33); page 33 unchanged (C-184).
- Tests: `src/phase05.test.tsx` (15 vitest), `e2e/phase05.spec.ts` (9 flows); fidelity specs pages 03 / 30 / 31 / 32 /
  51 (`e2e/fidelity`), generated `phase05-fit.css`; 23 pages >= 95 % at 1440 / 1180 / 768 / 390.

### 05.6 Integration (added in 05.8 from `reports/phase-05/step-6/REPORT.md`; commit `43a6b4f`)
- Added: consumer `planning.input_freshness` (PHASE_02 / 03 / 04 events -> append-only `planning_input_signal`,
  conflict queue `planning_repair_need`; never edits the committed schedule), retries with backoff, dead letter ->
  compensation (`INPUT_UNKNOWN`, `INPUT_DELIVERY_FAILED`), carry-over of open needs at apply; migration
  `0050_phase05_integration` (reverse refused while rows exist); contract 0.15.0-draft (+4 operations: input
  freshness, repair needs list / read / resolve); events `planning.repair_need.{raised,resolved,dismissed}` (306);
  `ops/jobs/run_capacity_solves.sh`, systemd templates `ops/systemd/aleekhan-{capacity-solves,outbox-dispatcher}`,
  `job_status` block `capacity_solve`.
- Fixed: REV-0537 (line scope re-checked on the locked row), REV-0539 (stale consumption flagged, not subtracted),
  REV-0551 / REV-0552 (screenshots, Gantt labels), REV-0554 (`phase05_world.approved_policy`).

### 05.7 Security & Ops (commit SHAs added by the orchestrator)
- Written on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (no private source read; every value SYNTHETIC). No migration.
- Fixed: REV-0560 (an owner's audited discard of a dead-lettered planning input closes the lost input: freshness
  leaves `INPUT_UNKNOWN`, `PLANNING_INPUT_LOST` clears, the `INPUT_DELIVERY_FAILED` need stays OPEN), REV-0561
  (`capacity_solve_health` passes `using` to the lost-input count), REV-0538 (least privilege: per-person capacity
  only for the lines on which the caller holds `resource.workforce.read`; otherwise a WARNING
  `PERSONS_NOT_VISIBLE`; scenario page shows "—" with the reason; OpenAPI description only, still 0.15.0-draft);
  05.6 gap: `planning_input_signal` UPDATE / DELETE and `planning_repair_need` DELETE revoked from the app role.
- Added: `docs/security/PHASE_05_SECURITY_CHECKLIST.md` (threat table: solver DoS, scenario spam, MFA / SoD on
  approval and apply, admin rights, line scope, roster minimisation, capacity exposure, input consumer, committed
  schedule; signature rows blank); tests `test_phase05_step7_privacy.py`, `test_phase05_step7_pii.py`,
  `test_phase05_step7_ops.py`, `test_perf_phase05.py` (marker `perf`); licence check `tools/licence_check.py` +
  `tools/licence_policy.json` + unit tests (security stage); `devtools/phase05_engine.py` (`seed_phase05`, used by
  the drill, the rehearsal and the roles check); drill PHASE_05 seed + `ops/backup/drill_verify_phase05.py`;
  rollback rehearsal scenarios I / J (0046-0050); roles check: 0049 / 0050 objects and the PHASE_05 runtime as the
  app role; systemd worker limits `MemoryMax` / `CPUQuota` / `TasksMax` (TECHNICAL DEFAULT); e2e viewer KPI check.
- Docs: JOB_MONITORING "05.7 additions", BACKUP_RESTORE section 10, ROLLBACK section 3e, DB_ROLES, CI,
  integration README section 13 (discard path).

### 05.8 Report & Review (report / docs commit by the orchestrator; no code, no migration)
- Phase report, Trace Map, Gate packet and UAT how-to (`reports/phase-05/`); ERD 10.1 row 0050; CHANGELOG 05.4 / 05.5 /
  05.6 entries (missing before). Full CI on one commit (DEC-083): result in `reports/phase-05/step-8/logs/`.
- Step commits: 05.1 `00e560a`, 05.2 `91c13f1`, 05.3 `64c71cc`, 05.4 `0a0b87a`, 05.5 `816ff6e`, 05.6 `43a6b4f`,
  05.7 `62fdf31`.

## PHASE_06 - Warehouse, Supply & ERP Snapshot (started 2026-12-22, employer card)

### 06.1 Discovery & Contract (commit SHAs added by the orchestrator)
- Written on machine `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`: no private source was read (neither `ListData (2).xlsx`
  nor `WH-.xlsm`). Questions for the employer and the work machine: `PHASE_06_DECISION_INPUTS.md` §6.
- Discovery: `docs/discovery/PHASE_06_DISCOVERY.md` (acceptance WH-01 … WH-05 + catalogue QA, scope per entity,
  C-201 … C-255, decided vs open, ownership, re-use of PHASE_00 … PHASE_05, data table with INV-06-01 … INV-06-14,
  state machines, UI binding for pages 18 / 19 / 20 / 24 / 43 / 44 / 49, risks R-95 … R-112, Gate trace),
  `PHASE_06_DECISION_INPUTS.md` (DEC-015, DEC-016, DEC-017, DEC-033, later-phase DEC-019 / 025 / 030 / 067, new
  proposals N6-1 … N6-13, blocking table), `PHASE_06_DECISION_PACKET_DRAFT.md`; pointer sections in CONFLICTS,
  RISKS, DATA_TABLE, STATE_TRANSITIONS (§9), MOCK_UI_BINDING (§11); PERMISSION_MATRIX_DRAFT §14 (PROPOSED v6.0);
  API_RUNTIME §23.
- Contract 0.16.0-draft: 81 planned PHASE_06 operations on 68 paths (step 06.4), additive only; `CONTRACT_VERSION`
  bumped; new contract test `test_api_contract_planned_phase06.py` (13 tests); version assertions of the PHASE_03 /
  PHASE_04 / PHASE_05 contract tests updated. No migration, no engine code, no data mutated.

### 06.2 Database (commit SHAs added by the orchestrator)
- Written on machine `cloud-vm` without `ALEEKHAN_PRIVATE_DIR`; every PHASE_06 decision still OPEN: the schema
  supports the recommended option of each packet; no factory value is seeded; the only seed is matrix v6.0 (0054)
  after DEC-094 was APPROVED.
- Added: migrations `0051_phase06_schema` (27 tables: `warehouse_*` 15, `supply_*` 7, `integration_*` 5; all
  constraints / indexes inside CreateModel), `0052_phase06_db_guards` (22 `phase06_*` functions, ledger -> balance
  posting with row locks, no negative stock, no double reservation, append-only ledger / receipts / raw cells /
  snapshot lines, view `supply_order_line_received_v`, `fk_` / `uq_` / `ix_` names), `0053_phase06_rollback_guard`
  (seeds nothing; reverse refused while PHASE_06 data exists); models `warehouse/`, `supply/material_models.py`,
  `integration/phase06_models.py`; test factories `devtools/phase06_factories.py`; tests `test_phase06_schema.py`,
  `test_phase06_db_races.py`, `test_phase06_migrations.py`; ERD §11; `ops/db/grants.sql` / `roles_check.sh` /
  `backend/scripts/db_roundtrip.sh` PHASE_06 sections.
- Added (DEC-094 = N6-1 (a) APPROVED 2026-12-22): migration `0054_dec094_matrix_v60` — permission matrix v6.0, 37
  PHASE_06 permissions (8 with MFA + BA + SoD), five BUSINESS roles `warehouse_officer`, `warehouse_manager`,
  `qa_inspector`, `supply_manager`, `data_integration_officer` (no user assigned, DEC-003), §14 grants except five
  WITHHELD permissions whose every operation is blocked by OPEN DEC-015 / DEC-017 (`warehouse.receipt.post`,
  `warehouse.issue.post`, `warehouse.opening.post`, `qa.material_hold.release`, `supply.requirement.run`); re-used
  roles to 6.0; owner BA exception 26 -> 31 (`authz.policy.OWNER_BA_ACTIONS`); reverse refused while a v6.0 role is
  held; test `test_phase06_matrix.py`; `roles_check.sh` v6.0 probes; matrix doc §14 APPROVED v6.0.
- Changed: migration head 0054 in `engine/events.py`, the event catalogue golden file and the PHASE_03 / 04 / 05 / 06
  migration tests; `test_schema.py` expects the PHASE_06 tables; role / version / owner-BA expectations of the
  PHASE_01 – 05 schema, authz and privacy tests follow matrix v6.0; the test catalogue helper re-creates v6.0.
- Fixed (06.1 review P3): REV-0602 (the PHASE_05 contract test asserts `x-aleekhan-decided-by` on the operations no
  longer PROVISIONAL), REV-0604 (rationale in `PHASE_06_DISCOVERY.md` §10).
- Fixed (06.2 review R1): REV-0611 (0052 edited in place, not yet released: a REVERSAL of a RECEIPT entry with a GAP
  allocation is refused, `RECEIPT_ALLOCATED_TO_GAP`; reversal locks the lot `FOR UPDATE`; the allocation guard locks
  the lot before its "not reversed" check; regression + two-connection race tests), REV-0612 (PROVISIONAL DB guards
  listed in `PHASE_06_DISCOVERY.md` §4.1), REV-0613 (report §6 aligned with the decision log).

### 06.3 Domain Engine (commit SHAs added by the orchestrator)
- Written on machine `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (no private source read; every test value
  SYNTHETIC). DEC-094 APPROVED (a); DEC-015 asked, implemented per recommendation (a) behind the rule switch;
  DEC-095..106 (a) PROVISIONAL where they decide only HOW (list in `reports/phase-06/step-3/REPORT.md`).
- Added: engine services `warehouse/{refusals,gates,pure,machines,w6common,postings,holds,separations,gaps,
  snapshots}.py`, `integration/phase06_import.py` (import profiles + revisions, Rahkaran workbook import: raw
  cells with formula text and cached value, IGNORED_SENSITIVE columns never stored / staged, staging + validation
  through the 00.6 framework, snapshot), `integration/reconciliation.py` (differences only, never adjusts),
  `supply/requirements.py` (DEC-106 (a) formula, gated); one rule switch = the reviewed registry
  `engine/rules._APPROVED_RULE_DECISIONS` (empty: every operation blocked by DEC-015 / 016 / 017 / 106 answers 409
  `RULE_NOT_APPROVED`); snapshot freshness `UNKNOWN` while the allowed age (parameter
  `warehouse.snapshot.max_age_hours`) is not configured; 52 PHASE_06 event types in `engine/events.py` + golden +
  `docs/integration/EVENT_CATALOGUE.md`; refusal golden `phase06_refusals.golden.json`; price / amount / tax /
  discount words in the sensitive-key deny-list (`engine/redaction.py`, R-104); tests
  `test_phase06_engine_pure.py` (incl. hypothesis properties), `test_phase06_engine_services.py` (incl. the
  synthetic golden workbook import), `test_phase06_engine_races.py`, helper `tests/phase06_world.py`;
  `docs/engine/ERROR_CODES.md` PHASE_06 section. No migration.
- Rework cycle 1 (review R1 REWORK): REV-0631 every operation the DEC-094 packet lists as blocked while open is
  gated by its own decision (`setLotGrade` / `reserveSeparation` DEC-096, `reserveSeparation` DEC-097,
  `postOpeningBalance` DEC-095, `closeGapCase` / `cancelGapCase` DEC-098, `listRawCells` DEC-101; reasons
  `RESERVATION_RULE_NOT_APPROVED`, `GAP_RULE_NOT_APPROVED`, `RAW_CELL_RULE_NOT_APPROVED`); REV-0632 idempotent
  replays compare the full canonical request per posting kind (422 `IDEMPOTENCY_PAYLOAD_MISMATCH`); REV-0633
  DEC-095..106 labelled "recommended option implemented behind its closed gate; not yet asked" (no DEC-068
  default); REV-0634 DEC-016 (c): same-date export accepted and flagged `SAME_AS_OF`, banner uses the labelled 24 h
  TECHNICAL_DEFAULT of the source until the parameter exists - migration `0055_phase06_snapshot_same_as_of`
  (function body of `phase06_snapshot_guard()` only, reversible; head pins moved); REV-0635 `raw_cells`
  offset / limit validated.

### 06.4 Backend/API (commit SHAs added by the orchestrator)
- Written on machine `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` (no private source read; every test value
  SYNTHETIC). Contract 0.17.0-draft: 63 of 81 PHASE_06 operations routed (`platform_core/api/phase06/`), 18 kept
  PLANNED with `x-aleekhan-planned-reason` (13 supply operations, requirement-run list / start, batch
  re-validation, ERP adjustment task, location update); `implemented_phase06` conventions; listRawCells bounds and
  the snapshot banner (threshold_hours, threshold_basis, flags) in the schemas (`docs/api/API_RUNTIME.md` §24).
- DEC-015 (a) PROVISIONAL (DEC-068 default) opened in `engine/rules._APPROVED_RULE_DECISIONS`;
  `warehouse/gates.DECISION_STATE["DEC-015"] = "PROVISIONAL"` (REV-0636); `gates.is_open` / `closed_decisions`.
- REV-0637: receipt replay changing owner, customer, supply order or supply order line -> 422.
- Tests: `test_api_phase06_contract.py`, `test_api_phase06_flows.py` (new); `test_api_contract_planned_phase06.py`
  removed; registry / gate tests of `test_engine_rules_state.py`, `test_phase06_engine_pure.py`,
  `test_phase06_engine_services.py` updated for the open DEC-015; version asserts of the PHASE_03 / 04 / 05 contract
  tests.
- DEC-095 APPROVED option (c) by the employer (2026-12-22 13:33 UTC): registry line in `engine/rules`,
  `gates.DECISION_STATE["DEC-095"] = "APPROVED"`; `postOpeningBalance` SNAPSHOT_UNLOTTED (one UNLOTTED lot per
  material from the ACCOUNTED Rahkaran totals, WAREHOUSE-level location, once, poster != accountant) and
  PHYSICAL_COUNT wave replacement of a material group (unlotted lot closed out by COUNT_ADJUSTMENT_OUT, the group
  ends at exactly the counted quantity); an unlotted lot never serves a graded line. Migration
  `0056_phase06_unlotted_opening` (lot kind UNLOTTED, `uq_warehouse_material_lot_one_unlotted`,
  `ck_warehouse_material_lot_unlotted_shape`, ledger guard `trg_warehouse_stock_ledger_a_unlotted`; reverse refused
  while an UNLOTTED lot exists); head pins moved. Contract: method / location_id / LotKind UNLOTTED /
  StockLedgerEntry.source_snapshot_id / StockPostingResult entry_count + lot_count; `opening_rule` convention.
- Rework cycle 1 (REVIEW R1 REWORK): REV-0641 - a wave replacement is refused `COUNT_STALE` (nothing written) when
  any ledger entry of a group material was recorded after the count was submitted; migration
  `0057_phase06_count_entry_mark` (`warehouse_cycle_count.scope_entry_mark` + `ck_warehouse_cycle_count_scope_entry_mark`,
  reversible); per-material stock lock `w6common.lock_materials` (advisory, 256 stripes) in every ledger posting
  (`postings._post`), in group-count submit and replacement, and before the lot lock in reversal / return; the
  `MaterialItem FOR UPDATE` of the replacement removed; head pins moved to 0057. REV-0642 / REV-0643: group-count
  truth and the once-only unlotted opening labelled as engineering choices pending the employer (gates.PROVISIONAL
  text, docstrings, contract description). Tests: services (receipt / issue / return / move / reversal after the
  count -> COUNT_STALE; control; receipt after the replacement stays), races (in-flight receipt vs replacement both
  orders, stock lock alone, two replacements -> second COUNT_STALE), 0057 reverse / forward.

### 06.5 UI (commits b7b5cf2, rework R1 b19b437; REVIEW R2 PASS)
- Pages 49 (stock, lots, ledger, moves, cycle counts, remnants), 18 (separation, reserve gated, GAP raise), 19 (GAP
  list / detail, refer, close / cancel gated), 20 (requirement run by id; no run can be started, WITHHELD), 24
  (PHASE_06 part of material QA: quarantine / hold; release / reject WITHHELD, lot grade gated), 43 (import wizard,
  profiles / mapping revisions, batches, staging, raw cells gated, snapshots) and 44 (reconciliation findings, control
  totals, sign-off) on the 0.17.0-draft API (MOCK_UI_BINDING section 11); the snapshot banner shows FRESH / STALE /
  UNKNOWN, the TECHNICAL_DEFAULT basis and SAME_AS_OF; gated and withheld actions are real calls shown disabled
  with their reason; RTL, four widths.
- Rework R1: REV-0651..0654 (paging, BOM line picker, KPI labels, WH-01 evidence wording). Fidelity baseline
  `reports/phase-06/step-5/fidelity/BASELINE.md` (30 pages).

### 06.6 Integration (commit 53b24f7; REVIEW PASS)
- Consumer `warehouse.material_inputs` (`warehouse/integration.py`): PHASE_02 / 04 / 05 events staged in the
  append-only `warehouse_input_signal`; open separations / GAP cases hit by a change raise a `warehouse_input_need`
  (conflict queue, resolved or dismissed by a person with a reason); nothing is auto-repaired; inbox + UNIQUE make a
  redelivery a no-op; retries with backoff, then dead letter (`INPUT_UNKNOWN`, `INPUT_DELIVERY_FAILED` need).
- Freshness read model (`getWarehouseInputFreshness`) incl. the Rahkaran queue; Rahkaran import with transient
  retry / backoff and a recorded give-up (503 `DEPENDENCY_UNAVAILABLE`); UNMATCHED / DISPUTED / MISMATCH snapshot
  lines become conflict items; no gate opened. Public read `warehouse.reads.lot_quality_status`; REV-0655 (Hold filter
  and expiry sort). Migrations `0058_phase06_integration` (signal / need tables, reverse refused while rows exist)
  and `0059_phase06_profile_revision_decision_guard` (a decision on an import-profile revision changes only the
  decision columns). Contract 0.18.0-draft (+4 operations).

### 06.7 Security & Ops (commit SHAs added by the orchestrator)
- REV-0661 (06.6 carry-over): the import give-up record (FAILED audit + `platform.integration.import_failed`) of the
  HTTP path is written after the request transaction rolled back (`phase06_import.import_failure_survives`), so a 503
  leaves exactly one committed failure row; docstring corrected. REV-0662: SQLSTATE 40001 is not retried inside an
  outer transaction (the retry would run inside an aborted snapshot); only the top level retries. REV-0663:
  `tools/run_logged.sh` (every step log starts with the exact command line).
- Job monitoring: `job_status` `warehouse_inputs` block (consumer delivered / retrying / dead letters, lost inputs,
  backlog age, open / delivery-failed needs, Rahkaran import failures since the last success) with reasons
  `WAREHOUSE_INPUT_LOST`, `WAREHOUSE_INPUT_BACKLOG`, `RAHKARAN_IMPORT_FAILED` (`ops/monitoring.py`).
- Least privilege: `grants.sql` revokes UPDATE / DELETE on `warehouse_input_signal` and DELETE on
  `warehouse_input_need` (a 06.6 gap found by the baseline roles check); `roles_check.sh` probes the 0058 / 0059
  guards and runs the PHASE_06 runtime as the app role.
- Backup / rollback: `devtools/phase06_engine.seed_phase06` (synthetic PHASE_06 set through the engines),
  `ops/backup/drill_verify_phase06.py`, drill step for PHASE_06, rollback rehearsal scenarios K / L (0051-0059).
- Tests: `test_phase06_step7_ops.py`, `test_phase06_step7_privacy.py` (30 seeded roles x every PHASE_06 operation,
  WITHHELD, MFA, four-eyes over HTTP, blind count / raw cell / sensitive column privacy), `test_perf_phase06.py`.
- Security checklist `docs/security/PHASE_06_SECURITY_CHECKLIST.md` (signatures open).

### 06.8 decision wiring (employer approvals of 2026-12-23; not committed by the implementer)
- DEC-015 (a) APPROVED (card 10:32 UTC; confirms the PROVISIONAL DEC-068 default), DEC-016 (c) APPROVED (card 11:30
  UTC) and DEC-097 (a) APPROVED (card 11:46 UTC): registry lines in `engine/rules._APPROVED_RULE_DECISIONS` labelled
  "APPROVED option (x)", `warehouse/gates.DECISION_STATE` = APPROVED, `gates.PROVISIONAL` texts. Opened: snapshot
  accounting, reconciliation (create / sign-off) and every operation gated only by DEC-015 / DEC-016 / DEC-095;
  still 409 RULE_NOT_APPROVED: receipt (DEC-017), reservation (DEC-017, DEC-096), requirement run (DEC-017, DEC-106),
  lot grade (DEC-096), GAP close / cancel (DEC-098), raw cells (DEC-101). DEC-016 (c) behaviour as built in 06.3 R1:
  warehouse-manager acceptance (accounter != uploader), SAME_AS_OF flag, missing items only counted, labelled 24 h
  TECHNICAL_DEFAULT age.
- Contract 0.19.0-draft: DEC-015 / DEC-016 / DEC-097 markers moved from `x-aleekhan-provisional-by` /
  `x-aleekhan-blocked-by` to `x-aleekhan-decided-by`; `implemented_phase06.decided_operations`;
  `provisional_operations` empty.
- Matrix v6.1, migration `0060_dec015_matrix_v61` (reversible): `warehouse.issue.post` -> warehouse_officer,
  warehouse_manager; `warehouse.opening.post` -> owner_admin, warehouse_manager (owner BA exception 31 -> 32 pairs,
  `authz.policy.OWNER_BA_ACTIONS`); the three roles on 6.1. Still withheld: `warehouse.receipt.post`,
  `supply.requirement.run` (DEC-017), `qa.material_hold.release` (DEC-143, PHASE_08 quality_manager).
  `PERMISSION_MATRIX_DRAFT.md` section 15; drill invariant updated.
- Synthetic sources / parameters in generic tests use the still-open DEC-017 instead of DEC-016; REV-0672 guard test
  for `in_outer_transaction`; report fixes (step headers, step-2 `review_request`, BASELINE heading, ERD section 11).

### 06.8 final wiring (employer approvals of 2026-12-24; not committed by the implementer)
- DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a) and DEC-106 (a) APPROVED (cards 04:34 .. 04:36 UTC, each
  replacing its PROVISIONAL DEC-068 default): registry lines in `engine/rules._APPROVED_RULE_DECISIONS`,
  `warehouse/gates.DECISION_STATE` = APPROVED, `gates.PROVISIONAL` texts. Every PHASE_06 P0 gate is open: receipt,
  reservation, lot grade, GAP close / cancel, raw cells and the `unit_conversion_used` / `grade_not_exact` paths.
  No operation is gated by a P1 decision (DEC-099 .. DEC-105, DEC-033). `startRequirementRun` stays PLANNED.
- Contract 0.20.0-draft: the five markers moved from `x-aleekhan-blocked-by` to `x-aleekhan-decided-by`;
  `blocked_by_decisions` empty; `startRequirementRun` names DEC-015 / DEC-017 / DEC-106 (its N6-13 pending proposal
  is gone).
- Matrix v6.2, migration `0061_dec017_matrix_v62` (reversible): `warehouse.receipt.post` -> warehouse_officer,
  warehouse_manager; the two roles on 6.2. Still withheld: `supply.requirement.run` (operation PLANNED),
  `qa.material_hold.release` (DEC-143). `PERMISSION_MATRIX_DRAFT.md` section 16; drill invariant and roles check
  probe updated; event-catalogue schema head = 0061.
- Generic tests use the open P1 DEC-099 as the "unapproved" example instead of DEC-017.
