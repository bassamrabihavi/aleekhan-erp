# Data table — core entities by owning module (PHASE_00 / 00.1)

Status: DRAFT logical model. Source: `handoff/02_DOMAIN_CONTRACTS/DOMAIN_ENTITY_CATALOG.md` (PROPOSED), `ARCHITECTURE_OVERVIEW_FA.md`, `SOURCE_MAPPING_AND_IMPORT.md`, `STATE_EVENT_AND_API_CONTRACT.md`, `time_capacity_v1/04_DOMAIN_MODEL_API_EVENTS_FA.md`, `UI_PAGE_PHASE_MAP.csv`/`PHASE_INDEX.csv`. Physical DDL is decided per phase in step xx.2; nothing here is a migration.

## Conventions (all entities)
- PK: internal UUID (non-guessable, PHASE_00 proposal; `bigint` surrogate allowed internally only if never exposed). Business codes are never PKs.
- 14-digit Rahkaran codes: `varchar(14)` + `CHECK (code ~ '^[0-9]{14}$')` + explicit namespace column/table (`product_code` and `die_code` are separate namespaces, no shared sequence). Leading zeros preserved; never numeric type. *Format* validation from PHASE_02; *issuing* new codes BLOCKED until DEC-005 (product) / DEC-008 (die).
- `cliche_code`: free alphanumeric `varchar` (e.g. DOR51); NOT a 14-digit code.
- `serial_number`: separate identity; format BLOCKED by DEC-006.
- Quantities and money: `numeric(p,s)` + UOM; never float. UOM conversion only via approved table (DEC-017).
- Time: `timestamptz` in UTC; Jalali only in UI (Asia/Tehran). Jalali strings never the source of truth.
- Every owned table: `created_at/by`, `updated_at/by`, `row_version` (ETag), soft-delete or reversal events instead of hard delete for ledger-like data; writes produce `AuditEvent` + `OutboxEvent` in the same transaction.
- Provenance: imported rows carry `source_file_id` + `raw_record_id` (+ `transform_rule_version`).

Sensitivity classes (proposed, to be confirmed in 00.7 threat model):
`S0` public-internal (no harm) · `S1` internal operational · `S2` confidential business (prices, customer identity, supplier terms, codes/designs) · `S3` restricted personal/financial (salary, PII contact, performance per person) · `SEC` secrets/credentials (never in DB plain, never in logs).

Provenance: `SYS` created in platform · `IMP` imported from Excel/ERP snapshot (read-only external evidence) · `DXF` derived by parser · `EXT` external reference only.

## Platform (Admin/Platform) — PHASE_00 skeleton, PHASE_01 full
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes / invariants |
|---|---|---|---|---|---|
| User | id, username (unique, citext), display_name, is_active, mfa_enrolled, network_policy (internal_only/any) | SYS (created only by owner/admin, DEC-003) | S3 (credentials hashes = SEC) | 01 | no AD/LDAP/SSO; admin ≠ business approval |
| OrgUnit / Position / ReportsTo | id, parent_id, name, position_id, user_id, valid_from/to | SYS | S1 | 01 | DEC-043; tree acyclic (check in engine); effect on approvals settled in 01.1 |
| Role, Permission, Scope, RoleAssignment | role code, action id, scope (department/customer/line/warehouse/site), assigned_by, reason | SYS | S1 | 01 | deny-by-default; self-assignment by owner audited (CLAUDE.md DEC-003 note) |
| ApprovalTask | id, resource_type/id, resource_revision, action, maker_id, checker_id, state | SYS | S1–S3 by resource | 01 | maker ≠ checker for material actions (DEC-032 PROPOSED) |
| AuditEvent | id, occurred_at (UTC), actor_id, request_id, action, resource, scope, reason, before/after (redacted) | SYS | S2 (append-only) | **00** skeleton | immutable; integrity check; retention DEC-032 |
| OutboxEvent | event_id uuid, aggregate_type/id, aggregate_version, occurred_at, actor, correlation_id, causation_id, schema_version, payload, delivery_status | SYS | S1 (no salary/password/PII in payload) | **00** skeleton | unique(event_id); consumers idempotent; DLQ visible |
| IdempotencyRecord | key uuid, actor_id, endpoint, request_hash, response, created_at, expires_at | SYS | S1 | **00** skeleton | unique(actor_id, key) |
| ImportBatch / SourceFile / RawRecord / DataConflict | SourceFile(id, original_name, sha256, size, actor, received_utc, source_type, parse_status, claimed_origin); RawRecord(workbook, sheet, row, cell_ref, raw_value, cell_type, formula_text, cached_value, normalized_value, transform_rule_version, error_code) | IMP | S2 (S3 if sheet holds salary/contact — those are not read, DEC-028) | 01 (framework) / 06, 12 (use) | binary original immutable (object storage + SHA-256); staging separate from official |
| Job | id, type, state, checkpoint, cancel_requested_by, protected (no force kill) | SYS | S1 | 01 / 11 | DEC-024 |
| Document | id, uri, sha256, revision, approved_revision immutable | SYS/IMP | S2 | 01 / 12 | |
| DynamicFieldDefinition | system_key, type, validity | SYS | S1 | 01 / 11 | typed, versioned |
| Notification | id, user_id, channel, payload ref | SYS | S1 | 01 | |

## Identity / Product Registry — PHASE_02
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| Customer | id, name, external_ids (namespaced) | SYS/IMP | S2 (contact = S3) | 02 | customer contact not read from legacy (DEC-028) |
| ProductFamily | code BAG/SHOE/BELT/POCKET | SYS | S1 | 02 | |
| Product, Style, Revision | id, family, size, color, released_version | SYS/IMP | S2 | 02 | |
| ProductCode | code varchar(14) + namespace `product_code` | IMP (Planning NOrder/Codding/Sorce) | S2 | 02 | validate format only; issue BLOCKED DEC-005 |
| Serial | id, serial_number (format BLOCKED DEC-006), customer_po_line_id (unique), product/style/revision snapshot | SYS | S2 | 02 | race-safe transactional sequence, idempotent (ID-02/04); no MAX()+1 |
| SerialSnapshot | serial_id, version, snapshot json, created_at | SYS | S2 | 02 | non-destructive |
| ExternalIdentity | system, namespace, external_id, internal_id | IMP | S2 | 02 | not assumed unique across systems |

## Commercial — PHASE_02 (pricing PHASE_10)
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| Inquiry, QuoteVersion | id, customer, version | SYS | S2 (price) | 02 / 10 | |
| CustomerPO, CustomerPOLine | po_id, external_po_number (not globally unique), line_no, product/style, qty+UOM, promised_date | SYS | S2 | 02 | header→many lines; line↔serial (DEC-006) |
| OrderChange | id, po_line, change, impact | SYS | S2 | 02 / 05 | amendments, never in-place history rewrite |
| CustomerArtworkApproval | artwork revision, approver (Commercial) | SYS | S2 | 03 | approval by Commercial only |

## Engineering — PHASE_03
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| DXFArtifact, PatternRevision | id, sha256, revision, parser_version | DXF/IMP | S2 | 03 | revision selection rule DEC-029 |
| DieCandidate | id, dxf_id, entity handles, raw/normalized text, bbox, confidence, warnings | DXF | S2 | 03 | parser never issues codes (ENG-02) |
| DieRegistry, DieRevision | die_code varchar(14) namespace `die_code`, description (from tracker), revision | IMP (tracker) | S2 | 03 | code via tracker only; DEC-007/008 |
| Cliche, ClicheApproval | cliche_code (alphanumeric), brand, size, revision | IMP | S2 | 03 | conflicting dims → manual (ENG-04, DEC-009) |
| Jig, SkivingPlan, ProductTechnicalPackage | revision refs | SYS | S2 | 03 | release immutable (ENG-03) |

## BOM / OPC / Time — PHASE_04
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| BOMRevision, BOMItem, MaterialRole, ConsumptionRule, WasteRule | rows unbounded; unit, color, print, finish, grade | SYS/IMP | S2 | 04 | DEC-031 |
| OPCRoute, OperationDefinition, OperationDependency | acyclic (OPC-01) | SYS | S2 | 04 | shoe route DEC-010 |
| TimeStudyPlan, RawObservation, StandardTimeRevision | person-min / machine-min / wait separately (TIME-02) | SYS | S2 (per-person = S3) | 04 | approval DEC-011; immutable observations |

## Planning — PHASE_05
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| Program (Season/Month/Week), Demand, Forecast, Commit | dedup forecast→commit (PLAN-01) | SYS | S2 | 05 | |
| CapacityScenario, ScheduleRevision, ResourceAllocation, FastTrackQueue | scenario snapshot, approvals | SYS | S2 | 05 | solver output not a promise; DEC-012/013/014/034 |

## Warehouse / Supply — PHASE_06
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| MaterialMaster, UOMConversion | material code (namespaced), conversions | IMP/SYS | S2 | 06 | DEC-017 |
| SourceInventorySnapshot | as_of, effective_at, freshness, source_reliability, qty | IMP (ListData) | S2 | 06 | read-only evidence; ≠ available (DEC-015/016) |
| Lot, Location, Hold, Reservation, Issue, Receipt, Return, ShortageGAP, StockLedger | ledger: type, qty numeric, UOM, lot, location, hold, owner serial/batch, external_ref, txn id, reason | SYS | S2 | 06 | no negative, no double reservation (WH-02/03) |
| PurchaseRequisition, Supplier, PO, ETAHistory, DieFabricationRequest | | SYS | S2 (supplier terms) | 06 | Supply never posts receipt (WH-04); DEC-033 |

## Production — PHASE_07
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| WorkOrder, WorkBatch, Bundle, StationActivity, QuantityLedger | event_id unique, qty in/out | SYS | S1 (per-operator = S3) | 07 | out ≤ in (WIP-01); offline DEC-018 |
| OperatorShift, Downtime, Scrap, Rework | | SYS | S1/S3 | 07 | no double credit (WIP-03) |

## Quality — PHASE_08
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| IncomingInspection, QualitySpecVersion, Defect, NCR, CAPA, ProductInspection, QCGrade, DeviationPermit | required_grade ≠ actual_grade | SYS | S2 | 08 | grade table DEC-019 |

## FG / Dispatch — PHASE_09
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| FGReceipt, FGCount, Pick, Delivery, DeliveryLine, ProofOfDelivery, ReturnAuthorization | partial deliveries | SYS | S2 | 09 | serial close rule DEC-020 (FG-01) |

## HR / Assets / Cost — PHASE_10 (assets 05/07)
| Entity | Key fields | Provenance | Sensitivity | Phase | Notes |
|---|---|---|---|---|---|
| Employee, SkillCertification, Assignment, Leave | | SYS | S3 | 10 (skills used 05) | |
| PayrollConfidential | field-level access, maker-checker | SYS | S3 | 10 | DEC-022; never in events/logs/AI |
| Machine, Maintenance, Calibration | | SYS | S1 | 05 / 07 | page 51 |
| CostRateRevision, StandardCost, ActualCost, MetricDefinition | versioned | SYS | S2/S3 | 10 | DEC-021 |

## PHASE_00 physical scope (for step 00.2)
Only platform skeleton tables are candidates in PHASE_00: `AuditEvent`, `OutboxEvent`, `IdempotencyRecord` (+ Django built-ins). No business entity and no real data are created in PHASE_00 (PHASE_00.md "NO business writes").

# PHASE_01 / 01.1 — Platform & Identity entities (detail for step 01.2)

Status: DRAFT logical model, refines the "Platform" table above. Sources: `PHASE_01.md` (domain: User, Role,
Scope, Permission, MFA, Audit, Outbox, Job, Task, Document, DynamicField draft, encrypted file refs),
`DOMAIN_ENTITY_CATALOG.md` Platform row, catalog `DATA_MODEL.md` §36/39/40/42/46 (DRAFT), DEC-003/042/043,
`docs/api/openapi-draft.yaml` 0.5.0 schemas. Physical DDL, indexes and migration ids are decided in 01.2; no
migration is created in 01.1.

Conventions added for PHASE_01 (all entities below):
- PK `uuid` (exposed) unless noted; `row_version` integer ≥ 1 (ETag); `created_at/by`, `updated_at/by`; every
  write = state + `AuditEvent` + `OutboxEvent` in one transaction (00.3 unit of work).
- No hard delete of identity, role, assignment, org or document rows: status/validity end instead (history
  needed for "who could do what, when"). Effective-dated rows use `valid_from`/`valid_to` (UTC, half-open
  `[from, to)`) with an exclusion/overlap check per key.
- Provenance column `provenance` ∈ `SYS` (created in the platform) / `SEED_SYNTHETIC` (dev/test/staging seed,
  never in production). PHASE_01 has no `IMP` platform data.
- Retention column: **KEEP** = no deletion while the system lives (history); **DEC-032** = retention decided
  by DEC-032 (APPROVED 2026-11-04: business and access audit never deleted, yearly archive; login events 2
  years; other DEC-032 rows below = KEEP); **TECH** = technical default stated, ops-confirmable,
  not a business rule.

| Entity | Key fields | Constraints / invariants | Prov. | Sens. | Retention |
|---|---|---|---|---|---|
| User | user_id, username (citext, unique), display_name, status (CREATED/ACTIVE/LOCKED/DISABLED), account_kind (PERSON/OPERATOR_TERMINAL/SERVICE), network_policy (INTERNAL_ONLY/ANY_WITH_MFA_OUTSIDE), mfa_enrolled, last_login_at, failed_login_count, locked_until | username regex `^[a-z0-9][a-z0-9._-]{2,63}$`; created only through `createUser` by a holder of `platform.identity.user.create` (DEC-003) or the bootstrap management command for the first owner; no self-registration, no directory sync; OPERATOR ⇒ INTERNAL_ONLY (CHECK); account kinds PERSON / OPERATOR only - personal operator accounts, no shared terminal or service accounts (DEC-052 APPROVED) | SYS | S1 (name) | KEEP (disabled, never deleted) |
| Credential (password hash) | user_id (PK/FK 1:1), hasher id, hash, set_at, must_change, one_time_expires_at | Django password-hasher encoding `<algorithm>$...` (CHECK; hasher choice in 01.3 - Argon2 needs a new pinned dependency); hash never leaves the DB, never in audit/outbox/logs; policy DEC-051 APPROVED (parameters `password_*`) | SYS | SEC | replaced on change; previous hashes kept append-only in `platform_password_history` (DEC-051 rotation; the last 5 are refused - `password_history_reuse_depth`, employer answer Q-0105 2026-11-05) |
| MfaFactor | factor_id, user_id FK, method (TOTP only, DEC-050 APPROVED), secret (encrypted at rest with a key from env/secret store, not the DB), confirmed_at, last_used_step (replay guard), status | at most one ACTIVE factor per method per user (partial unique); secret write-only; reset only by `resetUserMfa` (audited, MFA step-up) | SYS | SEC | removed factor kept as revoked metadata (no secret) |
| RecoveryCode | user_id FK, code_hash, used_at | hashed like passwords; shown once (DEC-050) | SYS | SEC | deleted when regenerated (hash only) |
| Session | session_key (Django, secret, never exposed), session_handle (public random id), user_id FK, state (MFA_PENDING/ACTIVE/EXPIRED/REVOKED/LOGGED_OUT), created_at, last_seen_at, expires_at (absolute), idle_expires_at, mfa_verified_at, network_zone (INTERNAL/EXTERNAL/UNKNOWN), client_ip (from trusted proxy), user_agent_hash | server-side store = table `platform_session`, cookie value stored as SHA-256 only (01.2); id rotated at login and MFA; timeouts DEC-051 APPROVED (parameters `session_*`); revoke-all on disable/password change | SYS | S1 (IP = personal data, S1) | TECH: session rows 90 days after end; security events go to AuditEvent (DEC-032) |
| LoginAttempt / SecurityEvent | id, occurred_at, username_attempted (normalised, may not exist), user_id (nullable), outcome (OK/INVALID_CREDENTIALS/LOCKED/NETWORK_POLICY_DENIED/MFA_FAILED), client_ip, network_zone, request_id | append-only; feeds lockout + page 36/46 counters; never stores the submitted password | SYS | S1 | DEC-032 |
| Permission (action catalogue) | action (PK text, e.g. `platform.identity.user.create`), module, description_fa, sensitivity S0–S3, mfa_step_up, business_approval | defined in code + seeded by migration (reviewed commit); not editable through the API; pattern as OpenAPI `action` | SYS | S0 | KEEP |
| Role | role_id, code (SystemKey, unique), name_fa, kind (TECHNICAL/BUSINESS), status (DRAFT/ACTIVE/RETIRED), matrix_version | CHECK: a TECHNICAL role contains no permission with business_approval=true (DEC-003 "admin ≠ business approval"); activation only if the permission set matches the approved matrix (DEC-049) | SYS | S0 | KEEP |
| RolePermission | role_id FK, action FK | unique(role_id, action); changes only while role DRAFT, or as a new matrix version (01.2 detail) | SYS | S0 | KEEP (history via audit) |
| RoleAssignment | assignment_id, user_id FK, role_id FK, scope_kind (GLOBAL/ORG_UNIT/ORG_UNIT_SUBTREE; SITE/WAREHOUSE/LINE/CUSTOMER reserved), scope_ref_id, valid_from, valid_to, status (PENDING_APPROVAL/ACTIVE/EXPIRED/REVOKED), granted_by, self_assignment (generated: granted_by = user_id), reason, approval_id (nullable) | no overlapping ACTIVE assignment for same (user, role, scope); reason mandatory; self_assignment always audited (DEC-003); need of a second approver: DEC-032; scope_ref_id FK to OrgUnit when scope_kind ORG_UNIT* | SYS | S1 | KEEP |
| OrgUnit | unit_id, code (SystemKey unique), name_fa, unit_type, parent_unit_id (self FK, nullable for roots), valid_from, valid_to, status | acyclic + depth ≤ `org_tree_max_depth` = 6 (DB trigger under an advisory lock, 01.2); unit types COMPANY/DEPARTMENT/SECTION/LINE seeded, admin may add (DEC-048 APPROVED); deactivate only when no active position | SYS | S1 | KEEP (effective-dated) |
| Position | position_id, unit_id FK, code, title_fa, reports_to_position_id (self FK), is_unit_head, status | reports-to graph acyclic; at most one is_unit_head per unit (partial unique, 01.2); reports-to at **position** level (person changes keep the line) | SYS | S1 | KEEP |
| PositionAssignment | position_assignment_id, position_id FK, user_id FK, kind (PRIMARY/ADDITIONAL/ACTING), valid_from, valid_to | one PRIMARY per user at any instant (exclusion constraint) + ACTING with an end date; no ADDITIONAL (DEC-048 APPROVED); **grants no permission by itself** (roles separate) | SYS | S1 | KEEP |
| WorkTask | task_id, subject, related_entity (type/id/revision), assignee (USER/ORG_UNIT/POSITION + id), status (STATE_TRANSITIONS §4.3), due_at, blocked_reason, blocked_by_ref, created_by, completed_by, closed_by | closer ≠ completer (verify step); reassign needs reason + scope check; SLA pause rules not in PHASE_01 (catalog invariant needs approved rule) | SYS | S1–S3 by related entity (field-level) | DEC-032 |
| ApprovalRequest | approval_id, action (permission id), resource (type/id), resource_revision, status (§4.4), requested_by, route (resolved approvers), decided_by, decided_at, decision_note, expires_at, workflow_instance_id | unique OPEN request per (resource, revision, action); decided_by ≠ requested_by (DB CHECK + engine); one-time decision; approval invalid if the resource revision changed; routing = role + unit scope only (DEC-048); actions requiring approval: document revision, BUSINESS_RULE publish, BA-role assignment; expiry 30 days (DEC-032) | SYS | S1–S3 by resource | DEC-032 |
| WorkflowDefinition | definition_id, key, version, status (DRAFT/ACTIVE/RETIRED), steps (json, schema-validated), decision_id | shipped as versioned data in reviewed migrations (not edited at runtime in PHASE_01); unique(key, version); one ACTIVE per key | SYS | S0 | KEEP |
| WorkflowInstance | instance_id, definition_id FK (pinned version), subject (type/id), status (§4.5), started_at, ended_at, current_step, history (separate table rows) | instance keeps the definition version it started with; cancel → compensation steps per definition | SYS | S1 | DEC-032 |
| AuditEvent (PHASE_00 table, extended) | + `session_handle`, `network_zone`, `self_assignment` flag in payload, hash-chain columns `prev_hash`, `event_hash` (proposal) | append-only (00.2 triggers); integrity check job writes `AuditIntegrityRun` (status OK/BROKEN, checked count); redaction per field permission at read time | SYS | S2 | DEC-032 (until then KEEP) |
| AuditIntegrityRun | run_id, started_at, finished_at, status, events_checked, first_broken_event_id | append-only | SYS | S1 | KEEP |
| JobDefinition | job_type (SystemKey PK), name_fa, cancellable, protected | seeded by migration; `protected=true` for migrations/restore/backup (SECURITY_BASELINE §4); full protected list DEC-024 | SYS | S0 | KEEP |
| JobRun | job_id, job_type FK, state (§4.7), queued_at, started_at, finished_at, progress (nullable, only if the job reports it), last_checkpoint_at, cancel_requested_by, cancel_reason, error_code, idempotency/task key (unique) | cancel only for cancellable & not protected; reason ≥ 3 chars; one terminal state; Celery task id unique (DEC-001 Celery) | SYS | S1 | TECH: 180 days, then summary rows only (ops to confirm) |
| Document | document_id, document_type (SystemKey), title_fa, owner_entity (type/id), sensitivity S1–S3, current_approved_revision_id, legacy_location_ref (text evidence, C-29) | approved revision immutable; download needs `platform.document.download` + record scope + scan CLEAN | SYS | S1–S3 (per document) | KEEP |
| DocumentRevision | revision_id, document_id FK, revision_no (unique per document), parent_revision_id, status (§4.6), scan_status (QUARANTINED/SCANNING/CLEAN/REJECTED), scan_finding, sha256 (`^[0-9a-f]{64}$`), size_bytes, media_type (server-detected), original_name (sanitised basename), storage_key (random, never a client path), encryption_key_ref | sha256 computed server-side while streaming; storage_key unique; never executed or rendered inline; PDF/PNG/JPG/DXF/XLSX, ≤ 25 MB = 26 214 400 bytes (Q-0104), ClamAV (DEC-053 APPROVED) | SYS | S1–S3 | KEEP (rejected file bytes: 30 days quarantine then purge, metadata + hash kept — DEC-053 APPROVED) |
| StoredObject (encrypted file ref) | storage_key, bucket/volume, size, sha256, encryption (algorithm, key_ref), created_at | private storage, not web-served; key material outside the DB (env/secret store) | SYS | SEC (key ref) / S1–S3 (content) | follows its revision |
| ParameterDefinition | parameter_key (SystemKey PK, immutable), label_fa, datatype, owner_module, classification (TECHNICAL/BUSINESS_RULE), decision_id | BUSINESS_RULE ⇒ decision_id required; values of a BUSINESS_RULE parameter cannot be published while its decision is not APPROVED (RULE_NOT_APPROVED) | SYS | S0–S2 | KEEP |
| ParameterValueRevision | value_revision_id, parameter_key FK, value (canonical string + datatype; decimals as strings), status (DRAFT/PENDING_APPROVAL/PUBLISHED/SUPERSEDED/REJECTED), effective_from, proposed_by, published_by, approval_id | one PUBLISHED revision effective at any instant per key; history never rewritten; publisher ≠ proposer for BUSINESS_RULE (DEC-032 APPROVED; trigger) | SYS | S0–S2 | KEEP |
| DynamicFieldDefinition | field_key (SystemKey, immutable), entity_scope, label_fa, datatype, security_class S0–S3, help_fa, status (DRAFT only in PHASE_01) | label change never changes the key; no form/layout binding until PHASE_11 (C-33) | SYS | S0–S1 | KEEP |
| Notification (in-app) | notification_id, user_id FK, kind, ref (type/id), created_at, read_at | in-app only in PHASE_01 (no SMS/email channel decided); payload ids only, no sensitive text | SYS | S1 | TECHNICAL DEFAULT: 180 days (REV-0104: not a business rule and not part of DEC-032; ops/employer to confirm before production; table not created in 01.2) |

Sensitive-field handling (field-level redaction, PHASE_01 engine): Credential/MfaFactor/RecoveryCode/session_key
are never serialised; `client_ip` and `user_agent_hash` visible only with `platform.identity.session.read`;
audit `changes` values for S2/S3 fields are redacted for callers without the field permission
(`redacted_fields[]` lists the field names, never the values).

## PHASE_01 physical scope (for step 01.2)
Candidates: all rows of the table above except `Notification` (optional, may move to 01.4/01.5 if the inbox
needs it). No business entity of later phases; no real people or org data in seeds (synthetic only, labelled).

### 01.2 result (migrations 0007-0010, docs/db/ERD.md section 6)
- Created: 33 tables (every row above except `Notification`, plus the additional tables below) and 5 columns on
  `platform_audit_event`
  (`session_id`, `network_zone`, `chain_seq`, `prev_hash`, `event_hash`; filled by the 01.3 engine).
  `Notification` is not created (no inbox endpoint before 01.4/01.5).
- Additional tables from the decisions: `platform_password_history` (DEC-051), `platform_break_glass_usage`
  (DEC-054), `platform_org_unit_type` (DEC-048), `platform_org_unit_history` / `platform_position_history`
  (DEC-048 item 7, effective-dated, written by trigger), `platform_upload_type` (DEC-053 allow-list).
- Not created on purpose: a network/CIDR table (DEC-052: the list lives only in server config, never in Git or
  the DB), any AD/LDAP/SSO column (DEC-003), a delegation/out-of-office table (STATE_TRANSITIONS 4.11).
- Numbers of DEC-032/048..054 are versioned parameter values with decision provenance
  (`platform_parameter_value`, classification `OWNER_POLICY`), not constants.
- Open questions raised by 01.2: STATE_TRANSITIONS.md section 4.12. Answered by the employer on 2026-11-05
  and seeded as DEC-051 parameters: Q-0101 (4th login ends the oldest session), Q-0102 (operator absolute
  session 12 h), Q-0105 (last 5 passwords refused), Q-0103 (OWNER_POLICY values: owner_admin alone, reason,
  MFA, audit), Q-0104 (25 MB = 26 214 400 bytes), Q-0106 (position `primary_capacity`, default 1, heads 1).
  Rework (REV-0105/0107): role lifecycle enforced in the DB; org changes never back-dated (60 s tolerance).

# PHASE_02 / 02.1 additions — Order & Product Identity (logical model for 02.2)

Status: DRAFT logical model (2026-11-11). Nothing here is a migration. Physical DDL is decided in 02.2.
Sources: `PHASE_02.md` (Customer, Product/Style, CodeRuleRevision, PO Header/Line, Serial, Historical Snapshot,
External Ref), `DOMAIN_ENTITY_CATALOG.md` (Identity, Commercial), `ARCHITECTURE_OVERVIEW_FA.md`,
`SOURCE_MAPPING_AND_IMPORT.md`, catalog `29_36…/DATA_MODEL.md` and `05_06…/DATA_MODEL.md` (DRAFT), and the conflicts
C-47…C-76. The rows of the PHASE_00 table above ("Identity / Product Registry — PHASE_02", "Commercial — PHASE_02")
are superseded by this section.

## 1. Conventions specific to PHASE_02 (in addition to the conventions at the top of this file)
- **Module ownership.** `identity_*` tables belong to the Identity module; `commercial_*` tables to the Commercial
  module. Neither module writes the other's tables. Cross-module effects travel as outbox events
  (ARCHITECTURE_OVERVIEW "never mutate other modules' authoritative data via direct table writes").
- **14-digit codes.** `varchar(14)` + `CHECK (code ~ '^[0-9]{14}$')` (the existing `Code14Field`,
  `platform_core/code14.py`), always with a `code_namespace` column, `CHECK (code_namespace IN ('product_code','die_code'))`.
  Never `numeric`, `bigint` or `char(14)` with padding. No Persian/Arabic-Indic digit normalisation inside the DB
  (normalisation is an import transform with the raw value kept). The **segments** of a product code are not
  modelled as columns: their number, order and width are DEC-005.
- **Serial number.** Its own namespace; `varchar`. Width, pattern and allocation are BLOCKED (DEC-006). 02.2 creates
  the column as `varchar(32)` with `CHECK (serial_number <> '' AND serial_number = btrim(serial_number))` and **no
  pattern**. The pattern CHECK is added by the migration that implements the approved DEC-006 rule.
- **Business dates** (`order_date`, `requested_due_date`): `date`. Event times: `timestamptz` UTC. Jalali only in the UI.
- **Quantities**: `integer > 0` with `uom` ∈ {PIECE, PAIR} in PHASE_02 (C-67). No float, no conversion.
- **Every owned table**: `id uuid` PK, `created_at/created_by`, `updated_at/updated_by`, `row_version bigint >= 1`
  (ETag), audit + outbox in the same transaction (UnitOfWork, 00.3). Ledger-like and versioned tables are
  append-only (DB trigger, like `platform_audit_event`).
- **Sensitivity**: customer identity, product codes, styles and order quantities are S2. Prices are absent from
  PHASE_02 (PHASE_10). Customer contact persons are not stored (DEC-028; C-54).

### 1.1 Source provenance block (columns on every table that can hold imported or legacy-derived data)
| Column | Type / constraint | Meaning |
|---|---|---|
| `provenance_kind` | `varchar(8)`, CHECK in (`SYS`, `IMP`, `LEG`, `EXT`) | SYS = created in the platform; IMP = applied from an import batch; LEG = read-only legacy evidence (historical); EXT = reference only |
| `import_batch_id` | uuid FK → `platform_import_batch(id)` ON DELETE PROTECT, nullable | the batch the value came from |
| `staging_row_id` | bigint FK → `platform_import_staging_row(id)` ON DELETE PROTECT, nullable | the raw row (workbook, sheet, row, payload hash) |
| `source_sheet` | `varchar(100)`, default '' | sheet name as in the source (e.g. `NOrder`) |
| `source_cell_ref` | `varchar(32)`, default '' | A1 reference of the cell that produced the value |
| `source_raw_value` | `text`, nullable | raw cell text exactly as read (never trimmed or normalised) |
| `source_formula` | `text`, nullable | formula text if the cell had one (formula ≠ evaluated truth, SOURCE_MAPPING §4) |
| `transform_rule_version` | `varchar(64)`, default '' | version id of the transform that normalised the raw value |
| CHECK | `provenance_kind IN ('IMP','LEG') ⇒ import_batch_id IS NOT NULL AND staging_row_id IS NOT NULL` | an imported value always points to its raw row |
| CHECK | `provenance_kind = 'SYS' ⇒ import_batch_id IS NULL` | no fake provenance |

The workbook hash is reached through `import_batch.file_sha256`. It is not copied, so one hash is the single truth.

## 2. Identity module
| Entity (table) | Key fields | Keys and constraints | Provenance | Sensitivity | Blocked parts |
|---|---|---|---|---|---|
| Customer (`identity_customer`) | id, `customer_no` (internal, system-generated text), `display_name_fa`, `legal_name_fa` (nullable), `status` (ACTIVE / INACTIVE), `default_required_quality_ref` (text, C-68) | UNIQUE(`customer_no`); UNIQUE(lower(normalised `display_name_fa`)) **as a warning index only** (non-unique index + engine duplicate check; never an auto-merge); CHECK status; no contact columns | block 1.1 | S2 | none |
| CustomerBrand (`identity_customer_brand`) | id, customer_id FK, `brand_name_fa`, `status` | UNIQUE(customer_id, normalised `brand_name_fa`); FK ON DELETE PROTECT | block 1.1 | S2 | whether brands exist as a separate level: DEC-058 q.1 (the table is harmless if unused) |
| ProductClass (`identity_product_class`) | id, `parent_id` (self FK, nullable), `level_key` (SystemKey of the classification level), `label_fa`, `segment_value` (`varchar(8)`, **nullable**), `rule_revision_id` FK (nullable), `status` (DRAFT / ACTIVE / RETIRED) | acyclic (engine + trigger); UNIQUE(parent_id, label_fa); UNIQUE(rule_revision_id, level_key, segment_value) WHERE segment_value IS NOT NULL; CHECK `segment_value ~ '^[0-9]+$'` | block 1.1 (IMP from `Sorce` after DEC-005) | S1 | the levels (type/category/…), their order and `segment_value` widths: DEC-005 E-1…E-3. Nothing is seeded (C-58). |
| Product (`identity_product`) | id, `product_class_id` FK, `product_no` (`varchar(8)`, digits, nullable), `name_fa`, `uom` (PIECE / PAIR), `status` (DRAFT / ACTIVE / RETIRED) | CHECK `product_no ~ '^[0-9]+$'`; uniqueness scope of `product_no`: DEC-005 E-4 (02.2 adds only a non-unique index); FK PROTECT | block 1.1 | S2 | product number width and scope: DEC-005 |
| Style (`identity_style`) | id, product_id FK, `style_no` (`varchar(8)`, digits, nullable), `name_fa`, `current_revision_id` FK (nullable), `status` | UNIQUE(product_id, style_no) WHERE style_no IS NOT NULL (C-57); CHECK digits | block 1.1 | S2 | style number width: DEC-005 |
| StyleRevision (`identity_style_revision`) | id, style_id FK, `revision_no` (int ≥ 1), `attributes` (jsonb: colour, main material **as text references**, hardware colour, notes), `status` (DRAFT / ACTIVE / SUPERSEDED), `technical_package_revision_id` (uuid, nullable, PHASE_03/04, C-59) | UNIQUE(style_id, revision_no); one ACTIVE per style (partial unique index); ACTIVE and SUPERSEDED rows immutable (trigger) | block 1.1 | S2 | material/colour master lists are PHASE_04/06; text only here |
| CodeRuleRevision (`identity_code_rule_revision`) | id, `code_namespace` (= product_code), `revision_no`, `scope` (jsonb: which classes the rule covers), `rule_spec` (jsonb, schema-validated, **content defined only after DEC-005**), `source_workbook_sha256`, `evidence_ref` (document id of the extraction report, PHASE_01 documents), `golden_case_count`, `status` (DRAFT / IN_REVIEW / APPROVED / ACTIVE / RETIRED / REJECTED), `decision_id` (`^DEC-[0-9]{3}$`), `approved_by`, `approved_at` | UNIQUE(code_namespace, revision_no); CHECK `source_workbook_sha256 ~ '^[0-9a-f]{64}$'`; ACTIVE ⇒ approved_by ≠ created_by (maker-checker, DEC-032 pattern) and `golden_case_count >= 20` (Gate text) and `decision_id` APPROVED; ACTIVE/RETIRED immutable | SYS (rule) + evidence hash | S2 | **entire activation BLOCKED by DEC-005**; the `rule_spec` JSON schema is written after the extraction |
| CodeRuleGoldenCase (`identity_code_rule_golden_case`) | id, rule_revision_id FK, `inputs` (jsonb), `expected_code` (Code14), `source_sheet`, `source_cell_ref`, `source_workbook_sha256`, `verified_by`, `verified_at` | UNIQUE(rule_revision_id, source_sheet, source_cell_ref); expected_code CHECK regex | LEG (server DB only) | S2 | real cases live **only** in the server DB and in the private directory, never in Git (DEC-028, DEC-046; R-38). Repository tests use synthetic cases. |
| ProductCode (`identity_product_code`) — registry | id, `code` (Code14), `code_namespace` (product_code), `style_id` FK (nullable until matched), `rule_revision_id` FK (nullable: imported legacy codes have none), `status` (RESERVED / ACTIVE / RETIRED / DISPUTED), `erp_status` (ERP_PENDING / ERP_MATCHED / ERP_MISSING), `erp_seen_batch_id` FK import batch (nullable), `issued_by`, `issued_at` | **UNIQUE(code_namespace, code)**; CHECK regex; ACTIVE ⇒ `erp_status = ERP_MATCHED` (C-75); `style_id` unique WHERE status IN (RESERVED, ACTIVE) only if DEC-005 confirms one code per style (open: E-6) | block 1.1 (IMP from the Rahkaran item list or LEG from Planning; SYS only through an APPROVED rule) | S2 | issuing (SYS rows) BLOCKED by DEC-005; ERP matching uses the Rahkaran import of PHASE_06 (`erp_status` stays ERP_PENDING until then) |
| SerialNamespace (`identity_serial_namespace`) | id, `namespace_key` (SystemKey), `pattern` (text regex, nullable), `next_value` (bigint), `reserved_below` (bigint, legacy collision guard), `decision_id`, `status` (DRAFT / ACTIVE) | UNIQUE(namespace_key); ACTIVE ⇒ pattern NOT NULL and decision APPROVED; `next_value` only moved by the allocation function under `SELECT … FOR UPDATE` (or a DB sequence per namespace, chosen in 02.2) | SYS | S1 | **BLOCKED by DEC-006** (no ACTIVE row can exist) |
| Serial (`identity_serial`) | id, `serial_namespace_id` FK, `serial_number` (varchar 32), `order_line_id` FK → `commercial_customer_order_line`, `customer_id`, `style_id`, `style_revision_id`, `product_code_id` (nullable), `status` (STATE_TRANSITIONS §5.4), `allocation_idempotency_key` (uuid), `allocated_by`, `allocated_at` | **UNIQUE(serial_namespace_id, serial_number)**; **UNIQUE(order_line_id)** (ID-03, C-47); UNIQUE(allocation_idempotency_key) (ID-04); number never re-used, even after CANCELLED (no delete; trigger); FK PROTECT | SYS (LEG serials live in HistoricalOrderRecord, not here) | S2 | allocation BLOCKED by DEC-006 |
| SerialSnapshot (`identity_serial_snapshot`) | id, serial_id FK, `version` (int ≥ 1), `snapshot` (jsonb: customer, brand, PO no, line no, product code, style + revision attributes, quantity + uom, dates, required quality reference), `reason` (ALLOCATED / CHANGE_APPLIED / TECH_PACKAGE_LINKED), `change_request_id` (nullable), `created_at`, `created_by` | UNIQUE(serial_id, version); append-only (trigger); version 1 written in the allocation transaction (ID-02, C-64) | SYS | S2 | none (needs a serial, so in practice after DEC-006) |
| ExternalRef (`identity_external_ref`) | id, `target_type` (customer / product / style / customer_order / order_line / serial), `target_id`, `system` (RAHKARAN / CUSTOMER / LEGACY_PLANNING / OTHER), `namespace` (SystemKey, e.g. `rahkaran_project_code`, `customer_style_code`, `customer_serial`, `contract_no`), `value` (`varchar(64)`, raw text kept exactly), `valid_from`, `valid_to` | UNIQUE(system, namespace, value, target_type, target_id); index (system, namespace, value); **no** global uniqueness of `value` (C-56); values never parsed into numbers | block 1.1 | S2 | the namespace list: DEC-058 q.4 (rows can be created with SystemKeys; new namespaces by data steward) |
| HistoricalOrderRecord (`identity_historical_order_record`) | id, `import_batch_id`, `staging_row_id`, `legacy_order_ref` (text), `legacy_serial_ref` (text), `legacy_product_code_raw` (text, **not** Code14-checked), `normalised_product_code` (Code14, nullable), `payload` (jsonb: the mapped legacy columns, raw), `match_status` (UNMATCHED / SUGGESTED / CONFIRMED / REJECTED), `matched_serial_id` (nullable), `matched_by` | UNIQUE(staging_row_id); never updated except `match_*` columns (trigger); never an official order | LEG | S2 | bulk import BLOCKED by DEC-025/035 (PHASE_12); PHASE_02 uses it for the golden extraction only |

## 3. Commercial module
| Entity (table) | Key fields | Keys and constraints | Provenance | Sensitivity | Blocked parts |
|---|---|---|---|---|---|
| CustomerOrder (`commercial_customer_order`) — PO header | id, `order_no` (internal, system-generated text), `customer_id` FK, `brand_id` FK (nullable), `external_po_number` (`varchar(64)`, raw), `order_type` (SystemKey, list DEC-058 q.6), `program_ref` (text, nullable; PHASE_05 owns programs), `order_date` (date), `requested_due_date` (date, nullable), `status` (STATE_TRANSITIONS §5.1), `hold_reason` (nullable), `current_version` (int), `cancel_reason` (nullable) | UNIQUE(order_no); index (customer_id, external_po_number) **non-unique** (C-55); CHECK status; CHECK `requested_due_date >= order_date`; CHECK `status IN (ON_HOLD, PAUSED) ⇔ hold_reason IS NOT NULL`; FK PROTECT | block 1.1 | S2 | confirmation authority DEC-057; cancellation after CONFIRMED DEC-059 |
| CustomerOrderLine (`commercial_customer_order_line`) | id, order_id FK, `line_no` (int ≥ 1), `style_id` FK, `style_revision_id` FK, `product_code_id` FK (nullable until known), `quantity` (int > 0), `uom`, `requested_due_date` (nullable), `status` (STATE_TRANSITIONS §5.2), `serial_id` (nullable, mirrors `identity_serial.order_line_id`), `cancel_reason` | UNIQUE(order_id, line_no); line_no never re-used inside an order; one Product/Style per line (single `style_id`, README_FA); CHECK quantity > 0; CHECK uom; CONFIRMED lines immutable except via change request (trigger checks `current_version`) | block 1.1 | S2 | whether a line may be CONFIRMED without a serial: DEC-006 q.2 |
| CustomerOrderVersion (`commercial_customer_order_version`) | id, order_id FK, `version` (int ≥ 1), `image` (jsonb: header + all lines), `reason` (CONFIRMED / CHANGE_APPLIED / CANCELLED), `change_request_id` (nullable), `created_at`, `created_by` | UNIQUE(order_id, version); append-only (trigger); `commercial_customer_order.current_version` = max(version) (engine + check in the same transaction) | SYS | S2 | none |
| OrderChangeRequest (`commercial_order_change_request`) | id, `request_no`, order_id FK, `base_order_version` (int), `kind` (QTY_CHANGE / DUE_DATE_CHANGE / ADD_LINE / CANCEL_LINE / CANCEL_ORDER / HOLD / RESUME), `items` (jsonb, schema per kind: line id, old value, new value), `reason` (≥ 3 chars), `status` (STATE_TRANSITIONS §5.5), `impact` (jsonb, PHASE_02 part only: affected lines/serials/snapshots), `approval_id` FK → `platform_approval_request` (nullable), `requested_by`, `decided_by`, `applied_version` (nullable) | UNIQUE(request_no); CHECK status; at most one SUBMITTED/APPROVED request per order at a time (partial unique index) so two changes never race on one version; APPLIED ⇒ `applied_version = base_order_version + 1`; decided_by ≠ requested_by (DEC-032 pattern) | SYS | S2 | allowed kinds per state and the approver: **DEC-059 / DEC-057** |

## 4. Platform tables reused (no new platform table in PHASE_02)
`platform_import_batch` / `platform_import_staging_row` (provenance), `platform_approval_request` (maker-checker of
CodeRuleRevision and change requests), `platform_audit_event`, `platform_outbox_event`, `platform_idempotency_record`
(ID-04), `platform_document` (extraction reports as evidence), `platform_conflict_item` (import conflicts, e.g. a
Rahkaran code that differs from the Planning code).

## 5. Invariants that 02.2/02.3 must prove with tests
| ID | Invariant | Evidence planned |
|---|---|---|
| INV-02-01 | A 14-digit code is stored and returned as the same 14-character string (leading zeros kept); integers and Persian digits are refused | ID-01; DB CHECK + API schema `Code14` + property test |
| INV-02-02 | No two serials share (namespace, number); a line has at most one serial | ID-02, ID-03; UNIQUE constraints + 100 concurrent allocations (Gate) |
| INV-02-03 | The same Idempotency-Key + body gives one serial and the same response | ID-04; `platform_idempotency_record` + UNIQUE(`allocation_idempotency_key`) |
| INV-02-04 | Exactly one SerialSnapshot v1 per committed line, written in the allocation transaction | ID-02; rollback test (failure after snapshot ⇒ no serial, no snapshot, no outbox) |
| INV-02-05 | A serial number is never re-used, and a serial row is never deleted | trigger test |
| INV-02-06 | CONFIRMED order data changes only through an APPLIED change request, which writes a new CustomerOrderVersion | trigger + engine test |
| INV-02-07 | A code is issued only under an ACTIVE CodeRuleRevision; otherwise 409 RULE_NOT_APPROVED (DEC-005) | engine test (runs today: blocked path) |
| INV-02-08 | Similarity never merges two styles/customers | API contract: no merge operation |
| INV-02-09 | Imported values keep raw + normalised + provenance; IMP/LEG rows always point to a staging row | DB CHECK (block 1.1) |

### 02.2 result (migrations 0019-0022, docs/db/ERD.md section 7)
- Built to the decisions APPROVED on 2026-11-12 (DEC-005/006/057/058/059); where they differ from the 02.1 draft
  above, the decision wins:
  - Classification: one table `identity_product_class` with two levels (`product_type`, `category`), 2-digit
    segments; `identity_product.product_no` and `identity_style.style_no` 4 digits (DEC-005). Units are a seeded
    table `identity_unit_of_measure` (PIECE/PAIR, DEC-058) referenced by the product type and checked on every line.
  - Serial: `identity_serial_counter` (single row `factory_serial`, start 63001, legacy < 63000) replaces the
    planned `SerialNamespace`; pattern `^[1-9][0-9]*$` (DEC-006). Legacy serials are text on
    `identity_historical_order_record` (`legacy_serial_text`, plain value, duplicate flag) - never in `identity_serial`.
  - REV-0201: no mirror column; the line holds `serial_id` (UNIQUE FK); Identity owns serial + snapshot (ERD 7.1).
  - Order states without `PAUSED` (DEC-059: single ON_HOLD with `status_before_hold`); line states without
    `SERIAL_ALLOCATED` (DEC-006 L-A: a confirmed line always has its serial). The 0.7.0-draft contract enums still
    list both; the 02.4 contract update removes them.
  - The customer representative name is on the order only (`customer_representative_name`, PII, DEC-058); no
    contact column exists anywhere.
- Not created: `Inquiry/QuoteVersion` (PHASE_10), `CustomerArtworkApproval` (PHASE_03).
- REV-0203 (untagged rules of the 02.1 draft): "one SUBMITTED/APPROVED change request per order" and "change request
  expires after 30 days" were decided by the employer on 2026-11-17 (DEC-059 amendment) and are enforced since the
  02.8 Gate follow-up (REV-0290, migration 0029: `expires_at`, `uq_commercial_cr_one_open_per_order`, job
  `change_request_expiry_sweep`); "uom of the family" is now DEC-058 (enforced by trigger).

### 02.3 result (domain engine, migrations 0023-0024)
- **Technical numbers — PROPOSED, waiting for the employer's confirmation** (gapless not required; unique and
  race-safe):

  | Record | Format | Example (synthetic) | Source |
  |---|---|---|---|
  | Customer `customer_no` | `CU-` + at least 6 digits | `CU-000042` | sequence `identity_customer_no_seq` |
  | Order `order_no` | `SO-` + at least 6 digits | `SO-000137` | sequence `commercial_order_no_seq` |
  | Change request `request_no` | `CR-` + at least 6 digits | `CR-000009` | sequence `commercial_change_request_no_seq` |

  One PostgreSQL sequence per kind (migration 0023): concurrent writers never get the same number; the UNIQUE
  constraints of the tables stay the final guard. A rolled-back write consumes a number (gaps allowed). The width
  grows past 6 digits instead of wrapping. These numbers are **not** the factory serial (DEC-006), which never
  uses a sequence. Alternatives the employer may prefer: a Jalali-year prefix (`SO-1405-000137`, resets yearly)
  or a per-customer order counter; neither is implemented.
- Code rule (DEC-005): `CodeRuleRevision.rule_spec` = `product_identity.coderule.RULE_SPEC_V1` (prefix `02`,
  segments 2/2/4/4, product number max + 1 per type or buckle + width, style count + 1 per product and category);
  `scope` = `{"product_types": [...]}`; submit requires >= 20 golden cases per type of the scope, every one
  reproduced; approval marks the cases verified by the approver.
- Change requests: `items` schema per kind (`commercial.changes.normalise_items`): QTY_CHANGE
  `{line_id, quantity}`, DUE_DATE_CHANGE `{line_id | null (header), requested_due_date}`, ADD_LINE
  `{style_id, style_revision_id, product_code_id | null, quantity, requested_due_date | null}`, CANCEL_LINE
  `{line_id}`, CANCEL_ORDER / HOLD / RESUME `[]`. `impact` = lines and serials touched (other modules
  `NOT_AVAILABLE_IN_PHASE_02`).
- Version images (`commercial_customer_order_version.image`) and serial snapshots carry identifiers, quantities,
  dates, codes and serial numbers, but **never** the representative name (only `has_customer_representative`).
- **Style 0000 (DEC-005 amendment 2026-11-13): legacy only.** The 14 real codes with style segment `0000` (all
  product type 02, golden run on the Planning baseline) are history: imported (IMP / LEG) styles and codes may carry
  `0000` and be registered / matched; the system never builds, issues or numbers it (new styles start at `0001`;
  `STYLE_0000_LEGACY_ONLY`). Engine: `coderule.validate_legacy_code` / `parse_code(..., legacy=True)`; DB:
  `ck_identity_style_no_fmt` (0000 only for IMP/LEG), `ck_identity_product_code_sys_no_style_0000`. Golden cases with
  style 0000 count in their family and pass only if the build path refuses them and the legacy parse is exact.
- DB: `ck_commercial_cr_planner_not_decider` (DEC-059 amendment 2026-11-12) and the ON_HOLD -> CANCELLED edge of
  `commercial_order_guard()` (stored state CONFIRMED only).

### 02.4 result (Backend/API, migration 0025) - employer amendments of 2026-11-14
- **Technical numbers - DECIDED (DEC-058 amendment 2026-11-14)**, replacing the PROPOSED 02.3 format:

  | Record | Format | Example (synthetic) |
  |---|---|---|
  | Customer `customer_no` | `CU-<Jalali year>-` + at least 6 digits | `CU-1405-000042` |
  | Order `order_no` | `SO-<Jalali year>-` + at least 6 digits | `SO-1405-000137` |
  | Change request `request_no` | `CR-<Jalali year>-` + at least 6 digits | `CR-1405-000009` |

  The year is the Jalali year of the creating transaction's database clock in Asia/Tehran
  (`product_identity/jalali.py`, verified against Nowruz dates: 1404/12/29 = 2026-03-20, 1405/01/01 = 2026-03-21).
  Numbering restarts at 1 every Jalali year. Counter: `platform_number_counter` (PK kind + jalali_year), one
  atomic `INSERT ... ON CONFLICT DO UPDATE SET last_value = last_value + 1` per number under the row lock (two
  writers never get the same number; the tables' UNIQUE constraints stay the final guard). Gaps are allowed. A guard
  trigger lets a row start at 1 and move forward by exactly 1 only; no reset, delete or truncate (runtime role
  checked by `roles_check.sh`). The 0023 sequences are dropped (reverse re-creates them after the largest plain
  number already used).
- **Style collision (DEC-005 amendment, REV-0232):** `count + 1` taken -> the first free number after it
  (`coderule.first_free_style_no`), the audit row carries `scope.style_no_collision` and a reason; never refused,
  never a duplicate (product row lock + UNIQUE). Gaps below are never back-filled.
- **Planning reject (DEC-059 amendment):** `commercial_order_change_request.planning_rejected_by` /
  `planning_rejected_at` (pair CHECK; due-date only; closes REJECTED; never the requester nor the deciding
  manager; excludes a planning approval).
- **External references:** written by `product_identity/external.py` (create / end; raw value kept exactly, never
  parsed; duplicate per system + type + value + target refused `EXTERNAL_REF_EXISTS`).

### Employer decisions 2026-11-14 (DEC-005 / DEC-006 follow-ups; REV-0241)
- **Belt width, new products:** the user types the 2-digit width (e.g. `35` = 3.5 cm) with the buckle-type code
  in the product form; both are stored on `identity_product` (`buckle_type_code`, `belt_width_code`) and
  `product_no` = buckle + width (`coderule.belt_product_no`; CHECK `ck_identity_product_belt_no`, trigger
  `ck_identity_product_belt_scheme`). No new column was needed.
- **Import rule for 02.6 (legacy belt rows):** the **14-digit code is authoritative**. A legacy belt product's
  segments are read from the code: buckle = `product_no[0:2]`, width = `product_no[2:4]`. When the order row's
  buckle-type column differs from the code (15 rows in the Planning baseline), the row is imported without review
  and that column is kept only as a note (payload text), never used to build or correct a segment. Golden
  evidence for belts uses only rows whose order buckle agrees with the code.
- **Serials:** `allocateSerial` is removed from the API; a serial is created only by order confirmation (and an
  applied ADD_LINE) in the same transaction (DEC-006 L-A).

### 02.6 result (Integration, migration 0026) - Planning catalogue import
- Source `planning_catalogue_xlsm` (seed 0026, READ_ONLY, policy DEC-005; TECHNICAL DEFAULT staleness 30 days).
  The legacy order / serial migration of the same workbook stays on `legacy_planning_xlsm` (DEC-025, blocked).
- Server command `import_planning_catalogue` (Identity use case `product_identity/planning_import.py`, through
  `integration.imports`: receive -> stage -> validate -> apply in one transaction):
  - `identity_product_class` product types from `Sorce!E` -> `Sorce!O` (2-digit text only), status ACTIVE
    (**DECIDED** by the employer 2026-11-15, DEC-005 follow-up: imported from the approved baseline = ACTIVE; any
    later change only through a new import + the conflict queue),
    provenance IMP (batch + staging row + `Sorce!E<row>` + raw value + `planning_catalogue.v1`); unit from the
    DEC-058 word list (normalised name match only), belt -> `BELT_BUCKLE_WIDTH`, others `SEQUENTIAL_PER_TYPE`.
  - categories per type from `Sorce!BE..BI` -> `Sorce!O` of the same row; column -> type by the operator's
    `--category-columns` map or by the header cell equal to a type name.
  - `identity_product_code` legacy registry: distinct valid 14-digit text codes of `NOrder!FZ` (+ an optional
    `Codding` column) as provenance LEG, `RESERVED / ERP_PENDING`, no rule revision; linked to a style only when
    that exact style exists and has no other live code; never more than one (product, style) pair per code.
  - Conflict kinds (`platform_conflict_item`, source `planning_catalogue_xlsm`): `catalogue_code_invalid`,
    `catalogue_code_duplicate`, `catalogue_name_duplicate`, `catalogue_unit_not_decided`,
    `catalogue_category_column_unmapped`, `catalogue_value_changed` (never overwritten),
    `legacy_code_disputed` (02.7, REV-0261: ONE item per sheet + distinct value - not text / not 14 digits / not
    prefix 02 - with `row_count` and up to 100 `cell_refs`, identical order rows included; the decision applies to
    every row of the value; raw kept in the staging rows; DECISION_LOG 2026-11-15),
    `legacy_code_multiple_product_style`, `legacy_code_style_has_other_code`. Details: sheet, cell, staging row
    id, reason, shape mask, codes - never a name.
- Not imported (unchanged): orders, `identity_historical_order_record`, serials, customers, brands, people,
  products and styles (PHASE_12 / DEC-025 / DEC-035; DEC-028 / DEC-060).
- File size: the Planning commands accept up to 128 MiB (`MAX_PLANNING_WORKBOOK_BYTES`, TECHNICAL DEFAULT; the
  baseline is about 70 MB); the generic 50 MiB upload limit is unchanged. Hash streamed first, bytes loaded once.
- `Sorce` reading rules (02.6 fix2): **two header rows** (row 1 Persian - its `BE..BI` cells name the types and
  drive the column -> type detection; row 2 English labels), so data starts at row 3 (`--sorce-header-rows`,
  default 2; never staged, never a conflict). **Product types are only the first contiguous non-empty block of
  column `E`** after the header rows; below its first empty cell column `E` holds an unrelated list, which is
  neither a type candidate nor staged (count `sorce_e_cells_below_type_block_not_staged`). The code column `O`
  and the category columns `BE..BI` continue down their own columns.
- Baseline layout confirmed by the orchestrator (02.6 fix1): the 14-digit code of `Codding` is column `Q`
  (`--codding-code-col Q`); the row-1 headers of `Sorce!BE..BI` are the type names (header detection).
- `legacy_serial_guard`: read-only counts of `NOrder!B` (plain integers >= `legacy_max_exclusive`, shapes by
  mask) for DEC-006 P-A; `load_code_rule_golden`: golden JSON outside the repo -> DRAFT revision (02.3 engine).
- Conflict queue access (02.6 fix3, matrix v2.2, DEC-057 amendment 2026-11-15): `product_data_steward` and
  `owner_admin` read and resolve; `management_viewer` sees freshness and open-conflict counts only.

# PHASE_03 / 03.1 additions — Engineering tools & DXF (logical model for 03.2, DRAFT)

Status: DRAFT logical model (2026-12-03). Nothing here is a migration. Physical DDL is decided in 03.2.
Sources: `PHASE_03.md` (entity list), `DOMAIN_ENTITY_CATALOG.md` (Engineering, Supply, Warehouse rows),
`DIE_AND_ENGINEERING_PROCESS.md`, `die_legacy_audit_v1/TARGET_CONTRACT_FA.md`, catalogue `09_10…/DATA_MODEL.md` and
`13_20…/DATA_MODEL.md` (DRAFT), conflicts C-77 … C-103 (`docs/discovery/PHASE_03_DISCOVERY.md` §3). The rows of the
PHASE_00 table "Engineering — PHASE_03" above are superseded by this section.

## 1. Conventions specific to PHASE_03 (in addition to the PHASE_00 and PHASE_02 conventions)
- **Module ownership.** `engineering_*` = Engineering; the follow-up / promise tables of the fabrication request =
  Supply (`supply_*`); `toolroom_*` = Warehouse (tools only, C-89); `commercial_cliche_artwork_approval` = Commercial
  (C-88). A module never writes another module's tables; cross-module effects go through the outbox (the projection
  `engineering_tool_location_projection` is rebuilt from toolroom events).
- **Codes.** `die_code`: `Code14Field` (`varchar(14)` + `^[0-9]{14}$`) with `code_namespace = 'die_code'`, separate
  from `product_code` (no shared sequence, no shared UNIQUE). `cliche_code`: `varchar(32)` alphanumeric text, never
  Code14 (C-87). Issuing a die code is BLOCKED (DEC-007/DEC-008).
- **Geometry and dimensions.** `numeric(12,3)` in mm (dies/jigs/skiving) or cm (cliche, as in the source; C-103),
  never float; bounding boxes `numeric(18,6)` in the file's own unit + the raw `$INSUNITS` code; no unit conversion in
  the parser.
- **Revisions.** Every tool revision table: `revision_no int >= 1`, `parent_revision_id` (self FK), `change_reason`,
  `status` (DRAFT / SUBMITTED / APPROVED / REJECTED / SUPERSEDED), `submitted_by`, `approved_by`, `approved_at`;
  APPROVED / SUPERSEDED / REJECTED rows immutable (trigger, like the PHASE_02 style revisions); at most one APPROVED
  per parent (partial UNIQUE); `approved_by <> created_by` (CHECK, DEC-032 pattern).
- **Provenance.** Imported tables (tracker entries, cliches) carry the PHASE_02 provenance block (§1.1 of the PHASE_02
  additions) with `provenance_kind` in {SYS, IMP, LEG}; DXF-derived rows carry `extraction_run_id` + `rule_version` +
  `parser_version` + entity handles (provenance `DXF`).
- **Files.** Every file (DXF, artwork image, photo) is a PHASE_01 document revision (quarantine, CLEAN only, SHA-256,
  object storage). PHASE_03 tables reference `platform_document_revision(id)`; they never store paths on a share.
- **Sensitivity.** Designs, DXF, die/cliche codes and customer brands are S2; supplier references S2. No price in
  PHASE_03 (fabrication cost is PHASE_10).
- **Every owned table**: `id uuid` PK, `created_at/by`, `updated_at/by`, `row_version`, audit + outbox in the same
  transaction.

## 2. Engineering module
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| DXFArtifact (`engineering_dxf_artifact`) | id, `document_revision_id` FK, `sha256` char(64), `original_name`, `aliases` (text[]), `purpose` (PATTERN / DIE / JIG / SKIVING / CLICHE_PLACEMENT / OTHER), `style_revision_id` FK (nullable), `revision_label`, `filename_version_hint`, `insunits_code` (smallint, nullable), `status` (REGISTERED / CURRENT_APPROVED / SUPERSEDED / REJECTED), `approved_by/at` | UNIQUE(`sha256`) (C-98, T06); CHECK sha256 hex; partial UNIQUE(style_revision_id, purpose) WHERE status = CURRENT_APPROVED; FK document revision PROTECT; document must be CLEAN (engine) | SYS | S2 | CURRENT_APPROVED rule: **DEC-029** |
| ExtractionRun (`engineering_dxf_extraction_run`) | id, `dxf_artifact_id` FK, `source_sha256`, `rule_version` (`LEGACY_ACI1_V1`), `parser_version`, `job_id` FK platform job, `state`, `entity_count`, `candidate_count`, `warnings` (jsonb list), `coverage_note`, `error_code`, `requested_by`, `finished_at` | UNIQUE(dxf_artifact_id, rule_version, parser_version): same input = same run (T06); CHECK counts >= 0; immutable after a final state | DXF | S2 | none |
| DieCandidate (`engineering_die_candidate`) | id, `extraction_run_id` FK, `group_index` (order in the legacy grouping), `source_entity_handles` (text[]), `source_aci_color`, `source_layer`, `geometry_types` (text[]), `member_count`, bbox (`min_x, min_y, max_x, max_y` numeric(18,6)), `bbox_unit`, `extracted_text_raw` (text[]), `candidate_name_normalized`, `warnings` (jsonb), `status`, `triage_decision`, `linked_die_id` FK (nullable), `tracker_entry_id` FK (nullable), `reviewed_by/at`, `review_reason` | UNIQUE(extraction_run_id, group_index); CHECK member_count > 2 for rule V1 (legacy `len(i) > 2`); CHECK `triage_decision = MATCH_EXISTING => linked_die_id IS NOT NULL`; geometry columns immutable (trigger); never deleted | DXF | S2 | `tracker_entry_id` only after **DEC-007** |
| DieTrackerEntry (`engineering_die_tracker_entry`) | id, `die_id` FK (nullable), `die_code` Code14 (nullable), `code_namespace` = die_code, `die_type_label`, `product_ref_raw` (text, never parsed to a number), `aleekhan_description`, `rahkaran_description`, `match_status` (UNVERIFIED / MATCHED / DISPUTED / ERP_MISSING), provenance block | UNIQUE(staging_row_id) for imported rows; index (code_namespace, die_code) **non-unique** (legacy duplicates are imported as DISPUTED, C-81); legacy rows immutable except the match columns | LEG / IMP / SYS | S2 | column contract **DEC-008**; system rows **DEC-007** |
| Die (`engineering_die`) | id, `die_type` (SystemKey; list from the DEC-008 extraction), `description_fa`, `description_original`, `original_product_id` FK identity_product (nullable), `current_revision_id` FK (nullable), `status` (DRAFT / ACTIVE / RETIRED / DISPUTED) | CHECK status; ACTIVE => current_revision_id NOT NULL; FK PROTECT | SYS / IMP | S2 | none |
| DieCode registry (`engineering_die_code`) | id, `code` Code14, `code_namespace` = die_code, `die_id` FK, `rule_revision_id` (nullable), `status` (RESERVED / ACTIVE / RETIRED / DISPUTED), `erp_status` (ERP_PENDING / ERP_MATCHED / ERP_MISSING), `erp_seen_batch_id`, `issued_by/at` | **UNIQUE(code_namespace, code)**; one RESERVED/ACTIVE code per die (partial UNIQUE die_id); ACTIVE => ERP_MATCHED (C-75 pattern); `issued_by` NULL for imported codes | IMP / SYS | S2 | SYS rows (issuing) **DEC-008** |
| DieRevision (`engineering_die_revision`) | revision columns (§1) + `die_id`, `dxf_artifact_id` FK, `geometry_fingerprint`, `length_mm`, `width_mm`, `tolerance_mm` (nullable = not confirmed) | UNIQUE(die_id, revision_no); one APPROVED per die; immutability trigger (ENG-03) | SYS | S2 | approver role N-1 |
| DieCompatibility (`engineering_die_compatibility`) | id, die_id, product_id, style_id (nullable), style_revision_id (nullable), status (PROPOSED / APPROVED / REJECTED / WITHDRAWN), approved_by | UNIQUE(die_id, product_id, style_id, style_revision_id) NULLS NOT DISTINCT WHERE status IN (PROPOSED, APPROVED) | SYS | S2 | none |
| Cliche (`engineering_cliche`) | id, `cliche_code` varchar(32), `brand_id` FK identity_customer_brand (nullable), `brand_label`, `model_label`, `length_cm`, `width_cm`, `size_label`, `status` (IMPORTED_UNVERIFIED / DISPUTED / DRAFT / ACTIVE / RETIRED), `has_conflict`, `source_row_count`, `current_revision_id`, provenance block | **no plain UNIQUE on the code** (C-87); partial UNIQUE(cliche_code) WHERE status IN (DRAFT, ACTIVE) AND provenance_kind = 'SYS' (widened after DEC-009); CHECK dims > 0 | LEG / IMP / SYS | S2 | conflict resolution **DEC-009** |
| ClicheRevision (`engineering_cliche_revision`) | revision columns + `cliche_id`, `artwork_document_revision_id`, `placement_dxf_artifact_id`, `placement_note`, `print_colour_ref` (text until the PHASE_04 colour master), `length_cm`, `width_cm`, `customer_approval` (NOT_REQUESTED / PENDING / APPROVED / REJECTED) | UNIQUE(cliche_id, revision_no); customer approval only after engineering APPROVED (CHECK + engine) | SYS | S2 | none |
| ClicheConflict (`engineering_cliche_conflict` + `engineering_cliche_conflict_variant`) | id, `cliche_code`, `kind`, `status` (OPEN / RESOLVED / DISMISSED), variants (conflict_id, cliche_id), `resolution`, `resolved_by`, `raised_by` | UNIQUE(cliche_code, kind) WHERE status = OPEN; resolved_by <> raised_by | SYS | S2 | resolution **DEC-009** |
| Jig (`engineering_jig`, `engineering_jig_revision`) | jig: id, `jig_type`, `name_fa`, `style_revision_id`, `current_revision_id`, status (DRAFT / ACTIVE / REVIEW_REQUIRED / RETIRED); revision: revision columns + `dxf_artifact_id`, `pattern_dxf_artifact_id` | UNIQUE(jig_id, revision_no); REVIEW_REQUIRED set when the CURRENT_APPROVED pattern of the style revision changes (engine; 13_20 QA l.14) | SYS | S2 | none |
| SkivingPlan (`engineering_skiving_plan`, `engineering_skiving_revision`, `engineering_skiving_region`) | plan: id, `style_revision_id`, `piece_label`, `material_ref`, status; revision: revision columns + `dxf_artifact_id`; region: revision_id, `seq`, `region_label`, `edge_ref`, `skiving_kind`, `target_f_label` (text), `target_thickness_mm`, `width_mm`, `machine_ref`, `direction`, `reason` | UNIQUE(style_revision_id, piece_label) among active plans; UNIQUE(revision_id, seq); CHECK width_mm > 0; regions immutable with their revision | SYS | S2 | F <-> mm table N-4 (no conversion) |
| EngineeringChangeRequest (`engineering_change_request`) | id, `change_no` (technical number, e.g. `ECR-<Jalali year>-<n>` like the DEC-058 numbers — proposal), `target_kind`, `target_id`, `reason`, `proposed_effectivity`, `status`, `impact` (jsonb: serials/packages referencing; other modules NOT_AVAILABLE_IN_PHASE_03), `requested_by`, `decided_by` | UNIQUE(change_no); one open ECR per target (partial UNIQUE); decided_by <> requested_by | SYS | S2 | none |
| TechnicalPackage (`engineering_technical_package`, `engineering_package_item`) | package: id, `package_no`, `style_revision_id`, `revision_no`, `parent_package_id`, status, `approved_by`, `released_by/at`; item: package_id, `item_kind`, `ref_id`, `ref_revision_no`, `state` | UNIQUE(style_revision_id, revision_no); one RELEASED per style revision (partial UNIQUE); RELEASED immutable (trigger); items immutable after submit | SYS | S2 | RELEASED: dependency PHASE_04 / N-2 |
| ToolFabricationRequest (`engineering_tool_fabrication_request` + `supply_fabrication_follow_up` + `supply_supplier_promise`) | request: id, `request_no`, `tool_kind` (DIE / CLICHE / JIG), `tool_id`, `tool_revision_id`, `need_type` (NEW / ADDITIONAL_COPY / REPAIR), `quantity`, `needed_by` (date), `similar_check_note`, `status`, `supplier_ref` (text, DEC-033), `received_quantity`, `quarantined_quantity`, `requested_by`, `approved_by`; follow-up and promise rows append-only | UNIQUE(request_no); one open request per (tool_kind, tool_id, need_type) (partial UNIQUE, SUP-01); CHECK received + quarantined <= quantity; approved_by <> requested_by; promises never updated (SUP-02) | SYS | S2 | none (supplier master PHASE_06) |
| ToolLocationProjection (`engineering_tool_location_projection`) | tool_kind, tool_id, copies_total / available / missing / under_repair, locations (jsonb), `as_of`, `source_event_id` | PK(tool_kind, tool_id); rebuilt from toolroom outbox events; read only for engineering | SYS (projection) | S1 | none |

## 3. Warehouse module — toolroom (tools only; PHASE_03 subject to N-3)
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked |
|---|---|---|---|---|---|
| ToolInstance (`toolroom_tool_instance`) | id, `tool_kind`, `tool_id`, `physical_tag` (nullable), `condition` (QUARANTINED / AVAILABLE / ISSUED / UNDER_REPAIR / MISSING / SCRAPPED), `location_ref` (text until the PHASE_06 locations), `issued_to_serial_id` (nullable), `fit_confirmed` (set from the engineering command), `last_counted_at` | UNIQUE(tool_kind, physical_tag) WHERE physical_tag IS NOT NULL; CHECK condition = ISSUED <=> issued_to_serial_id IS NOT NULL; one place at a time (single `location_ref` + movement ledger) | SYS | S1 | N-3 |
| ToolMovement (`toolroom_tool_movement`) | id, instance_id, `movement` (RECEIVE / MOVE / ISSUE / RETURN / CONDITION), from/to location, serial_id, condition before/after, reason, actor, at | append-only (trigger); ordered per instance | SYS | S1 | N-3 |
| ToolReceipt (`toolroom_tool_receipt`) | id, `fabrication_request_id` (nullable = opening count), tool_kind, tool_id, `received_quantity`, `quarantined_quantity`, `received_by`, `received_at` | CHECK quantities >= 0 and quarantined <= received; receipt + instances + request counters + audit + outbox in one transaction | SYS | S1 | N-3 |

## 4. Commercial module
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked |
|---|---|---|---|---|---|
| ClicheArtworkApproval (`commercial_cliche_artwork_approval`) | id, `cliche_revision_id` (cross-module uuid reference), `decision` (APPROVED / REJECTED), `note`, `customer_evidence_document_revision_id` (nullable), `decided_by`, `decided_at` | UNIQUE(cliche_revision_id) WHERE decision = APPROVED; append-only | SYS | S2 | role N-1 |

## 5. Invariants that 03.2 / 03.3 must prove with tests
- INV-03-01 The parser writes only runs and candidates: no code, die, tracker row or stock (ENG-02; TARGET_CONTRACT l.25).
- INV-03-02 Same DXF bytes + same rule/parser version => the same run, no new candidate (T06).
- INV-03-03 An APPROVED / RELEASED revision or package is never updated; a change is a new revision or an ECR (ENG-03).
- INV-03-04 A die code is unique in the `die_code` namespace and never derived from the product code (DIE-01, DEC-008).
- INV-03-05 A cliche code with conflicting rows is DISPUTED with an OPEN conflict and cannot enter a package or a
  fabrication request (ENG-04).
- INV-03-06 Only the toolroom changes a tool copy's location/condition; MISSING -> AVAILABLE needs a toolroom count
  (ENG-05, DIE-05).
- INV-03-07 One open fabrication request per tool and need type; promises append-only; READY_ANNOUNCED is not
  RECEIVED (SUP-01/02/03).
- INV-03-08 received + quarantined <= quantity; quarantined copies never count as available (SUP-04/05).
- INV-03-09 Maker <> checker on every approval (DEC-032).
- INV-03-10 A package is RELEASED only if every required item is APPROVED and compatible (13_20 DATA_MODEL rule 5);
  BOM/OPC items make release impossible before PHASE_04 (C-92).

### 03.2 result (migrations 0030-0033, docs/db/ERD.md section 8)
- Built to the decisions APPROVED on 2026-12-07 (DEC-007 C, DEC-008 B, DEC-009 A, DEC-029 A, DEC-062, DEC-064;
  DEC-063 REJECTED). Where they differ from the 03.1 draft above, the decision wins:
  - DXF: `source_unit` (UNITLESS / INCH / FOOT / MM / CM / M / UNKNOWN) next to the raw `insunits_code`, tied by a
    CHECK; no unit is assumed (the real samples are `$INSUNITS = 5`, cm). `revision_label` dropped (the filename is
    only a hint, DEC-029). Run: `job_run_id` (FK `platform_job_run`) instead of `job_id`; `requested_by` = `created_by`.
  - Candidate: `tracker_entry_id` dropped — a candidate links to a die; the tracker is reconciled through
    `engineering_die_tracker_link` (DEC-007 C).
  - Tracker (DEC-007 C): rows are LEG only, read-only (frozen except `is_duplicate_code`), one per staging row;
    `source_kind` (SUPPLY_LOG / CODE_REGISTER / RAHKARAN_EXPORT); the code is `die_code` Code14 (nullable) +
    `die_code_raw` (exactly as read) + `code_validation` (VALID / EMPTY / WRONG_LENGTH / NOT_DIGITS); raw text
    columns for product, type, name, file, dates, supplier, status; `match_status` and `die_id` replaced by
    `engineering_die_tracker_link` (die, basis CODE_EXACT / NAME_PRODUCT / FILE_NAME / MANUAL, status SUGGESTED /
    CONFIRMED / REJECTED / REVOKED, one CONFIRMED per row).
  - Die code (DEC-008 B): new `engineering_die_code_rule_revision` (prefix segment, rule spec, tracker hash, golden
    total / matched, DRAFT / ACTIVE / RETIRED, activated by another user) and `engineering_die_code_type_segment`
    (rule revision x product type -> 2-digit T). `engineering_die_code` holds the five segments, product, material
    (WOOD 01 / METAL 02), name key (reuse), status RESERVED / CONFIRMED / CANCELLED / LEGACY / DISPUTED (the draft's
    ACTIVE / RETIRED and `erp_status` replaced: confirmation in the ERP is a later engine step), `legacy_exception`
    + reason for non-conforming legacy codes, `issue_idempotency_key`. No P / T value is seeded (loaded on the
    server).
  - Die: `die_name` + `material` + `product_id` + `product_ref_raw` (the draft's `die_type` / `original_product_id`).
  - Cliche (DEC-009 A): dimensions in mm (`length_mm`, `width_mm`) with the source values kept
    (`source_dim_unit` CM / MM, `source_length`, `source_width`; CHECK mm = cm x 10); `source_count` instead of
    `source_row_count`; `has_conflict` dropped (the OPEN conflict is the flag); UNIQUE code only WHERE ACTIVE;
    duplicates are separate DISPUTED rows + one OPEN conflict with variants.
  - Fabrication: typed tool FKs (`die_id` / `cliche_id` / `jig_id` / `skiving_plan_id`, one set, = `tool_id`) and
    typed revision FKs instead of one `tool_revision_id`; SKIVING is a tool kind; `accepted_by/at` (Supply);
    `create_idempotency_key` UNIQUE.
  - Package items: typed revision FKs + `ref_id` (= the set one); `availability` REFERENCED / NOT_AVAILABLE_IN_PHASE_03
    (BOM / OPC / QUALITY_SPEC / SAMPLE_APPROVAL); RELEASED stays in the enum but is refused until PHASE_04 (DEC-063).
  - Toolroom (DEC-064): new `toolroom_location` (code, name, ACTIVE / INACTIVE) replaces `location_ref` text;
    new `toolroom_tool_inspection` (result AVAILABLE / UNDER_REPAIR / SCRAPPED / MISSING); movement kinds + INSPECTION,
    `seq` contiguous per copy, `idempotency_key` UNIQUE; receipt `location_id` + `idempotency_key`; instance
    `receipt_id`, `received_condition`, `last_movement_id` (the copy equals its last movement).
  - Skiving (DEC-065 OPEN): `target_f_label` and `target_thickness_mm` separate, nullable, no FK.
- Not created: watched-folder tables (DEC-066 OPEN), at-risk columns (DEC-067 OPEN), a die-code allocation job type
  and the DXF extraction job type (engine, 03.3).
- INV-03-01 … 09 are enforced in the database as far as a table can (`test_phase03_schema.py`); INV-03-10 is
  replaced by DEC-063 (no release in PHASE_03).

### 03.3 result (domain engine, migration 0034)
- No new table or column. `platform_number_counter.kind` also allows `eng_change`, `tech_package`, `fab_request`:
  `change_no` = `EC-<Jalali year>-<n>`, `package_no` = `TP-...`, `request_no` = `TF-...` (technical numbers, gaps
  allowed, never reused). Die codes stay 14-digit text built from five text segments (DEC-008); cliche codes stay
  alphanumeric text (C-87).

# PHASE_04 / 04.1 additions — BOM, OPC & time study (logical model for 04.2, DRAFT)

Status: DRAFT logical model (2026-12-17, `cloud-vm`). Nothing here is a migration. Physical DDL is decided in 04.2.
Sources: `PHASE_04.md` (entity list), `DOMAIN_ENTITY_CATALOG.md` l.10–11, 13, 33; catalogue `05_06…/DATA_MODEL.md`,
`13_20…/DATA_MODEL.md` and `DESIGN_CONTRACT.json` pages 15/16 (DRAFT, mockups signed off 2026-12-08/10);
`time_capacity_v1/02_TIME_STUDY_STANDARD_FA.md`, `04_DOMAIN_MODEL_API_EVENTS_FA.md`, `ENGINE_CONTRACT.json`
(PROPOSED); conflicts C-104 … C-145 (`docs/discovery/PHASE_04_DISCOVERY.md` §3). The rows of the PHASE_00 table
"BOM / OPC / Time — PHASE_04" above are superseded by this section. No private source was read; column lists that
depend on the legacy workbooks are marked **(§7)** and are confirmed on the work machine.

## 1. Conventions specific to PHASE_04 (in addition to the PHASE_00, PHASE_02 and PHASE_03 conventions)
- **Module ownership.** `engineering_*` = Engineering (BOM, OPC, time, production sheet); `material_*` = Warehouse /
  master data (minimal, read-only master in PHASE_04, subject to N-3; no stock). A module never writes another
  module's tables; cross-module effects go through the outbox.
- **Quantities.** `numeric(18,6)` decimals (never float), JSON as `DecimalText` strings; NULL means "unknown", 0 means
  "zero" (05_06 `DATA_MODEL.md` l.16); every quantity carries its unit (`material_uom` code). Waste is a fraction of
  net (`numeric(9,6)`, ≥ 0) with an explicit `waste_source`.
- **Durations.** Four typed values, never summed into one: `person_seconds`, `machine_seconds`, `setup_*_seconds` (per
  batch), `wait_calendar_seconds`; standards in minutes as `numeric(12,4)` with the unit in the column name
  (`std_person_min_per_unit`, …) (TIME-02, TC/04 `DurationValue`).
- **Codes.** Rahkaran item code = `varchar(32)` text with `code_namespace = 'rahkaran_item'` (format unknown, §7 C —
  never assumed Code14, never a number); product/die codes unchanged.
- **Revisions.** BOM, OPC, operation template, waste rule and time-standard revisions follow the PHASE_03 revision
  columns (`revision_no`, `parent_revision_id`, `status`, `submitted_by`, `decided_by/at`, `change_reason`);
  APPROVED / PUBLISHED / SUPERSEDED / REJECTED rows immutable (trigger); at most one APPROVED (BOM/OPC) or PUBLISHED
  (standard) per scope (partial UNIQUE); `decided_by <> created_by` (CHECK, DEC-032). Lines/nodes/operations/edges of
  a revision are frozen with it (trigger on the child tables).
- **Provenance.** Imported rows (material master, legacy BOM import) carry the PHASE_02 provenance block (`SYS`,
  `IMP`, `LEG`) + `source_file_sha256`, sheet, cell; DXF-derived proposals carry `dxf_artifact_id`; lines created from
  an import or a DXF are `origin = PROPOSED_IMPORT / PROPOSED_DXF` until the revision is approved.
- **Sensitivity.** BOM/OPC/standards S2; raw observations S2, operator-linked fields S3 (only after N-7); no cost,
  price or salary column anywhere in PHASE_04 (C-143).
- **Every owned table**: `id uuid` PK, `created_at/by`, `updated_at/by`, `row_version`, audit + outbox in the same
  transaction.

## 2. Material module (minimal master, N-3)
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| MaterialUom (`material_uom`) | `code` (PK, `^[A-Z][A-Z0-9_]{0,15}$`), `label_fa`, `unit_group` (COUNT / LENGTH / AREA / WEIGHT / VOLUME), `status` | CHECK group; labels from the sources (§7 A/C) | SYS / IMP | S1 | list content (§7) |
| UomConversion (`material_uom_conversion`) | id, `from_uom`, `to_uom`, `factor` numeric(24,12) > 0, `material_id` (NULL = generic), `status` (PROPOSED / APPROVED / RETIRED), `basis_note`, `proposed_by`, `approved_by/at` | UNIQUE(from, to, material) NULLS NOT DISTINCT WHERE status = APPROVED; CHECK from ≠ to; CHECK cross-group ⇒ material_id NOT NULL; approved_by <> proposed_by | SYS | S1 | none |
| MaterialItem (`material_item`) | id, `code` varchar(32), `code_namespace` = rahkaran_item, `canonical_name_fa`, `base_uom` FK, `material_kind` (LEATHER / LINING / HARDWARE / ADHESIVE / THREAD / PACKAGING / OTHER — list from §7), `status` (IMPORTED_UNVERIFIED / ACTIVE / DISPUTED / RETIRED), provenance block, `as_of` (import batch time) | UNIQUE(code_namespace, code) WHERE status <> DISPUTED; duplicates with different names imported as DISPUTED (never merged, C-127); FK PROTECT | IMP / LEG | S1 | import source **N-3** |
| MaterialAlias (`material_alias`) | id, `alias_text_raw`, `alias_folded` (search key), `material_id`, `status` (PROPOSED / APPROVED / REJECTED), `proposed_by`, `decided_by/at`, `reason` | UNIQUE(alias_folded) WHERE status = APPROVED (one approved meaning per text); decided_by <> proposed_by | SYS | S1 | none |

## 3. Engineering module — BOM
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| MaterialRole (`engineering_material_role`) | `code` (PK, e.g. MAIN_LEATHER, EXTRA_LEATHER, LINING, BACKING, HARDWARE, ADHESIVE, THREAD, ZIP, PACKAGING, OTHER), `label_fa`, `display_prefix_fa` («خرجکار», «آستر», …), `sort_order`, `status` | CHECK code format; seeded from 05_06 `DATA_MODEL.md` l.7 only; additions by engineering approver | SYS | S1 | full list **DEC-031** |
| ColourRef / FinishRef / PrintRef (`engineering_colour`, `engineering_finish`, `engineering_print_type`) | id, `label_fa`, `label_folded`, `status`, `legacy_texts` (text[]) | UNIQUE(label_folded) WHERE ACTIVE | SYS / IMP | S1 | **DEC-031** |
| BOMRevision (`engineering_bom_revision`) | revision columns + `bom_no` (`BM-<Jalali year>-<n>`), `style_revision_id` FK, `output_uom` (PIECE / PAIR from the product type, DEC-058), `origin` (MANUAL / COPY / LEGACY_IMPORT), `copied_from_bom_revision_id`, `import_id`, `note` | UNIQUE(style_revision_id, revision_no); one APPROVED per style revision (partial UNIQUE); immutable after decision; CHECK origin = COPY ⇒ copied_from NOT NULL | SYS / IMP | S2 | granularity **N-5** |
| BOMNode (`engineering_bom_node`) | id, `bom_revision_id`, `parent_node_id` (NULL only for the root), `node_kind` (PRODUCT / ASSEMBLY / PART), `name_fa`, `qty_per_parent` numeric(18,6) > 0, `qty_uom`, `sort_order`; PART only: `pattern_dxf_artifact_id`, `die_revision_id`, `skiving_plan_id`, `cut_qty_per_unit` (int ≥ 1), `mirror` (NONE / PAIR_LEFT_RIGHT), `crop_direction`, `print_type_id`, `cut_mix_label` (listGH «ترکیب برش») | exactly one root per revision (partial UNIQUE); parent in the same revision (trigger); no node cycle (tree: parent chain checked by the engine + trigger depth limit); UNIQUE(bom_revision_id, parent_node_id, name_fa) | SYS | S2 | none |
| BOMLine (`engineering_bom_line`) | id, `bom_revision_id`, `node_id`, `role_code`, `display_order` (int ≥ 1), `material_id` (NULL while UNRESOLVED), `material_text_raw`, `material_code_snapshot`, `colour_id`, `finish_id`, `print_type_id`, `net_qty` (NULL = unknown), `qty_uom`, `waste_rate`, `waste_source` (RULE / LINE / UNKNOWN), `waste_rule_revision_id`, `waste_reason`, `usage_location`, `required_grade_text`, `alternative_set_label`, `resolution` (RESOLVED / UNRESOLVED / CONFLICT), `origin` (MANUAL / PROPOSED_IMPORT / PROPOSED_DXF), provenance (sheet/cell of an import) | UNIQUE(bom_revision_id, node_id, role_code, display_order) (C-128: no UNIQUE on material); CHECK net_qty ≥ 0; CHECK waste_rate ≥ 0; CHECK waste_source = RULE ⇔ rule id NOT NULL; CHECK waste_source = LINE ⇒ reason ≥ 3 chars; CHECK resolution = RESOLVED ⇔ material_id NOT NULL | SYS / IMP | S2 | waste source and colour lists **DEC-031** |
| WasteRule (`engineering_waste_rule`, `engineering_waste_rule_revision`) | rule: id, `scope_kind` (ROLE / MATERIAL_KIND / MATERIAL), scope ref; revision: revision columns + `waste_rate`, `basis` (FRACTION_OF_NET), `reason` | one APPROVED revision per rule; UNIQUE(scope_kind, scope ref) among active rules | SYS | S2 | approval **DEC-031** |
| BOMImport (`engineering_bom_import`) | id, `document_revision_id` (PHASE_01 CLEAN upload), `source_sha256`, `layout_version`, `state` (STAGED / VALIDATED / APPLIED / FAILED), counts (rows, mapped, unmapped, conflicts), `unmapped_cells` (jsonb: sheet, address, raw), `target_style_revision_id`, `applied_bom_revision_id` | UNIQUE(source_sha256, layout_version): same file = same import; unmapped cells never dropped (05_06 `README_FA.md` "الزام بدون اتلاف داده") | IMP | S2 | apply **DEC-031** (column map) |

## 4. Engineering module — OPC
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| ResourceClass (`engineering_resource_class`) | id, `kind` (SKILL / MACHINE_CLASS / TOOL_KIND / RACK), `code`, `label_fa`, `status` | UNIQUE(kind, code) | SYS | S1 | none |
| OperationTemplate (`engineering_operation_template`) | revision columns + `family` (BAG / SHOE / BELT / POCKET; ACCESSORY / SET none until DEC-010), `operation_code` (e.g. BAG-030), `title_fa`, `route_stage`, `output_uom`, `op_kind` (MANUAL / MACHINE / WAIT / QC / SETUP), `optional`, `provenance` (LEGACY_ROUTE / CONDITIONAL / PROPOSED from `ENGINE_CONTRACT.json`), `legacy_aliases` (text[], C-120) | UNIQUE(operation_code, revision_no); one APPROVED per code | SYS | S1 | approval **DEC-010** |
| OPCRevision (`engineering_opc_revision`) | revision columns + `opc_no`, `style_revision_id`, `output_uom`, `copied_from_opc_revision_id` | UNIQUE(style_revision_id, revision_no); one APPROVED per style revision; immutable after decision | SYS | S2 | approval **DEC-010** |
| OPCOperation (`engineering_opc_operation`) | id, `opc_revision_id`, `seq_label` (e.g. «۱۰», text), `template_id` + `template_revision_no` (nullable), `title_fa`, `op_kind`, `output_uom`, `optional`, `alternative_group` (nullable text), `min_persons`, `max_persons`, `bom_node_id` (part/assembly worked on, nullable), `quality_gate` (bool) | UNIQUE(opc_revision_id, seq_label); CHECK 0 ≤ min ≤ max; frozen with the revision | SYS | S2 | none |
| OPCDependency (`engineering_opc_dependency`) | id, `opc_revision_id`, `predecessor_id`, `successor_id`, `kind` (FINISH_START) | UNIQUE(predecessor, successor); CHECK predecessor ≠ successor; both operations in the same revision (trigger); **acyclic** checked by the engine on submit/approve (OPC-01), not by a DB constraint | SYS | S2 | other kinds DEC-010 |
| ResourceRequirement (`engineering_opc_resource_requirement`) | id, `operation_id`, `resource_class_id`, `quantity` (int ≥ 1), `concurrent` (bool), tool refs: `die_revision_id` / `jig_revision_id` / `cliche_revision_id` (at most one, APPROVED, PHASE_03) | UNIQUE(operation_id, resource_class_id, tool ref) NULLS NOT DISTINCT; CHECK at most one tool ref | SYS | S2 | none |

## 5. Engineering module — time study
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| TimeStudy (`engineering_time_study`) | id, `study_no`, `opc_operation_id` (+ its revision), `style_revision_id`, `purpose`, `observation_type` (REPETITIVE_UNIT / BATCH / SETUP / MANUAL / MACHINE_ACTIVE / WAIT), `method_text`, `output_uom`, `resource_config` (jsonb: persons, machine class, tool refs), `planned_sample_note`, `observer_ids` (users), `status` (STUDY_PLANNED / COLLECTING / CLOSED / CANCELLED), `owner_id` | UNIQUE(study_no); CHECK status | SYS | S2 | sampling rule **DEC-011** (note only) |
| TimeObservation (`engineering_time_observation`) | id, `time_study_id`, `observation_kind` (+ REWORK / SCRAP / DOWNTIME with reason code), `start_utc`, `end_utc`, `quantity_input`, `quantity_good`, `quantity_scrap`, `elapsed_seconds`, `person_active_seconds` (numeric[] one per person, unnamed), `operator_count`, `skill_status`, `machine_busy_seconds`, `waiting_seconds`, `setup_seconds`, `batch_ref`, `batch_size`, `machine_ref`, `condition_note`, `anomaly_flag`, `anomaly_reason`, `exclusion` (NONE / REQUESTED / APPROVED / REJECTED), `observer_id`, `source_hash`, `idempotency_key` | **append-only** (trigger; only the exclusion columns change, through their own action); CHECK end > start; CHECK seconds ≥ 0; CHECK quantity_good + quantity_scrap ≤ quantity_input; CHECK operator_count = cardinality(person_active_seconds); UNIQUE(time_study_id, idempotency_key) | SYS | S2 (S3 only with N-7 identities) | identities **N-7** |
| ObservationCorrection (`engineering_time_observation_correction`) | id, `observation_id`, `corrected_payload` (jsonb, same fields), `reason`, `actor`, `at` | append-only; the newest correction is the effective value; the original row never changes (TC/02 "عدم دست‌کاری خام") | SYS | S2 | none |
| TimePolicy (`engineering_time_policy`) | revision columns + `sampling_rule` (jsonb), `centre_method` (MEDIAN / TRIMMED_MEAN), `rating_method` (UNRATED / named), `allowance_basis` (PCT_OF_BASIC / PCT_OF_STANDARD), `allowance_rows` (jsonb: condition → fraction), `impact_rules` (jsonb) | one APPROVED revision; immutable; values only from the employer's answer | SYS | S2 | **DEC-011** |
| TimeStandard (`engineering_time_standard`) | revision columns + `standard_no`, scope (`style_revision_id`, `opc_operation_id`, `method_key`, `resource_config_hash`, `equivalence_scope` jsonb NULL), `output_uom`, `std_person_min_per_unit`, `std_machine_min_per_unit`, `setup_person_min_per_batch`, `setup_machine_min_per_batch`, `wait_calendar_min`, `policy_revision_id`, `sample_set_hash`, `sample_count`, statistics (median, min, max, dispersion), `study_id`, `status` (DRAFT / UNDER_REVIEW / APPROVED / PUBLISHED / SUPERSEDED / REJECTED), `revalidation_required`, `revalidation_reason`, `published_by/at`, `effective_from_utc` | one PUBLISHED per scope (partial UNIQUE); published_by <> decided_by <> created_by (CHECK); values NULL allowed (not measured) but never 0 as "unknown"; immutable after APPROVED except the revalidation flag | SYS | S2 | approve / publish **DEC-011** |

## 6. Engineering module — production sheet (PRD.Form / listGH)
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| ProductionSheet (`engineering_production_sheet`) | id, `sheet_no`, `serial_id`, `sheet_revision` (int), `technical_package_id` (RELEASED), `bom_revision_id`, `opc_revision_id`, `serial_snapshot_id`, `form_code` (parameter value at issue time), `header` (jsonb from the snapshot), `material_rows` (jsonb, generated), `cut_rows` (jsonb, generated), `aggregate` (jsonb), `content_sha256`, `pdf_document_revision_id`, `status` (ISSUED / SUPERSEDED), `issued_by/at` | UNIQUE(serial_id, sheet_revision); one ISSUED per serial; immutable (trigger) except ISSUED → SUPERSEDED; content hash recomputed in tests | SYS | S2 | issuer **N-6**; release needs **N-2** |

## 7. Changes to PHASE_03 tables (additive, 04.2)
- `engineering_package_item`: BOM / OPC items get typed FKs `bom_revision_id`, `opc_revision_id` and availability
  REFERENCED; `NOT_AVAILABLE_IN_PHASE_03` stays valid for QUALITY_SPEC / SAMPLE_APPROVAL only.
- `engineering_technical_package` release guard: refused until N-2 is decided (`RULE_NOT_APPROVED`), then the N-2
  checks.
- `engineering_change_request.target_kind`: + BOM_REVISION, OPC_REVISION, TIME_STANDARD (C-141).
- `engineering_skiving_plan`: optional `bom_node_id` link (C-93 follow-up), no change to the F/thickness columns.

## 8. Invariants that 04.2 / 04.3 must prove with tests
- INV-04-01 A BOM revision accepts any number of lines per role (0, 1, 5, 10, 12 …); numbering «خرجکار n» is derived
  from (role, display order), never stored as a column (BOM-01, C-105).
- INV-04-02 Each line keeps its own unit, colour, finish, print, net quantity and waste; editing one line never changes
  another (05_06 QA 2).
- INV-04-03 NULL net quantity / waste is "unknown" and blocks approval; 0 is a real value; no default waste exists.
- INV-04-04 The aggregate multiplies `qty_per_parent` along the node path; each occurrence counts once; the aggregate of
  the synthetic multilevel fixture equals the hand-computed value (BOM-02).
- INV-04-05 An APPROVED BOM / OPC / template / waste rule revision and a PUBLISHED standard are never updated; a change
  is a new revision (ECR after release); lineage (parent, copied-from, import hash) is never rewritten.
- INV-04-06 A line with an UNRESOLVED or CONFLICT material, or a material code whose name contradicts the master
  (`BOM_MATERIAL_CODE_NAME_CONFLICT`), blocks approval; two lines with the same material and different usage are
  allowed (05_06 QA 4).
- INV-04-07 An OPC revision with a dependency cycle is never SUBMITTED or APPROVED (`OPC_DEPENDENCY_CYCLE`, OPC-01);
  edges stay inside one revision.
- INV-04-08 Unit conversion only inside a unit group with an exact constant, or with an APPROVED material-specific
  factor; otherwise `UOM_CONVERSION_NOT_APPROVED` (Gate "unit group").
- INV-04-09 Shoe BOM, OPC and standards are per pair; two pieces are never two pairs; piece ↔ pair only through the
  approved factor (Gate "shoe pair", TC17).
- INV-04-10 Person, machine, setup and wait durations are stored and returned separately; no response field sums them
  (TIME-02).
- INV-04-11 Raw observations are append-only; a correction is a new row with reason; an excluded observation stays
  stored with reason and approver (TC04).
- INV-04-12 `resolveTimeStandard` returns a value only for a PUBLISHED standard of the exact scope; otherwise
  `NO_APPROVED_STANDARD` (never 0, never a family average; TIME-01, TC01, TC18).
- INV-04-13 Approver ≠ maker on every approval; publisher ≠ approver for standards (DEC-032; DEC-011 proposal).
- INV-04-14 A technical package is RELEASED only under the N-2 rule set; no proposed (unapproved) time or consumption
  value is part of a release (Gate a).
- INV-04-15 An issued production sheet is immutable; its content hash equals the regenerated content of the same
  inputs; a new issue supersedes, never edits (C-106).
- INV-04-16 No PHASE_04 table or response carries cost, price or salary (C-143).

### 04.2 result (migrations 0039-0041, docs/db/ERD.md section 9)
Built on 2026-12-17 (`cloud-vm`) with every PHASE_04 decision still OPEN, following the recommendations of
`control/decisions/DEC-010_PACKET.md` (DEC-011 (a), DEC-031 (a), DEC-076 (a), DEC-078, DEC-079, DEC-080); every
choice below is reversible. Differences from the 04.1 draft above:
- Module layout: `platform_core/material/models.py` (`material_*`), `platform_core/engineering/bom_models.py`,
  `opc_models.py`, `time_models.py`, `sheet_models.py` (`engineering_*`); 26 tables (ERD §9).
- MaterialUom: `code` PK (`^[A-Z][A-Z0-9_]{0,15}$`), `status` ACTIVE / RETIRED, `provenance`; no row seeded.
- UomConversion: proposer = `created_by`, decider = `decided_by` (+ `retired_at`); `from_group` / `to_group` are
  copied from the units by a trigger (never trusted from the caller), so the cross-group CHECK is a plain CHECK.
- MaterialItem: provenance = the PHASE_02 `SourceProvenance` block (IMP needs batch + staging row); the code is
  UNIQUE among IMPORTED_UNVERIFIED / ACTIVE items (the draft said "<> DISPUTED"; RETIRED duplicates are kept too);
  an item starts IMPORTED_UNVERIFIED or DISPUTED (lifecycle).
- MaterialAlias: proposer = `created_by`; APPROVED and REJECTED are terminal (withdrawing an approved alias is not
  specified - open question); one PROPOSED row per (text, material).
- MaterialRole: seeded with the seven handoff codes only (05_06 `DATA_MODEL.md` l.7); ZIP / PACKAGING / OTHER of the
  draft list are not seeded (DEC-031).
- Colour / finish / print: three tables, one shape (`label_fa`, `label_folded`, `status`, `legacy_texts` array).
- WasteRule: `role_code` / `material_kind` / `material_id` with a CHECK that exactly the scope's reference is set;
  one ACTIVE rule per scope (NULLS NOT DISTINCT); revision = PHASE_03 revision columns + `waste_rate`, `basis`
  FRACTION_OF_NET, `reason`.
- BOMImport: `import_batch_id` (nullable) next to the document revision; `failure_code`; APPLIED ⇔ applied
  revision, which must be the LEGACY_IMPORT revision of this import (trigger).
- BOMRevision: + `change_request_id` (ECR after release), `note`; `output_uom_id` FK to `identity_unit_of_measure`
  and equal to the product type's unit (trigger, DEC-058); COPY ⇔ `copied_from_bom_revision_id`, LEGACY_IMPORT ⇔
  `bom_import_id` (validated import of the same style revision); parent revision of the same style revision.
- BOMNode: `qty_uom_id` FK `material_uom` (NULL only for the root); root = PRODUCT with quantity 1; PART-only fields
  CHECKed empty on other kinds; parent immutable + parent exists in the same revision at insert ⇒ a tree, no cycle;
  the draft's "trigger depth limit" was not needed.
- BOMLine: `role_code` FK; `dxf_artifact_id` for PROPOSED_DXF; PROPOSED_IMPORT ⇒ provenance IMP; the slot UNIQUE is
  DEFERRABLE INITIALLY DEFERRED (re-order); RESOLVED ⇔ material (CONFLICT / UNRESOLVED carry the raw text only).
- OperationTemplate: `provenance_tag` (LEGACY_ROUTE / CONDITIONAL / PROPOSED), `output_uom_id` FK `material_uom`; no
  template seeded (DEC-010).
- OPCOperation: `alternative_group` '' = none; `template_id` = the template revision row (provenance).
- OPCDependency: the cycle check moved from "engine only" to **engine + DB trigger** (per the 04.2 brief): recursive
  reachability under a per-revision advisory lock, endpoints immutable.
- ResourceRequirement: + `opc_revision_id` (= the operation's revision, trigger) so the draft-only guard and the
  per-revision queries need no join.
- TimeStudy: `observer_ids` jsonb array of platform-user ids (validated by trigger); `closed_at`, `cancel_reason`.
- TimeObservation (DEC-080 rec.): no operator identity; `person_active_seconds` jsonb array of non-negative numbers
  (length = `operator_count`); + `reason_code` (REWORK / SCRAP / DOWNTIME), `recorded_at`,
  `exclusion_requested_by/at`, `exclusion_decided_by/at`, `exclusion_reason`.
- ObservationCorrection: + `sequence_no` (contiguous, trigger) and `idempotency_key`; actor = `created_by`.
- TimePolicy: `policy_code` = TIME_STUDY (revision series), `decision_id`; complete + decision id required once
  submitted (CHECK).
- TimeStandard: `study_id` NOT NULL (values only from a CLOSED study, C-112); statistics as one jsonb object;
  `policy_revision_id` required from APPROVED on and fixed afterwards; PUBLISHED needs the operation's OPC revision
  APPROVED; SUPERSEDED only from PUBLISHED (STATE_TRANSITIONS 7.6).
- ProductionSheet: no `created_at` (issued_at); `superseded_at`; PDF settable once; insert needs a RELEASED package
  (still refused by the 0031 guard → nothing issuable, the safe state while DEC-075 / DEC-079 are open).
- Not built in 04.2: §7 changes to PHASE_03 tables (package-item FKs, ECR target kinds, skiving node link), PHASE_04
  permissions (DEC-074).

Trace of the invariants to the 04.2 tests (`backend/platform_core/tests/test_phase04_schema.py`; DB side only, the
engine / API side is 04.3 / 04.4): INV-04-01 `test_bom_01_any_number_of_lines_per_role`,
`test_bom_line_slot_unique_deferrable_and_same_material_twice_allowed`; INV-04-02 / 03
`test_bom_line_quantities_waste_source_and_resolution_checks`; INV-04-04 tree part
`test_bom_02_one_root_parent_in_same_revision_parts_are_leaves` (aggregate: 04.3); INV-04-05
`test_inv_04_05_decided_bom_revision_and_its_children_are_frozen`,
`test_bom_revision_lineage_output_unit_and_one_approved_per_style_revision`; INV-04-06 line checks (code / name
conflict detection: 04.3); INV-04-07 `test_opc_01_self_loop_cycle_and_cross_revision_edges_are_refused`,
`test_opc_01_two_concurrent_edges_cannot_close_a_cycle`; INV-04-08
`test_inv_04_08_uom_conversion_groups_copied_cross_group_needs_material`; INV-04-09 output unit (revision test);
INV-04-10 / 11 `test_tc02_step4_observation_validation_and_time02_separate_durations`,
`test_inv_04_11_observation_append_only_exclusion_and_corrections`; INV-04-12 DB side
`test_one_published_standard_per_exact_scope` (resolve: 04.3); INV-04-13
`test_dec011_standard_approval_needs_an_approved_policy_and_separate_people`; INV-04-14 / 15
`test_production_sheet_cannot_be_issued_without_a_released_package`; INV-04-16
`test_inv_04_16_no_cost_price_or_salary_column_and_dec080_no_operator_identity`. Migrations:
`test_phase04_migrations.py`.

Trace of the invariants to the 04.3 engine tests (`backend/platform_core/tests/`: `test_phase04_engine_pure.py` =
pure, `test_phase04_engine_services.py` = services on PostgreSQL): INV-04-01
`test_bom01_lines_per_role_unbounded_and_labels_derived`; INV-04-02 / 03
`test_bom_unknown_values_block_submission_one_reason_each`, `test_bom_waste_rule_source_needs_an_approved_rule_dec031`;
INV-04-04 `test_bom02_hand_computed_multilevel_example`,
`test_bom02_property_aggregate_equals_the_occurrence_walk`, `test_bom02_multilevel_aggregate_through_the_engine`;
INV-04-05 `test_bom_sod_supersede_and_copy_lineage_dec078`, `test_bom_and_opc_revision_events`; INV-04-06
`test_alias_resolution_conflict_is_never_auto_resolved`, `test_bom_unknown_values_block_submission_one_reason_each`;
INV-04-07 `test_opc_graph_cycle_parallel_wait_and_resources`, `test_opc_cycle_property_matches_the_closure_reference`,
`test_concurrent_dependency_edits_one_wins_the_other_gets_a_version_conflict`; INV-04-08
`test_conversion_proposal_decision_and_group_rule`, `test_cross_group_needs_a_material_specific_factor`; INV-04-09
`test_tc17_two_pieces_are_never_two_pairs`, `test_opc_submit_approve_guards_and_shoe_route_confirmation`; INV-04-10
`test_time02_five_durations_stay_separate_and_never_sum`; INV-04-11
`test_time_observations_append_only_idempotent_no_identity`,
`test_exclusion_is_refused_after_the_study_is_closed_or_cancelled` (REV-0422: sample set frozen at close),
`test_standard_approval_is_refused_when_the_included_sample_set_changed` (REV-0422: stale sample hash); INV-04-12
`test_time_standard_draft_approve_publish_and_resolution`; INV-04-13 the same +
`test_conversion_decider_is_never_the_proposer`, `test_time_policy_approval_stays_closed_until_the_method_sheet_is_signed`,
and the role x permission grid `test_phase04_privacy_grid.py` (all 22 seeded roles incl. `time_study_observer` /
`production_manager` x the 25 PHASE_04 permissions, MFA step-up); INV-04-14 `test_release_refused_*` (one per N-2
reason), `test_gate_a_release_shows_only_published_time_values`, `test_package_superseded_event_on_a_second_release`;
INV-04-15 `test_production_sheet_only_for_a_released_package_hash_and_supersede`, `test_content_hash_is_canonical`;
INV-04-16 DB side as above (the engine adds no cost / price / salary field). Every catalogued PHASE_04 event:
`test_every_phase04_catalogued_event_has_a_service_test`.

# PHASE_05 / 05.1 additions — Planning & finite capacity (logical model for 05.2, DRAFT)

Status: DRAFT logical model (2026-12-19, `cloud-vm`). Nothing here is a migration. Physical DDL is decided in 05.2.
Sources: `PHASE_05.md` (entity list), `DOMAIN_ENTITY_CATALOG.md` l.12, 15; catalogue `29_36…/DATA_MODEL.md` rows 2–4,
`DESIGN_CONTRACT.json` P30–P32, `45_52…/DATA_MODEL.md` §51 (all DRAFT, no mockup signed off);
`time_capacity_v1/03_CAPACITY_AND_SWU_FA.md`, `04_DOMAIN_MODEL_API_EVENTS_FA.md`, `06_SECURITY_PRIVACY_FA.md`,
`ENGINE_CONTRACT.json` (PROPOSED); conflicts C-146 … C-200 (`docs/discovery/PHASE_05_DISCOVERY.md` §3); decisions in
`PHASE_05_DECISION_INPUTS.md`. No private source was read; **no calendar value, shift time, headcount, line, machine or
SWU value is seeded** — every such row is entered by its owner after the decisions.

## 1. Conventions specific to PHASE_05 (in addition to the PHASE_00 … PHASE_04 conventions)
- **Module ownership.** `planning_*` = Planning (programs, forecast, consumption, scenarios, runs, schedules,
  commitments, FastTrack, estimates); `resource_*` = Production (lines, calendars; HR takes calendars / skills in
  PHASE_10 — DEC-013); `workforce_*` = Production interim roster (N5-3; HR in PHASE_10); `maintenance_*` =
  Maintenance (machines, downtime; N5-4). A module never writes another module's tables; cross-module effects go
  through the outbox (e.g. `MachineUnavailable` → Planning marks "repair suggested").
- **Time.** Instants `timestamptz` (UTC); intervals as `tstzrange` `[start, end)` with `CHECK (lower < upper)`;
  calendar content in local wall time (`time`) + IANA zone (`Asia/Tehran`), materialised to UTC windows with tzdata
  (C-160); program periods `date` pairs (Jalali labels in the UI, C-161).
- **Minutes.** `numeric(14,4)` with the unit in the column name (`person_min`, `machine_min`, `available_minutes`);
  person and machine minutes never in one column (TIME-02); NULL = unknown (no approved calendar / no published
  standard), 0 = zero.
- **Quantities.** Order quantities `numeric(18,6)` in the order unit (PIECE / PAIR, DEC-058); never summed across units.
- **No SWU, cost, price or salary column** anywhere in PHASE_05 (C-151, `TC/06`); no HR field (contract, contact,
  performance) on roster rows.
- **Snapshots.** A solver run stores the hash of its full input (demand rows, OPC / standard ids, calendar revision
  ids, roster / skills / machines / downtime / transfers, rule-set version) and the snapshot itself (jsonb, ≤ size cap);
  a committed schedule references its run, never a live projection (TC05).
- **Revisions.** Program versions and calendar revisions follow the PHASE_03/04 revision columns (`revision_no` /
  `version_no`, `status`, `submitted_by`, `decided_by/at`, `change_reason`); decided rows immutable (trigger);
  `decided_by <> created_by` (CHECK, DEC-032).
- **Sensitivity.** Plans, scenarios, commitments S2; roster entries and skills S2; planned absences S3 (kind only);
  machines / downtime S1.
- **Every owned table**: `id uuid` PK, `created_at/by`, `updated_at/by`, `row_version`, audit + outbox in the same
  transaction; every FK PROTECT with a leading index.

## 2. Planning module — programs, forecast, demand
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| Program (`planning_program`) | id, `kind` (SEASON / MONTH / WEEK / CAMPAIGN), `code` (`PG-<Jalali year>-<n>`), `title_fa`, `parent_program_id`, `period_start`, `period_end` | CHECK start ≤ end; child period inside the parent's (trigger); UNIQUE(code) | SYS | S2 | kinds / week definition **N5-7** |
| ProgramVersion (`planning_program_version`) | revision columns + `program_id`, `version_no`, `based_on_version_id` | UNIQUE(program_id, version_no); one APPROVED per program (partial UNIQUE); immutable after decision | SYS | S2 | approval **N5-7** |
| ForecastLine (`planning_forecast_line`) | id, `program_version_id`, `customer_id` (NULL = any customer), `product_id`, `style_id` (NULL = any style), `quantity` > 0, `uom_code` (PIECE / PAIR), `period_start/end`, `note` | CHECK quantity > 0; CHECK period inside the version's program period; frozen with the version | SYS | S2 | none |
| ForecastConsumption (`planning_forecast_consumption`) | id, `program_version_id`, `forecast_line_id`, `order_line_id`, `serial_id`, `consumed_qty` > 0, `uom_code`, `rule_version`, `preview_hash`, `consumed_at` | UNIQUE(program_version_id, order_line_id) (an order line consumes once per version); CHECK Σ consumed per forecast line ≤ its quantity (trigger); unit equals the forecast line's | SYS | S2 | apply **N5-6** |
| Demand (read model `planning_demand_v`) | order line (RELEASED_TO_PLAN), serial, product, style revision, quantity, unit, requested due date, package status, OPC revision, standard coverage, FastTrack flag | view over PHASE_02/03/04 tables, no writes (C-194) | — | S2 | none |

## 3. Resources — lines, calendars, roster (Production interim)
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| LineInstance (`resource_line`) | id, `code`, `title_fa`, `calendar_id`, `status`; link table `resource_line_product_type` (line, product class) | UNIQUE(code); no capacity column (C-154) | SYS | S1 | list from the factory (§6 B) |
| Calendar (`resource_calendar`) | id, `code`, `title_fa`, `scope_kind` (FACTORY / LINE / CREW) | UNIQUE(code) | SYS | S1 | none |
| CalendarRevision (`resource_calendar_revision`) | revision columns + `calendar_id`, `time_zone` (= `Asia/Tehran`), `valid_from`, `valid_to` | UNIQUE(calendar_id, revision_no); one APPROVED revision per calendar and date (EXCLUDE on `daterange(valid_from, valid_to)` WHERE APPROVED); immutable after decision | SYS | S1 | approval **DEC-013**, **DEC-034** |
| Shift / break / week day / rotation / exception (`resource_calendar_shift`, `_break`, `_week_day`, `_rotation_day`, `_exception`) | shift: `shift_code`, `title_fa`, `start_local`, `end_local`, `crosses_midnight`; break: shift, `start_local`, `end_local`, `counts_as_work` (NULL = undecided ⇒ excluded); week day: ISO weekday → shift codes; rotation: crew, cycle day → shift code / off; exception: date, kind (HOLIDAY / CLOSURE / SHORT_DAY / EXTRA_DAY), shift codes, note | children of one revision, frozen with it (trigger); UNIQUE(revision, shift_code); breaks inside their shift; shifts of one day do not overlap (engine `CALENDAR_SHIFTS_OVERLAP`) | SYS | S1 | content **DEC-013** |
| WorkforceMember (`workforce_member`) | id, `display_label` (may be a pseudonym), `user_id` (NULL; FK platform_user), `home_line_id`, `crew_code`, `status` | UNIQUE(user_id) WHERE NOT NULL; **no** HR / salary / contact columns (INV-05-14) | SYS | S2 | **N5-3** |
| SkillValidity (`workforce_skill_validity`) | id, `member_id`, `resource_class_id` (PHASE_04 class kind SKILL), `skill_status` (TRAINED / LEARNER), `valid_from`, `valid_to`, `status` (PROPOSED / APPROVED / REJECTED / REVOKED / EXPIRED), `proposed_by`, `decided_by/at` | CHECK class kind = SKILL (trigger); decided_by <> proposed_by; one APPROVED per (member, class) and date (EXCLUDE) | SYS | S2 | **N5-3** |
| PlannedAbsence (`workforce_planned_absence`) | id, `member_id`, `period` tstzrange, `kind` (PLANNED_LEAVE / TRAINING / OTHER), `status` (RECORDED / CANCELLED) | no reason text column (S3 minimisation); EXCLUDE overlapping RECORDED absences of one member | SYS | S3 | **N5-3** |
| ShiftAssignment (`workforce_shift_assignment`) | id, `member_id`, `line_id`, `calendar_id`, `crew_code`, `valid_from`, `valid_to`, `status` | EXCLUDE overlapping ACTIVE assignments of one member (a person is on one line at a time; transfers are scenario objects) | SYS | S2 | none |

## 4. Maintenance — machines and downtime (N5-4)
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| Machine (`maintenance_machine`) | id, `code`, `title_fa`, `resource_class_id` (kind MACHINE_CLASS), `home_line_id`, `shared`, `slots_proposed`, `slots_approved`, `slots_approved_by/at`, `status` (IN_SERVICE / DOWN / RETIRED) | UNIQUE(code); CHECK slots ≥ 1; slots_approved_by <> the proposer; RETIRED refused while a committed allocation uses it in the future (`MACHINE_IN_COMMITTED_SCHEDULE`) | SYS | S1 | register **N5-4** |
| Downtime (`maintenance_downtime`) | id, `machine_id`, `kind` (PLANNED_SERVICE / BREAKDOWN / CLEANING / RESERVED), `reason_text`, `reported_at`, `start_at`, `estimated_recovery_at` (NULL = open-ended), `actual_recovery_at`, `status` (OPEN / RELEASED / CANCELLED), `recorded_by` | CHECK start < recovery when set; outbox `MachineUnavailable` / `MachineReleasedToProduction` | SYS | S1 | none |

## 5. Planning module — scenarios, runs, schedules, commitments
| Entity (table) | Key fields | Keys and constraints | Prov. | Sens. | Blocked parts |
|---|---|---|---|---|---|
| CapacityScenario (`planning_capacity_scenario`) | id, `code`, `title_fa`, `kind` (WHAT_IF / WHAT_IF_UNVERIFIED / COMMIT_CANDIDATE / REPAIR), `status` (DRAFT / ARCHIVED), `horizon` tstzrange, `program_version_id`, demand scope (link table `planning_scenario_order_line`), `base_schedule_version_id`, repair trigger (kind, ref) | `kind` immutable after insert (trigger); CHECK horizon non-empty | SYS | S2 | none |
| ResourceTransfer (`planning_resource_transfer` + `_member`, `_machine`) | id, `scenario_id`, `from_line_id`, `to_line_id`, `period` tstzrange, `reason`, `status` (PROPOSED / APPROVED / REJECTED / REMOVED), effects (donor / receiver / net jsonb), `computed_by_run_id`, `proposed_by`, `decided_by/at` | CHECK from ≠ to; members must be assigned to the donor line in the period (engine `TRANSFER_RESOURCE_NOT_ON_DONOR`); APPROVED ⇒ effects and run NOT NULL; decided_by <> proposed_by | SYS | S2 | approval **N5-8** |
| PlanningEstimate (`planning_estimate`) | id, `scenario_id`, `opc_operation_id`, `style_revision_id`, four typed durations (as PHASE_04 `DurationSet`), `confidence`, `basis_text`, `status`, `proposed_by`, `decided_by` | scenario kind must be WHAT_IF_UNVERIFIED (trigger); never referenced by an engineering table | SYS | S2 | none |
| ScenarioRun (`planning_scenario_run`) | id, `scenario_id`, `scenario_kind` (copied), `job_run_id` (PHASE_01), `state`, `solver_status`, `stop_reason`, `objective_value`, `best_bound`, `relative_gap`, `time_limit_seconds`, `input_hash`, `input_snapshot` jsonb, `rule_set_version`, `rule_set_status`, `approval_status`, `approved_by/at`, `applied_schedule_version_id`, `firm_commit_eligible`, `error_code` | one active (QUEUED / RUNNING / CANCEL_REQUESTED) run per scenario (partial UNIQUE); CHECK solver_status = OPTIMAL ⇒ stop_reason = COMPLETED (a time limit never yields OPTIMAL, TC14); approved_by <> scenario creator; applied only if kind ∈ {COMMIT_CANDIDATE, REPAIR} (CHECK) | SYS | S2 | apply **N5-2**, **DEC-013** |
| ResourceAllocation (`planning_resource_allocation`) | id, `run_id`, `order_line_id`, `serial_id`, `opc_operation_id`, `resource_kind` (PERSON / MACHINE / TOOL / RACK), `resource_id`, `slot_no`, `line_id`, `period` tstzrange, `person_min`, `machine_min`, `time_source` (PUBLISHED_STANDARD / PLANNING_ESTIMATE), `fast_track` | per run: EXCLUDE (run_id, resource_kind, resource_id, slot_no WITH =, period WITH &&) — no overlap even in WHAT_IF output (Gate a); CHECK time_source = PLANNING_ESTIMATE ⇒ run kind WHAT_IF_UNVERIFIED | SYS | S2 | none |
| ConstraintViolation (`planning_constraint_violation`) | id, `run_id`, `code`, `severity` (HARD / SOFT / WARNING), ref kind / id, `message_fa`, `owner_module` | append-only per run | SYS | S2 | none |
| ScheduleVersion (`planning_schedule_version`) | id, `version_no`, `status` (COMMITTED / SUPERSEDED), `source_run_id`, solver status / gap (copied), `horizon`, `input_hash`, `unverified_constraints` (text[]), `approved_by`, `committed_by`, `committed_at` | one COMMITTED (partial UNIQUE); UNIQUE(source_run_id); immutable except COMMITTED → SUPERSEDED (trigger) | SYS | S2 | **N5-2** |
| OperationInstance + committed allocation (`planning_operation_instance`, `planning_committed_allocation`) | instance: schedule version, order line, serial, OPC operation, quantity, standard id(s), `frozen`; allocation: as ResourceAllocation | committed allocations: EXCLUDE (resource_kind, resource_id, slot_no WITH =, period WITH &&) **across** the COMMITTED version (Gate a, PLAN-02); frozen instances copied unchanged into the next version (`FROZEN_OPERATION_MOVED`) | SYS | S2 | none |
| Commitment (`planning_commitment`) | id, `serial_id`, `order_line_id`, `version_no`, `committed_date`, `requested_due_date` (copied), `firmness` (FIRM / TENTATIVE), `schedule_version_id`, `status`, `unverified_constraints` | UNIQUE(serial_id, version_no); one current per serial (partial UNIQUE); FIRM ⇒ schedule_version_id NOT NULL; never written by a WHAT_IF run (only by apply) | SYS | S2 | **N5-2** |
| FastTrackRequest (`planning_fasttrack_request`) | id, `serial_id`, `order_line_id`, `reason`, `valid_until`, `status` (REQUESTED / APPROVED / REJECTED / WITHDRAWN / EXPIRED), `donor_impact_run_id`, `requested_by`, `decided_by/at` | one open (REQUESTED / APPROVED) request per serial (partial UNIQUE); APPROVED ⇒ impact run NOT NULL; decided_by <> requested_by | SYS | S2 | approval **DEC-014** |
| Planning rule set (PHASE_01 parameters `planning.solver.*`, `planning.fasttrack.*`) | objective order, time limit, freeze horizon, FastTrack cap, ageing | typed parameter values, versioned, approved by `config_approver` (PHASE_01); no value seeded | SYS | S1 | **N5-5**, **DEC-014** |

## 6. Invariants that 05.2 / 05.3 must prove with tests
- INV-05-01 Total demand per bucket = firm + max(0, forecast − consumed); an order line consumes a forecast at most once
  per program version; Σ consumed ≤ forecast (PLAN-01; QA 30: 10000 + 2000 → 10000).
- INV-05-02 A scenario, a run or an approval never changes the committed schedule or a commitment; only
  `applyScenarioRun` does, in one transaction (Gate b; QA 32).
- INV-05-03 WHAT_IF and WHAT_IF_UNVERIFIED runs can never be applied (`SCENARIO_NOT_COMMITTABLE`); planning estimates
  exist only in WHAT_IF_UNVERIFIED scenarios.
- INV-05-04 At most one COMMITTED schedule version; a new one supersedes the previous in the same transaction; frozen
  operations are carried over unchanged.
- INV-05-05 No person, machine slot, tool copy or rack place holds two overlapping intervals in a run or in the
  committed schedule — checked by the solver model, an independent checker and a DB EXCLUDE constraint (Gate a,
  PLAN-02, TC08).
- INV-05-06 A run that stopped on its time limit reports FEASIBLE or UNKNOWN with gap and stop reason, never OPTIMAL; a
  cancelled run keeps no allocation as a plan (Gate d, TC14).
- INV-05-07 A firm commitment exists only for operations with a PUBLISHED standard, a RELEASED package, an APPROVED
  calendar covering every used window, APPROVED skills / slots and an APPROVED rule set (Gate e, TIME-01, N5-2);
  otherwise the commitment is TENTATIVE.
- INV-05-08 Available minutes are calendar-effective: shift windows minus breaks that do not count as work, minus
  approved exceptions, downtime and planned absences; a person or machine is never counted twice in one window (TC12);
  no approved calendar ⇒ NULL, never 0.
- INV-05-09 A transfer is approved only with donor, receiver and net effect from a finished run of the same scenario;
  the donor's capacity decreases by exactly what the receiver gains for the moved resources (Gate c, PLAN-03, TC09).
- INV-05-10 An operation requiring a skill class is never assigned to a person without an APPROVED, unexpired validity
  for that class (TC10); a LEARNER is not a TRAINED substitute.
- INV-05-11 A machine in downtime (OPEN, inside its interval) has zero capacity; open-ended downtime blocks to the end
  of the horizon (TC11).
- INV-05-12 Output quantities are never summed across units (piece / pair) or families; load is in minutes only.
- INV-05-13 Approver ≠ maker on every approval (programs, calendars, skills, slots, runs, transfers, estimates,
  FastTrack) (DEC-032; `TC/06` "two roles or four-eyes").
- INV-05-14 No PHASE_05 table or response carries SWU, cost, price, salary or HR fields; planned absences store no
  reason text.
- INV-05-15 Every run stores its input hash and snapshot; apply refuses a run whose inputs changed since it was queued
  (`INPUT_SNAPSHOT_STALE`); a committed schedule is reproducible from its snapshot (TC05).
- INV-05-16 Starting a run is idempotent (same key ⇒ same run); one active run per scenario; the job is visible on page
  36 and cancellable; a crashed worker leaves the run FAILED `RUN_STALE`, never RUNNING forever.
- INV-05-17 An approved FastTrack never moves a frozen operation and never delays a non-FastTrack serial beyond the
  approved bound of the rule set (PLAN-04; QA 31); without approved values FastTrack acts only in WHAT_IF runs.
- INV-05-18 A serial without a RELEASED package is never scheduled (`OPC_NOT_RELEASED`); an operation is scheduled only
  after all its FINISH_START predecessors (PHASE_04 DAG).
- INV-05-19 An operation needing a tool starts only when a usable copy exists, or at the supplier promise date with
  `TOOL_PROMISE` in `unverified_constraints` (C-167).
- INV-05-20 Every commitment lists the constraints not verified by PHASE_05 (MATERIAL, QUALITY_HOLD, WIP_PROGRESS,
  TOOL_PROMISE); the UI never presents such a date as fully checked (C-164, C-165).

## PHASE_06 / 06.1 additions
The proposed PHASE_06 tables (import profiles, raw cells, Rahkaran source snapshots, locations, lots and balances,
append-only stock ledger, receipts, quality holds, separations and reservations, cycle counts, GAP cases and receipt
allocations, suppliers, requisitions, supply orders, ETA revisions, requirement runs, reconciliations) and the
invariants **INV-06-01 … INV-06-14** are in `docs/discovery/PHASE_06_DISCOVERY.md` §7; the re-use of PHASE_00 … PHASE_05
tables is in §6. The rows of section "Warehouse / Supply — PHASE_06" above stay the contract-level summary.
