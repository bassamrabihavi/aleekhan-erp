# Permission matrix — PHASE_01 platform actions + PHASE_02 order & product identity (APPROVED v2.0, amended v2.1, v2.2) + PHASE_03 engineering tools (APPROVED v3.0, section 9; v3.1, section 10; v3.2 PROVISIONAL, section 11; PHASE_04 APPROVED v4.0 (DEC-074 (a), employer 2026-12-17), section 12 — seeded by migration 0042)

**Status: APPROVED v2.0 — DEC-049 (v1.0, employer بسام ربیهاوی, 2026-11-04) + DEC-056 (v1.1, 2026-11-06) + DEC-056
extensions (v1.2 and v1.3, 2026-11-10) + DEC-057 (v2.0, PHASE_02, 2026-11-12; section 7, migration
`platform_core.0022_dec057_matrix_v20`) + DEC-062 (v3.0, PHASE_03, 2026-12-07; section 9, migration
`platform_core.0033_dec062_matrix_v30`). v1.0 in force from PHASE_01 / 01.2; v1.1 from PHASE_01 / 01.5 (migration
`platform_core.0014_dec056_owner_approval_rights`); v1.2 from PHASE_01 / 01.6 (migration
`platform_core.0015_dec056_matrix_v12`); v1.3 from PHASE_01 / 01.7 (migration
`platform_core.0017_dec056_matrix_v13`).**

**Change note v2.2 (employer decision of 2026-11-15, DECISION_LOG "DEC-057 amendment (conflict queue access)";
PHASE_02 / 02.6, migration `platform_core.0027_dec057_matrix_v22`).** The three integration actions of the 00.6
framework enter the permission catalogue (section 8): `platform.integration.freshness.read`,
`platform.integration.conflict.read`, `platform.integration.conflict.resolve`. `product_data_steward` and
`owner_admin` hold all three (read and resolve the Planning import conflict queue); `management_viewer` holds
`freshness.read` only (data freshness and the open-conflict **count** per source, never the items). None is a
business approval (the owner exception stays six pairs); `conflict.resolve` carries SoD (the resolver is never
the user who raised the item, engine check). `product_data_steward`, `owner_admin` and `management_viewer` carry
`matrix_version = 2.2`; the new permissions carry 2.2 / DEC-057.

**Change note v2.1 (employer amendments of 2026-11-12 to DEC-057 and DEC-059; PHASE_02 / 02.3, migration
`platform_core.0024_dec057_dec059_matrix_v21`).** (a) DEC-057 owner read: the `owner_admin` (OA) cells of the nine
PHASE_02 read permissions change from `—` to `●` (customer, product, product code, code rule, serial, external
reference, historical record, order, change request). None is a business-approval permission, so the owner exception
of principle 2 stays exactly six pairs and no guard function changes. (b) DEC-059 due-date planning approval: new
permission `commercial.change.planning_approve` (name set in 02.3, family `commercial.change.*`), held by
`planning_officer` only; the approver is neither the requester nor the deciding manager (engine + DB CHECKs
`ck_commercial_cr_planner_not_requester` / `ck_commercial_cr_planner_not_decider`). Its flags **MFA, BA, SoD are
PROPOSED by 02.3** (same as `commercial.change.decide`; a second approval of the same request) and wait for the
employer's confirmation. `owner_admin` and `planning_officer` carry `matrix_version = 2.1`; the new permission
carries 2.1 / DEC-059; every other role keeps its version. The customer representative name stays masked for
`management_viewer` (engine, `commercial.orders.REPRESENTATIVE_MASKED_ROLES`).

**Change note v2.0 (DEC-057, APPROVED 2026-11-12, option M-A).** The PHASE_02 permissions and five new BUSINESS
roles (section 7). The explicit owner exception of principle 2 grows from three to exactly six pairs: `owner_admin` +
`identity.code_rule.approve`, `commercial.order.confirm`, `commercial.change.decide` (in the engine,
`authz.policy.OWNER_BA_ACTIONS`, and in the DB guard `ck_role_technical_no_business_approval`). Maker ≠ checker
stays: the owner never decides his own request (DB CHECKs on the PHASE_02 tables + engine). `owner_admin` and
`management_viewer` carry `matrix_version = 2.0`; the five new roles start at 2.0; the other roles keep 1.0.

**Change note v1.3 (DEC-056 extension 2, employer 2026-11-10, answer to the 01.6 question).** Two more cells of
the `owner_admin` (OA) column change from `—` to `●`: `platform.document.read` (the owner sees every document and
revision, no sensitivity cap: documents carry no unit and his assignment is GLOBAL) and
`platform.document.download` (CLEAN revisions only, DEC-053; every download is audited as
`platform.document.download`). Neither permission is a business-approval permission, so the explicit exception of
principle 2 is **unchanged** (still exactly three pairs) and the DB guard `ck_role_technical_no_business_approval`
is not touched. The owner can now open the file of a revision before he approves or rejects it. `owner_admin`
carries `matrix_version = 1.3`; the other ten roles keep `1.0`.

**Change note v1.2 (DEC-056 extension, employer 2026-11-10, REV-0125).** Two more cells of the `owner_admin` (OA)
column change from `—` to `●`: `platform.document.approve` (the owner approves / rejects document revisions
directly) and `platform.config.parameter.publish` (the owner publishes / rejects proposed values of
**BUSINESS_RULE** parameters directly; for TECHNICAL values his grant does not count — the engine answers 403
`ACCESS_DENIED` — because the decision names BUSINESS_RULE publish only). The explicit exception of principle 2
now covers exactly three pairs (`owner_admin` + `platform.workflow.approval.decide`, `platform.document.approve`,
`platform.config.parameter.publish`), in the engine (`authz.policy.OWNER_BA_ACTIONS`) and in the DB guard
`ck_role_technical_no_business_approval`. Unchanged: maker ≠ checker — the owner never decides his own request,
his own upload or his own proposal (also no rejection of his own BUSINESS_RULE proposal), except the one-time
DEC-055 bootstrap approval; `it_ops` and `security_auditor` hold no business approval; the owner got **no**
`platform.document.read` / `download` in v1.2 (granted by v1.3 above). `owner_admin` carried
`matrix_version = 1.2`; the other ten roles keep `1.0`.

**Change note v1.1 (DEC-056, APPROVED 2026-11-06).** Two cells of the `owner_admin` (OA) column change from `—` to
`●`: `platform.workflow.approval.read` (the owner reads every approval request; his assignment is GLOBAL) and
`platform.workflow.approval.decide` (the owner decides approval requests directly, without assigning himself a
separate approver role). Principle 2 gets exactly one explicit exception (the pair `owner_admin` +
`platform.workflow.approval.decide`), in the engine and in the DB guard `ck_role_technical_no_business_approval`.
Unchanged: maker ≠ checker (principle 4) — the owner never decides his own request, except the one-time
DEC-055 bootstrap approval; `it_ops` and `security_auditor` hold no business approval; `document.approve` and
`config.parameter.publish` are not granted to the owner (in v1.1; granted by v1.2 above). Every owner decision is audited with the deciding role
(`scope.via_role`). Consequence (DEC-032 read literally): `owner_admin` now holds a business-approval permission,
so an in-app grant of `owner_admin` to another person waits PENDING_APPROVAL for a second eligible person; the
console bootstrap of the first owner (DEC-049 item 4 / DEC-054 C) is not an in-app grant and is exempt. Only
`owner_admin` carries `matrix_version = 1.1`; the other ten roles are unchanged and keep `1.0`.

Approved content = the draft v0.1 below without a change of any cell; the employer's answers are recorded in
section 5. Seeded by migration `platform_core.0010_seed_phase01_catalogue` (roles carry `matrix_version = 1.0`);
the seed is compared cell by cell with this file by
`backend/platform_core/tests/test_phase01_schema.py::test_seeded_grants_equal_the_approved_matrix_document`.
Any change = new matrix version + reviewed commit + DEC entry (section 6). The file name keeps the `_DRAFT`
suffix only so that existing references stay valid.

Prepared in PHASE_01 / 01.1 (2026-11-04) from `handoff/05_SECURITY/ROLE_PERMISSION_MATRIX_FA.md` (PROPOSED,
"default deny … detailed design in Phase 1"), `SECURITY_BASELINE_FA.md` §1, DEC-003, DEC-042, DEC-043, DEC-047,
and the planned operations of `docs/api/openapi-draft.yaml` 0.5.0 (`x-aleekhan-permission`). Business-module
actions (orders, engineering, stock, QC, payroll, …) are **not** in this version; each module adds its rows in
its own xx.1 and the matrix version increases.

## 1. Principles (apply to every row)
1. **Deny by default.** A permission not listed for a role is denied; the backend checks action + record scope
   (+ field) on every request; hiding a button is not a control.
2. **Admin ≠ business approval (DEC-003).** Roles of kind TECHNICAL never contain a permission flagged
   `business_approval` (rows marked **BA**). The database refuses such a role (DATA_TABLE: Role CHECK).
   **Single exception (DEC-056, v1.1 / v1.2):** `owner_admin` holds `platform.workflow.approval.decide`,
   `platform.document.approve` and `platform.config.parameter.publish` (BUSINESS_RULE values only); maker ≠
   checker (principle 4) still applies to the owner.
3. **The owner may hold business roles only explicitly.** The owner/admin may assign himself a BUSINESS role;
   the assignment is flagged `self_assignment=true` and audited (DEC-003). DEC-032 (APPROVED): an assignment
   of a role holding a **BA** permission waits `PENDING_APPROVAL` until a second eligible person approves it
   (never self-approved; DB guard `ck_role_assignment_second_approval`).
4. **No self-approval.** For rows marked **SoD** the deciding user must differ from the maker
   (requester / uploader / proposer / completer); the server answers 403 `SELF_APPROVAL_FORBIDDEN`.
5. **Holding an org position grants nothing.** Permissions come only from role assignments (DEC-043 tree is
   structure; DEC-048 APPROVED: PHASE_01 routing = role + unit scope only).
6. **MFA.** Rows marked **MFA** need a recent MFA verification (step-up window 15 min, DEC-051; also inside the
   factory network, DEC-049 item 5) for every caller; in
   addition, MFA at login applies to the role list of DEC-003/SECURITY_BASELINE and to every login from outside
   the factory network (DEC-042). Factor: TOTP (DEC-050).
7. **Scope.** `●` = allowed within the assignment's scope (GLOBAL, ORG_UNIT, ORG_UNIT_SUBTREE); `○` = own
   records only (own tasks, own requests, own sessions); `—` = denied. Documents additionally respect the
   document's sensitivity class (S1–S3) and owner entity.

## 2. Roles (PHASE_01, approved)
| Code | Kind | Meaning (proposal) | Typical holder (employer decides) |
|---|---|---|---|
| `owner_admin` (OA) | TECHNICAL | system owner / main administrator: users, roles, org tree, parameter definitions | the employer (DEC-003) |
| `it_ops` (IT) | TECHNICAL | operations: health detail, jobs, safe cancel, sessions | IT staff (optional) |
| `security_auditor` (AUD) | TECHNICAL | read-only: audit query, identity/role read | auditor / reviewer (optional) |
| `management_viewer` (MGT) | BUSINESS | CEO/management read-only views (handoff matrix: "R health only") | management |
| `employee` (EMP) | BUSINESS | baseline for every personal account: own inbox, org tree, documents in scope | every person |
| `unit_manager` (MGR) | BUSINESS | tasks of the unit subtree: create, assign, verify-close, cancel | unit heads |
| `document_controller` (DOCC) | BUSINESS | register documents, upload revisions, submit for review | engineering/QA document owners |
| `document_approver` (DOCA) | BUSINESS | approve/reject document revisions | owners per document type |
| `config_approver` (CFGA) | BUSINESS | approve/publish parameter values | per owning module |
| `workflow_approver` (APR) | BUSINESS | decide approval requests in scope (module flows add their own approver roles later) | per flow |
| `operator_terminal` (OPT) | BUSINESS | shop-floor account: own tasks only, internal network only (DEC-042; account model DEC-052) | operators |

## 3. Matrix (platform actions of OpenAPI 0.5.0)
Flags: **MFA** = step-up required · **BA** = business-approval permission (never in TECHNICAL roles) ·
**SoD** = decider ≠ maker. (v0.1 also marked **BLK** = blocked until a decision; all those decisions are
APPROVED since 2026-11-04, so no row is blocked in v1.0.)

| Permission (`x-aleekhan-permission`) | Operations | Flags | OA | IT | AUD | MGT | EMP | MGR | DOCC | DOCA | CFGA | APR | OPT |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| platform.identity.user.read | listUsers, getUser, getUserEffectivePermissions | | ● | ● | ● | — | — | — | — | — | — | — | — |
| platform.identity.user.create | createUser | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.identity.user.update | updateUser | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.identity.user.disable | disableUser, enableUser | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.identity.user.unlock | unlockUser | MFA | ● | ● (option) | — | — | — | — | — | — | — | — | — |
| platform.identity.user.reset_password | resetUserPassword | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.identity.user.reset_mfa | resetUserMfa | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.identity.session.read | listUserSessions | | ● | ● | ● | — | — | — | — | — | — | — | — |
| platform.identity.session.revoke | revokeUserSessions | MFA | ● | ● | — | — | — | — | — | — | — | — | — |
| platform.identity.role.read | listPermissions, listRoles, getRole | | ● | ● | ● | — | — | — | — | — | — | — | — |
| platform.identity.role.manage | createRole, updateRole, activateRole, retireRole | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.identity.assignment.read | listRoleAssignments, getRoleAssignment | | ● | — | ● | — | — | — | — | — | — | — | — |
| platform.identity.assignment.grant | createRoleAssignment, revokeRoleAssignment | MFA; second person for business-approval roles (DEC-032) | ● | — | — | — | — | — | — | — | — | — | — |
| platform.org.read | getOrgTree, list/get units, positions, position assignments | | ● | — | ● | ● | ● | ● | ● | ● | ● | ● | — |
| platform.org.manage | create/update/move/deactivate units, positions, position assignments | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.workflow.task.read | listTasks, getTask | | — | — | — | — | ○ + own unit | ● subtree | ○ | ○ | ○ | ○ | ○ |
| platform.workflow.task.create | createTask | | — | — | — | — | ● own unit | ● | — | — | — | — | — |
| platform.workflow.task.work | startTask, completeTask, blockTask, unblockTask | | — | — | — | — | ○ | ○ | ○ | ○ | ○ | ○ | ○ |
| platform.workflow.task.assign | reassignTask | | — | — | — | — | — | ● | — | — | — | — | — |
| platform.workflow.task.verify | verifyCloseTask | SoD (≠ completer) | — | — | — | — | — | ● | — | — | — | — | — |
| platform.workflow.task.cancel | cancelTask | | — | — | — | — | ○ (created by me) | ● | — | — | — | — | — |
| platform.workflow.approval.read | listApprovals, getApproval, getWorkflowInstance | | ● | — | ● | ● | ○ | ● | ○ | ● | ● | ● | — |
| platform.workflow.approval.request | withdrawRequest | | — | — | — | — | ○ | ○ | ○ | ○ | ○ | ○ | — |
| platform.workflow.approval.decide | approveRequest, rejectRequest | MFA, BA, SoD | ● | — | — | — | — | — | — | — | — | ● | — |
| platform.workflow.definition.read | listWorkflowDefinitions, getWorkflowDefinition | | ● | — | ● | — | — | ● | — | — | — | ● | — |
| platform.workflow.instance.cancel | cancelWorkflowInstance | MFA | — | — | — | — | — | ● | — | — | — | — | — |
| platform.audit.read | listAuditEvents, getAuditEvent | MFA | ● | — | ● | — | — | — | — | — | — | — | — |
| platform.audit.integrity.read | getAuditIntegrity | | ● | ● | ● | — | — | — | — | — | — | — | — |
| platform.ops.health.read | getHealthDetail | | ● | ● | — | ● | — | — | — | — | — | — | — |
| platform.ops.job.read | listJobDefinitions, listJobs, getJob | | ● | ● | — | — | — | — | — | — | — | — | — |
| platform.ops.job.cancel | requestJobCancel (safe cancel only) | MFA | ● | ● | — | — | — | — | — | — | — | — | — |
| platform.document.read | listDocuments, getDocument, list/get revisions | | ● | — | — | ● (S1–S2) | ● (S1) | ● (S1–S2) | ● | ● | — | — | ○ (approved, linked to own tasks) |
| platform.document.download | downloadDocumentRevision (CLEAN only) | | ● | — | — | ● (S1–S2) | ● (S1) | ● (S1–S2) | ● | ● | — | — | ○ |
| platform.document.create | createDocument | | — | — | — | — | — | — | ● | — | — | — | — |
| platform.document.update | updateDocument, submitDocumentRevision | | — | — | — | — | — | — | ● | — | — | — | — |
| platform.document.upload | uploadDocumentRevision | quarantine (DEC-053) | — | — | — | — | — | — | ● | — | — | — | — |
| platform.document.approve | approveDocumentRevision, rejectDocumentRevision | MFA, BA, SoD (≠ uploader) | ● | — | — | — | — | — | — | ● | — | — | — |
| platform.config.parameter.read | listParameters, getParameter, listParameterValues | | ● | ● | ● | — | — | — | — | — | ● | — | — |
| platform.config.parameter.define | createParameterDefinition | MFA | ● | — | — | — | — | — | — | — | — | — | — |
| platform.config.parameter.propose | proposeParameterValue | | ● | ● | — | — | — | — | — | — | — | — | — |
| platform.config.parameter.publish | publishParameterValue | MFA, BA, SoD (≠ proposer) | ● | — | — | — | — | — | — | — | ● | — | — |
| platform.config.field.read | listDynamicFields, getDynamicField | | ● | ● | — | — | — | — | — | — | — | — | — |
| platform.config.field.define | createDynamicField, updateDynamicField (DRAFT only) | | ● | — | — | — | — | — | — | — | — | — | — |

Session-only operations (no permission row; any authenticated session acting on itself): `getCurrentSession`,
`listMySessions`, `revokeMySession`, `logout`, `getMe`, `getMyEffectivePermissions`, `changeMyPassword`
(DEC-051), `startMfaEnrolment` / `confirmMfaEnrolment` / `verifyMfa` (DEC-050). Pre-login:
`getLoginContext`, `login` (C-26).

Note on OA and audit: the owner reads the audit trail (MFA step-up), but there is no API to change or delete
audit events for anyone (append-only, DB triggers since 00.2).

## 4. Consistency with the handoff matrix (`ROLE_PERMISSION_MATRIX_FA.md`, column "Config / Jobs")
| Handoff row | Handoff value | This draft |
|---|---|---|
| IT Admin | C/U infra; safe job cancel with MFA/audit; X business approval | `owner_admin`/`it_ops`: TECHNICAL, `platform.ops.job.cancel` with MFA; no BA row |
| Planning | R health only | `platform.ops.health.read` can be added to the planning role when PHASE_05 defines it (not a PHASE_01 role) |
| CEO/Management | R health only | `management_viewer`: `platform.ops.health.read` |
| AI Copilot | X write/kill | no AI role in PHASE_01 (PHASE_11, DEC-023) |
| all other rows | X | no Config/Jobs permission |

## 5. Employer answers (DEC-049, 2026-11-04)
1. All 11 roles are created with these names.
2. `it_ops` may unlock users (row `user.unlock`, with MFA and audit; it cannot change passwords).
3. Document visibility was not asked separately: the v0.1 default applies (EMP: S1, MGR/MGT: S1–S2); the
   employer may change it later (new matrix version).
4. At go-live the employer holds `owner_admin` only; business roles come later, explicitly, flagged as
   self-assignment (and, for BA roles, confirmed by a second person, DEC-032).
5. MFA step-up is required on every MFA row, also inside the factory network.

## 6. Change control
- v1.0 (DEC-049, 2026-11-04): approved draft v0.1 unchanged.
- v1.1 (DEC-056, 2026-11-06): owner_admin `approval.read` ● and `approval.decide` ● (change note at the top).
- v1.2 (DEC-056 extension, 2026-11-10): owner_admin `document.approve` ● and `config.parameter.publish` ●
  (BUSINESS_RULE values only) (change note at the top).
- v1.3 (DEC-056 extension 2, 2026-11-10): owner_admin `document.read` ● and `document.download` ● (all documents;
  download CLEAN only, audited) (change note at the top).
- v2.0 (DEC-057, 2026-11-12): PHASE_02 permissions, five BUSINESS roles, owner_admin code-rule approve ●, order
  confirm ●, change decide ● (section 7; migration `platform_core.0022_dec057_matrix_v20`).
- v2.1 (DEC-057 / DEC-059 amendments, 2026-11-12): owner_admin ● on the nine PHASE_02 read permissions;
  `commercial.change.planning_approve` ● for planning_officer (flags PROPOSED) (section 7; migration
  `platform_core.0024_dec057_dec059_matrix_v21`).
- v2.2 (DEC-057 amendment, 2026-11-15): integration freshness / conflict queue (section 8; migration
  `platform_core.0027_dec057_matrix_v22`).
- v3.0 (DEC-062, 2026-12-07): PHASE_03 permissions and four BUSINESS roles (section 9; migration
  `platform_core.0033_dec062_matrix_v30`).
- v3.1 (DEC-062 amendment, 2026-12-15): engineering_officer / engineering_approver read-only `document.read` (≤ S2)
  and `product.read` (section 10; migration `platform_core.0036_dec062_engineering_read_rights`).

A change to this matrix = new matrix version + reviewed commit + DEC entry; roles keep `matrix_version`. Seeds
for dev/test use synthetic users only (`محیط آزمایشی — داده ساختگی`).

## 7. Matrix v2.0 — PHASE_02 actions (DEC-057, APPROVED 2026-11-12; amended v2.1 the same day)
Source: `control/decisions/DEC-057_PACKET.md` table, option M-A, "as written". Roles: `commercial_officer` (CO),
`commercial_manager` (CM), `planning_officer` (PO), `product_data_steward` (PDS), `code_rule_approver` (CRA) — all
BUSINESS. Scope: all customers for every role (grant mode SCOPE, no per-officer customer assignment; every read and
change is audited). `employee`, `it_ops`, `security_auditor` and the other PHASE_01 roles hold no PHASE_02
permission. Fresh MFA: the four MFA rows of DEC-057, plus `commercial.change.planning_approve` (v2.1, flags
PROPOSED). Order confirm = `planning_officer` (the serials are allocated in
the same transaction, DEC-006 L-A). The customer representative name (DEC-058, PII) is masked for
`management_viewer` by the engine (field level; 02.3/02.4).

| Permission (`x-aleekhan-permission`) | Flags | OA | MGT | CO | CM | PO | PDS | CRA |
|---|---|---|---|---|---|---|---|---|
| identity.customer.read | | ● | ● | ● | ● | ● | ● | ● |
| identity.customer.manage | | — | — | ● | — | — | — | — |
| identity.product.read | | ● | ● | ● | ● | ● | ● | ● |
| identity.product.manage | | — | — | — | — | — | ● | — |
| identity.product_code.read | | ● | — | ● | ● | ● | ● | ● |
| identity.product_code.issue | MFA | — | — | — | — | — | ● | — |
| identity.code_rule.read | | ● | — | — | — | ● | ● | ● |
| identity.code_rule.manage | | — | — | — | — | — | ● | — |
| identity.code_rule.approve | MFA, BA, SoD | ● | — | — | — | — | — | ● |
| identity.serial.read | | ● | ● | ● | ● | ● | ● | ● |
| identity.serial.allocate | | — | — | — | — | ● | — | — |
| identity.external_ref.read | | ● | — | ● | ● | ● | ● | ● |
| identity.external_ref.manage | | — | — | ● | — | — | ● | — |
| identity.historical.read | | ● | — | — | — | ● | ● | — |
| commercial.order.read | | ● | ● | ● | ● | ● | ● | ● |
| commercial.order.manage | | — | — | ● | — | — | — | — |
| commercial.order.confirm | MFA, BA, SoD | ● | — | — | — | ● | — | — |
| commercial.order.release | | — | — | — | — | ● | — | — |
| commercial.change.read | | ● | ● | ● | ● | ● | ● | ● |
| commercial.change.request | | — | — | ● | — | ● | — | — |
| commercial.change.decide | MFA, BA, SoD | ● | — | — | ● | — | — | — |
| commercial.change.planning_approve | MFA, BA, SoD | — | — | — | — | ● | — | — |
| commercial.change.apply | | — | — | — | — | ● | — | — |

Open points of v2.0, closed by the employer on 2026-11-12 (v2.1 above): the owner's PHASE_02 read permissions;
the due-date planning approval (`commercial.change.planning_approve`, a person other than the requester and the
deciding manager). Still open (02.3): the flags of `commercial.change.planning_approve` (PROPOSED MFA, BA, SoD).

### 02.4 note (2026-11-14)
`commercial.change.planning_approve` covers BOTH planning outcomes of a due-date change - approve and reject
(DEC-059 amendment 2026-11-14; operation `decidePlanningChangeRequest`). The id is kept (no rename, no migration)
so matrix v2.1 is unchanged; its flags stay MFA + BA + SoD as seeded by 0024 (still to be confirmed by the
employer at the Gate). `identity.serial.allocate`: its operation `allocateSerial` was **removed** by the
employer on 2026-11-14 (DEC-006 L-A: serials are drawn only by `commercial.order.confirm`). The row stays seeded
(matrix v2.1 unchanged) and reaches no operation; dropping it needs a matrix version (open question).

## 8. Matrix v2.2 — integration conflict queue and freshness (DEC-057 amendment, APPROVED 2026-11-15)
Source: DECISION_LOG 2026-11-15 "DEC-057 amendment (conflict queue access)". Grant mode SCOPE (all sources), GLOBAL
assignments. Every other role holds none of these rows.

| Permission | Flags | OA | MGT | PDS | Note |
|---|---|---|---|---|---|
| platform.integration.freshness.read | | ● | ● | ● | per-source freshness + `open_conflicts` count (contract 0.8.4-draft) |
| platform.integration.conflict.read | | ● | — | ● | conflict items (details: sheet, cell, reason, codes) |
| platform.integration.conflict.resolve | SoD | ● | — | ● | RESOLVED / DISMISSED + note; never by the user who raised it; no official row changes |

## 9. Matrix v3.0 — PHASE_03 actions (DEC-062, APPROVED 2026-12-07; seeded by migration 0033)
Status: **APPROVED v3.0 — DEC-062 (employer, 2026-12-07; DECISION_LOG "DEC-062 APPROVED"), seeded in PHASE_03 / 03.2 by
`platform_core.0033_dec062_matrix_v30`** (the 03.1 draft was N-1). Employer answers applied to the 03.1 draft: the four
roles below are accepted; `engineering.die_code.issue` = engineering_approver only (the data-steward cell is removed);
`commercial.cliche_artwork.approve` = commercial_manager only; `engineering.package.release` = engineering_approver only
(Planning reads, no co-signature). Read as "only", the owner cells of those two rows are **not** granted (open question
of 03.2: the employer may extend DEC-056 to them). DEC-029: `engineering.dxf.approve` has no SoD (the registrant may
approve his own file), hence no BA (a business approval always carries SoD, `ck_permission_ba_is_sod_and_mfa`); fresh
MFA and audit stay. Conventions as in §1 and §7: flags `MFA` = fresh MFA step-up (DEC-051 window), `BA` = business
approval (an admin role alone never decides; the owner column follows DEC-056), `SoD` = maker ≠ checker enforced by the
engine (DEC-032). Scope: GLOBAL (all products/customers) for every role, grant mode SCOPE (DEC-057 answer 3).

New BUSINESS roles (C-100, approved DEC-062 — the handoff matrix gives one Engineering role "C/U/A technical revision", which
conflicts with split-of-duty for a technical baseline):
| Code | Meaning | Typical holder (employer decides) |
|---|---|---|
| `engineering_officer` (ENG) | DXF registration and extraction, candidate triage, die/cliche/jig/skiving identity and revisions (maker), ECR request, fabrication need, fit confirmation | design / engineering staff |
| `engineering_approver` (ENGA) | approve/reject revisions, current DXF, compatibility, packages, ECR, fabrication need; reserve die codes (after DEC-008) | head of engineering |
| `supply_officer` (SUPO) | tool fabrication follow-up, supplier promises, ready announcement | supply staff |
| `toolroom_keeper` (TRK) | receipts, physical copies, moves/issue/return, condition, counts | انبارک keeper |
Re-used roles: `commercial_manager` (CM) records the customer artwork approval of a cliche; `planning_officer` (PO),
`product_data_steward` (PDS), `management_viewer` (MGT) and `owner_admin` (OA) read.

| Permission (`x-aleekhan-permission`) | Flags | OA | MGT | ENG | ENGA | SUPO | TRK | CM | PO | PDS | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| engineering.dxf.read | | ● | — | ● | ● | — | — | — | ● | ● | DXF and runs are S2 designs |
| engineering.dxf.import | | — | — | ● | ● | — | — | — | — | — | register + extraction run |
| engineering.dxf.approve | MFA | ● | — | — | ● | — | — | — | — | — | current revision per (style revision, purpose); registrant may approve (DEC-029) |
| engineering.die_candidate.read | | ● | — | ● | ● | — | — | — | — | ● | |
| engineering.die_candidate.review | | — | — | ● | ● | — | — | — | — | — | triage |
| engineering.die_tracker.read | | ● | — | ● | ● | ● | ● | — | ● | ● | |
| engineering.die_tracker.manage | | — | — | ● | ● | — | — | — | — | ● | suggest / confirm tracker-row links (DEC-007 C) |
| engineering.die.read | | ● | ● | ● | ● | ● | ● | ● | ● | ● | supply/toolroom read the technical identity only (T11) |
| engineering.die.manage | | — | — | ● | ● | — | — | — | — | — | maker |
| engineering.die.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | revisions + compatibility |
| engineering.die_code.issue | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | reserve + confirm the proposed die code (DEC-008); engineering approver only (DEC-062) |
| engineering.cliche.read | | ● | ● | ● | ● | ● | ● | ● | ● | ● | |
| engineering.cliche.manage | | — | — | ● | ● | — | — | — | — | — | |
| engineering.cliche.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | technical approval; conflict resolution (DEC-009) |
| commercial.cliche_artwork.approve | MFA, BA, SoD | — | — | — | — | — | — | ● | — | — | commercial_manager only (DEC-062, C-88) |
| engineering.jig.read / engineering.skiving.read | | ● | ● | ● | ● | ● | ● | — | ● | ● | |
| engineering.jig.manage / engineering.skiving.manage | | — | — | ● | ● | — | — | — | — | — | |
| engineering.jig.approve / engineering.skiving.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | |
| engineering.change.read | | ● | ● | ● | ● | — | — | ● | ● | ● | |
| engineering.change.request | | — | — | ● | ● | — | — | — | ● | — | planning may raise an ECR? (question) |
| engineering.change.decide | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | |
| engineering.package.read | | ● | ● | ● | ● | ● | ● | ● | ● | ● | Planning reads released packages (handoff matrix "R technical package") |
| engineering.package.manage | | — | — | ● | ● | — | — | — | — | — | |
| engineering.package.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | |
| engineering.package.release | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | engineering approver only, no Planning co-signature (DEC-062); release refused until PHASE_04 (DEC-063) |
| engineering.tool_fabrication.request | | — | — | ● | ● | — | — | — | — | — | need ("C tool fabrication need", handoff matrix) |
| engineering.tool_fabrication.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | hands the need to Supply |
| engineering.tool.confirm_fit | | — | — | ● | ● | — | — | — | — | — | technical fit of a received copy (stage 6) |
| engineering.tool_location.read | | ● | ● | ● | ● | ● | ● | ● | ● | ● | projection with `as_of` |
| supply.tool_fabrication.read | | ● | ● | ● | ● | ● | ● | — | ● | — | |
| supply.tool_fabrication.manage | | — | — | — | — | ● | — | — | — | — | follow-ups, promises, ready (never receipt, SUP-03; never technical edit, SUP-06) |
| toolroom.instance.read | | ● | ● | — | — | ● | ● | — | ● | — | engineering reads the projection instead |
| toolroom.receipt.post | | — | — | — | — | — | ● | — | — | — | handoff "Warehouse P physical receipt"; Supply has NO physical receipt |
| toolroom.instance.move | | — | — | — | — | — | ● | — | — | — | ENG-05 |
| toolroom.instance.inspect | | — | — | — | — | — | ● | — | — | — | MISSING → AVAILABLE only here (DIE-05) |

Owner column (DEC-056 pattern, DEC-062 "owner column per DEC-056"): `owner_admin` decides directly on die, cliche, jig
and skiving revisions, change requests, packages and fabrication needs (seven BA rows; DB guard exception widened to 13
pairs in 0033, `authz.policy.OWNER_BA_ACTIONS`), never his own request, and holds `engineering.dxf.approve` (no BA).
`it_ops`, `security_auditor`, `employee` and the PHASE_02 roles not listed hold no PHASE_03 permission. No user is
assigned by the migration (the owner assigns holders, DEC-003).

## 10. Matrix v3.1 — engineering roles read documents and products (DEC-062 amendment, APPROVED 2026-12-15)
Source: DECISION_LOG 2026-12-15 "DEC-062 amendment (engineering roles read documents and products)" (employer, «بله، فقط
خواندن»); seeded in PHASE_03 / 03.5 by `platform_core.0036_dec062_engineering_read_rights`. Found by the 03.5 E2E run:
the DXF register dialog and the die / cliche / package pages list the documents and styles the person can read.
Read-only; no write, approve, release or issue cell is added; every other cell of sections 3, 7, 8 and 9 is unchanged.
`engineering_officer` and `engineering_approver` move to `matrix_version` 3.1. Grant mode SCOPE (GLOBAL).

| Permission | Flags | ENG | ENGA | Note |
|---|---|---|---|---|
| platform.document.read | | ● (≤ S2) | ● (≤ S2) | sensitivity cap S2 = level of the engineering designs (§9) and of the other non-document read roles (§3); a wider cap needs an employer answer |
| identity.product.read | | ● | ● | products, styles, style revisions (as §7) |

`platform.document.download` is **not** granted (not part of the decision).

## 11. Matrix v3.2 — re-queue of a FAILED DXF extraction run (DEC-073 (a), PROVISIONAL, 2026-12-16)
Source: DECISION_LOG 2026-12-16 "DEC-069..DEC-073 applied as PROVISIONAL (DEC-068 default)" (packet
`control/decisions/DEC-069_PACKET.md`, asked 2026-12-15 16:46 UTC, no answer by 18:46 UTC). **PROVISIONAL**: a later
employer answer wins; the change is reversible (migration `platform_core.0038_dec073_dxf_run_retry`, exact inverse).
Seeded in PHASE_03 / 03.6. `engineering_approver` moves to `matrix_version` 3.2; every other cell of sections 3, 7, 8, 9
and 10 is unchanged. Grant mode SCOPE (GLOBAL).

| Permission | Flags | ENG | ENGA | Note |
|---|---|---|---|---|
| engineering.extraction_run.retry | | — | ● | `retryExtractionRun`: a FAILED run is re-queued as a new attempt (max 3 per artifact / rule / parser version), audited + outbox `engineering.extraction_run.requeued`. No MFA / BA / SoD flag: an operational re-queue, not a business approval (open question to the employer: MFA wanted?) |

DEC-071 (b) PROVISIONAL needs **no** matrix change: rule create / golden run / activate use the existing
`engineering.die_code.issue` cell (engineering_approver only, MFA + BA + SoD, section 9); the two-person rule is the
engine's maker != checker (`ACTIVATOR_IS_MAKER`) and the DB CHECK `ck_engineering_die_rule_activation`.

## 12. Matrix v4.0 — PHASE_04 actions (PROPOSED 04.1; DEC-074 (a) APPROVED 2026-12-17, seeded in 04.3 by 0042)
**Status: APPROVED v4.0** — DEC-074 option (a), applied 2026-12-17 07:28 UTC as a DEC-068 default and confirmed
by the employer 2026-12-17 10:56 UTC (DECISION_LOG "employer confirms PHASE_04 decisions"):
the table below is seeded cell by cell by migration `0042_dec074_matrix_v40` (25 permissions, roles
`time_study_observer` and `production_manager` ACTIVE at 4.0 with no user, re-used roles moved to 4.0), and the former
open owner cell is answered by option (a): `owner_admin` does **not** hold `engineering.time_standard.publish`.
The owner's business-approval exception grows from 13 to 19 pairs (aliases, unit conversions, BOM, OPC, standard
approval, time policy). Reverse is refused while a user holds a v4.0 role. A later change needs a new decision and a new
migration. Pinned by `test_phase04_schema.py::test_dec074_matrix_v40_is_seeded_as_approved`.
The original 04.1 status text follows.

Status: **PROPOSED v4.0 — draft of PHASE_04 / 04.1 for the employer (proposal N-1 in
`docs/discovery/PHASE_04_DECISION_INPUTS.md` §5; the orchestrator assigns the DEC id).** Until it is approved no role
holds any PHASE_04 permission (deny by default, DEC-047): every PHASE_04 page answers 403. Option B of N-1 (re-use the
existing roles only) is listed after the table. Conventions as in §1, §7 and §9: `MFA` = fresh MFA step-up (DEC-051
window), `BA` = business approval (owner column follows DEC-056), `SoD` = maker ≠ checker enforced by the engine
(DEC-032). Scope GLOBAL, grant mode SCOPE. Operations and permissions: `docs/api/openapi-draft.yaml` 0.11.0-draft
(planned, `x-aleekhan-step: '04.4'`); the MFA set is pinned by `test_api_contract_planned_phase04.py`
(04.4: implemented in 0.12.0-draft, pinned by `test_api_phase04_contract.py`).

New BUSINESS roles proposed (C-140):
| Code | Meaning | Typical holder (employer decides) |
|---|---|---|
| `time_study_observer` (TSO) | records raw observations, corrections and anomaly flags for the studies he is named on (object scope = study observer list, `OBSERVER_NOT_OF_STUDY`) | time-study / industrial-engineering staff |
| `production_manager` (PM) | reads BOM / OPC / standards (publishing a standard time moved to `planning_manager` in matrix v6.3, signed DEC-011 sheet item 5, migration 0062) | head of production |
Re-used roles: `engineering_officer` (ENG) maker of BOM / OPC / studies; `engineering_approver` (ENGA) approves BOM / OPC /
standards / templates; `product_data_steward` (PDS) extended to the material master (aliases, unit conversions: proposes);
`planning_officer` (PO) reads and issues the production sheet (N-6); `supply_officer` (SUPO), `management_viewer` (MGT) and
`owner_admin` (OA) read.

| Permission (`x-aleekhan-permission`) | Flags | OA | MGT | ENG | ENGA | TSO | PM | PDS | PO | SUPO | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| material.master.read | | ● | ● | ● | ● | — | ● | ● | ● | ● | identity only, no stock (N-3) |
| material.alias.propose | | — | — | ● | ● | — | — | ● | — | — | free-text → Rahkaran item |
| material.alias.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | proposer ≠ decider (`DECIDER_IS_PROPOSER`); PDS approves? (question) |
| material.uom_conversion.propose | | — | — | ● | ● | — | — | ● | — | — | |
| material.uom_conversion.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | per material, within / across unit groups (R-67) |
| engineering.bom.read | | ● | ● | ● | ● | — | ● | ● | ● | ● | supply reads to prepare purchasing (no cost field) |
| engineering.bom.manage | | — | — | ● | ● | — | — | — | — | — | maker: revisions, nodes, lines, imports, waste-rule drafts |
| engineering.bom_reference.manage | | — | — | ● | ● | — | — | ● | — | — | material roles, colours / finishes / prints |
| engineering.bom.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | BOM revisions and waste rules (waste-rule approval BLOCKED, DEC-031) |
| engineering.opc.read | | ● | ● | ● | ● | ● | ● | — | ● | — | |
| engineering.opc.manage | | — | — | ● | ● | — | — | — | — | — | maker |
| engineering.opc_reference.manage | | — | — | ● | ● | — | — | — | — | — | resource classes, operation templates |
| engineering.opc.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | open per style revision, DEC-010 (a) APPROVED (`approveOpcRevision`; approver ≠ maker; a PAIR / shoe route needs `shoe_route_confirmed`); generic operation-template approval stays closed (`approveOperationTemplate` → 409 RULE_NOT_APPROVED `TEMPLATE_APPROVAL_CLOSED`) |
| engineering.time_study.read | | ● | ● | ● | ● | ● | ● | — | — | — | observations without operator identity (N-7) |
| engineering.time_study.manage | | — | — | ● | ● | — | — | — | — | — | study plan, start / close / cancel |
| engineering.time_observation.record | | — | — | ● | — | ● | — | — | — | — | named observers of the study only |
| engineering.time_observation.review | | — | — | — | ● | — | ● | — | — | — | exclusion decision; decider ≠ observer (`DECIDER_IS_OBSERVER`); no MFA (data hygiene, not a business approval) |
| engineering.time_standard.read | | ● | ● | ● | ● | ● | ● | — | ● | — | published standards; drafts to ENG / ENGA / PM only (field / state filter) |
| engineering.time_standard.manage | | — | — | ● | ● | — | — | — | — | — | standard draft from a closed study |
| engineering.time_standard.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | approve / reject / revalidation; BLOCKED (DEC-011) for approve |
| engineering.time_standard.publish | MFA, BA, SoD | — | — | — | — | — | ● | — | — | — | publisher ≠ approver (`PUBLISHER_IS_APPROVER`); BLOCKED (DEC-011) |
| engineering.time_policy.manage | | — | — | ● | ● | — | — | — | — | — | method sheet draft (sampling, allowance, rating) |
| engineering.time_policy.approve | MFA, BA, SoD | ● | — | — | ● | — | ● | — | — | — | BLOCKED (DEC-011); who signs (Engineering + Production?) is part of DEC-011 |
| engineering.production_sheet.read | | ● | ● | ● | ● | — | ● | — | ● | ● | |
| engineering.production_sheet.issue | | — | — | — | — | — | — | — | ● | — | PENDING (N-6); planning issues an immutable snapshot |

Owner column: as DEC-056 / DEC-062 the owner may decide BA rows directly (never his own request); the cells above are a
proposal — the employer confirms whether the owner also publishes standards (left empty: publication is a production
act). `it_ops`, `security_auditor`, `employee` and the roles not listed hold no PHASE_04 permission. No user is assigned
by a migration (DEC-003). The seed migration (04.2) is written only after the decision and is reversible.

Option B of N-1 (no new roles): `engineering_officer` records observations, `engineering_approver` approves and
publishes standards — this merges approve and publish in one role, so the two-person rule of DEC-011 (a) is kept only
by the engine (`PUBLISHER_IS_APPROVER`), and the people pool may be too small; hence A is recommended.

## 13. Matrix v5.0 — PHASE_05 actions (PROPOSED 05.1; DEC-084 (a) PROVISIONAL 2026-12-19, seeded in 05.2 by 0049)
**Status: PROVISIONAL v5.0** — DEC-084 option (a) (= N5-1 (a)), applied 2026-12-19 13:42 UTC as a DEC-068 default
(DECISION_LOG "PHASE_05 decisions PROVISIONAL"; no employer answer yet, a later answer wins): the table below is
seeded cell by cell by migration `0049_dec084_matrix_v50` in PHASE_05 / 05.2 (29 permissions, BUSINESS roles
`planning_manager`, `maintenance_officer`, `line_supervisor` with no user (DEC-003), re-used roles moved to 5.0;
owner business-approval exception 19 -> 26 pairs). Reverse is refused while a user holds a v5.0 role. Formal approval
is part of the PHASE_05 Gate. Pinned by
`test_phase05_schema.py::test_matrix_v50_grants_are_the_section_13_cells_and_no_user_is_assigned`.
The original 05.1 status text follows.
Status: **PROPOSED v5.0 — draft of PHASE_05 / 05.1 for the employer (proposal N5-1 in
`docs/discovery/PHASE_05_DECISION_INPUTS.md` §7; the orchestrator assigns the DEC id).** Until it is approved no role
holds any PHASE_05 permission (deny by default, DEC-047): every PHASE_05 page answers 403. Conventions as in §1, §7,
§9, §12: `MFA` = fresh MFA step-up (DEC-051 window), `BA` = business approval (owner column follows DEC-056), `SoD` =
maker ≠ checker enforced by the engine (DEC-032; `TC/06` "publishing a commitment-producing scenario needs two
separate roles or four-eyes"). Operations and permissions: `docs/api/openapi-draft.yaml` 0.13.0-draft (planned,
`x-aleekhan-step: '05.4'`); the MFA set is pinned by `test_api_contract_planned_phase05.py`. The seed migration is
written only after the decision and is reversible; no user is assigned by a migration (DEC-003).

New BUSINESS roles proposed:
| Code | Meaning | Typical holder (employer decides) |
|---|---|---|
| `planning_manager` (PLM) | approves program versions, scenario runs, resource transfers, planning estimates and FastTrack; never his own (SoD) | head of planning |
| `maintenance_officer` (MNT) | registers machines, proposes parallel slots, records / releases downtime (page 51, PHASE_05 part; N5-4) | maintenance (نت) staff — or the production manager explicitly, if no such unit exists |
| `line_supervisor` (LSUP) | scope LINE (record scope of PHASE_01 `Scope.kind = LINE`): reads own line's plan and roster, creates WHAT_IF scenarios and proposes transfers / planned absences for own line, reports breakdowns; approves nothing | line supervisors |
Re-used roles: `planning_officer` (PO) prepares programs, scenarios, runs and applies an APPROVED run; `production_manager`
(PM, matrix v4.0) owns calendars, roster and skills in the interim (until HR, PHASE_10) and approves calendars, skills and
machine slots; `commercial_manager` (CM) reads commitments and may request FastTrack; `management_viewer` (MGT) and
`owner_admin` (OA) read; `it_ops` (IT) keeps only the PHASE_01 job controls (page 36: `capacity_solve` health and safe
cancel) and holds no PHASE_05 permission.

| Permission (`x-aleekhan-permission`) | Flags | OA | MGT | PO | PLM | PM | MNT | LSUP | CM | Note |
|---|---|---|---|---|---|---|---|---|---|---|
| planning.program.read | | ● | ● | ● | ● | ● | — | — | ● | programs, forecast lines, aggregate demand, gross material requirement |
| planning.program.manage | | — | — | ● | ● | — | — | — | — | maker: programs, versions, forecast lines, consumption apply (PENDING N5-6) |
| planning.program.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | approve / reject versions; approve PENDING (N5-7) |
| planning.demand.read | | ● | ● | ● | ● | ● | — | ● | ● | firm demand read model; LSUP scope LINE |
| planning.capacity.read | | ● | ● | ● | ● | ● | ● | ● | — | available minutes, screening; LSUP scope LINE |
| planning.scenario.read | | ● | ● | ● | ● | ● | — | ● | — | scenarios, runs, allocations, violations, impact; LSUP only own line's scenarios |
| planning.scenario.manage | | — | — | ● | ● | — | — | ● | — | create / update scenarios, transfers, estimates, start / cancel runs, repair; LSUP: own WHAT_IF scenarios and transfers from own line only |
| planning.scenario.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | approve / reject a run; approver ≠ scenario creator |
| planning.schedule.read | | ● | ● | ● | ● | ● | ● | ● | ● | committed schedule, commitments, FastTrack list, control tower; names of roster entries filtered by scope (C-197) |
| planning.schedule.apply | MFA | — | — | ● | ● | — | — | — | — | apply an APPROVED committable run; BLOCKED (DEC-013) + PENDING (N5-2); not a BA flag: the approval already happened in `planning.scenario.approve` |
| planning.transfer.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | PENDING (N5-8); donor supervisor notified |
| planning.estimate.approve | MFA, BA, SoD | — | — | — | ● | — | — | — | — | scenario-only estimates (WHAT_IF_UNVERIFIED) |
| planning.fasttrack.request | | — | — | ● | ● | — | — | — | ● | request / withdraw; CM request is a proposal (question to the employer) |
| planning.fasttrack.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | BLOCKED (DEC-014) |
| resource.line.read | | ● | ● | ● | ● | ● | ● | ● | — | |
| resource.line.manage | | — | — | — | ● | ● | — | — | — | line instances (no capacity figure) |
| resource.calendar.read | | ● | ● | ● | ● | ● | ● | ● | — | |
| resource.calendar.manage | | — | — | — | ● | ● | — | — | — | calendar drafts (interim owner Production; HR in PHASE_10) |
| resource.calendar.approve | MFA, BA, SoD | ● | — | — | — | ● | — | — | — | BLOCKED (DEC-013, DEC-034); approver ≠ maker — with one production manager, the planning manager drafts and the production manager approves |
| resource.workforce.read | | ● | — | ● | ● | ● | — | ● | — | roster and shift assignments; LSUP scope LINE; MGT sees counts only (control tower) |
| resource.workforce.manage | | — | — | — | ● | ● | — | — | — | roster entries (PENDING N5-3), skill proposals, shift assignments |
| resource.skill.approve | MFA, BA, SoD | ● | — | — | — | ● | — | — | — | approve / reject / revoke skill validities (PENDING N5-3); approver ≠ proposer |
| resource.absence.read | | — | — | ● | ● | ● | — | ● | — | S3: kind and interval only; LSUP scope LINE; owner not included (admin ≠ HR, `TC/06`) |
| resource.absence.manage | | — | — | — | — | ● | — | ● | — | record / cancel planned absences (PENDING N5-3) |
| maintenance.machine.read | | ● | ● | ● | ● | ● | ● | ● | — | machines, downtime, machine calendar |
| maintenance.machine.manage | | — | — | — | — | — | ● | — | — | register (PENDING N5-4), update, retire |
| maintenance.machine.approve | MFA, BA, SoD | ● | — | — | — | ● | — | — | — | approve parallel slots (PENDING N5-4); approver ≠ proposer |
| maintenance.downtime.record | | — | — | — | — | ● | ● | ● | — | record / update / cancel downtime; LSUP own line's machines |
| maintenance.downtime.release | | — | — | — | — | ● | ● | — | — | release to production with the actual recovery time |

Owner column: as DEC-056 / DEC-062 / DEC-074 the owner may decide BA rows directly (never his own request); the cells
above are a proposal — the employer confirms. The owner neither applies schedules nor reads planned absences.
`employee`, `security_auditor`, `it_ops` and the roles not listed hold no PHASE_05 permission.

Option B of N5-1 (no new roles): `planning_officer` approves runs, transfers and FastTrack — maker ≠ checker is then kept
only between two planning officers (the engine still refuses self-approval), machines are registered by the production
manager and supervisors have no system access to the plan; hence A is recommended.

## 14. Matrix v6.0 — PHASE_06 actions (PROPOSED 06.1; DEC-094 (a) APPROVED 2026-12-22, seeded in 06.2 by 0054)
**Status: APPROVED v6.0** — DEC-094 (= N6-1) option (a), approved by the employer (card 2026-12-22 06:40 UTC,
`control/decisions/DECISION_LOG.md`). Seeded by `backend/platform_core/migrations/0054_dec094_matrix_v60.py`
(reversible; no user assigned, DEC-003), pinned by `backend/platform_core/tests/test_phase06_matrix.py`. Applied
exactly as the table below, with two points made explicit by the seed:
- **Withheld cells.** The five permissions whose *every* planned operation is blocked by a decision that is still
  OPEN (`x-aleekhan-blocked-by`) exist in the catalogue with their flags but are granted to nobody until that decision
  closes (then a new matrix version grants the cells below): `warehouse.receipt.post` (DEC-015, DEC-017),
  `warehouse.issue.post` (DEC-015), `warehouse.opening.post` (DEC-015), `qa.material_hold.release` (DEC-015),
  `supply.requirement.run` (DEC-015, DEC-017). A permission with at least one unblocked operation is granted; its
  blocked operations answer `RULE_NOT_APPROVED` in the engine whatever the grant (as v5.0 did for its BLOCKED rows).
- **QA rows are SoD too.** `qa.material_hold.release` and `qa.material_grade.set` are listed "MFA, BA" below; the
  approved DB CHECK `ck_permission_ba_is_sod_and_mfa` (DEC-032: every business approval is maker ≠ checker with MFA)
  makes them MFA + BA + SoD (the stricter reading; the engine in 06.3 names the maker of each).
- Owner: `ck_role_technical_no_business_approval` exception grows from 26 to 31 pairs (snapshot account,
  import-profile approve, reconciliation sign-off, count approve, requisition approve; the opening-balance cell is
  withheld). The owner neither posts stock nor releases a QA hold (the open question below keeps the owner column
  of `qa.material_hold.release` empty).

The original 06.1 status text follows.
Status: **PROPOSED v6.0 — draft of PHASE_06 / 06.1 for the employer (proposal N6-1 in
`docs/discovery/PHASE_06_DECISION_INPUTS.md` §7; the orchestrator assigns the DEC id).** Until it is approved no role
holds any PHASE_06 permission (deny by default, DEC-047): every PHASE_06 page answers 403. Conventions as in §1, §7, §9,
§12, §13: `MFA` = fresh MFA step-up (DEC-051 window), `BA` = business approval (owner column follows DEC-056), `SoD` =
maker ≠ checker enforced by the engine (DEC-032; ROLES "creator cannot self-approve if approval materially changes …
warehouse balance"). Operations and permissions: `docs/api/openapi-draft.yaml` 0.16.0-draft (planned,
`x-aleekhan-step: '06.4'`); the MFA set is pinned by `test_api_contract_planned_phase06.py`. The seed migration is
written only after the decision and is reversible; no user is assigned by a migration (DEC-003).

New BUSINESS roles proposed:
| Code | Meaning | Typical holder (employer decides) |
|---|---|---|
| `warehouse_officer` (WHO) | physical receipts, moves, issues, returns, counts, reservations (confirm), GAP cases; applies holds | warehouse staff (انبار مواد) |
| `warehouse_manager` (WHM) | everything of WHO plus snapshot accounting, count approval, opening balance, import-profile approval, reconciliation sign-off; never his own (SoD) | head of the material warehouse |
| `qa_inspector` (QAI) | quarantine / hold / release / reject of material lots, lot grade text (PHASE_08 extends with inspections) | QA (تضمین کیفیت) |
| `supply_manager` (SUPM) | approves purchase requisitions, manages supply orders | head of supply (تأمین) |
| `data_integration_officer` (DIO) | uploads, stages and validates Rahkaran / WH files, proposes import profiles, opens reconciliations | the person who exports from Rahkaran today, or IT data staff (no business approval) |
Re-used roles: `supply_officer` (SUPO, PHASE_03) suppliers, requisitions, supply follow-up, requirement runs;
`planning_officer` (PO) requests separations and runs requirements; `production_manager` (PM), `commercial_manager` (CM),
`management_viewer` (MGT) and `owner_admin` (OA) read. `toolroom_keeper` keeps the tools (PHASE_03) and holds no
PHASE_06 permission; `it_ops` holds none (job health only).

| Permission (`x-aleekhan-permission`) | Flags | OA | MGT | WHO | WHM | QAI | SUPO | SUPM | DIO | PO | PM | CM | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| warehouse.snapshot.read |  | ● | ● | ● | ● | — | ● | ● | ● | ● | ● | — | Rahkaran snapshots with `as_of` / freshness |
| warehouse.snapshot.account | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | — | — | account / reject a snapshot; accounter ≠ batch uploader; BLOCKED (DEC-016) |
| integration.import.read |  | ● | — | ● | ● | — | ● | — | ● | ● | — | — | profiles, batches, findings, staging rows |
| integration.import.upload |  | — | — | — | — | — | — | — | ● | — | — | — | stage / validate / reject a batch (PENDING N6-7 for browser upload) |
| integration.import_profile.manage |  | — | — | — | — | — | — | — | ● | — | — | — | profiles and mapping revisions (PENDING N6-7) |
| integration.import_profile.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | — | — | approver ≠ proposer |
| integration.raw_cell.read |  | ● | — | — | ● | — | — | — | ● | — | — | — | raw cells incl. formula text (S2, PENDING N6-8); never logged |
| integration.reconciliation.read |  | ● | ● | ● | ● | ● | ● | — | ● | ● | ● | — | reconciliations, findings, control totals |
| integration.reconciliation.manage |  | — | — | ● | ● | — | — | — | ● | — | — | — | create (BLOCKED DEC-015 / DEC-016), decide findings, request ERP adjustment (task, PENDING N6-9) |
| integration.reconciliation.signoff | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | — | — | signer ≠ creator; zero open findings (PENDING N6-9) |
| warehouse.stock.read |  | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● | ● | lots, ledger, receipts, counts, availability (BLOCKED DEC-015); MGT / CM: summary views |
| warehouse.location.manage |  | — | — | ● | ● | — | — | — | — | — | — | — | locations (nothing seeded) |
| warehouse.receipt.post |  | — | — | ● | ● | — | — | — | — | — | — | — | physical receipt — Warehouse only (Gate d); BLOCKED (DEC-015, DEC-017), PENDING N6-6 |
| warehouse.stock.move |  | — | — | ● | ● | — | — | — | — | — | — | — | moves between locations |
| warehouse.issue.post |  | — | — | ● | ● | — | — | — | — | — | — | — | issue to production, returns (BLOCKED DEC-015) |
| warehouse.opening.post | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | — | — | opening balance (PENDING N6-2); poster ≠ count approver |
| warehouse.count.manage |  | — | — | ● | ● | — | — | — | — | — | — | — | start counts, record lines, submit |
| warehouse.count.approve | MFA, BA, SoD | ● | — | — | ● | — | — | — | — | — | — | — | approve / reject; approver ≠ counter (PENDING N6-9) |
| qa.material_hold.read |  | ● | ● | ● | ● | ● | ● | — | — | ● | ● | — | quarantines and holds |
| qa.material_hold.apply |  | — | — | ● | ● | ● | — | — | — | — | — | — | adding a restriction is always allowed |
| qa.material_hold.release | MFA, BA | — | — | — | — | ● | — | — | — | — | — | — | QA only, never Warehouse (STATE_EVENT l.26); owner column empty (question); BLOCKED (DEC-015), PENDING N6-6 |
| qa.material_grade.set | MFA, BA | — | — | — | — | ● | — | — | — | — | — | — | lot grade text (PENDING N6-3) |
| warehouse.reservation.read |  | ● | ● | ● | ● | — | ● | — | — | ● | ● | ● | separations and reservations |
| warehouse.reservation.request |  | — | — | ● | ● | — | — | — | — | ● | — | — | open a separation for a serial |
| warehouse.reservation.confirm |  | — | — | ● | ● | — | — | — | — | — | — | — | reserve (BLOCKED DEC-015, DEC-017; PENDING N6-3, N6-4), release, cancel |
| warehouse.gap.read |  | ● | ● | ● | ● | — | ● | ● | — | ● | ● | ● | GAP cases with ETA history |
| warehouse.gap.manage |  | — | — | ● | ● | — | — | — | — | — | — | — | raise, refer to supply |
| warehouse.gap.close |  | — | — | ● | ● | — | — | — | — | — | — | — | close only when covered by receipts (PENDING N6-5); cancel with reason (WHM per N6-5 (a): engine check) — v6.2 (§16): cancel split off into `warehouse.gap.cancel` (WHM only) |
| supply.supplier.read |  | ● | ● | — | ● | — | ● | ● | — | — | — | — | no contact / bank / price |
| supply.supplier.manage |  | — | — | — | — | — | ● | ● | — | — | — | — | PENDING N6-11 |
| supply.requisition.read |  | ● | ● | ● | ● | — | ● | ● | — | ● | — | — | purchase requisitions |
| supply.requisition.manage |  | — | — | — | ● | — | ● | — | — | ● | — | — | create / cancel (from GAP, requirement run, manual) |
| supply.requisition.approve | MFA, BA, SoD | ● | — | — | — | — | — | ● | — | — | — | — | approver ≠ requester (PENDING N6-11) |
| supply.order.read |  | ● | ● | ● | ● | — | ● | ● | — | ● | ● | — | supply orders, ETA history |
| supply.order.manage |  | — | — | — | — | — | ● | ● | — | — | — | — | follow-up orders (PENDING N6-11), ETA revisions, delivery notices — never a receipt |
| supply.requirement.read |  | ● | ● | — | ● | — | ● | ● | — | ● | — | — | requirement runs |
| supply.requirement.run |  | — | — | — | — | — | ● | — | — | ● | — | — | start a run (BLOCKED DEC-015, DEC-017; PENDING N6-13) |

Owner column: as DEC-056 / DEC-062 / DEC-074 / DEC-084 the owner may decide BA rows directly (never his own request);
the owner neither posts stock nor releases a QA hold (question to the employer: should the owner hold
`qa.material_hold.release` at all?). `employee`, `security_auditor`, `it_ops`, `toolroom_keeper` and the roles not listed
hold no PHASE_06 permission. Scope: GLOBAL for all rows (one material warehouse assumed; a per-warehouse scope
`Scope.kind = WAREHOUSE` is proposed only if the answer to DECISION_INPUTS §6 A shows several warehouses).

Option B of N6-1 (re-use existing roles only): `toolroom_keeper` posts material receipts and `supply_officer` approves
requisitions — split of duty between Supply and Warehouse (Gate d) and maker ≠ checker on requisitions are then lost;
hence A is recommended.

## 15. Matrix v6.1 — grants released by DEC-015 (a) (APPROVED 2026-12-23; seeded in 06.8 by 0060)
**Status: APPROVED basis** — DEC-015 option (a) was approved by the employer (card 2026-12-23 10:32 UTC,
`control/decisions/DECISION_LOG.md`; it confirms the PROVISIONAL DEC-068 default of 2026-12-22). Seeded by
`backend/platform_core/migrations/0060_dec015_matrix_v61.py` (reversible; no new permission, role or cell; no user
assigned, DEC-003), pinned by `backend/platform_core/tests/test_phase06_matrix.py`. Only the section-14 cells whose
**only** withholding reason was DEC-015 are granted, with the holders already in that table:

| permission | flags | granted to (v6.1) | why now |
|---|---|---|---|
| warehouse.issue.post |  | warehouse_officer, warehouse_manager | withheld in v6.0 only for DEC-015 (now APPROVED) |
| warehouse.opening.post | MFA, BA, SoD | owner_admin, warehouse_manager | withheld in v6.0 only for DEC-015; DEC-095 (c) APPROVED; poster ≠ count approver / snapshot accountant |

Still **withheld** (granted to nobody, 403 for every role):
- `warehouse.receipt.post`, `supply.requirement.run` — DEC-017 (units) is still OPEN (the requirement run is also
  gated by DEC-106).
- `qa.material_hold.release` — no longer blocked by DEC-015, but per DEC-143 the quality manager decides on
  releases; the PHASE_08 thread grants it to its new `quality_manager` role (the section-14 `qa_inspector` cell is not
  granted).

Owner: the `ck_role_technical_no_business_approval` exception grows from 31 to 32 pairs (+ `warehouse.opening.post`,
the section-14 OA cell; `authz.policy.OWNER_BA_ACTIONS`). The owner still never posts a receipt / move / issue and
never releases a QA hold. `owner_admin`, `warehouse_officer` and `warehouse_manager` move to `matrix_version` 6.1;
every other role keeps its version; the 37 catalogue rows stay `matrix_version` 6.0 / DEC-094.

## 16. Matrix v6.2 — grant released by DEC-017 (b) (APPROVED 2026-12-24; seeded in 06.8 final wiring by 0061)
**Status: APPROVED basis** — DEC-017 option (b) was approved by the employer (card 2026-12-24 04:35 UTC,
`control/decisions/DECISION_LOG.md`; it replaces the PROVISIONAL DEC-068 default of 2026-12-23). Seeded by
`backend/platform_core/migrations/0061_dec017_matrix_v62.py` (reversible; one new permission for DEC-098 (a), no
new role; no user assigned, DEC-003), pinned by `backend/platform_core/tests/test_phase06_matrix.py`.

| permission | flags | granted to (v6.2) | why now |
|---|---|---|---|
| warehouse.receipt.post |  | warehouse_officer, warehouse_manager | withheld in v6.0 for DEC-015 + DEC-017, both APPROVED; only Warehouse posts a receipt (`RECEIPT_NOT_BY_SUPPLY`) |
| warehouse.gap.cancel (new row, «لغو پرونده GAP», DEC-098) |  | warehouse_manager | DEC-098 (a) APPROVED 2026-12-24: "a GAP closes only by a warehouse receipt; the warehouse manager may cancel it with a reason". `cancelGapCase` requires it (reason 3..500 chars, 400 without) |

Still **withheld** (granted to nobody, 403 for every role):
- `supply.requirement.run` — DEC-017 (b) and DEC-106 (a) are APPROVED and its rule gates are open, but its only
  operation `startRequirementRun` stays PLANNED in the contract (the input assembly from the database is not built,
  not routed). It goes to its section-14 holders (`supply_officer`, `planning_officer`) with the step that implements
  the run.
- `qa.material_hold.release` — per DEC-143 the quality manager decides on releases; the PHASE_08 thread grants it to
  its new `quality_manager` role (unchanged from v6.1).

`qa.material_grade.set` keeps its v6.0 holder (`qa_inspector`) on this branch: per DEC-143 the quality manager
decides, and PHASE_08 moves it to `quality_manager` in its matrix 8.0.

DEC-098 (a): the v6.0 cell `warehouse.gap.close` ("close or cancel a GAP", `warehouse_officer` and
`warehouse_manager`) is split. `warehouse.gap.close` keeps its holders and now only closes (`closeGapCase`, refused
with `GAP_UNCONFIRMED_RECEIPT` while `qty_open > 0`; only a warehouse receipt allocation lowers `qty_open`); its label
becomes «بستن پرونده GAP» (no «یا لغو»). The cancel is the new row `warehouse.gap.cancel` (`matrix_version` 6.2,
`decision_id` DEC-098), held by `warehouse_manager` only. The reverse of 0061 removes the row and its grant and
restores the v6.0 label.

06.8 GAP allocation (DEC-098 (a), no matrix change): allocating a posted receipt to a GAP (`allocateGapReceipt`) and
listing the receipts that may still lower it (`listGapReceiptCandidates`) reuse `warehouse.receipt.post`
(`warehouse_officer`, `warehouse_manager`): allocating is part of receiving. The GAP closes automatically when an
allocation brings `qty_open` to 0, so `warehouse.gap.close` (`closeGapCase`) is kept but no longer reachable in
practice (409 for every GAP; the page-19 UI no longer offers it). No new permission was added.

Owner: no change (the 32 business-approval pairs of v6.1 stay 32; receipt posting has no MFA / BA flag and the owner
never posts a receipt). `warehouse_officer` and `warehouse_manager` move to `matrix_version` 6.2; `owner_admin` stays
on 6.1; every other role keeps its version; the 37 catalogue rows stay `matrix_version` 6.0 / DEC-094 (38 PHASE_06
rows with `warehouse.gap.cancel`).

## 17. Matrix v6.4 — style time groups, DEC-011 signed sheet item 6 (signed 2026-12-24; seeded by 0064)
**Status: APPROVED basis (the rule) / interpretation of the holders listed for the employer** — DEC-011 signed
time-study method sheet item 6: "a time may be reused for other styles in groups approved by engineering"
(`control/decisions/DECISION_LOG.md`, 2026-12-24 11:33 UTC). Seeded by
`backend/platform_core/migrations/0064_dec011_style_time_groups.py` (reversible; three new catalogue rows, no new
role, no user assigned, DEC-003), pinned by
`backend/platform_core/tests/test_phase04_style_time_groups.py::test_matrix_v64_grants_and_flags` and the 0064
round-trip tests. The preceding v6.3 (migration `0062_dec011_matrix_v63`, sheet item 5) moved
`engineering.time_standard.publish` from production_manager to planning_manager and gave planning_manager
`engineering.time_standard.read` / `engineering.time_study.read`.

| permission (new row, `matrix_version` 6.4, `decision_id` DEC-011) | flags | granted to | operations |
|---|---|---|---|
| engineering.style_time_group.read («مشاهده گروه‌های زمان مدل») | | engineering_officer, engineering_approver, planning_manager, production_manager | `listStyleTimeGroups`, `getStyleTimeGroup`, `listStyleTimeGroupStyleOptions` |
| engineering.style_time_group.manage («ثبت و ارسال گروه زمان مدل») | | engineering_officer | `createStyleTimeGroup`, `submitStyleTimeGroup` |
| engineering.style_time_group.approve («تأیید یا رد گروه زمان مدل») | MFA, BA, SoD | engineering_approver (the head of engineering, sheet item 5) | `approveStyleTimeGroup`, `rejectStyleTimeGroup`; the maker or the submitter never decides (`APPROVER_IS_MAKER`, DB CHECK `ck_engineering_style_time_group_decided_by_other`) |

Owner: `owner_admin` holds none of the three (DEC-003: admin ≠ business approval); the
`ck_role_technical_no_business_approval` exception does not change. `it_ops`, `security_auditor`, `employee`,
`time_study_observer`, `planning_officer` and every other role hold none (403). The four granted roles move to
`matrix_version` 6.4 (engineering_officer / engineering_approver from 4.0, planning_manager / production_manager from
6.3); every other role keeps its version. Planning and production only read: the reuse itself is applied by the
engine when a standard is resolved (`resolveTimeStandard`, PHASE_05 snapshot), never by a planning write. The reverse
of 0064 is refused while a group row exists (`STYLE_TIME_GROUP_ROLLBACK_REFUSED`); otherwise it removes exactly the
v6.4 grants and the three rows and restores the four versions.
