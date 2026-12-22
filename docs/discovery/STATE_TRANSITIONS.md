# State transitions — PHASE_00 / 00.1

Status: DRAFT. Business state machines below are copied from `handoff/02_DOMAIN_CONTRACTS/STATE_EVENT_AND_API_CONTRACT.md` (all **PROPOSED**, "must be approved per owner"). They are documentation for later phases; none is implemented in PHASE_00. Guards that depend on an OPEN decision are marked **BLOCKED (DEC-xxx)**: the engine must refuse the transition with `RULE_NOT_APPROVED` + `decision_id` until the decision is approved.

General rules (all machines): server-side only; each transition = one DB transaction (state + audit + outbox event); `If-Match` row version; idempotency key on the command; illegal transition → `409 STATE_TRANSITION_NOT_ALLOWED`; terminal/approved states immutable (changes create a new revision).

## 1. Platform machines (PHASE_00/01, proposed by this step)

### 1.1 OutboxEvent delivery (PHASE_00 skeleton)
`PENDING → DISPATCHED → ACKED`; `PENDING|DISPATCHED → FAILED` (attempt++, backoff) `→ PENDING`; `FAILED → DEAD_LETTER` after max attempts (visible to Admin); `DEAD_LETTER → PENDING` only by authorised admin replay (audited); `DEAD_LETTER → DISCARDED` (terminal, PHASE_01 / 01.7, REV-0129) only by the owner (`owner_admin`) from the server console with a reason (audited `platform.outbox.discard`) — a discarded event is never delivered and no longer holds later events of its aggregate back. Replay runs from the server console (`manage.py outbox_dead_letter replay`) by an ACTIVE `owner_admin` or `it_ops` holder with a reason (employer decision 2026-11-10, REV-0133; audited `platform.outbox.replay`); discard stays owner-only. Consumers dedupe by `event_id`.
Implemented in 00.3 (`platform_core/engine/outbox.py`, golden `tests/golden/outbox_delivery_machine.golden.json`). Composite moves are validated edge by edge and written in one UPDATE: a due retry is claimed as `FAILED → PENDING → DISPATCHED`; a final failure is `DISPATCHED → FAILED → DEAD_LETTER`. Attempts are counted at claim time; a `DISPATCHED` row older than the lease is recovered as a failed attempt. See `docs/engine/README.md` §5.

### 1.2 IdempotencyRecord (PHASE_00 skeleton)
`IN_PROGRESS → COMPLETED` (response stored) | `IN_PROGRESS → FAILED_RETRYABLE` (deleted/expired so retry allowed). Same key + different request hash → 422 `IDEMPOTENCY_KEY_REUSED`. Concurrent duplicate while `IN_PROGRESS` → 409 `IDEMPOTENCY_IN_PROGRESS`. Retention window: proposal 24h, confirm in 00.3.
Implemented in 00.3 (`platform_core/engine/idempotency.py`): retention 24 h and in-progress lease 5 min are technical parameters (defaults, not business rules; ops confirmation in 00.7). `FAILED_RETRYABLE` and expired records are re-claimed in place (`→ IN_PROGRESS`); an `IN_PROGRESS` record past its lease (holder crashed) is taken over. See `docs/engine/README.md` §2.

### 1.3 Job (PHASE_01/11)
`QUEUED → RUNNING → SUCCEEDED | FAILED`; `RUNNING → CANCEL_REQUESTED → CANCELLED` (at checkpoint, safe); force-kill of protected jobs **BLOCKED (DEC-024)** (SEC-02).

### 1.4 ApprovalTask (PHASE_01)
`OPEN → APPROVED | REJECTED | EXPIRED | WITHDRAWN`; maker cannot approve own material change (split-of-duty, ROLE_PERMISSION_MATRIX); approval bound to resource revision, one-time. Exact maker-checker list **BLOCKED (DEC-032, PROPOSED)**; routing via org hierarchy per DEC-043 (detail in 01.1).

### 1.5 User account (PHASE_01)
`INVITED/CREATED (by owner/admin) → ACTIVE ↔ LOCKED (brute force) → DISABLED`; no self-registration; no external directory (DEC-003). MFA enrolment required before ACTIVE for MFA roles and outside access (DEC-003/DEC-042).

### 1.6 Import batch (PHASE_01 framework, PHASE_06/12 use)
`RECEIVED → QUARANTINED (scan) → PARSED → VALIDATED → PENDING_REVIEW → APPROVED | REJECTED`; `APPROVED → COMPENSATED` (rollback-with-compensation). Row statuses: `PENDING_REVIEW, ERROR, MATCHED, REJECTED, APPROVED` (ARCHITECTURE_OVERVIEW §کیفیت داده). Snapshot freshness/reimport policy **BLOCKED (DEC-016)**.
Implemented as a platform framework in 00.6 (`platform_core/integration/imports.py`, golden `tests/golden/import_batch_machine.golden.json`): `RECEIVED → STAGED → VALIDATED → APPLIED → COMPENSATED`, `RECEIVED|STAGED|VALIDATED → REJECTED`, `VALIDATED → SUPERSEDED`. Mapping to the proposal above: PARSED = STAGED; PENDING_REVIEW = VALIDATED (awaiting review); APPROVED = APPLIED. `QUARANTINED` (file scan) is not implemented: there is no file upload/storage path in PHASE_00 (SEC-03 is PHASE_01; scan tooling 00.7). APPLIED / SUPERSEDED / COMPENSATED are gated per source by `policy_decision_id` (DEC-016 Rahkaran, DEC-025 legacy workbooks) → always `RULE_NOT_APPROVED` in PHASE_00. Row status `NEW` added for "staged, not yet validated". Conflict queue: `OPEN → RESOLVED | DISMISSED` (docs/integration/README.md §6).

## 2. Business machines (from contract, PROPOSED)

| Machine | Transitions (as contracted) | Phase | Blocked guards |
|---|---|---|---|
| CustomerPO | DRAFT → VALIDATED → CONFIRMED → RELEASED_TO_PLAN → PARTIAL_FULFILLED → FULFILLED → CLOSED; side states PAUSED / ON_HOLD; change via AMENDMENT; cancellation with authorization | 02/09 | serial allocation at CONFIRMED: **BLOCKED (DEC-006)**; product code issue: **BLOCKED (DEC-005)**; FULFILLED→CLOSED: **BLOCKED (DEC-020)** |
| Serial (derived, not in contract text) | proposal: ALLOCATED → IN_PRODUCTION → PARTIALLY_DELIVERED → DELIVERED → CLOSED | 02/09 | entire machine **BLOCKED (DEC-006, DEC-020)** — to be proposed to the owner in 02.1, not invented here |
| TechnicalPackage | DRAFT → UNDER_REVIEW → APPROVED → RELEASED → SUPERSEDED; REJECTED → new revision (never mutate approved) | 03/04 | post-release change needs ECR/ECO |
| DieCandidate | EXTRACTED → TRIAGED → LINKED_TO_TRACKER → CODE_PENDING → ERP_MATCHED → ENGINEERING_APPROVED → TOOL_READY | 03 | LINKED_TO_TRACKER **BLOCKED (DEC-007)**; CODE_PENDING→ERP_MATCHED **BLOCKED (DEC-008)**; DXF revision choice **(DEC-029 PROPOSED)**; physical receipt owned by Warehouse |
| TimeStandard | DRAFT → REVIEWED → APPROVED → ACTIVE → SUPERSEDED; active immutable | 04 | APPROVED **BLOCKED (DEC-011, TC-DEC-03/04/05)**; shoe **(DEC-010)** |
| Reservation | REQUESTED → RESERVED / SHORTAGE → ISSUED / PARTIALLY_ISSUED → CLOSED / RELEASED; no negative or dual use | 06 | availability semantics **BLOCKED (DEC-015)**; UOM **(DEC-017)**; snapshot validity **(DEC-016)** |
| ProductionBatch | PLANNED → MATERIAL_READY → CUTTING → WORK_IN_PROGRESS → QC_PENDING → QC_RELEASED / REWORK / HOLD → FG_RECEIVED | 07/08 | SWU credit on rework **BLOCKED (DEC-012, TC-DEC-08)**; offline replay **(DEC-018)** |
| NCR | OPEN → CONTAINED → INVESTIGATED → ACTION_APPROVED → VERIFIED → CLOSED; closure needs evidence | 08 | — |
| QC grade (guard) | required vs actual grade compare | 08 | **BLOCKED (DEC-019)** |
| Shipment | DRAFT → DOCUMENT_MATCHED → PICKED → DISPATCHED → CUSTOMER_RECEIVED / RETURN_PENDING → RECONCILED | 09 | hold/unapproved grade cannot ship (QC-02); customer receipt rule **(DEC-020)** |

Unspecified in the contract (must be asked of the owner in the phase's xx.1, not assumed): reverse transitions (e.g. RELEASED_TO_PLAN → CONFIRMED), exits from PAUSED/ON_HOLD, Reservation SHORTAGE → RESERVED on receipt, Shipment RETURN_PENDING outcomes.

## 3. Project control (phase/step) — governance, not product
Enforced by `control/tools/status.py` `STEP_TRANSITIONS` (not part of the product): `TODO → IN_PROGRESS | BLOCKED`; `IN_PROGRESS → IN_REVIEW | BLOCKED`; `IN_REVIEW → PASS | REWORK | BLOCKED`; `REWORK → IN_PROGRESS | BLOCKED`; `BLOCKED → IN_PROGRESS | TODO`; `PASS → REWORK` (only via a recorded REV issue). 3 rework cycles → BLOCKED/escalate (CLAUDE.md). Phase states `NOT_STARTED, ACTIVE, GATE_PENDING, ACCEPTED, BLOCKED`; ACCEPTED only with employer signature (DEC-036). Open P0 decisions block phase start.

## 4. PHASE_01 platform machines (01.1, PROPOSED — implemented in 01.3; decisions updated in 01.2)

01.2 update (2026-11-04): the employer APPROVED DEC-032 and DEC-048..DEC-054. Guards that were **BLOCKED** by
them are now marked **DECIDED (DEC-xxx)** with the approved value; the numbers live in versioned parameters
(`platform_parameter_value`, migration 0010) and the DB guards of migration 0008 (docs/db/ERD.md section 6).
Still open and therefore still blocked: force kill (DEC-024, PHASE_11), the items of section 4.11, and the
01.2 open questions listed in section 4.12.

Status: DRAFT/PROPOSED. Refines §1.3 (Job), §1.4 (ApprovalTask → split into §4.3 WorkTask and §4.4
ApprovalRequest, CONFLICTS C-30; `OPEN` of §1.4 is `PENDING` here) and §1.5 (User → §4.1). The general rules at
the top of this file apply to every machine (one transaction = state + audit + outbox; If-Match; idempotency
key except the authentication ceremonies of `x-aleekhan-conventions.idempotency_exempt`; illegal move →
409 `STATE_TRANSITION_NOT_ALLOWED`). A guard that depends on an unapproved rule is **BLOCKED (DEC-xxx)**: the
engine refuses with 409 `RULE_NOT_APPROVED` + `decision_id` and changes nothing. "TECH" marks a technical
default (no business meaning, ops-confirmable). Every transition records actor, reason (where listed),
request_id and session handle in the audit event.

### 4.1 User account
| From | To | Trigger / actor | Guards |
|---|---|---|---|
| — | CREATED | `createUser` (holder of `platform.identity.user.create`, MFA step-up) or the console bootstrap command for the first owner (audited as system bootstrap) | username unique; reason; initial one-time credential **DECIDED (DEC-051)**: set by the admin, valid 72 h (`password_initial_validity_hours`), forced change at first login |
| CREATED | ACTIVE | first successful login + password changed | password policy **DECIDED (DEC-051)**: min 8, upper-case + digit + symbol, rotation 90 days (history of hashes in `platform_password_history`); MFA enrolment if MFA is required for the user (role list DEC-049, outside access DEC-042) — factor **DECIDED (DEC-050)**: TOTP + 10 recovery codes |
| ACTIVE | LOCKED | system, after N failed logins / MFA codes in a window | thresholds **DECIDED (DEC-051)**: 5 failures in 15 min -> automatic lock 15 min + event on pages 36/46 (`lockout_*` parameters) |
| LOCKED | ACTIVE | `unlockUser` (reason, MFA step-up) or automatic expiry of `locked_until` | auto-expiry **DECIDED (DEC-051)**: `locked_until` = lock + 15 min; `it_ops` may also unlock (DEC-049) |
| CREATED, ACTIVE, LOCKED | DISABLED | `disableUser` (reason, MFA step-up) | revokes all sessions in the same transaction; refused if the target is the last ACTIVE holder of `platform.identity.user.disable` (lock-out protection, TECH) |
| DISABLED | ACTIVE | `enableUser` (reason, MFA step-up) | sessions stay revoked; `must_change` set if the credential is older than policy (DEC-051) |

No delete, no self-registration, no directory sync (DEC-003). `resetUserPassword` / `resetUserMfa` do not change
the state; they revoke sessions and set `must_change` / remove the factor (DECIDED DEC-051 / DEC-050: admin MFA reset needs reason + admin MFA + audit).

### 4.2 Session
| From | To | Trigger | Guards / notes |
|---|---|---|---|
| — | ACTIVE | `login` when MFA does not apply | network policy: OPERATOR / INTERNAL_ONLY accounts from EXTERNAL or UNKNOWN zone → 403 `NETWORK_POLICY_DENIED`, no session (DEC-042; zone **DECIDED (DEC-052)**: explicit CIDR list in server config only, client IP from the trusted proxy, unknown = outside, VPN = outside; personal operator accounts only) |
| — | MFA_PENDING | `login` when MFA applies (role list or outside login) | MFA_PENDING accepts only `verifyMfa` and `logout` |
| MFA_PENDING | ACTIVE | `verifyMfa` | factor **DECIDED (DEC-050)**: TOTP (replay guard `last_used_step`); session id rotated |
| MFA_PENDING | EXPIRED | timeout | TECH 5 min |
| ACTIVE | EXPIRED | idle or absolute timeout | durations **DECIDED (DEC-051)**: users idle 2 h / absolute 12 h; operators idle 8 h / absolute 12 h (employer answer Q-0102, 2026-11-05), internal network only |
| ACTIVE, MFA_PENDING | LOGGED_OUT | `logout` | — |
| ACTIVE, MFA_PENDING | REVOKED | `revokeMySession`, `revokeUserSessions`, user DISABLED, password change/reset, MFA reset | reason stored for admin revoke |

Step-up (operations with `x-aleekhan-mfa-step-up`) does not change the state; it updates `mfa_verified_at`.
Window **DECIDED (DEC-051)**: 15 minutes (also inside the factory network, DEC-049). Concurrent session limit
**DECIDED (DEC-051)**: 3; on the 4th login the OLDEST live session is ended automatically (state REVOKED,
audited; parameter `session_limit_exceeded_action = END_OLDEST_SESSION`, employer answer Q-0101, 2026-11-05;
engine logic in 01.3).

### 4.3 WorkTask (operational task, page 39)
| From | To | Trigger | Guards |
|---|---|---|---|
| — | OPEN / ASSIGNED | `createTask` (ASSIGNED when the assignee is a user) | assignee within the creator's scope |
| OPEN, ASSIGNED, IN_PROGRESS, BLOCKED | ASSIGNED | `reassignTask` | reason; new assignee within scope; cross-unit reassignment recorded with both units |
| OPEN, ASSIGNED | IN_PROGRESS | `startTask` by the assignee (or a member of the assigned unit) | — |
| IN_PROGRESS | BLOCKED | `blockTask` | reason; optional blocking reference |
| BLOCKED | IN_PROGRESS | `unblockTask` | — |
| IN_PROGRESS | DONE | `completeTask` | DONE ≠ CLOSED (catalog invariant) |
| DONE | CLOSED | `verifyCloseTask` | verifier ≠ completer; verifier holds `platform.workflow.task.verify` in scope |
| any non-terminal | CANCELLED | `cancelTask` | reason; tasks owned by a workflow instance are cancelled only through §4.5 |

Terminal: CLOSED, CANCELLED. Reopen of DONE by the verifier is not in the 0.5.0 contract (proposal for 01.3 if the
owner asks). SLA clock and SLA pause: no approved rule exists (catalog: "Pause only per approved rule") → not
implemented in PHASE_01; `due_at` is informational only.

### 4.4 ApprovalRequest (maker-checker)
| From | To | Trigger | Guards |
|---|---|---|---|
| — | PENDING | raised by the owning use case (document approval, parameter publish, role grant if DEC-032 requires) | one PENDING per (resource, revision, action); which actions require it **DECIDED (DEC-032)**: document revision approval, BUSINESS_RULE parameter publish, assignment of roles holding a business-approval permission; route **DECIDED (DEC-048)**: role + unit scope only in PHASE_01 (`route_kind = ROLE_UNIT_SCOPE`) |
| PENDING | APPROVED | `approveRequest` | decider ≠ requester (403 `SELF_APPROVAL_FORBIDDEN`); decider in the resolved route and holds `platform.workflow.approval.decide` in scope; technical-admin roles never qualify (DEC-003); `resource_revision` equals the request revision; MFA step-up; one-time |
| PENDING | REJECTED | `rejectRequest` | same decider rules; note mandatory |
| PENDING | WITHDRAWN | `withdrawRequest` by the requester, or the owning workflow is cancelled | — |
| PENDING | SUPERSEDED | system: the resource got a new revision | approval never carries over to a new revision |
| PENDING | EXPIRED | system at `expires_at` | expiry period **DECIDED (DEC-032)**: 30 days (`approval_request_expiry_days`; `expires_at` NOT NULL) |

Terminal: all except PENDING. Single-person deadlock (requester is the only eligible approver, e.g. the owner):
the request stays PENDING; **DECIDED (DEC-032, D1)**: never self-approved; an emergency approval needs a later decision. Never auto-approve.

### 4.5 WorkflowInstance and cancellation
| From | To | Trigger | Guards / effects |
|---|---|---|---|
| — | RUNNING | owning use case starts a definition | definition ACTIVE; instance pins the definition version |
| RUNNING | WAITING | step waits for a task/approval | — |
| WAITING | RUNNING | the awaited task CLOSED / approval decided | — |
| RUNNING, WAITING | COMPLETED | last step done | — |
| RUNNING, WAITING | CANCEL_REQUESTED | `cancelWorkflowInstance` | reason; `platform.workflow.instance.cancel` in scope; MFA step-up |
| CANCEL_REQUESTED | COMPENSATING | definition has compensation steps for completed steps | in the same transaction: PENDING approvals → WITHDRAWN, open tasks → CANCELLED |
| CANCEL_REQUESTED, COMPENSATING | CANCELLED | no (more) compensation | completed side effects are reversed only by compensation steps (new records), never by deleting rows |
| RUNNING, WAITING, COMPENSATING | FAILED | unrecoverable error | failure + partial compensation recorded; visible on page 36; manual resolution task created |

PHASE_01 ships no business workflow definition; definitions for module flows arrive with their phases. The
cancellation machine is implemented and tested with a synthetic test-only definition.

### 4.6 Document revision and upload quarantine (SEC-03)
Scan status (file safety), independent of the approval status:

| From | To | Trigger | Guards |
|---|---|---|---|
| — | QUARANTINED | `uploadDocumentRevision` | stored under a random key in private storage, sha256 computed server-side, never executed/rendered; **DECIDED (DEC-053)**: PDF, PNG, JPG, DXF, XLSX without macros (never XLSM/DOCM/EXE/scripts), max 25 MB (`document_upload_max_bytes`), encrypted server folder |
| QUARANTINED | SCANNING | scanner job picks it up | scanner **DECIDED (DEC-053)**: ClamAV in an isolated container on the same server + magic bytes; scanner unavailable → stays QUARANTINED (never auto-CLEAN) |
| SCANNING | CLEAN | scanner verdict clean + magic-bytes type matches the allowlist | — |
| SCANNING | REJECTED | malware/type mismatch/parser bomb | finding stored (no file content in the finding); file bytes purged after 30 days of quarantine, metadata + hash kept (DEC-053) |

Revision status (business approval):

| From | To | Trigger | Guards |
|---|---|---|---|
| — | WORKING | upload accepted | — |
| WORKING | IN_REVIEW | `submitDocumentRevision` | scan_status CLEAN |
| IN_REVIEW | APPROVED | `approveDocumentRevision` (raises/uses §4.4) | approver ≠ uploader; MFA step-up; maker-checker **DECIDED (DEC-032)**; approvers = `document_approver` role in scope (DEC-049) |
| IN_REVIEW | REJECTED | `rejectDocumentRevision` | reason |
| WORKING | REJECTED | system when scan REJECTED | — |
| APPROVED | SUPERSEDED | system when a newer revision of the same document is APPROVED | approved bytes and metadata immutable |

Download (`downloadDocumentRevision`) only when scan_status = CLEAN; otherwise 409 `FILE_NOT_RELEASED`.

### 4.7 Job run (page 36; Gate-1 "Job kill تحت مجوز و دلیل")
| From | To | Trigger | Guards |
|---|---|---|---|
| — | QUEUED | system / owning use case | unique task key (idempotent enqueue) |
| QUEUED | RUNNING | worker start | — |
| RUNNING | SUCCEEDED / FAILED | worker end | error_code only, no exception text |
| QUEUED | CANCELLED | `requestJobCancel` before start | as below |
| RUNNING | CANCEL_REQUESTED | `requestJobCancel` | `platform.ops.job.cancel`; reason (≥ 3 chars); MFA step-up; job type `cancellable` and not `protected` (else 409 `JOB_PROTECTED`) |
| CANCEL_REQUESTED | CANCELLED | job reaches its next checkpoint and stops safely | — |
| CANCEL_REQUESTED | SUCCEEDED / FAILED | job ended before a checkpoint | outcome recorded as "cancel too late" |

Force kill: not in the contract; **BLOCKED (DEC-024)**, PHASE_11 (SEC-02). Protected types (migrations,
restore, backup) are seeded `protected=true`; the complete protected list is DEC-024. A retry is a new run
(new `job_id`), not a transition.

### 4.8 Role and RoleAssignment
| Machine | Transitions | Guards |
|---|---|---|
| Role | DRAFT → ACTIVE → RETIRED (DB-enforced since 01.2 rework, REV-0105: no other move; RETIRED terminal; kind/matrix_version frozen after DRAFT) | ACTIVE only if the permission set is in the approved matrix **DECIDED (DEC-049, v1.0)**; TECHNICAL roles never contain business-approval permissions (DEC-003); RETIRED requires no ACTIVE assignment |
| RoleAssignment | — → ACTIVE, or — → PENDING_APPROVAL → ACTIVE / REVOKED; ACTIVE → EXPIRED (system at `valid_to`); ACTIVE → REVOKED (`revokeRoleAssignment`, reason) | role ACTIVE; reason; self-assignment allowed only explicitly and always flagged (DEC-003); second approver **DECIDED (DEC-032)**: roles holding a business-approval permission wait PENDING_APPROVAL until a second eligible person approves (DB guard `ck_role_assignment_second_approval`) |

### 4.9 Parameter value revision (page 42)
`DRAFT → PENDING_APPROVAL → PUBLISHED | REJECTED`; `PUBLISHED → SUPERSEDED` (a newer revision becomes
effective). TECHNICAL parameters: DEC-032 requires maker-checker only for BUSINESS_RULE publish, so TECHNICAL publish has no
second person. OWNER_POLICY values (seeded DEC-048..054 values): proposed and published by the owner alone,
only by a holder of `owner_admin`, with reason, MFA step-up and audit (Q-0103, employer answer 2026-11-05). BUSINESS_RULE
parameters: publish **BLOCKED** by their own `decision_id` (e.g. DEC-016 thresholds) until that decision is
APPROVED. History is never rewritten; `effective_from` in the past is refused (TECH).

### 4.10 Org unit / position (effective-dated)
`ACTIVE → INACTIVE` (deactivate with effective date - never back-dated: `effective_from >= now - 60 s`, the
60 s being a TECHNICAL clock tolerance; a late change records the real date only in the audit reason
(employer answer 2026-11-05, REV-0107); unit must have no ACTIVE position; position must have no
current holder). `moveOrgUnit` closes the current parent link and opens a new one at `effective_from` (acyclic
check). **DECIDED (DEC-048)**: unit types COMPANY/DEPARTMENT/SECTION/LINE (admin may add), max depth 6, one
PRIMARY position per person + ACTING with an end date, reports-to between positions, edited by the owner/admin
only in PHASE_01, history with effective dates. No transition grants a permission.

### 4.11 Unspecified (ask the owner, do not assume)
Reopen of a DONE task; SLA clocks; delegation of approvals during absence (out of office); emergency access
(break-glass) **DECIDED (DEC-054)**: console recovery command now (audited), sealed emergency account before
production (schema flag + usage record in 01.2, no API); notification channels outside the app.

### 4.12 Open questions raised by 01.2 (not decided; the engine refuses, it does not guess)
| ID | Question | Proposed safe behaviour for 01.3 until the employer answers (proposal only) |
|---|---|---|
| Q-0101 | DEC-051 "max 3 concurrent sessions": refuse the 4th login, or end the oldest session? | **ANSWERED 2026-11-05**: end the oldest session automatically, audited (`session_limit_exceeded_action`) |
| Q-0102 | DEC-051 gives operators idle 8 h but no absolute session limit | **ANSWERED 2026-11-05**: 12 h (`session_operator_absolute_hours`) |
| Q-0103 | Does publishing a changed OWNER_POLICY value (e.g. lockout threshold) need a second person? | **ANSWERED 2026-11-05**: no second person; only a holder of `owner_admin` proposes/publishes, with reason, MFA step-up and audit (DB: `ck_parameter_value_owner_policy`; MFA/audit in 01.3/01.4) |
| Q-0104 | DEC-053 "25 مگابایت": 25 000 000 or 26 214 400 bytes? | **ANSWERED 2026-11-05**: 26 214 400 bytes (binary, as Windows shows it) |
| Q-0105 | Password history depth for the 90-day rotation (how many previous passwords are refused) | **ANSWERED 2026-11-05**: the last 5 passwords are refused (`password_history_reuse_depth`) |
| Q-0106 | May a position have several PRIMARY holders at once (e.g. many operators in one position)? | **ANSWERED 2026-11-05**: yes, up to `platform_position.primary_capacity` (default 1; unit-head positions always 1); one PRIMARY position per person stays |

All 01.2 questions Q-0101..Q-0106 are answered (employer, 2026-11-05).


### 4.13 Implemented by the 01.3 engine (2026-11-05)
All machines of 4.1-4.10 are implemented as `engine.state.StateMachine` definitions in their service modules
(`identity/auth.py` USER, `identity/sessions.py` SESSION, `workflow/tasks.py`, `workflow/approvals.py`,
`workflow/instances.py`, `documents/service.py` revision + scan, `jobs/service.py`, `identity/roles.py`,
`params/service.py`) and tested pair by pair. Engine-level additions and interpretations (CREATED -> LOCKED,
SCANNING -> QUARANTINED when the scanner is unavailable, QUEUED -> CANCELLED, login MFA role list, "own unit")
are listed in `docs/engine/PHASE01_ENGINE.md` section 3. REV-0109 (employer 2026-11-05): person-to-position
assignments are never back-dated either (migration 0011).

## 5. PHASE_02 machines (02.1, PROPOSED — engine in 02.3)

Sources: `STATE_EVENT_AND_API_CONTRACT.md` (CustomerPO), §2 above, CONFLICTS C-47…C-76, `DATA_TABLE.md` PHASE_02.
Rules for every machine: transitions run in ONE transaction with the audit record and the outbox event (UnitOfWork,
00.3); every action endpoint needs `Idempotency-Key` + `If-Match` (row version); an action that is not listed is
409 `STATE_TRANSITION_NOT_ALLOWED`; a guard whose rule is not approved is 409 `RULE_NOT_APPROVED` with its
`decision_id`; nobody approves their own request (DEC-032 pattern, `SELF_APPROVAL_FORBIDDEN`). Permission ids are
the proposals of `docs/api/openapi-draft.yaml` 0.7.0-draft; no role holds them before **DEC-057**.

### 5.1 CustomerOrder (PO header)
| From | Action (operation) | To | Guard | Event |
|---|---|---|---|---|
| — | `createCustomerOrder` | DRAFT | customer ACTIVE; `order_no` generated by the system (technical sequence, not the serial) | `CustomerOrderDrafted` (new, proposed) |
| DRAFT | `updateCustomerOrder`, `addCustomerOrderLine`, `updateCustomerOrderLine`, `removeCustomerOrderLine` | DRAFT | edits only in DRAFT | `CustomerOrderDraftChanged` (new) |
| DRAFT | `validateCustomerOrder` | VALIDATED | ≥ 1 line; every line has an ACTIVE style revision, quantity > 0, uom of the product type (DEC-058, DB trigger 0020); product code (if given) passes `validateProductCode`; duplicate PO number warning acknowledged | `CustomerOrderValidated` (new) |
| VALIDATED | `reopenCustomerOrder` | DRAFT | reason | `CustomerOrderReopened` (new) |
| VALIDATED | `confirmCustomerOrder` | CONFIRMED | **DEC-057** (who confirms); writes `CustomerOrderVersion` v1; serial allocation per line: at confirmation or separately = **DEC-006 q.2** | `CustomerOrderConfirmed` (handoff catalogue) |
| CONFIRMED | `releaseCustomerOrderToPlan` | RELEASED_TO_PLAN | every non-cancelled line has a serial (if DEC-006 answers "serial mandatory"); **DEC-057** (planning role); consumer is PHASE_05 | `CustomerOrderReleasedToPlan` (new) |
| DRAFT, VALIDATED | `cancelCustomerOrder` | CANCELLED | reason; nothing allocated yet | `CustomerOrderCancelled` (new) |
| CONFIRMED, RELEASED_TO_PLAN | change request `CANCEL_ORDER` APPLIED | CANCELLED | **DEC-059** (allowed? WIP disposition is PHASE_05/07) | `CustomerOrderChanged` + `CustomerOrderCancelled` |
| CONFIRMED, RELEASED_TO_PLAN | change request `HOLD` APPLIED | ON_HOLD | reason; **DEC-059** (who may hold; PAUSED vs ON_HOLD meaning) | `CustomerOrderChanged` |
| ON_HOLD / PAUSED | change request `RESUME` APPLIED | the state before the hold | **DEC-059** (exit rule; the contract does not define it) | `CustomerOrderChanged` |
| RELEASED_TO_PLAN | (PHASE_07/09) | PARTIAL_FULFILLED → FULFILLED → CLOSED | written only by later phases; FULFILLED → CLOSED BLOCKED (DEC-020) | — |

Reverse transitions not listed (for example RELEASED_TO_PLAN → CONFIRMED) do not exist until the owner asks for them
(§2 "Unspecified in the contract").

### 5.2 CustomerOrderLine
| From | Action | To | Guard |
|---|---|---|---|
| — | `addCustomerOrderLine` (order DRAFT) or change request `ADD_LINE` APPLIED | OPEN | one style per line; `line_no` = next free number of the order, never re-used |
| OPEN | order confirmed | CONFIRMED | order transition 5.1 |
| CONFIRMED | `allocateSerial` | SERIAL_ALLOCATED | **BLOCKED (DEC-006)**; idempotent; exactly one serial + snapshot v1 (ID-02/03/04) |
| OPEN | `removeCustomerOrderLine` (order DRAFT) | REMOVED | the row stays (history); `line_no` is not re-used |
| CONFIRMED, SERIAL_ALLOCATED | change request `CANCEL_LINE` APPLIED | CANCELLED | **DEC-059**; the serial moves to CANCELLED (5.4), its number is never re-used |
| CONFIRMED, SERIAL_ALLOCATED | change request `QTY_CHANGE` / `DUE_DATE_CHANGE` APPLIED | same state | new order version; new serial snapshot version; **DEC-059** (does a quantity change keep the serial?) |

### 5.3 CodeRuleRevision (product_code namespace)
| From | Action | To | Guard |
|---|---|---|---|
| — | `createCodeRuleRevision` | DRAFT | **BLOCKED (DEC-005)**: the `rule_spec` schema does not exist before the extraction |
| DRAFT | `submitCodeRuleRevision` | IN_REVIEW | `source_workbook_sha256` = registered v2 hash (DEC-037); ≥ 20 golden cases per covered family (Gate) all reproduce; creates an approval request |
| IN_REVIEW | `approveCodeRuleRevision` | APPROVED | approver ≠ maker (DEC-032); MFA step-up; the approver role is **DEC-057**; DEC-005 must be APPROVED |
| IN_REVIEW | `rejectCodeRuleRevision` | REJECTED | reason; a correction is a new revision (never an edit of the rejected one) |
| APPROVED | `activateCodeRuleRevision` | ACTIVE | at most one ACTIVE revision per covered class; the previous one becomes RETIRED in the same transaction |
| ACTIVE | superseded by a newer ACTIVE revision | RETIRED | codes issued under it keep their `rule_revision_id` |

### 5.4 Serial
| From | Action | To | Guard |
|---|---|---|---|
| — | `allocateSerial` | ALLOCATED | **BLOCKED (DEC-006)**; line CONFIRMED; no serial yet; namespace ACTIVE; number from the namespace under a row lock or a DB sequence (never `MAX()+1`); snapshot v1 + outbox `SerialAllocated` in the same transaction |
| ALLOCATED | change request applied | ALLOCATED (new snapshot version) | snapshot versions only grow; old versions immutable |
| ALLOCATED | line cancelled (5.2) | CANCELLED | **DEC-059**; the number is never re-used (INV-02-05) |
| ALLOCATED | production starts (PHASE_07) | IN_PRODUCTION | later phase; listed so the enum is reserved, not implemented in PHASE_02 |
| IN_PRODUCTION | partial/complete delivery (PHASE_09) | PARTIALLY_DELIVERED → DELIVERED → CLOSED | later phases; close rule **BLOCKED (DEC-020)** |

PHASE_02 implements ALLOCATED and CANCELLED only (after DEC-006/DEC-059). The other values are reserved in the
contract enum so later phases add no breaking change.

### 5.5 OrderChangeRequest (page 33, PHASE_02 part per C-61)
| From | Action | To | Guard |
|---|---|---|---|
| — | `createChangeRequest` | DRAFT | order is CONFIRMED / RELEASED_TO_PLAN / ON_HOLD / PAUSED (DRAFT orders are edited directly); `base_order_version` = current version; kind allowed in that state: **DEC-059** |
| DRAFT | `submitChangeRequest` | SUBMITTED | impact computed (PHASE_02 part: lines, serials, snapshots touched; other modules "not available"); creates an approval request; **DECIDED (DEC-059 amendment 2026-11-17, REV-0290)**: at most one SUBMITTED/APPROVED request per order - a second submit is refused (409 `OPEN_CHANGE_REQUEST_EXISTS`) until the first is applied, rejected, withdrawn or expired (order row lock + partial UNIQUE `uq_commercial_cr_one_open_per_order`, migration 0029); `expires_at` = submit + 30 days |
| DRAFT, SUBMITTED | `withdrawChangeRequest` | WITHDRAWN | requester only; reason |
| SUBMITTED | `decideChangeRequest` (approve) | APPROVED | approver ≠ requester; approver role: **DEC-057**; kinds allowed: **DEC-059** |
| SUBMITTED | `decideChangeRequest` (reject) | REJECTED | reason |
| APPROVED | `applyChangeRequest` | APPLIED | `base_order_version` still current (else 409 `STATE_TRANSITION_NOT_ALLOWED`, re-submit on the new version); writes `CustomerOrderVersion` n+1, new serial snapshots, `CustomerOrderChanged` |
| SUBMITTED, APPROVED | expiry period | EXPIRED | **DECIDED (DEC-059 amendment 2026-11-17, REV-0290)**: 30 days after submit, the same period and mechanism as platform approval requests (DEC-032, parameter `approval_request_expiry_days`): housekeeping job `change_request_expiry_sweep` (system actor, audit + outbox `commercial.change_request.expired`); an overdue request cannot be decided or applied (409 `CHANGE_REQUEST_EXPIRED`) |

ECR/ECO (engineering changes) and WIP/material/cost dispositions are not part of this machine (C-61).

### 5.6 ProductCode registry
| From | Action | To | Guard |
|---|---|---|---|
| — | Rahkaran item import (PHASE_06 source) or legacy evidence | ACTIVE + ERP_MATCHED (Rahkaran) / RESERVED + ERP_PENDING (Planning only) | provenance IMP/LEG; never auto-linked to a style (similarity only suggests) |
| — | `issueProductCode` | RESERVED + ERP_PENDING | **BLOCKED (DEC-005)**: ACTIVE CodeRuleRevision for the class; uniqueness in the namespace (UNIQUE constraint; race → one winner, the other 409); idempotent |
| RESERVED | Rahkaran import shows the same code | ACTIVE + ERP_MATCHED | exact match in the `product_code` namespace only (SOURCE_MAPPING §6) |
| RESERVED | Rahkaran import shows the code with a different description/class | DISPUTED | conflict item raised (`DataConflictRaised`); a human decides |
| ACTIVE | retired in Rahkaran | RETIRED | import evidence; existing serials keep the code |

### 5.7 Not specified — ask the owner, do not assume
- Exits from ON_HOLD/PAUSED and the difference between the two (DEC-059).
- Cancellation after CONFIRMED and what happens to the allocated serial (DEC-059, DEC-006).
- Whether a quantity increase above some size becomes a new line or a new serial (DEC-059 q.4).
- Whether codes are proposed by our system or always created in Rahkaran first (DEC-005 Q-B; C-75).
- Who may confirm an order, release it to planning and approve changes (DEC-057).

### 5.8 Events (outbox) — names for docs/integration/EVENT_CATALOGUE.md in 02.6
From the handoff catalogue: `CustomerOrderConfirmed`, `SerialAllocated`, `CustomerOrderChanged`, `DataConflictRaised`,
`ImportBatchValidated`. Proposed new: `CustomerOrderDrafted`, `CustomerOrderValidated`, `CustomerOrderReleasedToPlan`,
`CustomerOrderCancelled`, `CustomerOrderLineCancelled`, `SerialCancelled`, `ProductCodeReserved`,
`ProductCodeErpMatched`, `CodeRuleRevisionActivated`, `ChangeRequestSubmitted`, `ChangeRequestDecided`.
Payloads carry identifiers and versions only. Customer names stay out of generic payloads; consumers
read the owning API.

### 5.9 02.2 result (DB, migrations 0019-0022)
The machines above are enforced in the database as decided on 2026-11-12 (ERD section 7): order DRAFT ->
VALIDATED -> CONFIRMED (version 1, every line gets its serial in the same transaction) -> RELEASED_TO_PLAN; a single
ON_HOLD resuming to `status_before_hold`; cancel only from DRAFT/VALIDATED, or from CONFIRMED with a version bump
(before release). Line OPEN -> CONFIRMED (with serial) / REMOVED; CONFIRMED -> CANCELLED (serial CANCELLED in the
same transaction). Serial ALLOCATED -> CANCELLED only in PHASE_02. Change request DRAFT -> SUBMITTED -> APPROVED /
REJECTED / WITHDRAWN / EXPIRED -> APPLIED (writes order version base + 1). Code rule DRAFT -> IN_REVIEW -> APPROVED
-> ACTIVE -> RETIRED / REJECTED. Who may act (DEC-057) and the error codes are the 02.3 engine.

### 5.10 02.3 result (domain engine; DEC-005/006/057/058/059 + amendments 2026-11-12)
Engine machines (`engine.state.StateMachine`, tested pair by pair against the lists below and against the DB guards):
`commercial.orders.ORDER_MACHINE` / `LINE_MACHINE`, `commercial.changes.CHANGE_MACHINE`,
`product_identity.codes.CODE_RULE_MACHINE` / `PRODUCT_CODE_MACHINE`, `product_identity.master.MASTER_MACHINE` /
`PARTY_MACHINE` / `STYLE_REVISION_MACHINE`. Refusal reasons: docs/engine/ERROR_CODES.md "PHASE_02 refusal reasons".

**Order** (who: matrix v2.1, PERMISSION_MATRIX_DRAFT section 7)
| From | Action | To | Who | Guard |
|---|---|---|---|---|
| — | `create_order` | DRAFT | commercial_officer | customer ACTIVE; brand of the customer (optional); order type ACTIVE; due >= order date; representative = a name only |
| DRAFT | `update_order`, `add_line`, `update_line`, `remove_line` | DRAFT | commercial_officer | every line edit moves the order ETag; line unit = product type unit; `line_no` never re-used |
| DRAFT | `validate_order` | VALIDATED | commercial_officer | >= 1 OPEN line; customer/brand/type/style/product/revision ACTIVE; duplicate PO number of the same customer acknowledged (`DUPLICATE_PO_NUMBER`) |
| VALIDATED | `reopen_order` | DRAFT | commercial_officer | reason |
| DRAFT, VALIDATED | `cancel_unconfirmed_order` | CANCELLED | commercial_officer | reason; nothing allocated |
| VALIDATED | `confirm_order` | CONFIRMED (v1) | planning_officer, owner | BA + fresh MFA; confirmer ≠ creator; every OPEN line gets its serial in the same unit of work |
| CONFIRMED | `release_order` | RELEASED_TO_PLAN | planning_officer | >= 1 confirmed line |
| CONFIRMED, RELEASED_TO_PLAN | CR `HOLD` applied | ON_HOLD (+1) | CR flow | stores the previous state |
| ON_HOLD | CR `RESUME` applied | stored state (+1) | CR flow | — |
| CONFIRMED, ON_HOLD (stored CONFIRMED) | CR `CANCEL_ORDER` applied | CANCELLED (+1) | CR flow | **amendment 2026-11-12** for ON_HOLD; every line and serial CANCELLED |
| RELEASED_TO_PLAN, ON_HOLD (stored RELEASED) | cancel | — | — | refused `CANCEL_AFTER_RELEASE` until PHASE_05 (C-A) |

**Change request** (`commercial.changes`)
| From | Action | To | Who | Guard |
|---|---|---|---|---|
| — | `create_change_request` | DRAFT / SUBMITTED | commercial_officer, planning_officer | order CONFIRMED / RELEASED / ON_HOLD; base = current version; kind allowed in the order state (below); SUBMITTED only if the order has no other SUBMITTED/APPROVED request (`OPEN_CHANGE_REQUEST_EXISTS`, DEC-059 amendment 2026-11-17) |
| DRAFT | `submit_change_request` | SUBMITTED | the requester | base still current; impact computed; no other open request of the order (`OPEN_CHANGE_REQUEST_EXISTS`); writes `expires_at` |
| DRAFT, SUBMITTED | `withdraw_change_request` | WITHDRAWN | the requester | reason |
| SUBMITTED | `decide_change_request` | APPROVED / REJECTED | commercial_manager, owner | BA + fresh MFA; ≠ requester; ≠ planning approver; a rejection needs a note |
| SUBMITTED, APPROVED (DUE_DATE_CHANGE) | `planning_decide_change_request` approve | (same) | planning_officer | fresh MFA; ≠ requester and ≠ deciding manager (amendment 2026-11-12; DB CHECKs); once |
| SUBMITTED, APPROVED (DUE_DATE_CHANGE) | `planning_decide_change_request` reject (02.4, amendment 2026-11-14) | REJECTED | planning_officer | fresh MFA; a reason (note >= 3); ≠ requester and ≠ deciding manager; not after a planning approval; the old due date stays (DB edge APPROVED -> REJECTED only with `planning_rejected_by`, migration 0025) |
| APPROVED | `apply_change_request` | APPLIED | planning_officer | base still current (`STALE_BASE_VERSION`); kind still allowed (the order may have been released or held since); due-date change needs the planning approval; writes order version n+1 and the next snapshot of every touched serial |
| SUBMITTED, APPROVED | `expire_due` (job `change_request_expiry_sweep`) | EXPIRED | system | `expires_at` (submit + `approval_request_expiry_days` = 30 days) reached (DEC-059 amendment 2026-11-17, REV-0290); a submit on the same order first expires an overdue open request |

Kinds by order state: CONFIRMED - all seven; RELEASED_TO_PLAN - DUE_DATE_CHANGE, HOLD; ON_HOLD (stored CONFIRMED) -
RESUME, CANCEL_ORDER, CANCEL_LINE; ON_HOLD (stored RELEASED) - RESUME, DUE_DATE_CHANGE is **refused** (see open
items). QTY_CHANGE keeps the serial (no new number); ADD_LINE draws a new serial; CANCEL_LINE of every live line is
refused (`LAST_LINE_CANCEL`: use CANCEL_ORDER).

**Code rule / product code** (`product_identity.codes`): DRAFT -> IN_REVIEW (identity.code_rule.manage; >= 20
golden cases per type of the scope, all reproduced) -> APPROVED / REJECTED (identity.code_rule.approve: BA + fresh
MFA, ≠ maker; golden cases marked verified) -> ACTIVE (previous ACTIVE -> RETIRED, same transaction). Issue:
RESERVED / ERP_PENDING (identity.product_code.issue, fresh MFA) only under an ACTIVE revision whose spec this engine
implements and whose scope covers the type, else 409 `RULE_NOT_APPROVED` (DEC-005); one live code per style;
idempotent per key. RESERVED -> ACTIVE / ERP_MATCHED by the Rahkaran import only (system actor, 02.6).
Style `0000` (DEC-005 amendment 2026-11-13) is legacy only: a legacy code / imported style may carry it (preview
shows `legacy_only: true`), but issue refuses it (`STYLE_0000_LEGACY_ONLY`) and the DB refuses a SYS style or SYS
code with style 0000.

**Interpretations made by 02.3 (conservative; the employer may change them):**
- On a held order, only RESUME and the cancellations are accepted; quantity, due date and new lines are refused
  (`ORDER_ON_HOLD`). **DECIDED** by the employer on 2026-11-14 (DEC-059 amendment): only resume or cancel (cancel
  before release only).
- Cancelling every live line through CANCEL_LINE is refused (`LAST_LINE_CANCEL`); CANCEL_ORDER is the way.
- ~~A due-date planning approval can only approve~~ - superseded 2026-11-14 (DEC-059 amendment): planning
  approves OR rejects (02.4, `decidePlanningChangeRequest`).
- `apply` has no maker-checker of its own (DEC-059 names the applier role only).
- Products and styles are created DRAFT; an order line needs the style, its product and the product type ACTIVE.
  **DECIDED** by the employer on 2026-11-18 (DEC-005 amendment, option A, REV-0293): a style is **activated**
  (`set_style_status` DRAFT -> ACTIVE) and a product code is **issued** (`issue_product_code`) only while the
  style's product is ACTIVE; otherwise 409 `STATE_TRANSITION_NOT_ALLOWED` / `MASTER_NOT_ACTIVE` on
  `product_id` (the product row is locked after the style row). Styles are always created DRAFT, so no create
  path yields an ACTIVE style. Not covered by this rule: the Planning legacy-code registration (02.6, system
  actor) links an imported code to an existing style whatever the product status - it is a registry import, not
  an issue; and existing rows are not changed (a style already ACTIVE under a DRAFT product keeps its state;
  page 4 shows the hint and the order wizard still lists only ACTIVE products).

## 6. PHASE_03 machines (03.1, PROPOSED — engine in 03.3)

Sources: `STATE_EVENT_AND_API_CONTRACT.md` (DieCandidate, TechnicalPackage), `DIE_AND_ENGINEERING_PROCESS.md`,
`die_legacy_audit_v1/TARGET_CONTRACT_FA.md` l.17, catalogue `09_10…` (page 10 six stages, accepted at the sign-off
2026-12-03), `DATA_TABLE.md` PHASE_03 additions, conflicts C-77 … C-103 (`PHASE_03_DISCOVERY.md` §3).
Rules for every machine (same as §5): one transaction with audit + outbox (UnitOfWork); actions need
`Idempotency-Key` + `If-Match`; a transition not listed is 409 `STATE_TRANSITION_NOT_ALLOWED`; a guard whose rule is
not approved is 409 `RULE_NOT_APPROVED` with its `decision_id` (marked **BLOCKED (DEC-xxx)** below); maker ≠ checker
(`SELF_APPROVAL_FORBIDDEN`). Permission ids are the proposals of `openapi-draft.yaml` 0.9.0-draft; no role holds them
before the PHASE_03 permission matrix (N-1). Event names are proposals for `docs/integration/EVENT_CATALOGUE.md`
(03.6); the handoff catalogue names `DieCandidateExtracted`, `DieTrackerLinked`, `TechnicalPackageReleased`.

### 6.1 DXFArtifact and ExtractionRun
| From | Action (operation) | To | Guard | Event |
|---|---|---|---|---|
| — | `registerDxfArtifact` | REGISTERED | document revision CLEAN (SEC-03); same SHA-256 already registered ⇒ the existing artifact is returned (alias added), no new row (C-98, T06) | `DxfArtifactRegistered` (new) |
| REGISTERED | `approveDxfArtifactAsCurrent` | CURRENT_APPROVED | **BLOCKED (DEC-029)**; style revision + purpose set; approver ≠ registrant; the previous CURRENT_APPROVED of the same (style revision, purpose) → SUPERSEDED in the same transaction; never chosen by mtime (T07) | `DxfArtifactApproved` (new) |
| REGISTERED | reject (same permission) | REJECTED | reason | `DxfArtifactRejected` (new) |
| CURRENT_APPROVED | newer artifact approved | SUPERSEDED | automatic, same transaction | — |

ExtractionRun (PHASE_01 job): QUEUED → RUNNING → SUCCEEDED / FAILED / CANCELLED. `startDieExtraction` on an
artifact returns the existing run when (hash, rule version, parser version) already ran (T06). Limits: file size,
entity count, wall time, memory (T14; TECHNICAL DEFAULT values set in 03.3, not business rules). FAILED keeps the
error code; nothing partial is published (T12: candidates are written only in the final transaction of a
SUCCEEDED run). A DXF without ACI=1 entities is SUCCEEDED with 0 candidates and warning `NO_ACI1_ENTITY` (T03).
Event `DieCandidateExtracted` (handoff) per run (count + run id, never geometry).

### 6.2 DieCandidate
| From | Action | To | Guard |
|---|---|---|---|
| — | extraction run SUCCEEDED | EXTRACTED | rule `LEGACY_ACI1_V1` (C-77); a group with too little text/geometry gets a warning and stays for human review (T04) |
| EXTRACTED, NEEDS_INFO | `triageDieCandidate` REJECT | REJECTED | reason |
| EXTRACTED, NEEDS_INFO | `triageDieCandidate` NEEDS_INFO | NEEDS_INFO | reason |
| EXTRACTED, NEEDS_INFO | `triageDieCandidate` MATCH_EXISTING | TRIAGED | `die_id` of an existing die; the similar-die list was fetched for this candidate (DIE-07); suggestion only, never a merge (DIE-02) |
| EXTRACTED, NEEDS_INFO | `triageDieCandidate` PROPOSE_NEW | TRIAGED | creates / links a DRAFT die (`createDie` with `from_candidate_id`) |
| TRIAGED | `linkDieCandidateToTracker` | LINKED_TO_TRACKER | **BLOCKED (DEC-007)** |
| LINKED_TO_TRACKER | die code reserved for the linked die | CODE_PENDING | **BLOCKED (DEC-008)** |
| CODE_PENDING | Rahkaran import shows the code | ERP_MATCHED | **BLOCKED (DEC-008)**; system actor (import) |
| ERP_MATCHED | die revision APPROVED | ENGINEERING_APPROVED | reflects the die (C-78: approval may precede the code; the order is confirmed in DEC-007) |
| ENGINEERING_APPROVED | first copy of the die AVAILABLE with fit confirmed | TOOL_READY | reflects the toolroom (projection event) |

Candidate states from LINKED_TO_TRACKER on mirror the die; they are kept because the handoff machine names them.
Geometry, handles and raw text never change after EXTRACTED.

### 6.3 Die, DieRevision, DieCode, DieCompatibility
**Die**: DRAFT → ACTIVE (first revision APPROVED) → RETIRED (reason; no open fabrication request; copies stay in the
toolroom history). DISPUTED = imported identity with conflicting tracker rows (C-81), leaves DISPUTED only by an
engineering decision recorded with reason (after DEC-008).

**Tool revision machine** (die, cliche, jig, skiving revisions; ENG-03):
| From | Action | To | Guard |
|---|---|---|---|
| — | `create…Revision` | DRAFT | parent = the current APPROVED revision (if any); change reason ≥ 3 characters; an APPROVED parent stays untouched |
| DRAFT | `submit…Revision` | SUBMITTED | required fields (die: DXF artifact; jig: jig + pattern DXF; skiving: ≥ 1 region, unique sequence) |
| SUBMITTED | `approve…Revision` | APPROVED | approver ≠ maker; fresh MFA; the previous APPROVED → SUPERSEDED in the same transaction; parent becomes ACTIVE |
| SUBMITTED | `reject…Revision` | REJECTED | reason; a correction is a new revision |
| APPROVED | newer revision approved | SUPERSEDED | automatic |

An APPROVED revision referenced by a RELEASED package (or by a serial in a later phase) changes only through an ECR
(§6.6).

**DieCode** (registry, mirrors the PHASE_02 product code, §5.6): imported codes are ACTIVE/ERP_MATCHED or DISPUTED
(LEG/IMP); `issueDieCode` RESERVED / ERP_PENDING is **BLOCKED (DEC-007, DEC-008)**; RESERVED → ACTIVE / ERP_MATCHED
by a Rahkaran import only (system actor, PHASE_06/12 import, DEC-030); a code differing from the Rahkaran description
opens a conflict item, no automatic correction (DIE-08, T09).

**DieCompatibility**: PROPOSED → APPROVED / REJECTED (approver ≠ proposer) → WITHDRAWN.

### 6.4 Cliche, ClicheRevision, ClicheConflict
**Cliche**: IMPORTED_UNVERIFIED (legacy row) → ACTIVE (engineering confirms with a first APPROVED revision) →
RETIRED. Import of a code that already exists with different dimensions/brand ⇒ every variant DISPUTED + one OPEN
`ClicheConflict` (ENG-04). DRAFT = created in the system (`createCliche`); a system-created code equal to an existing
one is refused (`CLICHE_CODE_CONFLICT`) unless DEC-009 decides otherwise.

**ClicheRevision**: the tool revision machine (§6.3) for engineering; then the customer artwork approval:
| From (customer_approval) | Action | To | Guard |
|---|---|---|---|
| NOT_REQUESTED | revision APPROVED by engineering | PENDING | automatic |
| PENDING | `recordClicheCustomerApproval` APPROVE | APPROVED | Commercial permission (C-88); fresh MFA; decider ≠ engineering approver; evidence document optional |
| PENDING | `recordClicheCustomerApproval` REJECT | REJECTED | reason; a new revision is needed |

Page 12 stages: identify need → engineering review → commercial approval → fabrication/supply → toolroom receipt →
ready for use. A cliche is usable in a package / fabrication request only if not DISPUTED, engineering APPROVED and
customer APPROVED.

**ClicheConflict**: OPEN → RESOLVED / DISMISSED via `resolveClicheConflict` — **BLOCKED (DEC-009)**; resolver ≠
raiser; outcomes (proposal): KEEP_AS_SEPARATE (second cliche gets a distinct code), ONE_IS_CORRECT (others →
RETIRED with reason), DATA_ERROR (source correction recorded, re-import applies it). Never an automatic merge.

### 6.5 Jig and SkivingPlan
Jig / skiving plan: DRAFT → ACTIVE (first revision APPROVED) → REVIEW_REQUIRED (the CURRENT_APPROVED pattern DXF of
the style revision changed after the revision was approved; set by the engine on `DxfArtifactApproved`, 13_20 QA
l.14 and "لیویس روی الگوی جدید دوباره ارزیابی شود") → ACTIVE (new revision approved) → RETIRED. Revisions use §6.3.
No simulator/validator result approves a revision (DIE_AND_ENGINEERING "مقر و لیویس").

### 6.6 EngineeringChangeRequest (EngineeringRevision after approval / release, C-94)
| From | Action | To | Guard |
|---|---|---|---|
| — | `createEngineeringChange` | DRAFT | target is an APPROVED revision or a RELEASED package; one open ECR per target |
| DRAFT | `submitEngineeringChange` | SUBMITTED | impact computed: serials / packages referencing the target (identity data); material / WIP / order impact `NOT_AVAILABLE_IN_PHASE_03` (PHASE_05+) |
| DRAFT, SUBMITTED | withdraw (requester) | WITHDRAWN | reason |
| SUBMITTED | `decideEngineeringChange` APPROVE | APPROVED | decider ≠ requester; fresh MFA |
| SUBMITTED | `decideEngineeringChange` REJECT | REJECTED | reason |
| APPROVED | the new revision / package revision that implements it is approved | IMPLEMENTED | link to the new revision; the old one is never edited |

Effectivity on running serials (which serials switch to the new revision) is PHASE_05/07; PHASE_03 only records the
proposed effectivity text (DIE-06 needs it at approval time; the decision of effect is later).

### 6.7 TechnicalPackage / Release (page 17)
| From | Action | To | Guard |
|---|---|---|---|
| — | `createTechnicalPackage` | DRAFT | style revision; items reference revisions (pattern DXF, die set, cliche, jig, skiving; BOM/OPC/quality spec as `NOT_AVAILABLE_IN_PHASE_03`) |
| DRAFT | `submitTechnicalPackage` | UNDER_REVIEW | `checkTechnicalPackage` has no blocking problem except the PHASE_04 items; items frozen |
| UNDER_REVIEW | `approveTechnicalPackage` | APPROVED | approver ≠ maker; fresh MFA |
| UNDER_REVIEW | `rejectTechnicalPackage` | REJECTED | reason; a new package revision is created (never edit) |
| APPROVED | `releaseTechnicalPackage` | RELEASED | **BLOCKED (dependency PHASE_04)**: all items APPROVED and compatible incl. BOM/OPC (C-92); tooling-only release only if N-2 decides so; previous RELEASED of the style revision → SUPERSEDED, same transaction; event `TechnicalPackageReleased` |
| RELEASED | newer package released | SUPERSEDED | automatic |

### 6.8 ToolFabricationRequest (page 10, six stages)
| From | Action | To | Owner | Guard |
|---|---|---|---|---|
| — | `createToolFabricationRequest` | NEED_DRAFT | Engineering | tool revision APPROVED (`DIE_REVISION_NOT_APPROVED`); similar-tool check note (DIE-07); no other open request for (tool, need type) (`OPEN_FABRICATION_REQUEST_EXISTS`, SUP-01); cliche not DISPUTED and customer APPROVED |
| NEED_DRAFT | `approveToolFabricationRequest` APPROVE | NEED_APPROVED | Engineering approver | approver ≠ requester; fresh MFA |
| NEED_APPROVED | `acceptToolFabricationRequest` | IN_SUPPLY | Supply | supplier reference (text) |
| IN_SUPPLY | first follow-up / promise | IN_FABRICATION | Supply | follow-ups and promises are append-only; every new promise keeps the earlier ones (SUP-02) |
| IN_FABRICATION | `announceFabricationReady` | READY_ANNOUNCED | Supply | not a receipt (SUP-03) |
| IN_FABRICATION, READY_ANNOUNCED | `recordToolReceipt` (part) | PARTIALLY_RECEIVED | Toolroom | received + quarantined ≤ quantity (SUP-04) |
| IN_FABRICATION, READY_ANNOUNCED, PARTIALLY_RECEIVED | `recordToolReceipt` (rest) | RECEIVED | Toolroom | defective copies QUARANTINED, not counted as ready (SUP-05) |
| RECEIVED | `confirmToolFit` for the received copies | READY_FOR_USE | Engineering | at least the requested quantity AVAILABLE with fit confirmed |
| NEED_DRAFT … READY_ANNOUNCED | `cancelToolFabricationRequest` | CANCELLED | Engineering (requester / approver) | reason; not after a receipt |

Supply can never edit the technical revision (SUP-06 → 403). "At risk" (KPI) = latest promise date past and nothing
received — PROPOSED (N-6). The Rahkaran purchase document link (`rahkaran_document_ref`) is LATER (PHASE_06/12).

### 6.9 ToolInstance (toolroom, ENG-05)
| From | Action | To | Guard |
|---|---|---|---|
| — | `recordToolReceipt` | AVAILABLE or QUARANTINED | toolroom role; location required |
| QUARANTINED | `setToolCondition` | AVAILABLE / UNDER_REPAIR / SCRAPPED | inspection reason |
| AVAILABLE | `moveToolInstance` ISSUE | ISSUED | serial id; the copy is not ISSUED elsewhere (one place at a time) |
| ISSUED | `moveToolInstance` RETURN | AVAILABLE / UNDER_REPAIR | condition on return |
| AVAILABLE | `moveToolInstance` MOVE | AVAILABLE | new location |
| any but SCRAPPED | `setToolCondition` MISSING | MISSING | reason |
| MISSING | `setToolCondition` AVAILABLE | AVAILABLE | **toolroom physical count only**; engineering is refused (`TOOL_LOCATION_TOOLROOM_ONLY`, DIE-05) |
| UNDER_REPAIR | `setToolCondition` | AVAILABLE / SCRAPPED | reason |

Engineering sees copies only through `listToolLocations` (projection with `as_of`); it requests a physical check by
a PHASE_01 task (C-101). `confirmToolFit` sets `fit_confirmed` on a copy (engineering), never its location/condition.

### 6.10 Not specified — ask the owner, do not assume
- Whether a REJECTED DXF artifact may later be approved (assumed: no; register again is impossible for the same hash,
  so the engine needs an explicit "reopen" if wanted).
- Whether retiring a die retires its code in the registry (assumed: no; the code stays ACTIVE in Rahkaran).
- Who may cancel a fabrication request after Supply accepted it (assumed: engineering approver with a note to Supply).
- Effectivity rules of an ECR on running serials (PHASE_05/07).

### 6.11 03.2 result (DB, migrations 0030-0033)
The allowed edges of every PHASE_03 status column are listed in migration 0031 (`LIFECYCLES`, trigger
`phase03_state_guard`, message `ck_<table>_lifecycle`); terminal states are immutable. Differences from the 03.1
proposal, by the decisions of 2026-12-07: DXF REGISTERED -> CURRENT_APPROVED / REJECTED, CURRENT_APPROVED ->
SUPERSEDED (the previous current one in the same transaction, DEC-029; no maker-checker). Die code RESERVED ->
CONFIRMED / CANCELLED for system codes (only under an ACTIVE rule revision, else `RULE_NOT_APPROVED`, DEC-008);
legacy codes LEGACY <-> DISPUTED, never corrected. Die-code rule revision DRAFT -> ACTIVE (complete golden run,
another user) -> RETIRED. Tracker link SUGGESTED -> CONFIRMED / REJECTED, CONFIRMED -> REVOKED (DEC-007). Cliche
IMPORTED_UNVERIFIED / DISPUTED / DRAFT -> ACTIVE -> RETIRED; DISPUTED -> IMPORTED_UNVERIFIED when a dispute is
resolved (DEC-009). Customer approval of a cliche revision NOT_REQUESTED -> PENDING -> APPROVED / REJECTED, only
with the Commercial record. Package APPROVED -> RELEASED is in the graph but refused by the release guard until
PHASE_04 (`RULE_NOT_APPROVED`, DEC-063). Tool copy: QUARANTINED / MISSING leave only by an INSPECTION movement
(DEC-064). Who may act (matrix v3.0, DEC-062), audit, outbox and the error codes are the 03.3 engine. Open items of
6.10 are unchanged.

### 6.12 03.3 result (domain engine)
The engine machines (`backend/platform_core/engineering/machines.py`) list exactly the 0031 edges (test
`test_engine_machines_equal_the_0031_db_guard_edges`), so a refused transition is a stable 409
`STATE_TRANSITION_NOT_ALLOWED` / `STATE_NOT_ALLOWED` before the database would refuse it. Who triggers each edge:
DXF register / extraction (`engineering.dxf.import`), approve / reject (`engineering.dxf.approve`, no maker-checker,
DEC-029); extraction QUEUED -> RUNNING -> SUCCEEDED / FAILED by the job runner (system actor) only. Candidate
EXTRACTED / NEEDS_INFO -> TRIAGED / NEEDS_INFO / REJECTED (`engineering.die_candidate.review`), TRIAGED ->
LINKED_TO_TRACKER (registered, DEC-007 C); CODE_PENDING / ERP_MATCHED / ENGINEERING_APPROVED / TOOL_READY mirror the
die (code reserved / confirmed, revision approved, fit confirmed). Die code RESERVED only by
`engineering.die_code.issue` under an ACTIVE rule; CONFIRMED by another holder of the same permission (SoD).
Sequence (REV-0332, live `Sheet3` formula): 1 + earlier first occurrences of the same product number (any T, any
material; a count, not max + 1); first occurrence per (product, material, name) for issued codes and per (product,
name) for imported legacy codes; a (product number, material, name) already in the register is never re-issued
by a plain reserve (`DIE_CODE_IN_REGISTRY`). DEC-008 amendment 2026-12-08 (REV-0335): a CANCELLED code stays
CANCELLED (terminal); its die gets the code again only by the explicit re-issue of `engineering.die_code.issue`
(engineering_approver) with a mandatory reason - a NEW RESERVED row with the same code and `reissue_of` = the
cancelled row (one re-issue per cancelled row; the live formula must still give that code; DB guard 0035: never
two non-cancelled rows with one code, a repeated code only as the linked re-issue of the same die and key); the
re-issued row then follows RESERVED -> CONFIRMED / CANCELLED with confirmer != re-issuer; issues for one product number are serialised by an advisory lock. Die names are keyed as
the formula's COUNTIFS / MATCH compare them (REV-0333): exact text, case-insensitive; ي/ی, ك/ک, ZWNJ and extra spaces
are different names for the sequence (folding is for display / search / candidate matching only).
Revisions: SUBMITTED -> APPROVED by `<kind>.approve` (not the maker); the previous APPROVED -> SUPERSEDED in the same
transaction; a stale parent is refused (`STALE_PARENT`). Cliche conflict OPEN -> RESOLVED only with
KEEP_AS_SEPARATE (DEC-009 A); other resolutions and DISMISSED are `RULE_NOT_APPROVED`. ECR APPROVED -> IMPLEMENTED
only by the approval of the next revision of its target. Package APPROVED -> RELEASED always refused
(`PACKAGE_RELEASE_BLOCKED`, DEC-063). Fabrication: stages 1-2 Engineering, 3-4 Supply, 5 toolroom receipt
(PARTIALLY_RECEIVED / RECEIVED from the receipt totals), 6 Engineering fit -> READY_FOR_USE. Tool copy condition
changes only by a toolroom inspection; MOVE / ISSUE / RETURN by the toolroom keeper (DEC-064).

## 7. PHASE_04 machines (04.1, PROPOSED — engine in 04.3)

Sources: `STATE_EVENT_AND_API_CONTRACT.md` l.11 (TimeStandard), `time_capacity_v1/02_TIME_STUDY_STANDARD_FA.md`
"مدیریت قطعیت", `13_20…/DATA_MODEL.md` rules 1, 4, 5, `05_06…/DATA_MODEL.md` l.5, 12, 18, `DATA_TABLE.md` PHASE_04
additions, conflicts C-104 … C-145 (`PHASE_04_DISCOVERY.md` §3).
Rules for every machine (same as §5/§6): one transaction with audit + outbox; actions need `Idempotency-Key` +
`If-Match`; a transition not listed is 409 `STATE_TRANSITION_NOT_ALLOWED`; a guard whose rule is not approved is 409
`RULE_NOT_APPROVED` with its `decision_id` (marked **BLOCKED (DEC-xxx)**; for new proposals **BLOCKED (N-x)** until
the orchestrator registers the decision); maker ≠ checker (`SELF_APPROVAL_FORBIDDEN`). Permission ids are the
proposals of `openapi-draft.yaml` 0.11.0-draft (PERMISSION_MATRIX_DRAFT §12, N-1); no role holds them before the
matrix decision. Event names are proposals for `docs/integration/EVENT_CATALOGUE.md` (04.6); the handoff names
`TechnicalPackageReleased`, `TimeStandardApproved`, `TimeStudyCreated`, `ObservationFinalized`,
`TimeStandardPublished`, `TimeStandardSuperseded`, `StandardInvalidatedByECO` (`TC/04`).

### 7.1 BOMRevision (page 15)
| From | Action (operation) | To | Guard | Event |
|---|---|---|---|---|
| — | `createBomRevision` | DRAFT | style revision exists; origin MANUAL / COPY (source revision readable) / LEGACY_IMPORT (applied import); output UOM from the product type (DEC-058) | `BomRevisionCreated` |
| DRAFT | nodes / lines edits (`createBomNode`, `updateBomLine`, `reorderBomLines`, `remove…`) | DRAFT | If-Match on the revision; one root node | — |
| DRAFT | `submitBomRevision` | SUBMITTED | `validateBomRevision` has no blocking problem: every line RESOLVED, `net_qty` not NULL, `waste_source` ≠ UNKNOWN (**BLOCKED (DEC-031)** for RULE sources until a rule is approved), no code/name conflict, units convertible to the material base unit (INV-04-08), parts with an APPROVED compatible die when they are cut parts; tree valid | `BomRevisionSubmitted` |
| SUBMITTED | `approveBomRevision` | APPROVED | approver ≠ maker; fresh MFA; the previous APPROVED of the style revision → SUPERSEDED in the same transaction; PROPOSED_IMPORT / PROPOSED_DXF lines become approved values only by this act | `BomRevisionApproved` |
| SUBMITTED | `rejectBomRevision` | REJECTED | reason | `BomRevisionRejected` |
| APPROVED | a newer revision approved | SUPERSEDED | automatic | — |

A change after the BOM is part of a RELEASED package needs an ECR (target BOM_REVISION, C-141); the new revision
references the ECR.

### 7.2 OPCRevision (page 16) and OperationTemplate
| From | Action | To | Guard | Event |
|---|---|---|---|---|
| — | `createOpcRevision` | DRAFT | style revision; optional copy from templates (provenance kept) or a previous revision | `OpcRevisionCreated` |
| DRAFT | operations / dependencies / resource requirements edits | DRAFT | edges inside the revision; no self edge | — |
| DRAFT | `submitOpcRevision` | SUBMITTED | `validateOpcGraph`: acyclic (`OPC_DEPENDENCY_CYCLE`, OPC-01), every operation reachable, alternative groups well formed, WAIT operations have no person requirement, tool requirements reference APPROVED PHASE_03 revisions, no line instance (C-111) | `OpcRevisionSubmitted` |
| SUBMITTED | `approveOpcRevision` | APPROVED | **BLOCKED (DEC-010)**; re-validates the graph; approver ≠ maker; fresh MFA; SHOE family: explicit route confirmation flag (DEC-010 proposal a); previous APPROVED → SUPERSEDED | `OpcRevisionApproved` |
| SUBMITTED | `rejectOpcRevision` | REJECTED | reason | — |
| APPROVED | newer approved | SUPERSEDED | automatic; published standards of the old revision get `revalidation_required` (C-142) | `StandardInvalidatedByECO` (per standard) |

OperationTemplate: DRAFT → APPROVED (`approveOperationTemplate`, **BLOCKED (DEC-010)**) → SUPERSEDED. Seeded
templates from `ENGINE_CONTRACT.json` stay DRAFT with their provenance until DEC-010 says otherwise.

### 7.3 WasteRule revision
DRAFT → SUBMITTED → APPROVED (`approveWasteRule`, **BLOCKED (DEC-031)**, approver ≠ maker, MFA) → SUPERSEDED;
REJECTED with reason.

### 7.4 Material alias and UOM conversion (steward)
MaterialAlias: PROPOSED → APPROVED / REJECTED (`approveMaterialAlias` / `rejectMaterialAlias`, decider ≠ proposer;
an APPROVED alias text maps to exactly one material). UomConversion: PROPOSED → APPROVED (decider ≠ proposer) →
RETIRED (new factor = new row). MaterialItem status changes only by an import (IMPORTED_UNVERIFIED / ACTIVE /
DISPUTED / RETIRED); no HTTP edit of identity (N-3).

### 7.5 TimeStudy
| From | Action | To | Guard |
|---|---|---|---|
| — | `createTimeStudy` | STUDY_PLANNED | operation of an OPC revision (DRAFT or APPROVED); observation type; output UOM; observers named |
| STUDY_PLANNED | `startTimeStudy` | COLLECTING | owner or observer |
| COLLECTING | `recordTimeObservation` | COLLECTING | observer of this study only; TC/02 step 4 checks (end > start, no negative time, good + scrap ≤ input, operator count = number of person entries); idempotent per key |
| COLLECTING | `closeTimeStudy` | CLOSED | owner; no further observations |
| STUDY_PLANNED, COLLECTING | `cancelTimeStudy` (same permission) | CANCELLED | reason; observations kept |

Observation exclusion (TC04): `flagTimeObservationAnomaly` (observer: anomaly flag + reason, `exclusion = REQUESTED`)
→ `decideObservationExclusion` (approver ≠ observer: APPROVED / REJECTED). Corrections (`correctTimeObservation`) add a
row; the raw row never changes.

Note (04.3, REV-0422 — conservative engine default, the employer may relax it): an exclusion request
(`flagTimeObservationAnomaly` with an exclusion request) and an exclusion decision are accepted only while the study is
COLLECTING. After CLOSED the engine refuses both with `STATE_TRANSITION_NOT_ALLOWED` (reason `STUDY_CLOSED`); after
CANCELLED with `STUDY_NOT_COLLECTING`. The included sample set is therefore frozen at close (corrections are
COLLECTING-only too). A request still REQUESTED at close stays undecided and the observation stays included (only an
APPROVED exclusion removes it). A plain anomaly flag (no exclusion request) remains possible after close. Every
exclusion decision records the study's current `sample_set_sha256` in its audit row; a TimeStandard stores the hash of
the set it was drafted from and `approveTimeStandard` is refused (`STANDARD_SAMPLE_STALE`) when the live included set no
longer has that hash (§7.6).

### 7.6 TimeStandard (STATE_EVENT `TimeStandard` vs time spec, C-113)
| From | Action | To | Guard | Event |
|---|---|---|---|---|
| — | `createTimeStandardDraft` | DRAFT | from a CLOSED study; statistics computed; values only from observations (no typed number, C-112) | — |
| DRAFT | `submitTimeStandard` | UNDER_REVIEW | scope complete; four durations kept separate | — |
| UNDER_REVIEW | `approveTimeStandard` | APPROVED | **BLOCKED (DEC-011)**; an APPROVED time policy revision; approver ≠ study owner / drafter; fresh MFA; the study's included sample set still has the stored `sample_set_hash` (else `STANDARD_SAMPLE_STALE`, REV-0422) | `TimeStandardApproved` (handoff) |
| UNDER_REVIEW | `rejectTimeStandard` | REJECTED | reason | — |
| APPROVED | `publishTimeStandard` | PUBLISHED | **BLOCKED (DEC-011)**; publisher ≠ approver; fresh MFA; OPC revision APPROVED; the previous PUBLISHED of the scope → SUPERSEDED | `TimeStandardPublished` |
| PUBLISHED | newer published | SUPERSEDED | automatic | `TimeStandardSuperseded` |
| PUBLISHED | `markTimeStandardRevalidation` / automatic on an engineering change (C-142) | PUBLISHED (+ `revalidation_required`) | reason; never deletes or edits the values | `StandardInvalidatedByECO` |

NOT_STUDIED and ACTIVE of the handoff are derived: NOT_STUDIED = no PUBLISHED standard for the scope; ACTIVE =
PUBLISHED. TimePolicy revision: DRAFT → APPROVED (`approveTimePolicy`, **BLOCKED (DEC-011)**) → SUPERSEDED.

### 7.7 TechnicalPackage release (PHASE_03 machine §6.7, PHASE_04 guard)
APPROVED → RELEASED (`releaseTechnicalPackage`): **BLOCKED (N-2)** until the release rule set is decided; then: the BOM
and OPC items reference APPROVED revisions of the package's style revision, every BOM line resolved with an approved
waste source, OPC acyclic; no operation carries a non-PUBLISHED standard value (absence allowed, N-2 A); (N-4 check if
decided). DEC-063 (no tooling-only release) stays.

### 7.8 ProductionSheet (pages 5/6)
| From | Action | To | Guard |
|---|---|---|---|
| — | `issueProductionSheet` | ISSUED | **BLOCKED (N-6)**; serial with a RELEASED package for its style revision; content generated from the serial snapshot + package BOM/OPC; PDF generated server-side; content hash stored |
| ISSUED | a newer issue for the serial | SUPERSEDED | automatic, same transaction |

`previewProductionSheet` is side-effect free and works for any serial (warnings list what is missing, e.g. "no
released package").

### 7.9 Not specified — ask the owner, do not assume
- Whether a REJECTED BOM/OPC revision may be reopened (assumed: no; a new revision is created).
- Whether an observation can be recorded on an APPROVED OPC revision that is later superseded (assumed: yes, the study
  keeps its revision; standards then need revalidation).
- Who may cancel a study after observations exist (assumed: owner, observations kept).
- Whether a SUPERSEDED production sheet must be recalled physically from the floor (PHASE_07).

## 8. PHASE_05 machines (05.1, PROPOSED — engine in 05.3)

Sources: `29_36…/DESIGN_CONTRACT.json` P30–P32 `state_transitions` (DRAFT), `time_capacity_v1/03_CAPACITY_AND_SWU_FA.md`,
`04_DOMAIN_MODEL_API_EVENTS_FA.md` "رفتار خطا", `06_SECURITY_PRIVACY_FA.md`, `07_TEST_ACCEPTANCE_FA.md` TC08–TC14, §4.7
(job run), `DATA_TABLE.md` PHASE_05 additions, conflicts C-146 … C-200 (`PHASE_05_DISCOVERY.md` §3).
Rules for every machine (same as §5–§7): one transaction with audit + outbox; actions need `Idempotency-Key` +
`If-Match`; a transition not listed is 409 `STATE_TRANSITION_NOT_ALLOWED`; a guard whose rule is not approved is 409
`RULE_NOT_APPROVED` with its `decision_id` (**BLOCKED (DEC-xxx)**; for new proposals **BLOCKED (N5-x)** until the
orchestrator registers the decision); maker ≠ checker (`SELF_APPROVAL_FORBIDDEN`). Permission ids are the proposals of
`openapi-draft.yaml` 0.13.0-draft (PERMISSION_MATRIX_DRAFT §13, N5-1); no role holds them before the matrix decision.
Event names are proposals for `docs/integration/EVENT_CATALOGUE.md` (05.6); the handoff names `ShiftAssignmentPublished`,
`MachineUnavailable`, `ScenarioCalculated`, `ScenarioApproved`, `ScheduleReleased` (`TC/04`).

### 8.1 ProgramVersion (page 30) — C-148
| From | Action (operation) | To | Guard | Event |
|---|---|---|---|---|
| — | `createProgramVersion` | DRAFT | program exists; optional copy of a previous version (lines copied, lineage kept) | `ProgramVersionCreated` |
| DRAFT | forecast line edits (`createForecastLine`, `updateForecastLine`, `removeForecastLine`) | DRAFT | line period inside the program period; unit PIECE / PAIR of the product type | — |
| DRAFT | `submitProgramVersion` | SUBMITTED | at least one line | `ProgramVersionSubmitted` |
| SUBMITTED | `approveProgramVersion` | APPROVED | approver ≠ maker; fresh MFA; previous APPROVED → SUPERSEDED in the same transaction; **BLOCKED (N5-7)** | `ProgramVersionApproved` |
| SUBMITTED | `rejectProgramVersion` | REJECTED | reason | `ProgramVersionRejected` |
| APPROVED | newer version approved / period ended (system) | SUPERSEDED / CLOSED | automatic | — |

Forecast consumption (`applyForecastConsumption`, **BLOCKED (N5-6)**) is a ledger on an APPROVED version: preview →
apply with the same `preview_hash` (else `CONSUMPTION_PREVIEW_STALE`); "partially consumed" is derived, not a state.

### 8.2 CalendarRevision (resources) — DEC-013, DEC-034
| From | Action | To | Guard | Event |
|---|---|---|---|---|
| — | `createCalendarRevision` | DRAFT | optional copy of a revision | — |
| DRAFT | `updateCalendarRevision` | DRAFT | shifts of a day do not overlap; breaks inside their shift; valid zone | — |
| DRAFT | `submitCalendarRevision` | SUBMITTED | at least one shift and one week day | `CalendarRevisionSubmitted` |
| SUBMITTED | `approveCalendarRevision` | APPROVED | approver ≠ maker; fresh MFA; overlapping APPROVED revision of the same calendar → `valid_to` closed / SUPERSEDED; **BLOCKED (DEC-013, DEC-034)** | `CalendarRevisionApproved` (→ Planning: repair suggested for affected committed operations) |
| SUBMITTED | `rejectCalendarRevision` | REJECTED | reason | — |

### 8.3 Machine, Downtime, SkillValidity, roster
| Machine | Transitions | Guards |
|---|---|---|
| Machine | — → IN_SERVICE (`registerMachine`, **BLOCKED (N5-4)**); IN_SERVICE ↔ DOWN (derived from an OPEN downtime covering now); → RETIRED (`retireMachine`) | slots used only when `slots_approved` (`approveMachineSlots`, approver ≠ proposer, MFA, **BLOCKED (N5-4)**); RETIRED refused while a committed future allocation uses it |
| Downtime | — → OPEN (`recordDowntime`) → RELEASED (`releaseMachineToProduction`, actual recovery ≥ start) / CANCELLED (`cancelDowntime`, reason) | every change emits `MachineUnavailable` / `MachineReleasedToProduction`; Planning marks affected committed operations "repair suggested" — never moves them itself (C-195) |
| SkillValidity | — → PROPOSED (`proposeMemberSkill`, **BLOCKED (N5-3)**) → APPROVED (`approveMemberSkill`, ≠ proposer, MFA, **BLOCKED (N5-3)**) / REJECTED; APPROVED → REVOKED (`revokeMemberSkill`) / EXPIRED (system at `valid_to`) | only APPROVED and unexpired validities count (TC10) |
| WorkforceMember / ShiftAssignment / PlannedAbsence | member ACTIVE ↔ INACTIVE; assignment ACTIVE → ENDED (`endShiftAssignment`); absence RECORDED → CANCELLED | create **BLOCKED (N5-3)**; one ACTIVE assignment per member at a time |

### 8.4 CapacityScenario (pages 31 / 32) — C-147
| From | Action | To | Guard | Event |
|---|---|---|---|---|
| — | `createCapacityScenario` | DRAFT | kind WHAT_IF / WHAT_IF_UNVERIFIED / COMMIT_CANDIDATE (REPAIR only via `startScheduleRepair`); horizon non-empty | `CapacityScenarioCreated` |
| DRAFT | `updateCapacityScenario`, transfers (`proposeResourceTransfer`, `removeResourceTransfer`), estimates (`createPlanningEstimate`, WHAT_IF_UNVERIFIED only) | DRAFT | kind immutable; edits never touch a finished run (runs solve their snapshot) | — |
| DRAFT | `updateCapacityScenario(status=ARCHIVED)` | ARCHIVED | no active run | — |
| COMMITTED schedule | `startScheduleRepair` (trigger DOWNTIME / ABSENCE / CALENDAR_CHANGE / MANUAL) | new REPAIR scenario DRAFT | If-Match on the schedule version; base = current COMMITTED version | `ScheduleRepairStarted` |

### 8.5 ScenarioRun (solver job; extends §4.7 job run) — Gate (b), (d), (e)
| From | Action / trigger | To | Guard | Event |
|---|---|---|---|---|
| — | `startScenarioRun` | QUEUED | scenario DRAFT; no active run (`RUN_ALREADY_ACTIVE`); input snapshot + hash stored; PHASE_01 job run `capacity_solve` enqueued with the same idempotent task key; time limit from the rule set (TECHNICAL DEFAULT until N5-5) | `ScenarioRunQueued` |
| QUEUED | `cancelScenarioRun` / `requestJobCancel` | CANCELLED | reason; at once | `ScenarioRunCancelled` |
| QUEUED | worker picks it | RUNNING | — | — |
| RUNNING | `cancelScenarioRun` / `requestJobCancel` | CANCEL_REQUESTED | reason | — |
| CANCEL_REQUESTED | solver callback sees the flag and stops | CANCELLED | partial solution discarded (no allocation kept as a plan), `stop_reason = CANCELLED` | `ScenarioRunCancelled` |
| RUNNING | solver ends: proven optimum | SUCCEEDED | `solver_status = OPTIMAL`, `stop_reason = COMPLETED`; independent overlap check passes (else FAILED `RESOURCE_DOUBLE_BOOKED`, a defect) | `ScenarioCalculated` |
| RUNNING | time limit reached with a solution | SUCCEEDED | `solver_status = FEASIBLE`, `stop_reason = TIME_LIMIT`, `relative_gap` stored; **never OPTIMAL** (TC14) | `ScenarioCalculated` |
| RUNNING | time limit without a solution / infeasible model | SUCCEEDED | `solver_status = UNKNOWN` / `INFEASIBLE`; violations list why (constraint, owner); no allocation | `ScenarioCalculated` |
| RUNNING | worker error / lease expired | FAILED | `error_code` (`RUN_STALE`, `MODEL_INVALID`, …), no exception text | `ScenarioRunFailed` |
| SUCCEEDED (approval NONE) | `approveScenarioRun` | approval APPROVED | approver ≠ scenario creator; fresh MFA; status OPTIMAL / FEASIBLE; listed warnings acknowledged | `ScenarioApproved` |
| SUCCEEDED (approval NONE) | `rejectScenarioRun` | approval REJECTED | reason | — |
| SUCCEEDED + APPROVED | `applyScenarioRun` | APPLIED (new ScheduleVersion COMMITTED, previous SUPERSEDED, commitments versioned) | kind COMMIT_CANDIDATE / REPAIR (`SCENARIO_NOT_COMMITTABLE`); inputs unchanged (`INPUT_SNAPSHOT_STALE`); approved calendars, published standards, released packages, approved skills / slots, approved rule set, no estimate (`firm_commit_blockers` empty); frozen operations unchanged; fresh MFA; **BLOCKED (DEC-013)**, **BLOCKED (N5-2)** | `ScheduleReleased`, `CommitmentChanged` (per serial) |

A retry is a new run (new id). A FAILED, CANCELLED, REJECTED or WHAT_IF run never becomes a schedule.

### 8.6 ScheduleVersion and Commitment
| Machine | Transitions | Guards |
|---|---|---|
| ScheduleVersion | — → COMMITTED (only by `applyScenarioRun`) → SUPERSEDED (next apply) | one COMMITTED; immutable otherwise |
| Commitment | — → version n (FIRM or TENTATIVE) by apply; status ON_TRACK ↔ AT_RISK ↔ LATE (system, from the committed plan vs today; actual progress PHASE_07) → SUPERSEDED (next version) | FIRM only under INV-05-07; `unverified_constraints` always listed; a customer due-date change stays a PHASE_02 change request (C-183) |

### 8.7 ResourceTransfer (page 32) — Gate (c), PLAN-03
| From | Action | To | Guard | Event |
|---|---|---|---|---|
| — | `proposeResourceTransfer` | PROPOSED | from ≠ to; moved members assigned to the donor line, machines homed there, in the period; reason | — |
| PROPOSED | a run of the scenario finishes | PROPOSED (effects filled) | donor / receiver / net effect computed from that run | — |
| PROPOSED | `approveResourceTransfer` | APPROVED | effects present (`TRANSFER_EFFECT_NOT_COMPUTED`); approver ≠ proposer; fresh MFA; donor supervisor notified (N5-8); **BLOCKED (N5-8)** | `ResourceTransferApproved` |
| PROPOSED | `rejectResourceTransfer` / `removeResourceTransfer` | REJECTED / REMOVED | reason | — |

An APPROVED transfer changes only its scenario; it becomes real through `applyScenarioRun`.

### 8.8 FastTrackRequest (pages 3 / 31) — DEC-014, PLAN-04
| From | Action | To | Guard | Event |
|---|---|---|---|---|
| — | `createFastTrackRequest` | REQUESTED | serial released; no other open request; reason | `FastTrackRequested` |
| REQUESTED | `approveFastTrackRequest` | APPROVED | impact run (WHAT_IF with the request) finished; approver ≠ requester; fresh MFA; **BLOCKED (DEC-014)** (`FASTTRACK_RULE_NOT_APPROVED` while the rule-set values are missing) | `FastTrackApproved` |
| REQUESTED | `rejectFastTrackRequest` / `withdrawFastTrackRequest` | REJECTED / WITHDRAWN | reason | — |
| APPROVED | `valid_until` passed / serial finished (system) | EXPIRED | — | — |

### 8.9 Not specified — ask the owner, do not assume
- Whether an APPROVED run may be applied by the approver himself (assumed: yes; four-eyes is creator ≠ approver).
- How long an APPROVED, not applied run stays valid (assumed: until its inputs change — hash check).
- Whether a planner may cancel another planner's run (assumed: yes with `planning.scenario.manage` and a reason; IT via
  page 36).
- Whether AT_RISK is computed from slack against the committed date (needs a threshold — no default; until decided only
  LATE (committed date passed / scenario date later) is shown).
- Whether a REPAIR run may be applied without a new approval when it only moves operations later than the freeze zone
  (assumed: no — every apply needs an approved run).

## 9. PHASE_06 machines (06.1, PROPOSED — engine in 06.3)
Import profile revision, SourceSnapshot (STAGED → ACCOUNTED → SUPERSEDED / REJECTED), lot quality status and
QualityHold, Separation and Reservation (the STATE_EVENT `Reservation` machine), CycleCount, GapCase, PurchaseRequisition
and SupplyOrder, RequirementRun (immutable), Reconciliation and its findings, and the event names are specified in
`docs/discovery/PHASE_06_DISCOVERY.md` §8 (blocked guards name DEC-015 / DEC-016 / DEC-017 and N6-x). The row
"Reservation" of §2 above stays the contract summary.
