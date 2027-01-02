# ERD - platform tables (PHASE_00 migrations 0001-0006, PHASE_01 migrations 0007-0018, PHASE_02 0019-0029, PHASE_03 0030-0038, PHASE_04 0039-0045)

Status: as of step 00.8 (code identical to commit `d6b6de96784d8d4d715e5978a2552c3531798faa` for the schema; no
migration was added after 00.6). Source of every column, constraint and index below: the schema dump of the
migration round-trip `reports/phase-00/step-7/logs/ci/migration/schema_up_1.sql` (diff against the re-applied
schema is empty: `reports/phase-00/step-7/logs/ci/migration/schema_diff.txt`). Conventions and rollback:
`docs/db/README.md`; integration behaviour: `docs/integration/README.md`.

PHASE_00 has no business tables, no user table and no 14-digit code column (code issuing is BLOCKED,
DEC-005 / DEC-008). `actor_id`, `raised_by_id`, `resolved_by` are UUIDs without FK; the FK to the user table
comes in PHASE_01.

## 1. Migration IDs (app `platform_core`)

| ID | Step | Kind | Content | Reverse |
|---|---|---|---|---|
| `0001_initial` | 00.2 | schema | `platform_audit_event`, `platform_outbox_event`, `platform_idempotency_record`, `platform_schema_meta` | drop the 4 tables |
| `0002_db_triggers` | 00.2 | `RunSQL` | append-only + no-truncate triggers on audit, `platform_touch_row` on outbox / idempotency | drop triggers + functions |
| `0003_seed_schema_meta` | 00.2 | seed | singleton row `platform_schema_meta(id=1)` | delete that row |
| `0004_integration` | 00.6 | schema | `platform_integration_source`, `platform_import_batch`, `platform_import_staging_row`, `platform_conflict_item`, `platform_inbox_event`, `platform_compensation_record` | drop the 6 tables |
| `0005_integration_triggers` | 00.6 | `RunSQL` | touch triggers (source, batch, staging row, conflict), `platform_import_batch_provenance_guard`, `platform_staging_row_payload_guard`, compensation append-only, inbox no-update | drop triggers + functions |
| `0006_seed_integration_sources` | 00.6 | seed | 3 READ-ONLY source rows (`rahkaran_excel` -> DEC-016, `legacy_planning_xlsm` / `legacy_wh_xlsm` -> DEC-025), thresholds TECHNICAL DEFAULT | delete the seeded rows only if they have no batches/conflicts |

Round-trip evidence (up -> zero -> up, schema diff empty): 00.2 `reports/phase-00/step-2/logs/schema/`, 00.6
`reports/phase-00/step-6/logs/migrations/`, 00.7 `reports/phase-00/step-7/logs/ci/05_migration.log`.

## 2. Diagram

Solid lines are real foreign keys (all `ON DELETE PROTECT` in Django, except staging rows: `CASCADE` from their
batch). Dotted lines are logical correlations (no FK).

```mermaid
erDiagram
    platform_audit_event {
        uuid id PK
        timestamptz occurred_at
        varchar actor_type "ck USER|SYSTEM|ANONYMOUS"
        uuid actor_id "no FK until PHASE_01"
        uuid request_id "ix"
        uuid correlation_id
        varchar action
        varchar outcome "ck SUCCESS|DENIED|FAILED"
        varchar resource_type
        varchar resource_id
        bigint resource_version
        jsonb scope
        text reason
        jsonb before "redacted"
        jsonb after "redacted"
    }
    platform_outbox_event {
        bigint id PK "internal"
        uuid event_id UK
        varchar event_type
        int schema_version
        varchar aggregate_type
        varchar aggregate_id
        bigint aggregate_version
        uuid correlation_id "ix"
        uuid causation_id
        jsonb payload
        varchar delivery_status "ck PENDING|DISPATCHED|ACKED|FAILED|DEAD_LETTER"
        int attempts
        timestamptz next_attempt_at "partial ix"
        bigint row_version "trigger"
    }
    platform_idempotency_record {
        uuid id PK
        uuid actor_id "uq with key"
        uuid key
        varchar method
        varchar endpoint
        varchar request_hash "sha256"
        varchar state "ck IN_PROGRESS|COMPLETED|FAILED_RETRYABLE"
        smallint response_status
        timestamptz expires_at "ix"
        bigint row_version "trigger"
    }
    platform_schema_meta {
        smallint id PK "ck = 1"
        varchar schema_contract
        varchar seeded_by_migration
    }
    platform_integration_source {
        smallint id PK
        varchar code UK "ck ^[a-z][a-z0-9_]{2,63}$"
        varchar name_fa
        varchar kind "ck EXCEL_FILE|XLSM_FILE|..."
        varchar direction "ck = READ_ONLY"
        varchar policy_decision_id "ck ^DEC-[0-9]{3}$"
        interval staleness_threshold "ck > 0"
        varchar threshold_basis "TECHNICAL_DEFAULT until decided"
        boolean is_enabled
        timestamptz last_success_at
        timestamptz last_as_of
        uuid last_success_batch_id FK
        bigint row_version "trigger"
    }
    platform_import_batch {
        uuid id PK
        smallint source_id FK
        varchar file_sha256 "ck sha256 hex; uq with source"
        bigint byte_size "ck > 0"
        varchar original_name
        varchar actor_type
        uuid actor_id
        uuid request_id
        uuid correlation_id
        varchar status "ck RECEIVED|STAGED|VALIDATED|..."
        timestamptz source_as_of
        int row_count
        int error_row_count "ck <= row_count"
        timestamptz received_at
        timestamptz staged_at
        timestamptz validated_at
        timestamptz closed_at
        varchar close_reason
        bigint row_version "trigger; provenance guard"
    }
    platform_import_staging_row {
        bigint id PK
        uuid batch_id FK
        varchar sheet_name "uq batch+sheet+row"
        int row_number "ck >= 1"
        jsonb payload "ck object; payload guard"
        varchar payload_sha256
        varchar validation_status "ck NEW|..."
        jsonb error_codes "ck array"
        bigint row_version "trigger"
    }
    platform_conflict_item {
        bigint id PK
        uuid conflict_id UK
        smallint source_id FK
        uuid batch_id FK "nullable"
        varchar conflict_key "partial uq source+kind+key WHERE OPEN"
        varchar kind
        jsonb details
        varchar status "ck OPEN|RESOLVED|..."
        varchar raised_by_type
        uuid raised_by_id
        uuid resolved_by
        timestamptz resolved_at
        varchar resolution_note
        bigint row_version "trigger"
    }
    platform_inbox_event {
        bigint id PK
        varchar consumer "uq with event_id"
        uuid event_id "ix"
        varchar event_type
        int attempt "ck >= 1"
        timestamptz processed_at "no-update trigger"
    }
    platform_compensation_record {
        uuid id PK
        uuid event_id "ix; uq with consumer"
        varchar event_type
        varchar consumer
        varchar aggregate_type
        varchar aggregate_id
        varchar trigger "ck = DEAD_LETTER"
        varchar failure_code
        varchar outcome "ck MANUAL_REQUIRED|HOOK_FAILED|..."
        varchar hook_error
        timestamptz recorded_at "append-only trigger"
    }

    platform_integration_source ||--o{ platform_import_batch : "source_id"
    platform_import_batch ||--o{ platform_import_staging_row : "batch_id (CASCADE)"
    platform_integration_source ||--o{ platform_conflict_item : "source_id"
    platform_import_batch |o--o{ platform_conflict_item : "batch_id (nullable)"
    platform_import_batch |o--o| platform_integration_source : "last_success_batch_id"
    platform_outbox_event ||..o{ platform_inbox_event : "event_id (logical)"
    platform_outbox_event ||..o| platform_compensation_record : "event_id (logical, dead letter)"
    platform_audit_event }o..o{ platform_outbox_event : "request_id / correlation_id (logical)"
```

## 3. Keys and indexes of the 00.6 tables (from the schema dump)

| Table | Unique | Indexes |
|---|---|---|
| `platform_integration_source` | `uq_integration_source_code (code)` | FK index on `last_success_batch_id` |
| `platform_import_batch` | `uq_import_batch_source_sha256 (source_id, file_sha256)` (idempotent receive) | `ix_import_batch_source_recv (source_id, received_at)`, `ix_import_batch_status (status, received_at)`, FK index |
| `platform_import_staging_row` | `uq_staging_row_position (batch_id, sheet_name, row_number)` | `ix_staging_row_batch_status (batch_id, validation_status)`, FK index |
| `platform_conflict_item` | `uq_conflict_item_conflict_id (conflict_id)`; partial `uq_conflict_item_open_key (source_id, kind, conflict_key) WHERE status = 'OPEN'` | `ix_conflict_item_batch`, `ix_conflict_item_status (status, id)`, FK indexes |
| `platform_inbox_event` | `uq_inbox_event_consumer_event (consumer, event_id)` (dedup) | `ix_inbox_event_event` |
| `platform_compensation_record` | `uq_compensation_record_consumer_event (consumer, event_id)` | `ix_compensation_record_event`, `ix_compensation_record_outcome (outcome, recorded_at)` |

Indexes of the 00.2 tables: `docs/db/README.md` section 5. Every CHECK is named `ck_<table>_<rule>` (test
`test_all_check_constraints_are_explicitly_named`). DB roles: `ops/db/grants.sql` (app role: audit and
compensation INSERT+SELECT only), `docs/ops/DB_ROLES.md`.

---

# PHASE_01 / 01.2 - Platform & Identity schema (migrations 0007-0010)

Status: implemented in step 01.2 (commit: PENDING, see `reports/phase-01/step-2/REPORT.md`). Source of truth for
columns: the models in `backend/platform_core/{identity,org,workflow,documents,params,jobs}/models.py` and the
round-trip schema dump `reports/phase-01/step-2/logs/migration/schema_up_1.sql`. Logical design:
`docs/discovery/DATA_TABLE.md` (PHASE_01), state machines `docs/discovery/STATE_TRANSITIONS.md` section 4.
Decisions reflected: DEC-003, DEC-032, DEC-043, DEC-048..DEC-054 (all APPROVED 2026-11-04).

Note on PHASE_00 actor columns: `platform_audit_event.actor_id`, outbox and idempotency `actor_id` stay UUIDs
**without** FK to `platform_user` (audit is evidence: it must stay writable/readable independently of identity
rows; users are never deleted, so the id always resolves). Proposal for 01.3: verify actor existence in the
unit of work instead of a FK.

## 4. Migration IDs (app `platform_core`)

| ID | Kind | Content | Reverse |
|---|---|---|---|
| `0007_phase01_platform_schema` | schema | 33 tables (below) + 5 audit columns (`session_id`, `network_zone`, `chain_seq` unique, `prev_hash`, `event_hash`; DB defaults so older INSERTs stay valid); named CHECK/UNIQUE/INDEX; generated column `role_assignment.self_assignment`. Hand edit: the GeneratedField is added after the FK fields it references | drop tables / columns |
| `0008_phase01_db_guards` | `RunSQL` | `btree_gist`; 5 exclusion constraints; row-version triggers; append-only and terminal-state triggers; invariant triggers; `platform_param_value()` / `platform_param_int()` | drop all of it incl. the extension |
| `0009_phase01_constraint_names` | `RunPython` | renames Django-generated FK / unique / `_like` names of the 33 tables to `fk_/uq_/ix_<table>__<cols>`; the original name is kept in the catalog comment | renames back from the comment (exact) |
| `0010_seed_phase01_catalogue` | seed | 43 permissions, 11 roles (ACTIVE, matrix 1.0), 111 grants (matrix v1.0, DEC-049); unit types (DEC-048); upload allow-list (DEC-053); 3 protected job types; 32 parameter definitions + PUBLISHED values (DEC-032/048..054); `platform_schema_meta` -> `PHASE_01.2` | deletes exactly the seed rows (refused by PROTECT FKs once used); restores `PHASE_00.2` |
| `0011_phase01_engine` | `RunSQL` + schema + seed | REV-0109: trigger `trg_position_assignment_a_not_backdated` (`ck_position_assignment_not_backdated`: start >= now - 60 s, a new end >= now - 60 s, an ended assignment never changes); `ck_session_end_reason` + `CONCURRENT_LIMIT` (Q-0101); 7 housekeeping job types (not protected, cancellable) | drop trigger/function; restore the old CHECK (only while no session uses `CONCURRENT_LIMIT`); delete the job types (refused once a run references them) |
| `0012_phase01_engine_rework` | `RunSQL` + schema | REV-0113: `platform_param_value_at(key, at)` (a value superseded before its `effective_from` never applies) and `platform_param_value(key)` redefined on top of it (grant: EXECUTE on the new function, `ops/db/grants.sql`); REV-0114: `ck_login_attempt_outcome` + `MFA_ENROLMENT_REQUIRED` | restore the 0008 function body, drop the new function; restore the old CHECK (only while no login event uses the new value) |
| `0013_dec055_bootstrap_self_approval` | schema + `RunSQL` | DEC-055 B: `platform_approval_request.bootstrap_self_approval`; CHECKs `ck_approval_request_maker_checker` (self-decision only with the flag) and `ck_approval_request_bootstrap_scope`; trigger `trg_approval_request_bootstrap_guard` (owner_admin requester, first holder of the role, once per role, reason, per-role advisory lock); `platform_role_assignment_guard` accepts only such a flagged self-decision | restore the 0008 guard body, drop trigger/function, CHECKs and column (only while no row carries the flag) |
| `0014_dec056_owner_approval_rights` | `RunPython` + `RunSQL` | DEC-056 matrix v1.1: `owner_admin` gets `platform.workflow.approval.read` + `.decide`; the three "TECHNICAL role holds no business approval" guards allow exactly the pair (`owner_admin`, `approval.decide`); `requires_second_approval` fixed at creation (console bootstrap exempt) | remove the two grants, `matrix_version` 1.0, restore the 0008/0013 guard bodies |
| `0015_dec056_matrix_v12` | `RunPython` + `RunSQL` | DEC-056 extension (REV-0125) matrix v1.2: `owner_admin` also gets `platform.document.approve` + `platform.config.parameter.publish`; guard exception widened to exactly three owner pairs | remove the two grants, `matrix_version` 1.1, restore the 0014 guard bodies |
| `0016_outbox_provenance_and_order` | schema | `platform_outbox_event.producer`, `build_commit`, `schema_migration` (format CHECKs; `''` = row older than 0016); partial index `ix_outbox_event_agg_open` (per-aggregate ordering) | drop index, CHECKs and columns (provenance values lost) |
| `0017_dec056_matrix_v13` | `RunPython` | DEC-056 extension 2 matrix v1.3: `owner_admin` gets `platform.document.read` + `platform.document.download` (not business approval; guards unchanged) | remove the two grants, `matrix_version` 1.2 |
| `0018_outbox_discard_and_orphan_job` | schema + seed | REV-0129: delivery state `DISCARDED` + `discarded_at` + CHECK `ck_outbox_event_discarded_has_ts`; `ix_outbox_event_agg_open` excludes settled rows; job type `document_orphan_cleanup` | DISCARDED rows back to DEAD_LETTER; orphan job runs/definition removed; old index restored |
| `0019_phase02_identity_commercial_schema` | schema | PHASE_02 / 02.2: 21 tables `identity_*` / `commercial_*` (section 7); named CHECK / UNIQUE / partial UNIQUE / INDEX; every FK PROTECT and indexed | drop the tables (only while empty: PROTECT + 0020/0021 reverses refuse used rows) |
| `0020_phase02_db_guards` | `RunSQL` + `RunPython` | touch / no-delete / append-only / terminal / immutable-column triggers; classification, code registry, serial, legacy, order, line, version and change-request guards; 6 deferred constraint triggers (gapless counter, serial snapshot v1 + one line, order version row + no OPEN line, applied change request has its version, line/serial cancel pairing); FK/index renaming as 0009 | drop triggers/functions; rename back from the catalog comment |
| `0021_phase02_seed_catalogue` | seed | units PIECE/PAIR, 4 order types, 4 external reference types (DEC-058); the factory serial counter `factory_serial` start 63001, legacy < 63000 (DEC-006). No type/category/code/customer/serial | deletes exactly these rows (counter only while no serial exists) |
| `0022_dec057_matrix_v20` | `RunSQL` + `RunPython` | DEC-057 matrix v2.0: 22 `identity.*`/`commercial.*` permissions, 5 BUSINESS roles, grants; `management_viewer` read rows; owner exception widened to exactly six pairs | removes them; owner 1.3 / viewer 1.0; restores the 0015 guard bodies byte-identically |
| `0023_phase02_engine` | `RunSQL` + schema | 02.3: ON_HOLD (stored CONFIRMED) -> CANCELLED edge of `commercial_order_guard()` (DEC-059 amendment); CHECK `ck_commercial_cr_planner_not_decider`; three technical number sequences (section 7.5); DEC-005 amendment 2026-11-13: `ck_identity_style_no_fmt` accepts style `0000` for IMP/LEG only, new `ck_identity_product_code_sys_no_style_0000` | the 0020 function body byte-identically; drop CHECKs and sequences; the 0019 style CHECK back (only while no legacy 0000 style exists) |
| `0024_dec057_dec059_matrix_v21` | `RunPython` | 02.3 matrix v2.1: `commercial.change.planning_approve` (PO); owner_admin PHASE_02 reads; owner / PO -> 2.1 | removes permission + grants; both roles back to 2.0 |

No users, no org units, no network ranges, no secrets are seeded. Round trip (up -> zero -> up, partial rollback
to 0006, empty schema diff, no extension left): `reports/phase-01/step-2/logs/migration/`; on the final PHASE_01
tree (0001-0018): `reports/phase-01/step-8/logs/ci/05_migration.log` + `migration/`. Rows 0014-0018 were added
in 01.8 from the migration docstrings (the table/column sections below describe the 01.2 schema; the 0016/0018
outbox columns are listed in the row above).

## 5. PHASE_01 tables

| Area | Table | PK | Key FKs | Unique / exclusion | State CHECK (values = OpenAPI 0.5.1 enums) |
|---|---|---|---|---|---|
| identity | `platform_user` | uuid | created_by/updated_by -> user | `uq_user_username`; partial `uq_user_single_break_glass` | status CREATED/ACTIVE/LOCKED/DISABLED; account_kind PERSON/OPERATOR |
| identity | `platform_credential` | user_id (1:1) | user, set_by | - | one-time password: expiry + must_change |
| identity | `platform_password_history` | bigint | user | - | append-only |
| identity | `platform_mfa_factor` | uuid | user, revoked_by | partial `uq_mfa_factor_one_active` (user, method), `uq_mfa_factor_one_pending` | method TOTP; status PENDING/ACTIVE/REVOKED |
| identity | `platform_recovery_code` | bigint | user | `uq_recovery_code_user_hash` | used_at set once |
| identity | `platform_session` | uuid (public handle) | user, revoked_by | `uq_session_key_hash` (SHA-256 of the cookie) | state MFA_PENDING/ACTIVE/EXPIRED/REVOKED/LOGGED_OUT; zone INTERNAL/EXTERNAL/UNKNOWN |
| identity | `platform_login_attempt` | bigint | user, session (nullable) | - | outcome list; append-only, delete only after 24 months |
| identity | `platform_permission` | action (varchar) | - | - | BA => maker_checker + MFA |
| identity | `platform_role` | uuid | created_by/updated_by | `uq_role_code` | status DRAFT/ACTIVE/RETIRED (only DRAFT->ACTIVE->RETIRED, REV-0105); kind TECHNICAL/BUSINESS |
| identity | `platform_role_permission` | bigint | role, permission_action | `uq_role_permission_pair` | grant_mode SCOPE/OWN/OWN_UNIT/OWN_AND_OWN_UNIT |
| identity | `platform_role_assignment` | uuid | user, role, scope_unit, approval_request, granted_by/revoked_by | `ex_role_assignment_no_overlap` (user, role, scope, period) for PENDING/ACTIVE | status PENDING_APPROVAL/ACTIVE/EXPIRED/REVOKED |
| identity | `platform_break_glass_usage` | uuid | user (break-glass only), session | - | closing columns once only |
| org | `platform_org_unit_type` | code | created_by | - | seeded COMPANY/DEPARTMENT/SECTION/LINE |
| org | `platform_org_unit` | uuid | unit_type_code, parent (self) | `uq_org_unit_code` | status ACTIVE/INACTIVE |
| org | `platform_org_unit_history` | bigint | unit, parent | `uq_org_unit_history_version`; `ex_org_unit_history_no_overlap` | written by trigger only |
| org | `platform_position` | uuid | unit, reports_to (self) | `uq_position_code`; partial `uq_position_one_active_head` | status ACTIVE/INACTIVE; `primary_capacity` >= 1, unit head = 1 (Q-0106) |
| org | `platform_position_history` | bigint | position, unit, reports_to | `uq_position_history_version`; `ex_position_history_no_overlap` | written by trigger only |
| org | `platform_position_assignment` | uuid | position, user | `ex_position_assignment_one_primary` (user, period, PRIMARY); `ex_position_assignment_no_duplicate` | kind PRIMARY/ACTING (ACTING needs valid_to) |
| workflow | `platform_workflow_definition` | uuid | - | `uq_workflow_definition_key_version`; partial `uq_workflow_definition_active` | DRAFT/ACTIVE/RETIRED; steps JSON array |
| workflow | `platform_workflow_instance` | uuid | definition (pinned), started_by, cancel_requested_by | - | RUNNING/WAITING/CANCEL_REQUESTED/COMPENSATING/COMPLETED/CANCELLED/FAILED |
| workflow | `platform_workflow_step_event` | bigint | instance, actor | `uq_workflow_step_event_seq` | append-only |
| workflow | `platform_approval_request` | uuid | action -> permission, requested_by, decided_by, route_scope_unit, workflow_instance | partial `uq_approval_request_one_pending` (resource, revision, action) | PENDING/APPROVED/REJECTED/WITHDRAWN/SUPERSEDED/EXPIRED; decided_by <> requested_by; expires_at NOT NULL |
| workflow | `platform_work_task` | uuid | assignee user/unit/position, workflow_instance, created/completed/closed/cancelled_by | - | OPEN/ASSIGNED/IN_PROGRESS/BLOCKED/DONE/CLOSED/CANCELLED; closed_by <> completed_by |
| documents | `platform_upload_type` | extension | - | - | never xlsm/docm/exe/scripts (CHECK) |
| documents | `platform_stored_object` | storage_key | - | - | encryption ENCRYPTED_VOLUME; purge markers once only |
| documents | `platform_document` | uuid | current_approved_revision, created_by/updated_by | - | sensitivity S1/S2/S3 |
| documents | `platform_document_revision` | uuid | document, parent_revision, storage_key (1:1), upload_extension, uploaded/submitted/decided_by, approval_request | `uq_document_revision_no`; partial `uq_document_revision_one_approved` | status WORKING/IN_REVIEW/APPROVED/REJECTED/SUPERSEDED; scan QUARANTINED/SCANNING/CLEAN/REJECTED |
| params | `platform_parameter_definition` | key | created_by | - | datatype list; classification TECHNICAL/OWNER_POLICY/BUSINESS_RULE |
| params | `platform_parameter_value` | uuid | parameter_key, proposed_by/published_by, approval_request | partial `uq_parameter_value_effective` (key, effective_from) for PUBLISHED/SUPERSEDED | DRAFT/PENDING_APPROVAL/PUBLISHED/SUPERSEDED/REJECTED |
| params | `platform_dynamic_field_definition` | uuid | created_by/updated_by | `uq_dynamic_field_key` | status DRAFT only |
| jobs | `platform_job_definition` | job_type | - | - | protected => not cancellable |
| jobs | `platform_job_run` | uuid | job_type, requested_by, cancel_requested_by | `uq_job_run_task_key`; partial `uq_job_run_worker_task_id` | QUEUED/RUNNING/CANCEL_REQUESTED/CANCELLED/SUCCEEDED/FAILED |
| jobs | `platform_audit_integrity_run` | uuid | job_run | - | OK/BROKEN/ERROR; append-only |

Every FK is `ON DELETE PROTECT` (Django) / `DEFERRABLE INITIALLY DEFERRED`, named `fk_<table>__<column>`, and has
an explicit `ix_` index. Every timestamp is `timestamptz` (UTC). Codes and keys are `varchar` (never numeric).

```mermaid
erDiagram
    platform_user ||--o| platform_credential : "1:1"
    platform_user ||--o{ platform_password_history : ""
    platform_user ||--o{ platform_mfa_factor : ""
    platform_user ||--o{ platform_recovery_code : ""
    platform_user ||--o{ platform_session : ""
    platform_user |o--o{ platform_login_attempt : "nullable"
    platform_user ||--o{ platform_break_glass_usage : "break-glass only"
    platform_role ||--o{ platform_role_permission : ""
    platform_permission ||--o{ platform_role_permission : ""
    platform_user ||--o{ platform_role_assignment : ""
    platform_role ||--o{ platform_role_assignment : ""
    platform_org_unit |o--o{ platform_role_assignment : "scope_unit"
    platform_approval_request |o--o{ platform_role_assignment : "DEC-032 second person"
    platform_org_unit_type ||--o{ platform_org_unit : ""
    platform_org_unit |o--o{ platform_org_unit : "parent"
    platform_org_unit ||--o{ platform_org_unit_history : "trigger"
    platform_org_unit ||--o{ platform_position : ""
    platform_position |o--o{ platform_position : "reports_to"
    platform_position ||--o{ platform_position_history : "trigger"
    platform_position ||--o{ platform_position_assignment : ""
    platform_user ||--o{ platform_position_assignment : ""
    platform_permission ||--o{ platform_approval_request : "action"
    platform_workflow_definition ||--o{ platform_workflow_instance : "pinned"
    platform_workflow_instance ||--o{ platform_workflow_step_event : ""
    platform_workflow_instance |o--o{ platform_work_task : ""
    platform_workflow_instance |o--o{ platform_approval_request : ""
    platform_document ||--o{ platform_document_revision : ""
    platform_document |o--o| platform_document_revision : "current_approved"
    platform_stored_object ||--|| platform_document_revision : "storage_key"
    platform_upload_type ||--o{ platform_document_revision : ""
    platform_parameter_definition ||--o{ platform_parameter_value : ""
    platform_job_definition ||--o{ platform_job_run : ""
    platform_job_run |o--o{ platform_audit_integrity_run : ""
```

## 6. PHASE_01 guards (migration 0008) and privileges (`ops/db/grants.sql`)

| Guard | Rule (decision) | Object |
|---|---|---|
| TECHNICAL role never holds a business-approval permission | DEC-003 | `trg_role_permission_guard`, `trg_role_kind_guard`, `trg_permission_ba_guard` (`ck_role_technical_no_business_approval`) |
| grants change only while the role is DRAFT | matrix versioning (DEC-049) | `trg_role_permission_guard` (`ck_role_permission_draft_only`) |
| role lifecycle DRAFT->ACTIVE->RETIRED only; RETIRED terminal and only without live assignments; kind/matrix_version frozen after DRAFT (closes the ACTIVE->DRAFT->add BA->ACTIVE bypass) | REV-0105, DEC-032 | `trg_role_kind_guard` (`ck_role_lifecycle`, `ck_role_retire_unassigned`), `trg_role_a_terminal`; the 0010 reverse disables the grant guard as schema owner only |
| OWNER_POLICY values proposed/published only by an ACTIVE `owner_admin` holder, with reason (no second person) | Q-0103 employer answer 2026-11-05 | `trg_parameter_value_guard` (`ck_parameter_value_owner_policy`), `platform_holds_owner_admin()` |
| at most `primary_capacity` PRIMARY holders per position at any instant (exact peak count, per-position advisory lock) | Q-0106 employer answer 2026-11-05 | `trg_position_assignment_guard`, `platform_position_peak_primary()` (`ck_position_primary_capacity`) |
| BA-role assignment needs an APPROVED request decided by a person other than grantor and assignee; the flag cannot be forced off | DEC-032 | `trg_role_assignment_guard` + `ck_role_assignment_second_approval` |
| console bootstrap only for TECHNICAL roles | DEC-049 item 4 | `ck_role_assignment_bootstrap_technical` |
| approval decided_by <> requested_by; one PENDING per (resource, revision, action); terminal immutable | DEC-032 | `ck_approval_request_maker_checker`, `uq_approval_request_one_pending`, `trg_approval_request_a_terminal` |
| document approver <> uploader; review only when CLEAN; content immutable; APPROVED -> SUPERSEDED only; size <= `document_upload_max_bytes`; type allowed; starts QUARANTINED | DEC-032, DEC-053, SEC-03 | `ck_document_revision_*`, `trg_document_revision_guard` |
| BUSINESS_RULE publisher <> proposer; typed/bounded values; published values immutable | DEC-032 | `trg_parameter_value_guard` |
| org tree acyclic, depth <= `org_tree_max_depth` (6), ACTIVE child needs ACTIVE parent, deactivate only empty units; serialised by an advisory lock | DEC-048 | `trg_org_unit_tree_guard` |
| reports-to between positions acyclic; one ACTIVE head per unit; deactivate only without holder | DEC-048 | `trg_position_guard`, `uq_position_one_active_head` |
| one PRIMARY position per person at any instant; ACTING needs an end date; no ADDITIONAL | DEC-048 | `ex_position_assignment_one_primary`, `ck_position_assignment_acting_has_end`, `ck_position_assignment_kind` |
| effective-dated history, never back-dated (`effective_from >= now - 60 s` technical clock tolerance) or future-dated | DEC-048 item 7, REV-0107 employer answer 2026-11-05 | `trg_org_unit_effective` / `trg_position_effective`, history writers (SECURITY DEFINER) |
| operator accounts internal-only; no shared/service/directory accounts | DEC-052, DEC-003 | `ck_user_operator_internal_only`, `ck_user_account_kind` |
| TOTP only, replay guard, revoked factor has no secret | DEC-050 | `ck_mfa_factor_*`, `trg_mfa_factor_guard` |
| one break-glass account; usage only for it; usage record append-only | DEC-054 | `uq_user_single_break_glass`, `trg_break_glass_usage_*` |
| login events never updated, deleted only after `retention_login_events_months` (24) | DEC-032 | `trg_login_attempt_guard` |
| protected/non-cancellable job types cannot be cancelled; terminal runs immutable | Gate-1, DEC-024 | `trg_job_run_guard`, `ck_job_definition_protected_not_cancellable` |
| synthetic rows must carry «محیط آزمایشی — داده ساختگی» | PHASE_01 forbidden scope | `ck_user_synthetic_label`, `ck_org_unit_synthetic_label`, `ck_position_synthetic_label` |

Privileges for the runtime (app) role, on top of the triggers: no UPDATE/DELETE on password history, workflow
step events, integrity runs; no UPDATE on login attempts; no INSERT/UPDATE/DELETE on the two history tables
(written by SECURITY DEFINER triggers); no DELETE on identity/role/assignment/org/workflow/document/job/parameter
rows; no INSERT/UPDATE/DELETE on the reviewed catalogues (permissions, upload types, job types, workflow
definitions); EXECUTE on the parameter functions, `platform_holds_owner_admin()` and
`platform_position_peak_primary()`. As before, the app role owns nothing, so it cannot
disable/drop triggers or constraints. Evidence: `reports/phase-01/step-2/logs/roles/roles_check.json`.

## 7. PHASE_02 tables (migrations 0019-0022, step 02.2)

Owning modules (DATA_TABLE.md PHASE_02 section 1): `identity_*` = Identity (`platform_core/product_identity`),
`commercial_*` = Commercial (`platform_core/commercial`). Same Django app and migration history as the platform.

```
identity_product_class (type, parent NULL) 1-N identity_product_class (category)      [segments 2+2, DEC-005]
identity_product_class (type) 1-N identity_product 1-N identity_style N-1 identity_product_class (category)
identity_style 1-N identity_style_revision (one ACTIVE)          identity_style 1-N identity_product_code
identity_code_rule_revision 1-N identity_code_rule_golden_case   identity_code_rule_revision 1-N identity_product_code
identity_customer 1-N identity_customer_brand
identity_serial_counter (single row, 63001) 1-N identity_serial 1-N identity_serial_snapshot (v1..n)
commercial_customer_order N-1 identity_customer / identity_customer_brand / commercial_order_type
commercial_customer_order 1-N commercial_customer_order_line --serial_id UNIQUE--> identity_serial   (REV-0201)
commercial_customer_order 1-N commercial_customer_order_version   commercial_customer_order 1-N commercial_order_change_request
identity_external_ref N-1 identity_external_ref_type (target = customer/product/style/order/line/serial, by id)
identity_historical_order_record (LEG) -> platform_import_staging_row (UNIQUE), legacy serial/code as text
```

### 7.1 Ownership of the serial (REV-0201, decided in 02.2)
Option (a)+(b) of the review: **Identity owns `identity_serial` and `identity_serial_snapshot`; the Commercial
order line holds the only pairing column, `commercial_customer_order_line.serial_id` (UNIQUE FK, PROTECT)**. There is
no mirror column on the Identity side. The confirm transaction is one unit of work in which each module writes
only its own rows: Commercial locks its order and lines, calls Identity's `allocate_serial`
(`product_identity/serials.py`: counter row lock, serial, snapshot v1, audit, outbox `identity.serial.allocated`)
and then writes `serial_id` on its own line row. The database proves the pairing at COMMIT
(`trg_identity_serial_committed`: exactly one line per serial; `trg_commercial_customer_order_committed`: no OPEN
line once the order is versioned; `ck_commercial_line_serial_by_status`: a CONFIRMED line has its serial).

### 7.2 Keys, checks and guards (selection; every name is in the models / migration 0020)
| Table | Keys / CHECKs | Triggers |
|---|---|---|
| `identity_product_class` | partial UNIQUE type segment; UNIQUE (parent, segment) for categories; `^[0-9]{2}$`; type has unit + product-number scheme | category under a type; segments immutable |
| `identity_product` | UNIQUE (type, product_no); `^[0-9]{4}$`; belt: product_no = buckle (2) + width (2) | of a type; belt scheme ⇔ buckle + width |
| `identity_style` | UNIQUE (product, category, style_no); `^[0-9]{4}$`, not `0000` (since 0023: `0000` only for IMP/LEG provenance, DEC-005 amendment 2026-11-13) | category of the product's type; segments immutable |
| `identity_style_revision` | UNIQUE (style, revision_no); one ACTIVE (partial UNIQUE) | ACTIVE immutable except -> SUPERSEDED (terminal) |
| `identity_code_rule_revision` | UNIQUE (namespace, revision); one ACTIVE; approved_by ≠ created_by; 02.7 (0028): `golden_summary` jsonb NULL or object (`ck_identity_code_rule_golden_summary_object`) | lifecycle DRAFT -> IN_REVIEW -> APPROVED -> ACTIVE -> RETIRED / REJECTED; content frozen after DRAFT (`golden_summary` is derived display data, stored at golden-add / submit / approve, not frozen) |
| `identity_product_code` | UNIQUE (namespace, code); `varchar(14)` `^[0-9]{14}$`; ACTIVE ⇒ ERP_MATCHED; RESERVED ⇒ ERP_PENDING; SYS ⇒ rule + style + issuer + key + prefix `02` | SYS insert needs an ACTIVE rule (`RULE_NOT_APPROVED`); live code = `02` + style segments; style link set once |
| `identity_serial_counter` | single namespace `factory_serial`; next ≥ start; legacy ceiling < start | +1 per step; fixed columns immutable; **deferred: gapless** |
| `identity_serial` | UNIQUE (counter, number), (counter, value), allocation key; `^[1-9][0-9]*$`; number = value::text; CANCELLED ⇒ reason | drawn from the counter; ALLOCATED -> CANCELLED only; revision/code of the same style; no delete; **deferred: snapshot v1 + one line**; **deferred: cancel paired with the line** |
| `identity_serial_snapshot` | UNIQUE (serial, version); v1 ⇔ ALLOCATED; CHANGE_APPLIED ⇒ change request id | contiguous versions; append-only |
| `identity_historical_order_record` | LEG only; UNIQUE staging row; code flag OK / DISPUTED / ABSENT; plain legacy serial carries its value | legacy serial < counter ceiling (63000); only match columns + duplicate flag change |
| `identity_external_ref` | UNIQUE (system, type, value, target); typed (FK to type) | key columns immutable |
| `commercial_customer_order` | UNIQUE order_no; due ≥ order date; ON_HOLD ⇔ previous state + reason; confirmer ≠ creator; versioned ⇔ confirmed | status graph (DEC-059); header frozen after confirm (due date only with version +1); brand of the customer; **deferred: version row + no OPEN line** |
| `commercial_customer_order_line` | UNIQUE (order, line_no); UNIQUE serial; qty > 0; OPEN/REMOVED ⇔ no serial; CONFIRMED/CANCELLED ⇒ serial | unit = the type's unit (DEC-058); insert only into DRAFT or by ADD_LINE; confirmed line changes only with the order version; after release only the due date |
| `commercial_customer_order_version` | UNIQUE (order, version); v1 ⇔ CONFIRMED; later versions name their change request | contiguous; append-only |
| `commercial_order_change_request` | UNIQUE request_no; decider ≠ requester; planning approver ≠ requester; APPLIED ⇒ version = base + 1; applied DUE_DATE_CHANGE ⇒ planning approval | only for confirmed orders; base = current; after release only DUE_DATE_CHANGE / HOLD / RESUME; content frozen; **deferred: applied ⇒ version row** |

### 7.3 Privileges (`ops/db/grants.sql`, checked by `ops/db/roles_check.sh`)
No DELETE on any PHASE_02 business table; no UPDATE/DELETE on snapshots and order versions; units and order types
written by migrations only; the counter row is inserted by migration 0021 only and moved by UPDATE at runtime;
external reference types are extensible at runtime (DEC-058).

### 7.4 Not enforced in the database on purpose (not decided)
Nothing left from 02.2: "one open change request per order" and the change-request expiry (REV-0203) were decided
on 2026-11-17 (DEC-059 amendment) and are enforced since migration 0029 (section 7.6). The two other 02.2 open
items were decided on 2026-11-12 and are enforced since 02.3 (section 7.5).

### 7.5 PHASE_02 / 02.3 (migrations 0023-0024)
| Migration | Content | Reverse |
|---|---|---|
| `0023_phase02_engine` | `commercial_order_guard()` gains ON_HOLD -> CANCELLED (stored state CONFIRMED, version + 1; DEC-059 amendment, REV-0222); CHECK `ck_commercial_cr_planner_not_decider`; sequences `identity_customer_no_seq`, `commercial_order_no_seq`, `commercial_change_request_no_seq` (technical numbers, PROPOSED format, DATA_TABLE "02.3 result") | the 0020 function body byte-identically (taken from the frozen 0020 text), drop the CHECK and the sequences |
| `0024_dec057_dec059_matrix_v21` | permission `commercial.change.planning_approve` (planning_officer; flags MFA/BA/SoD PROPOSED); owner_admin gets the nine PHASE_02 read permissions; `owner_admin` / `planning_officer` -> matrix 2.1 | removes the permission and the ten grants, both roles back to 2.0 |

DEC-005 amendment 2026-11-13 (also in 0023): style `0000` is legacy only. `ck_identity_style_no_fmt` accepts it only for
imported / legacy styles (provenance IMP / LEG), so a legacy code with style 0000 can be registered and linked to its
style; `ck_identity_product_code_sys_no_style_0000` keeps "never issued by the system" in the DB (a SYS code never
ends with 0000, a SYS style is never 0000). Reverse: the 0019 CHECK (only while no legacy 0000 style exists).

The app role may `nextval` the three sequences but not `setval` them (`roles_check.sh`). The engine that writes these
tables is `product_identity/{master,codes,serials}.py` and `commercial/{orders,changes}.py`
(docs/discovery/STATE_TRANSITIONS.md 5.10).

### 7.6 PHASE_02 / 02.8 Gate follow-up (migration 0029, DEC-059 amendment 2026-11-17, REV-0290)
| Migration | Content | Reverse |
|---|---|---|
| `0029_dec059_cr_open_expiry` | `commercial_order_change_request.expires_at` (nullable; written at submit = submit + `approval_request_expiry_days`, 30 days); partial UNIQUE `uq_commercial_cr_one_open_per_order` (order WHERE status IN SUBMITTED, APPROVED); CHECK `ck_commercial_cr_open_has_expiry` (open ⇒ `expires_at`), CHECK `ck_commercial_cr_expiry_after_submit`; partial index `ix_ccr_open_expires_at`; existing open rows backfilled from `submitted_at`; job type `change_request_expiry_sweep`. Stops with a count-only message if an order already has two open requests (a person decides / withdraws first) | job runs + definition removed, constraints / index / column dropped |

## 8. PHASE_03 tables (migrations 0030-0033, step 03.2)

Status: final for 03.2 (2026-12-07), built from the 03.1 draft with the decisions approved on 2026-12-07: DEC-007 C
(tracker rows read-only LEG + link table + review), DEC-008 B (die-code rule revisions, product-type segments,
atomic reservation; P and T values never in Git), DEC-009 A (all cliche rows, duplicates DISPUTED + one conflict),
DEC-029 A (one CURRENT_APPROVED DXF per style revision and purpose, no maker-checker), DEC-062 (four roles, matrix
v3.0), DEC-063 REJECTED (RELEASED in the enum, refused until PHASE_04), DEC-064 (minimal toolroom). Still OPEN and
therefore not modelled beyond nullable values: DEC-065 (F label and thickness: two separate nullable columns, no
FK), DEC-066 (upload only, no watched-folder table), DEC-067 (no at-risk column). Logical model:
`docs/discovery/DATA_TABLE.md` "PHASE_03 / 03.2 result"; machines: `STATE_TRANSITIONS.md` §6. Owning modules:
`engineering_*` (Engineering), `supply_*` (Supply, fabrication follow-up only), `toolroom_*` (Warehouse, tool copies
only — N-3), `commercial_cliche_artwork_approval` (Commercial). 33 tables; every FK is PROTECT (NO ACTION) and leads
an index; names follow `fk_` / `uq_` / `ck_` / `ix_` / `trg_` (test `test_phase03_schema.py`).

```
platform_document_revision (CLEAN, same sha256) 1-1 engineering_dxf_artifact (UNIQUE sha256; insunits_code + source_unit)
engineering_dxf_artifact N-1 identity_style_revision (nullable; one CURRENT_APPROVED per (style revision, purpose))
engineering_dxf_artifact 1-N engineering_dxf_extraction_run (UNIQUE artifact+rule+parser) N-1 platform_job_run
engineering_dxf_extraction_run 1-N engineering_die_candidate (UNIQUE run+group_index; bbox_unit = artifact unit)
engineering_die_candidate N-1 engineering_die (linked_die_id, nullable)
engineering_die_code_rule_revision (one ACTIVE) 1-N engineering_die_code_type_segment N-1 identity_product_class (type)
engineering_die_code (SYS / IMP / LEG) N-1 rule revision, identity_product, engineering_die (set once), staging row
engineering_die_tracker_entry (LEG only, UNIQUE staging row) 1-N engineering_die_tracker_link N-1 engineering_die
engineering_die 1-N engineering_die_revision (one APPROVED) N-1 engineering_dxf_artifact (purpose DIE)
engineering_die 1-N engineering_die_compatibility N-1 identity_product / identity_style / identity_style_revision
engineering_cliche (UNIQUE code WHERE ACTIVE) 1-N engineering_cliche_revision N-1 platform_document_revision (artwork)
engineering_cliche_revision N-1 engineering_dxf_artifact (purpose CLICHE_PLACEMENT)
engineering_cliche_conflict (one OPEN per code+kind) 1-N engineering_cliche_conflict_variant N-1 engineering_cliche (DISPUTED)
engineering_cliche_revision 1-N commercial_cliche_artwork_approval (Commercial record; one APPROVED per revision)
engineering_jig N-1 identity_style_revision; engineering_jig 1-N engineering_jig_revision N-1 dxf (JIG, PATTERN)
engineering_skiving_plan 1-N engineering_skiving_revision 1-N engineering_skiving_region (UNIQUE revision+seq)
engineering_change_request -> (target_kind, target_id) one open per target
engineering_technical_package (UNIQUE style revision+revision_no) 1-N engineering_package_item -> typed revision FKs
engineering_tool_fabrication_request -> typed tool FK (die / cliche / jig / skiving plan) + typed APPROVED revision FK
engineering_tool_fabrication_request 1-N supply_fabrication_follow_up / supply_supplier_promise (append-only)
engineering_tool_fabrication_request 1-N toolroom_tool_receipt (append-only) 1-N toolroom_tool_instance
toolroom_tool_instance 1-N toolroom_tool_movement (append-only, contiguous seq) / toolroom_tool_inspection
toolroom_tool_instance N-1 toolroom_location; N-1 identity_serial (ISSUED only)
toolroom outbox events --> engineering_tool_location_projection (read model, UNIQUE tool, as_of)
```

### 8.1 Migrations (app `platform_core`)
| Migration | Content | Reverse |
|---|---|---|
| `0030_phase03_engineering_schema` | the 33 tables (32 engineering / supply / toolroom + `commercial_cliche_artwork_approval`) with every CHECK, UNIQUE / partial UNIQUE and index of the models (generated; `makemigrations --check` clean) | tables dropped (only while empty; data must be exported first) |
| `0031_phase03_db_guards` | trigger functions (fixed `search_path`), generic triggers (touch, no-delete, append-only, terminal, immutable columns, lifecycle edges, frozen content), table guards (8.2), deferred `trg_toolroom_tool_receipt_committed`; Django FK names renamed to `fk_` (exactly reversible) | triggers and functions dropped, FK names restored |
| `0032_phase03_seed_sources` | two read-only Excel integration sources `legacy_die_tracker_xlsx` (DEC-007) and `legacy_cliche_xlsx` (DEC-009), 30-day technical threshold. No rule, prefix P, type segment T, code, die, cliche, DXF or tracker row (DEC-008, R-38) | the two sources deleted (refused by PROTECT once a batch was imported) |
| `0033_dec062_matrix_v30` | matrix v3.0: 38 permissions, roles `engineering_officer`, `engineering_approver`, `supply_officer`, `toolroom_keeper` (BUSINESS, ACTIVE, no user), section-9 grants; `owner_admin`, `management_viewer`, `commercial_manager`, `planning_officer`, `product_data_steward` to 3.0; owner BA exception of the three guard functions widened from 6 to 13 pairs | grants, roles, permissions removed, previous versions restored, 0022 guard bodies restored byte-identically (refused by PROTECT once a new role is assigned) |
| `0034_phase03_engine_numbers` | 03.3 engine: `platform_number_counter.kind` CHECK widened by `eng_change` (EC-), `tech_package` (TP-), `fab_request` (TF-) - technical numbers of ECR, technical package and fabrication request (`<prefix>-<Jalali year>-<n>`, >= 6 digits, forward only) | the 0025 CHECK restored (refused while a counter row of a new kind exists - counter rows are never deleted) |
| `0035_dec008_die_code_reissue` | 03.4, DEC-008 amendment 2026-12-08 (REV-0335): `engineering_die_code.reissue_of_id` (PROTECT, one re-issue per cancelled row) + `reissue_reason` (non-blank CHECK), both immutable; `uq_engineering_die_code_ns_code` becomes one NON-CANCELLED row per code; the die-code guard accepts a repeated code only as the explicit re-issue of that cancelled code (same die and key, parent CANCELLED) | the 0031 guard and the unconditional unique constraint restored; refused once a re-issue row exists (duplicate code) - compensation plan, never a silent delete |
| `0036_dec062_engineering_read_rights` | 03.5, DEC-062 amendment 2026-12-15: matrix v3.1 - `engineering_officer` / `engineering_approver` get read-only `platform.document.read` (cap S2) and `identity.product.read` (four grants); both roles to 3.1 | removes exactly the four grants, both roles back to 3.0 |
| `0037_phase03_integration` | 03.6 (REV-0334, REV-0336): `engineering_die_tracker_entry.source_row_no`, `formula_built`, `register_product_no` / `register_material` / `register_name_key` (CODE_REGISTER rows only, CHECKs); `engineering_die_code_rule_revision.golden_batch_id`, `golden_source_sha256`, `golden_formula_rows`, `golden_invalid_code_rows`, `golden_skipped` (activation CHECK: golden batch hash = `source_workbook_sha256`, nothing skipped); job type `dxf_extraction` | drops columns / constraints / job type; refused once an ACTIVE rule revision or a linked extraction job exists (rehearsal F) |
| `0038_dec073_dxf_run_retry` | 03.6, DEC-073 (a) PROVISIONAL (DEC-068 default): `engineering_dxf_extraction_run.attempt_no` (1..3) + `retry_of` (PROTECT, unique); input key with attempt; chain / range CHECKs; guard `trg_engineering_dxf_run_attempt_guard`; matrix v3.2 - permission `engineering.extraction_run.retry` (no MFA / BA / SoD flag) for `engineering_approver` only | removes grant, permission, guard, constraints, columns; role back to 3.1; refused once a second attempt exists (REV-0362 test, rehearsal E) |

Rollback (operator): `python manage.py migrate platform_core 0029_dec059_cr_open_expiry` on an environment where no
PHASE_03 data exists yet; with data, export first and write a compensation plan (the guards forbid deleting
history). Proven on the test database by `backend/scripts/db_roundtrip.sh` (partial rollback to 0029: PHASE_03
tables, functions and DEC-062 permissions counted as 0, owner back at 2.2; then forward; schema dumps equal) and by
`platform_core/tests/test_phase03_migrations.py` (schema + matrix snapshot equal after 0029 -> leaf).

### 8.2 Keys, checks and guards (selection; every name is in the models / migration 0031)
- DXF (DEC-029): `uq_engineering_dxf_artifact_sha256`; `uq_engineering_dxf_artifact_one_current` (style revision,
  purpose WHERE CURRENT_APPROVED); the previous one is SUPERSEDED in the same transaction; no maker-checker (the
  registrant may approve). `ck_engineering_dxf_unit_matches_insunits`: `insunits_code` is stored as read and
  `source_unit` follows it (0 UNITLESS, 1 INCH, 2 FOOT, 4 MM, 5 CM, 6 M, else / absent UNKNOWN) — mm is never
  assumed. Trigger: only a CLEAN document revision with the same sha256; style revision and purpose fixed after
  REGISTERED.
- Extraction (T12, C-77): candidates only while the run is RUNNING; SUCCEEDED counts its candidates; FAILED /
  CANCELLED has none; rule `LEGACY_ACI1_V1` groups have more than 2 members; candidate bbox unit = artifact unit.
- Die code (DEC-008): Code14 `varchar(14)` + `^[0-9]{14}$`; `uq_engineering_die_code_ns_code`; reuse key
  (product, material, name) live UNIQUE; one live code per die; `issue_idempotency_key` UNIQUE;
  `ck_engineering_die_code_sys_issued` (segments 4+2+4+2+2 digits, seq <> 00, 01 WOOD / 02 METAL, code = concat);
  trigger `RULE_NOT_APPROVED` unless an ACTIVE rule with the same prefix, the type segment of that rule for the
  product's type, product segment = product number; die link set once. Rule revision: one ACTIVE, activation only
  with a complete golden run (`golden_matched = golden_total > 0`) by another user; type segments change only while
  DRAFT. Legacy codes (IMP / LEG): LEGACY / DISPUTED, `legacy_exception` + reason, never corrected (immutable).
- Tracker (DEC-007): LEG only, UNIQUE staging row, frozen except `is_duplicate_code`; malformed codes stay in
  `die_code_raw` with `code_validation`; links SUGGESTED / CONFIRMED / REJECTED / REVOKED, one CONFIRMED per row.
- Revisions (die / cliche / jig / skiving): UNIQUE number, one APPROVED, `decided_by <> created_by`, content frozen
  after DRAFT, the tool's `current_revision` is an APPROVED revision of that tool, DXF purpose matches.
- Cliche (DEC-009): `uq_engineering_cliche_active_code` (only ACTIVE); conflict variants are DISPUTED cliches of the
  conflict's code; a DISPUTED cliche cannot enter a package or a fabrication request; the code changes only while
  DISPUTED; `ck_engineering_cliche_mm_from_source` (mm = source cm x 10, or source mm). Customer artwork: the
  revision's `customer_approval` follows the Commercial record; the Commercial decider is not the engineering
  approver.
- Package (DEC-063): RELEASED refused (`RULE_NOT_APPROVED`, dependency PHASE_04); items only while DRAFT; BOM / OPC /
  QUALITY_SPEC / SAMPLE_APPROVAL only as `NOT_AVAILABLE_IN_PHASE_03`.
- Fabrication / Supply: an APPROVED revision of the tool; one open request per (tool kind, tool id, need type);
  `approved_by <> created_by`; `received + quarantined <= quantity`, counts never decrease; promises contiguous.
- Toolroom (DEC-064): receipts within the request and for its tool; deferred check at COMMIT: a receipt has exactly
  its copies, each with its RECEIVE movement; every condition / place / serial change is backed by a new movement;
  MISSING / QUARANTINED leave only by an INSPECTION movement; ISSUED <=> serial and no shelf; movement and receipt
  keys UNIQUE (idempotent retries); projection counts add up.

### 8.3 Privileges and audit
`ops/db/grants.sql`: no DELETE on any PHASE_03 business table; no UPDATE / DELETE on the append-only tables (cliche
conflict variants, follow-ups, promises, receipts, movements, inspections, artwork approvals). Audit and outbox are
written by the 03.3 engine through the existing audit / outbox mechanism (no new DB mechanism in 03.2); the
builders of `devtools/phase03_factories.py` write rows directly for schema tests only.

## 9. PHASE_04 tables (migrations 0039-0041, step 04.2)

Status: built in 04.2 (2026-12-17, `cloud-vm`) from the 04.1 draft. Logical model: `docs/discovery/DATA_TABLE.md`
"PHASE_04 / 04.1 additions" + "04.2 result"; machines: `STATE_TRANSITIONS.md` §7; conflicts C-104 … C-145. All
PHASE_04 decisions were still OPEN at 04.2 (all APPROVED by the employer 2026-12-17 10:56 UTC with these
recommended options, DECISION_LOG); the schema follows the recommendations of `control/decisions/DEC-010_PACKET.md`
(reversible, nothing approved by them): DEC-011 (a) (record now, approve / publish only under an APPROVED time policy),
DEC-031 (a) (one row per material, per-line unit / colour / finish / print / qty / waste with waste source + reason,
no default waste), DEC-076 (a) (minimal read-only material master, steward approves aliases / conversions), DEC-078
(BOM per style revision, copy from a product base with lineage), DEC-079 (production sheet = immutable issued
snapshot), DEC-080 (no operator identity in observations, count only). Not built here: PHASE_04 permissions / roles
(DEC-074, separate later migration: 0042 in 04.3), the package release rule (DEC-075: the 0031 guard still refuses RELEASED),
the PHASE_03 table changes of DATA_TABLE §7 (package-item BOM / OPC FKs, ECR target kinds, skiving node link) - see
"Not in 04.2" below. Owning modules: `engineering_*` (Engineering), `material_*` (Warehouse / master data, no
stock). 26 tables; every FK is PROTECT (NO ACTION) and leads an index; names follow `fk_` / `uq_` / `ck_` / `ix_` /
`trg_` (test `test_phase04_schema.py`). No cost / price / salary column (INV-04-16, tested).

```
material_uom (PK code, unit_group immutable)
material_uom_conversion N-1 material_uom (from / to; groups copied by trigger), N-1 material_item (NULL = generic;
    required across groups); one APPROVED per (from, to, material) NULLS NOT DISTINCT
material_item (rahkaran_item + code text(32); UNIQUE code among IMPORTED_UNVERIFIED / ACTIVE; DISPUTED kept) N-1 material_uom
material_item 1-N material_alias (one APPROVED per alias_folded; decider <> proposer)
engineering_material_role (PK code; 7 seeded codes) / engineering_colour / engineering_finish / engineering_print_type
engineering_waste_rule (ROLE | MATERIAL_KIND | MATERIAL; one ACTIVE per scope) 1-N engineering_waste_rule_revision (one APPROVED)
engineering_bom_import (UNIQUE sha256 + layout) N-1 platform_document_revision, platform_import_batch (nullable)
engineering_bom_import 1-1 engineering_bom_import_column_map (04.6, migration 0045; PROPOSED -> CONFIRMED | REJECTED, final;
    N-1 platform_import_batch of source legacy_bom_xlsx with the staged rows; decider <> stager; DEC-031 (a): apply closed)
identity_style_revision 1-N engineering_bom_revision (one APPROVED; output_uom = product type unit, DEC-058)
    lineage: parent_revision (same style revision), copied_from_bom_revision (COPY), bom_import (LEGACY_IMPORT), ECR
engineering_bom_revision 1-N engineering_bom_node (one PRODUCT root, qty 1; parent in the same revision, never a PART)
engineering_bom_node (PART) N-1 engineering_dxf_artifact (PATTERN) / engineering_die_revision / engineering_skiving_plan / print type
engineering_bom_node 1-N engineering_bom_line N-1 material_item (NULL unless RESOLVED), engineering_material_role,
    colour / finish / print, material_uom, engineering_waste_rule_revision (APPROVED, RULE source), dxf (PROPOSED_DXF)
engineering_resource_class (UNIQUE kind + code)
engineering_operation_template (revision per operation_code; one APPROVED) N-1 material_uom
identity_style_revision 1-N engineering_opc_revision (one APPROVED; output_uom = product type unit) - copied_from, ECR
engineering_opc_revision 1-N engineering_opc_operation (UNIQUE seq_label) N-1 template revision, bom node (same style)
engineering_opc_operation 1-N engineering_opc_dependency (pred / succ in the edge's revision; no self loop; no cycle)
engineering_opc_operation 1-N engineering_opc_resource_requirement N-1 resource class, APPROVED die / jig / cliche revision (<= 1)
engineering_time_policy (revision of TIME_STUDY; one APPROVED; complete + decision id once submitted)
engineering_opc_operation 1-N engineering_time_study (style revision + OPC revision consistent; observers = platform users)
engineering_time_study 1-N engineering_time_observation (append-only except anomaly / exclusion; NO operator identity)
engineering_time_observation 1-N engineering_time_observation_correction (append-only, contiguous sequence)
engineering_time_standard (scope = style revision + operation + method + resource config hash; one PUBLISHED)
    N-1 engineering_time_study (CLOSED), engineering_time_policy (APPROVED, required from APPROVED on)
identity_serial 1-N engineering_production_sheet (one ISSUED; UNIQUE serial + sheet_revision) N-1 technical package
    (RELEASED), BOM / OPC revision (the package's release pins, 0044), identity_serial_snapshot (same serial), PDF revision
```

### 9.1 Migrations (app `platform_core`)
| Migration | Content | Reverse |
|---|---|---|
| `0039_phase04_schema` | the 26 tables with every CHECK, UNIQUE / partial UNIQUE (incl. NULLS NOT DISTINCT), deferrable UNIQUE (`uq_engineering_bom_line_slot`) and index of the models (generated; `makemigrations --check` clean) | tables dropped (the 0041 reverse refuses first while any PHASE_04 row exists) |
| `0040_phase04_db_guards` | trigger functions `phase04_*` (fixed `search_path`), generic triggers (touch / bump, no-delete, append-only, terminal, immutable columns, lifecycle edges via `phase03_state_guard`, frozen content via `phase03_frozen_content`, draft-only children via `phase04_child_of_draft`), table guards (9.2); Django FK / UNIQUE / index names renamed to `fk_` / `uq_` / `ix_` (exactly reversible, same mechanism as 0031) | triggers and `phase04_*` functions dropped, names restored; the 0031 / 0002 / 0008 functions are kept |
| `0041_phase04_seed_catalogue` | the seven handoff role codes (05_06 `DATA_MODEL.md` l.7: MAIN_LEATHER, EXTRA_LEATHER, LINING, BACKING, HARDWARE, ADHESIVE, THREAD; provenance MIGRATION_SEED) and two READ-ONLY sources, both **disabled**: `legacy_bom_xlsx` (DEC-031), `rahkaran_item_list_xlsx` (DEC-076); 30-day technical threshold. No unit, material, colour, waste value, template, route, policy or time; no permission or role | **refused** (`PHASE04_ROLLBACK_REFUSED`) while any PHASE_04 row exists (a non-seed role counts); otherwise the sources (only while unused) and the seeded roles are deleted |
| `0042_dec074_matrix_v40` (04.3) | permission matrix v4.0, DEC-074 (a) APPROVED: 25 PHASE_04 permissions (MFA + BA + SoD on approvals and on `engineering.time_standard.publish`; `engineering.time_observation.review` SoD only), BUSINESS roles `time_study_observer` / `production_manager` (no user), section-12 grants, re-used roles -> 4.0; the owner exception of `ck_role_technical_no_business_approval` widened from 13 to 19 pairs (same function bodies as 0033 otherwise) | **refused** (`PHASE04_MATRIX_ROLLBACK_REFUSED`) while a user holds a v4.0 role; otherwise grants, the two roles and the 25 permissions removed, versions and the 0033 guard bodies restored |
| `0043_phase04_engine_guards` (04.3) | `engineering_package_guard` (0031) replaced: RELEASED needs `released_by` / `released_at` (`ck_engineering_package_release_named`) and an APPROVED BOM + APPROVED OPC revision of the style revision (`ck_engineering_package_release_bom_opc`, DEC-075 (a) APPROVED; disputed-cliche check kept); number-counter kinds + `bom_revision`, `opc_revision`, `time_study`, `time_standard`, `prod_sheet` (BM- / OP- / TS- / ST- / PS-) | the 0031 function body (byte-identical, RELEASED refused again) and the 0034 kind list; the CHECK refuses to come back while a counter row of a new kind exists (by design) |
| `0044_package_release_pins` (04.3 rework, REV-0431) | `engineering_technical_package.released_bom_revision` / `released_opc_revision` (nullable PROTECT FKs, `fk_` names, `ix_etpk_released_bom` / `_opc`); CHECKs `ck_engineering_package_release_pin_pair` (both or none), `..._release_pin_released` (pins only with `released_at`), `..._released_pinned` (RELEASED ⇒ pinned); frozen trigger (0031) lets the pins change outside DRAFT; `engineering_package_guard`: the release pins the APPROVED BOM / OPC of the style revision (rows FOR SHARE; `ck_engineering_package_released_pinned`, `ck_engineering_package_release_bom_opc`), pins write-once afterwards (`ck_engineering_package_release_pin_immutable`); `phase04_production_sheet_guard`: the sheet's BOM / OPC = the pins of its RELEASED package (a newer approved revision needs a new release); backfill of RELEASED rows from their `engineering.package.released` outbox payload | the 0043 package guard, the 0040 sheet guard and the 0031 frozen-trigger arguments (byte-identical), then constraints, indexes and columns dropped (pins lost; the outbox payload keeps them) |
| `0045_phase04_integration` (04.6; reverse guard widened in 04.8, REV-0461) | `engineering_bom_import_column_map` (one proposed map per legacy BOM import + engineering's decision; named CHECKs / UNIQUE / indexes in the CreateModel options, `fk_` FK names; triggers: row version + `updated_at`, no DELETE, PROPOSED -> CONFIRMED / REJECTED, terminal decisions frozen, proposal columns immutable); sources `rahkaran_item_list_xlsx` (DEC-076 (a)) and `legacy_bom_xlsx` (DEC-031 (a), dry run only) enabled, both `READ_ONLY`; job type `bom_import_dry_run` | **refused** (`PHASE04_ROLLBACK_REFUSED`) while a column map exists or (04.8) while any `bom_import_dry_run` job run exists; otherwise both sources disabled (batches, staging rows, conflicts, imported items kept), the job type removed, the table dropped |

Rollback (operator): `python manage.py migrate platform_core 0038_dec073_dxf_run_retry` on an environment without
PHASE_04 data; with data the first reverse step refuses and the database stays at 0041 (export / compensation plan
first - the guards forbid deleting history). Proven on the test database by
`platform_core/tests/test_phase04_migrations.py` (schema snapshot equal after 0038 -> leaf; PHASE_03 tables,
functions, permissions and roles unchanged; refusal with a row, database stays at the head) and by
`backend/scripts/db_roundtrip.sh` (full rollback to zero, `phase04_%` / `material_%` functions counted as 0).

### 9.2 Keys, checks and guards (selection; every name is in the models / migration 0040)
| Guard | Kind | Proves |
|---|---|---|
| `uq_engineering_bom_line_slot` (revision, node, role, display order), DEFERRABLE INITIALLY DEFERRED; no UNIQUE on material | UNIQUE | BOM-01, C-128, INV-04-01 (0 / 1 / 5 / 10 / 12 lines per role tested) |
| `ck_engineering_bom_line_waste_source` (RULE ⇔ approved rule revision + value; LINE ⇒ value + reason ≥ 3; UNKNOWN ⇒ no value), `..._net_qty_nonneg`, `..._qty_unit`, `..._waste_nonneg`, `..._resolution_material` (RESOLVED ⇔ material), `..._material_evidence`, `..._dxf_origin`, `..._import_origin`; trigger `..._waste_rule_approved`, `..._material_live` (no DISPUTED / RETIRED material), `..._node_same_revision` | CHECK / trigger | DEC-031 (a), INV-04-02, INV-04-03, INV-04-06 |
| `uq_engineering_bom_node_one_root`, `ck_engineering_bom_node_root` (PRODUCT ⇔ no parent, qty 1), `..._parent_same_revision`, `..._parent_not_part`, parent immutable, `..._part_fields`, `..._pattern_dxf` | partial UNIQUE / CHECK / trigger | BOM-02 (a tree: no cycle can be built) |
| `ck_<bom/opc>_revision_output_uom` | trigger | DEC-058, INV-04-09 (shoe = PAIR; a PIECE type never counts in PAIR) |
| `uq_<revision>_one_approved`, `ck_<revision>_decided_by_other`, frozen content after DRAFT, lineage columns immutable (`copied_from_*`, `bom_import_id`, `origin`, `parent_revision_id`, `style_revision_id`, ECR), terminal REJECTED / SUPERSEDED | partial UNIQUE / CHECK / trigger | INV-04-05, INV-04-13, DEC-078 |
| `ck_<child>_draft_only` (nodes, lines, operations, dependencies, resource requirements: INSERT / UPDATE / DELETE only while the revision is DRAFT; revision row share-locked) | trigger | INV-04-05 |
| `ck_engineering_opc_dependency_no_self`, `..._same_revision`, `..._acyclic` (`OPC_DEPENDENCY_CYCLE`; recursive reachability under a per-revision advisory lock; endpoints immutable) | CHECK / trigger | OPC-01, INV-04-07 (incl. two concurrent opposite edges: one refused) |
| `ck_engineering_opc_resource_requirement_one_tool`, `..._tool_approved`, `..._same_revision` | CHECK / trigger | C-123 |
| `ck_material_uom_conversion_cross_group_material` (groups copied from the units by `trg_material_uom_conversion_groups`), `..._distinct`, `..._factor_pos`, `..._decided_by_other`, one APPROVED NULLS NOT DISTINCT; unit group immutable | CHECK / trigger | INV-04-08 |
| `uq_material_item_code_live` (IMPORTED_UNVERIFIED / ACTIVE only), `ck_material_item_namespace` (`rahkaran_item`), lifecycle (imports start IMPORTED_UNVERIFIED / DISPUTED); `uq_material_alias_one_approved`, `ck_material_alias_decided_by_other` | partial UNIQUE / CHECK / trigger | C-127, DEC-076 (a) |
| `ck_engineering_time_study_operation` (DRAFT / APPROVED OPC revision of the study's style revision), `..._observer_users` (observer ids are platform users) | trigger | STATE_TRANSITIONS 7.5, DEC-080 |
| `ck_engineering_time_observation_collecting`, `..._observer`, `..._operator_count` (= length of the unnamed per-person list), `..._person_seconds` (numbers ≥ 0), `..._quantities` (good + scrap ≤ input), `..._end_after_start`, `..._seconds`, `..._reason_code`; frozen except anomaly / exclusion; exclusion NONE → REQUESTED → APPROVED / REJECTED by someone other than the observer and requester; anomaly flag never cleared | CHECK / trigger | TC/02 step 4, TIME-02, INV-04-10, INV-04-11 |
| `trg_engineering_time_observation_correction_append_only`, `ck_engineering_time_obs_correction_contiguous` | trigger | INV-04-11 |
| `ck_engineering_time_standard_from_closed_study`, `..._parent_same_scope`, `..._policy` + `..._policy_approved` (`RULE_NOT_APPROVED` without an APPROVED policy - none exists before DEC-011), `..._policy_fixed`, `..._opc_approved` (publish), `..._decided_by_other`, `..._published_by_other`, `..._revalidation` + flag never cleared, `uq_engineering_time_standard_one_published`, lifecycle starts at DRAFT | CHECK / partial UNIQUE / trigger | DEC-011 (a), C-112, INV-04-12 (DB side), INV-04-13 |
| `ck_engineering_time_policy_complete` (submitted / decided only with decision id, centre method, rating method, allowance basis) | CHECK | DEC-011 (a), C-115 |
| `ck_engineering_production_sheet_released` (RELEASED package of the serial's style revision + exactly the BOM / OPC revisions that package pinned at release (0044, REV-0431) + snapshot of the serial), frozen except ISSUED → SUPERSEDED, `..._pdf_once`, `uq_engineering_production_sheet_one_issued` | trigger / partial UNIQUE | DEC-079, INV-04-15 (nothing issuable while the release guard refuses RELEASED) |
| no operator identity column / FK in `engineering_time_*`; no cost / price / salary column | test | DEC-080, INV-04-16 |

### 9.3 Privileges and audit
`ops/db/grants.sql` "PHASE_04 / 04.2": DELETE revoked from the app role on the 20 master / catalogue / revision /
import / study / observation / standard / policy / sheet tables; UPDATE + DELETE revoked on
`engineering_time_observation_correction`; the five draft children keep DELETE (trigger-guarded). Checked by
`ops/db/roles_check.sh` (PHASE_04 section: probes per table, guarded-table count = probed list, draft-only children,
guards not disableable by the app role). Audit + outbox rows are written by the 04.3 engine in the same transaction
(no trigger writes audit, same as PHASE_03).

### 9.4 Not in 04.2 (open / later steps)
- PHASE_04 permission matrix v4.0 and roles `time_study_observer` / `production_manager`: DEC-074 (separate later
  migration: 0042 in 04.3; DEC-074 (a) APPROVED 2026-12-17).
- Package release rule (DEC-075 / N-2): the 0031 guard still refuses RELEASED; therefore no production sheet can be
  issued (safe blocked state).
- PHASE_03 additive changes of DATA_TABLE §7: `engineering_package_item` BOM / OPC typed FKs, ECR target kinds
  BOM_REVISION / OPC_REVISION / TIME_STANDARD, `engineering_skiving_plan.bom_node_id` - with the release rule /
  04.3 engine.
- Application rules of 04.3: whole-graph validation on submit / approve, reachability, WAIT without persons, BOM
  aggregate, code / name conflict, `resolveTimeStandard`, number formats (`BM-` / `OPC-` / `TS-` / standard numbers).

## 10. PHASE_05 tables (migrations 0046-0050, steps 05.2 and 05.6)

Status: built in 05.2 (2026-12-19, `cloud-vm`, no `ALEEKHAN_PRIVATE_DIR`) from the 05.1 logical model
(`docs/discovery/DATA_TABLE.md` "PHASE_05 / 05.1 additions", INV-05-01 … INV-05-20; machines `STATE_TRANSITIONS.md`
§8). Decisions applied as PROVISIONAL (DEC-068 default, 2026-12-19 13:42 UTC, reversible): DEC-084 … DEC-093
(= N5-1 … N5-10 option (a)), DEC-013 / DEC-014 / DEC-034 (a), DEC-012 (b). Owning modules: `planning_*`
(Planning), `resource_*` (lines / calendars), `workforce_*` (planning roster, minimal personal data DEC-086),
`maintenance_*` (machines / downtime, DEC-087). 33 tables + one read view; every FK is PROTECT and leads an index;
names follow `fk_` / `uq_` / `ck_` / `ix_` / `ex_` / `trg_` (`test_phase05_schema.py`). No cost / price / salary /
SWU / national-id / phone / address column; no factory value is seeded (no shift time, headcount, machine,
calendar, skill or SWU value). Intervals are two columns read half-open `[start, end)`; minutes `numeric(14,4)`,
quantities `numeric(18,6)`; person and machine minutes never share a column.

```
resource_line (code; org unit = LINE scope of line_supervisor) 1-N resource_line_product_type N-1 identity_product_type
resource_calendar (FACTORY | LINE | CREW) 1-N resource_calendar_revision (Asia/Tehran; DRAFT -> SUBMITTED -> APPROVED |
    REJECTED -> SUPERSEDED; approved validity windows never overlap per calendar - ex_; decider <> maker)
resource_calendar_revision 1-N resource_calendar_shift / _break / _week_day / _rotation_day / _exception (DRAFT only)
workforce_member (display label, optional user, home line, crew) 1-N workforce_skill_validity (N-1
    engineering_resource_class kind SKILL; approved windows per member + class never overlap - ex_)
workforce_member 1-N workforce_planned_absence (no reason column; RECORDED windows never overlap - ex_)
workforce_member 1-N workforce_shift_assignment (line + calendar + crew; ACTIVE windows never overlap - ex_)
maintenance_machine (N-1 resource class MACHINE_CLASS; slots proposed / approved by another user) 1-N maintenance_downtime
    (an allocation uses slot_no <= coalesce(slots_approved, 1), C-179; approved slots never drop below a slot of a
    future committed allocation; only a MACHINE has slot_no > 1 - person / tool copy / rack place = one unit)
planning_program (Season / Month / Week, PG-yyyy-n) 1-N planning_program_version (one APPROVED) 1-N planning_forecast_line
planning_forecast_line 1-N planning_forecast_consumption (append-only ledger, UNIQUE (version, order line);
    sum <= forecast under a row lock, INV-05-01) N-1 commercial_customer_order_line
planning_capacity_scenario (WHAT_IF | WHAT_IF_UNVERIFIED | COMMIT_CANDIDATE | REPAIR; REPAIR has a COMMITTED base)
    1-N planning_scenario_order_line, planning_resource_transfer (+ _member / _machine), planning_estimate
planning_capacity_scenario 1-N planning_scenario_run (one active; idempotency key; solver status incl. TIME_LIMIT /
    CANCELLED stop reasons; approver <> scenario creator) 1-N planning_resource_allocation (only while RUNNING; no
    person / machine overlap per run - ex_), planning_constraint_violation (append-only)
planning_scenario_run 1-1 planning_schedule_version (one COMMITTED; only from an APPROVED SUCCEEDED committable run
    with APPROVED calendars; sealed before SUPERSEDED) 1-N planning_operation_instance, planning_committed_allocation
    (append-only, only while unsealed; no person / machine overlap per version - ex_, Gate a)
planning_schedule_version 1-N planning_commitment (FIRM only under DEC-085; MATERIAL / QUALITY_HOLD / WIP_PROGRESS
    always listed as unverified in PHASE_05)
commercial_customer_order_line 1-N planning_fasttrack_request (one open per serial; approval needs a SUCCEEDED
    donor-impact run; decider <> requester)
planning_demand_v (view): CONFIRMED lines of orders RELEASED_TO_PLAN + package status + FastTrack flag (read only)
```

### 10.1 Migrations (app `platform_core`)
| Migration | Content | Reverse |
|---|---|---|
| `0046_phase05_schema` | the 33 tables; every CHECK / UNIQUE / partial UNIQUE / index inside the CreateModel `options` (no separate AddIndex / AddConstraint: linear backward state rendering); only the circular FKs `capacityscenario.base_schedule_version` and `scenariorun.applied_schedule_version` are separate AddFields followed by their index / CHECK | tables dropped (the 0048 reverse refuses first while any PHASE_05 row exists) |
| `0047_phase05_db_guards` | `phase05_*` trigger functions (fixed `search_path`), generic triggers (touch / bump, no-delete, append-only, terminal, immutable columns, lifecycle edges via `phase03_state_guard`, frozen content, draft-only children via `phase04_child_of_draft`, open-only transfer children via `phase05_child_of_open`), six btree_gist exclusion constraints, the `planning_demand_v` view, `fk_` / `uq_` / `ix_` renaming (0040 helpers) | triggers, view, exclusions and `phase05_*` functions dropped, names restored |
| `0048_phase05_seed_catalogue` | job type `capacity_solve` (cancellable, DEC-088) — the only seeded row | **refused** (`PHASE05_ROLLBACK_REFUSED`) while any PHASE_05 row or `capacity_solve` job run exists |
| `0049_dec084_matrix_v50` | permission matrix v5.0 (DEC-084 PROVISIONAL): 29 PHASE_05 permissions, BUSINESS roles `planning_manager` / `maintenance_officer` / `line_supervisor` (no user, DEC-003), §13 grants, re-used roles -> 5.0; owner exception of `ck_role_technical_no_business_approval` widened from 19 to 26 pairs | **refused** (`PHASE05_MATRIX_ROLLBACK_REFUSED`) while a user holds a v5.0 role; otherwise grants / roles / permissions removed, versions and the 0042 guard bodies restored |
| `0050_phase05_integration` (05.6, added to this table in 05.8) | `planning_input_signal` (append-only staging of upstream events, UNIQUE (source event, delivery)) and `planning_repair_need` (conflict queue: one OPEN need per version, reason and serial, partial UNIQUE NULLS NOT DISTINCT; CHECKs for closed / decided / dismissed / superseded); FKs PROTECT; triggers: append-only on signals, touch / no-delete / terminal / immutable / lifecycle on needs | **refused** (`PHASE05_INTEGRATION_ROLLBACK_REFUSED`) while a signal or a need exists; otherwise both tables dropped |

Rollback (operator): `python manage.py migrate platform_core 0045_phase04_integration` on an environment without
PHASE_05 data. Proven by `platform_core/tests/test_phase05_migrations.py` and `backend/scripts/db_roundtrip.sh`
(rollback to 0045 + full rollback to zero, `phase05_%` functions counted as 0). Privileges: `ops/db/grants.sql`
"PHASE_05 / 05.2" (no DELETE on 18 tables, no UPDATE / DELETE on 4 append-only tables), probed by
`ops/db/roles_check.sh`.

Lock order (REV-0522): both allocation guards call `phase05_allocation_resource_check`, which reads the machine row
`FOR SHARE`; a retire or slot change is an `UPDATE` of that row. Under READ COMMITTED the two therefore serialise:
an allocation insert waits for a retiring transaction and re-reads the committed row (RETIRED -> refused,
`..._resource_exists`); a retire waiting for an allocation insert then sees the committed allocation
(`MACHINE_IN_COMMITTED_SCHEDULE`). Proven in both orders by `platform_core/tests/test_phase05_db_races.py`
(two connections, `pg_blocking_pids`).

### 10.2 Not in 05.2
Engine rules (solver, consumption period match, frozen-window carry-over, transfer donor checks, TOOL / RACK
resource existence), audit / outbox event types of PHASE_05 (05.3 / 05.6), API (05.4), UI (05.5).

## 11. PHASE_06 tables (migrations 0051-0054, step 06.2; 0055-0061 in 06.3 - 06.8)

Status: built in 06.2 (2026-12-22, `cloud-vm`, no `ALEEKHAN_PRIVATE_DIR`) from the 06.1 logical model
(`docs/discovery/PHASE_06_DISCOVERY.md` section 7, INV-06-01 … INV-06-14; machines `STATE_TRANSITIONS.md` §9).
Every PHASE_06 business decision except DEC-094 (= N6-1, permission matrix v6.0, APPROVED 2026-12-22 → 0054) is
**OPEN** (DEC-015 / DEC-016 / DEC-017 / DEC-033, DEC-095 … DEC-106 = N6-2 … N6-13): the schema supports the recommended option of each packet and decides no business rule. Owning modules: `warehouse_*`
(Warehouse), `supply_*` (material purchasing follow-up; the PHASE_03 `supply_*` tables are unchanged),
`integration_*` (import profiles, raw source cells, reconciliation; the 0004 batch / staging tables are re-used).
27 tables + one read view; every FK is PROTECT and leads an index; names follow `fk_` / `uq_` / `ck_` / `ix_` /
`trg_` (`test_phase06_schema.py`). Quantities `numeric(24,6)`, no float; no new 14-digit column (serial / material / BOM are FKs to the existing
`varchar(14)` + regex tables), every code / number / reference is text. **No
price / tax / cost column** (DEC-103 proposal) and **no factory value is seeded** (no location, unit factor, grade,
supplier, quantity, profile or snapshot). Permissions / roles / grants: matrix v6.0 of 0054 (DEC-094), no user
assigned (DEC-003), so every PHASE_06 action stays denied until the owner assigns a role.

```
warehouse_location (tree: SITE > ZONE > BIN; code regex; parent required except SITE) 1-N warehouse_lot_balance
material (0039) 1-N warehouse_material_lot (lot no UNIQUE per material; QUARANTINE | RELEASED | ON_HOLD |
    REJECTED; optional receipt) 1-N warehouse_lot_balance (UNIQUE (lot, location); on_hand >= 0, reserved >= 0,
    reserved <= on_hand; written only by the ledger / reservation triggers)
warehouse_receipt (append-only; optional supply_order) 1-N warehouse_material_lot
warehouse_stock_ledger (append-only; OPENING | RECEIPT | ISSUE | RETURN | MOVE | COUNT_ADJUSTMENT_IN / _OUT |
    REMNANT_SPLIT | REVERSAL; kind_shape CHECK; one REVERSAL per entry - partial UNIQUE) -> lot, from / to location,
    receipt, reservation (ISSUE), cycle count line (COUNT_*), source snapshot (OPENING)
warehouse_quality_hold (ACTIVE -> RELEASED | LOT_REJECTED) N-1 lot
warehouse_separation (one OPEN per serial - partial UNIQUE; RELEASED technical package + its released BOM revision)
    1-N warehouse_separation_line (material role, required qty, conversion CHECK) 1-N warehouse_reservation
    (RESERVED | PARTIALLY_ISSUED | ISSUED | RELEASED | CLOSED; suspended_by_hold) N-1 lot / location
warehouse_cycle_count (OPEN -> SUBMITTED -> APPROVED | REJECTED) 1-N warehouse_cycle_count_line
integration_batch (0004, source rahkaran_excel) 1-1 warehouse_source_snapshot (STAGED -> ACCOUNTED | REJECTED |
    SUPERSEDED; one ACCOUNTED per source) 1-N warehouse_source_snapshot_line (signed evidence, append-only)
integration_batch 1-N integration_source_cell (raw value + formula per cell ref, append-only, WH-05)
integration_import_profile 1-N integration_import_profile_revision (DRAFT -> APPROVED | REJECTED -> SUPERSEDED);
    profile.current_revision -> an APPROVED revision of the same profile
integration_reconciliation (on an ACCOUNTED snapshot; OPEN -> SIGNED_OFF only without OPEN finding)
    1-N integration_reconciliation_finding
warehouse_gap_case (material, qty_open falls only through allocations) 1-N warehouse_gap_receipt_allocation
    (append-only) N-1 RECEIPT ledger entry (same material, not reversed)
supply_supplier 1-N supply_order 1-N supply_order_line (no received column) N-1 supply_purchase_requisition
supply_order / _line 1-N supply_eta_revision (append-only, supersedes the previous one)
supply_requirement_run 1-N supply_requirement_row (append-only)
supply_order_line_received_v = Σ not reversed RECEIPT entries of the line's lots (INV-06-08)
```

### 11.1 Migrations (app `platform_core`)
| Migration | Content | Reverse |
|---|---|---|
| `0051_phase06_schema` | the 27 tables; every CHECK / UNIQUE / partial UNIQUE / index inside the CreateModel `options` (linear backward state rendering); only the circular FK `importprofile.current_revision` is a separate AddField followed by its index / CHECK | tables dropped (the 0053 reverse refuses first while any PHASE_06 row exists) |
| `0052_phase06_db_guards` | 22 `phase06_*` trigger functions (fixed `search_path`), generic triggers (touch / bump, no-delete on 19 tables, append-only on 8, terminal, immutable columns, lifecycles via `phase03_state_guard`, frozen content via `phase03_frozen_content`, open-only children via `phase05_child_of_open`), the view `supply_order_line_received_v`, `fk_` / `uq_` / `ix_` renaming (0040 helpers) | triggers, view and `phase06_*` functions dropped, names restored |
| `0053_phase06_rollback_guard` | seeds nothing (no factory data, integration sources unchanged, no job type; the matrix follows in 0054) | **refused** (`PHASE06_ROLLBACK_REFUSED`) while any PHASE_06 row exists |
| `0054_dec094_matrix_v60` | permission matrix v6.0 (DEC-094 (a) APPROVED): 37 PHASE_06 permissions (MFA + BA + SoD on the eight approvals / postings incl. the two QA decisions, DB CHECK `ck_permission_ba_is_sod_and_mfa`), BUSINESS roles `warehouse_officer` / `warehouse_manager` / `qa_inspector` / `supply_manager` / `data_integration_officer` (no user, DEC-003), §14 grants except the five WITHHELD permissions whose every operation is blocked by DEC-015 / DEC-017 (granted to nobody), re-used roles -> 6.0; owner exception of `ck_role_technical_no_business_approval` widened from 26 to 31 pairs | **refused** (`PHASE06_MATRIX_ROLLBACK_REFUSED`) while a user holds a v6.0 role; otherwise grants / roles / permissions removed, versions and the 0049 guard bodies restored |
| `0055_phase06_snapshot_same_as_of` | 06.3 R1 (REV-0634), DEC-016 (c): body of `phase06_snapshot_guard()` only - a second export with the SAME `as_of` may be accounted (supersedes the current one, engine flag `SAME_AS_OF`); a strictly older one stays refused (`ck_warehouse_source_snapshot_not_older`) | the 0052 function body restored verbatim |
| `0056_phase06_unlotted_opening` | 06.4, DEC-095 (c): `lot_kind` UNLOTTED, `uq_warehouse_material_lot_one_unlotted`, `ck_warehouse_material_lot_unlotted_shape`, ledger trigger `trg_warehouse_stock_ledger_a_unlotted` | **refused** (`PHASE06_UNLOTTED_ROLLBACK_REFUSED`) while an UNLOTTED lot exists; otherwise trigger / function dropped and the 0051 constraint restored |
| `0057_phase06_count_entry_mark` | 06.4 R1 (REV-0641): `warehouse_cycle_count.scope_entry_mark` + `ck_warehouse_cycle_count_scope_entry_mark` (ledger entry count of a group count at submit; `COUNT_STALE`) | column and CHECK dropped (a group count submitted before is then refused `COUNT_STALE`) |
| `0058_phase06_integration` | 06.6: `warehouse_input_signal` (append-only, UNIQUE source event + delivery) and `warehouse_input_need` (OPEN -> RESOLVED / DISMISSED, one OPEN need per reason + target), `fk_` names, generic triggers | **refused** (`PHASE06_INTEGRATION_ROLLBACK_REFUSED`) while a row exists in either table |
| `0059_phase06_profile_revision_decision_guard` | 06.6 (PHASE_08 thread request): `trg_integration_import_profile_revision_d_decision_only` - a status change of an import-profile revision changes only the decision columns (`ck_integration_import_profile_revision_decision_only`) | trigger and function dropped (0052 behaviour) |
| `0060_dec015_matrix_v61` | 06.8, matrix v6.1 (DEC-015 (a) APPROVED 2026-12-23): grants `warehouse.issue.post` (warehouse_officer, warehouse_manager) and `warehouse.opening.post` (owner_admin, warehouse_manager); owner exception of `ck_role_technical_no_business_approval` 31 -> 32 pairs; the three roles -> 6.1; `warehouse.receipt.post`, `supply.requirement.run` (DEC-017) and `qa.material_hold.release` (DEC-143) stay granted to nobody | the four grants removed, the three roles back on 6.0, the 0054 guard bodies restored byte-identically (not refused: no role or catalogue row is removed) |
| `0061_dec017_matrix_v62` | 06.8 final wiring, matrix v6.2 (DEC-017 (b) APPROVED 2026-12-24): grants `warehouse.receipt.post` (warehouse_officer, warehouse_manager); the two roles -> 6.2 (owner_admin stays 6.1); `supply.requirement.run` (operation PLANNED) and `qa.material_hold.release` (DEC-143) stay granted to nobody; no SQL guard change | the two grants removed, the two roles back on 6.1 (not refused: no role or catalogue row is removed) |

### 11.2 Stock guards and lock order
- `phase06_ledger_post` (AFTER INSERT on the ledger): lot `FOR SHARE`, the balance rows of the touched locations
  `FOR UPDATE` ordered by `location_id` (two moves in opposite directions cannot deadlock), then
  `NEGATIVE_STOCK_REFUSED` (on_hand would go below 0 at any location, also the source of a MOVE),
  `RESERVED_STOCK_NOT_FREE` (an outflow would take reserved quantity), `ISSUE_EXCEEDS_RESERVATION`; REVERSAL mirrors
  the original entry exactly once; OPENING needs an ACCOUNTED snapshot, COUNT_* an APPROVED count line.
- GAP allocation vs receipt reversal (REV-0611): a REVERSAL locks its lot `FOR UPDATE` (other postings `FOR
  SHARE`) before reading the original entry and is refused when the original RECEIPT entry has any
  `warehouse_gap_receipt_allocation` (`RECEIPT_ALLOCATED_TO_GAP`); `phase06_gap_allocation_guard` locks the GAP row,
  then the receipt entry's lot `FOR UPDATE` BEFORE checking "not reversed". Either order of a concurrent reversal and
  allocation therefore serialises on the lot row and the second is refused (`test_phase06_db_races.py`). Re-opening a
  GAP when its receipt is reversed is DEC-098 (open) and not implemented. The PROVISIONAL guards pinning an option
  of an OPEN decision are listed in `docs/discovery/PHASE_06_DISCOVERY.md` §4.1.
- `phase06_balance_guard`: `on_hand_qty` / `reserved_qty` change only at trigger depth >= 2 (from the ledger /
  reservation triggers), a balance row is never deleted; the CHECKs remain the last line.
- `phase06_reservation_guard`: lot `FOR SHARE` (must be RELEASED, no ACTIVE hold), separation line and balance
  `FOR UPDATE`; Σ reservations per line <= required (`RESERVATION_EXCEEDS_REQUIREMENT`), open quantity <= free stock
  (`RESERVATION_EXCEEDS_FREE_STOCK`); `issued_qty` only from ISSUE entries.
- Under READ COMMITTED the second of two concurrent reservations / issues / moves waits on the balance row and
  re-checks the committed value; proven by `platform_core/tests/test_phase06_db_races.py` (two real connections,
  `pg_blocking_pids`).

Rollback (operator): `python manage.py migrate platform_core 0050_phase05_integration` on an environment without
PHASE_06 data. Proven by `platform_core/tests/test_phase06_migrations.py` and `backend/scripts/db_roundtrip.sh`
(rollback to 0050, `phase06_%` functions counted as 0 after full rollback). Privileges: `ops/db/grants.sql`
"PHASE_06 / 06.2" (no DELETE on 19 tables, no UPDATE / DELETE on 8 append-only tables), probed by
`ops/db/roles_check.sh` (the PHASE_06 `supply_*` tables are excluded from the PHASE_03 probe).

### 11.3 Not in 06.2
Grants of the five WITHHELD v6.0 permissions (DEC-015 / DEC-017), engine rules (grade / owner / expiry eligibility, FIFO /
FEFO choice, conversion factors, GAP policy, snapshot cut-off), audit / outbox event types of PHASE_06 (06.3), API
(06.4), UI (06.5). Lot initial state (RELEASED vs QUARANTINE) waits for DEC-099; ISSUE is corrected by RETURN, not
by REVERSAL.

## 12. PHASE_04 follow-up: DEC-011 signed time-study method sheet (migrations 0062-0064)
```
engineering_style_time_group (revision of a group: group_code + revision_no; one APPROVED per code;
    maker != decider; a later revision states change_reason; parent_revision = the APPROVED one it replaces)
engineering_style_time_group 1-N engineering_style_time_group_member (UNIQUE group + style; append-only;
    inserted only while the group is DRAFT)
engineering_style_time_group_member N-1 identity_style (a style may be a member of several groups)
engineering_time_standard (another style's PUBLISHED standard) --read only--> resolveTimeStandard / PHASE_05
    snapshot, when both styles share an APPROVED group (no FK; the reuse is computed, never stored)
```

| Migration | Content | Reverse |
|---|---|---|
| `0062_dec011_matrix_v63` | matrix v6.3 (sheet item 5): `engineering.time_standard.publish` production_manager -> planning_manager; planning_manager + `engineering.time_standard.read` / `engineering.time_study.read`; the two roles -> 6.3 | the three grants removed, publication back to production_manager, versions restored (not refused) |
| `0063_dec011_time_method` | `engineering_time_observation.operator_no` (1..99, study-local, never identity, `ck_engineering_time_observation_operator_no`); `engineering_time_standard.basis` (MEASURED / ESTIMATE), `allowance_class` + `allowance_fraction` (`ck_engineering_time_standard_allowance`), `revalidation_cause` (`ck_engineering_time_standard_restudy_cause`); `revalidation_cause` may change outside DRAFT (0040 frozen trigger arguments) | the 0040 frozen-trigger arguments byte-identically, constraints and columns dropped |
| `0064_dec011_style_time_groups` | tables `engineering_style_time_group` (revision CHECKs `uq_engineering_style_time_group_no`, `uq_engineering_style_time_group_one_approved`, `ck_engineering_style_time_group_decided_by_other`, `..._change_reason`, `..._rejected_reason`, `..._submitted_pair`, `..._not_own_parent`, `..._no_pos`, `..._status`, `..._row_version_pos`, `..._code` (`^[A-Z][A-Z0-9_-]{1,31}$`), `..._name`; indexes `ix_estg_*`) and `engineering_style_time_group_member` (`uq_engineering_style_time_group_member`, `ix_estgm_style`, `ix_estgm_created_by`); triggers of the 0040 generic functions: touch, no DELETE, REJECTED / SUPERSEDED immutable, lineage + `group_code` immutable, lifecycle DRAFT -> SUBMITTED -> APPROVED / REJECTED, APPROVED -> SUPERSEDED (no RETIRED), content frozen after DRAFT; members append-only and insert only while DRAFT (`phase04_child_of_draft`); `fk_` / `uq_` / `ix_` renaming (0040 mechanism); matrix v6.4 (`docs/security/PERMISSION_MATRIX_DRAFT.md` section 17) | **refused** (`STYLE_TIME_GROUP_ROLLBACK_REFUSED`) while any group row exists; otherwise the v6.4 grants and the three catalogue rows removed, the four role versions restored, names restored, triggers and both tables dropped |

Privileges: `ops/db/grants.sql` revokes DELETE on `engineering_style_time_group` and UPDATE / DELETE on
`engineering_style_time_group_member` from the app role; probed by `ops/db/roles_check.sh`. Audit + outbox
(`engineering.style_time_group.created` / `submitted` / `approved` / `rejected` / `superseded`,
`docs/integration/EVENT_CATALOGUE.md`) are written by the engine in the same unit of work. Proven by
`platform_core/tests/test_phase04_style_time_groups.py` (`test_group_db_guards`,
`test_group_names_and_triggers_follow_the_conventions`, `test_0064_reverse_restores_v63_and_forward_restores_v64`,
`test_0064_rollback_is_refused_while_a_group_exists`) and `ops/backup/rollback_rehearsal.sh`. Newest migration of
PHASE_06 and before: 0064. The head of the graph (`engine/events.py` `SCHEMA_MIGRATION_HEAD`) is the last one of
PHASE_07 (section 13).

## 13. PHASE_07 tables (migrations 0700-0703, steps 07.2 - 07.4)

**The four numbers are temporary** until the merge with the other phases. Full text, every rule with the name of its constraint:
`docs/db/PHASE_07_ERD.md`; rules of the work: `docs/discovery/PHASE_07_DISCOVERY.md` sections 6 - 9. 51 tables, `production_*` and
`maintenance_*`.

| Group | Tables | In one sentence |
|---|---|---|
| order and batch | `production_work_order`, `_work_order_separate_pair`, `_work_batch`, `_batch_operation`, `_batch_route_edge`, `_batch_link`, `_line_split_*`, `_bundle`, `_bundle_label` | one live order per serial, pinned to package, BOM and OPC; batches split, merge and move |
| floor | `production_activity`, `_activity_participant`, `_posting`, `_quantity_ledger`, `_wip_balance` | the ledger is append-only, a wrong entry gets a mirror; the balance follows from it and is checked at the commit |
| Quality and store | `production_qc_submission`, `_rework_order`, `_replacement_*`, `_fg_receipt` | results come through services of PHASE_08 and 09, whose ids are plain uuids |
| material | `production_material_receipt`, `_receipt_batch`, `_count_correction`, `_consumption`, `_return_request`, `_measured_material` | mirrors the ISSUE and RETURN entries of `warehouse_stock_ledger`, the only foreign keys to the warehouse; no stock effect |
| line | `production_batch_transfer`, `_shift_*`, `_downtime`, `_reason_code`, `_station`, `_terminal_device`, `_offline_*` | shifts, handover, stops; reasons are named by the factory |
| maintenance | `maintenance_*` | repair orders, spare part needs, instruments and calibrations |

| Migration | Forward | Backward |
|---|---|---|
| `0700_phase07_schema` | the tables; on `platform_user` the kind DISPLAY (DEC-121) | drops them |
| `0701_phase07_db_guards` | functions and triggers `phase07_*`, fixed search path | drops them |
| `0702_phase07_rollback_guard` | the decided reasons of a stop and of a pause | **refused** (`PHASE07_ROLLBACK_REFUSED`) while any of the tables has another row |
| `0703_phase07_matrix_v70` | permission matrix 7.0 (DEC-112 (a)) | **refused** (`PHASE07_MATRIX_ROLLBACK_REFUSED`) while an account of a hall screen exists or anybody ever held its role |

Proven by `test_phase07_schema.py`, `test_phase07_migrations.py`, `test_phase07_guards*.py`, `backend/scripts/db_roundtrip.sh` and
`ops/db/roles_check.sh`.
