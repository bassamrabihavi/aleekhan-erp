# Mock / UI binding — how the DRAFT catalog maps to real APIs (PHASE_00 / 00.1)

Status: DRAFT rules. Sources: `handoff/08_UI_AND_UX/UI_HANDOFF_INSTRUCTIONS_FA.md`, `DESIGN_CATALOG_52/README_FIRST_FA.md`, `UI_PAGE_PHASE_MAP.csv`, catalog `API_CONTRACT.md` / `DATA_MODEL.md` / `QA_TESTS.md` per group, `00_START_HERE/DECISION_AND_PRECEDENCE.md` (level 5 = DRAFT prototypes), `PHASE_00.md` (forbidden: mock as ERP reality).

## 1. Status of the catalog
- 52 pages, all `DRAFT`, `approved=False` (UI_PAGE_PHASE_MAP.csv). Pages 1–2 have no HTML (DEC-027). Page 41 has no phase (CONFLICTS C-18).
- HTML/JS, sample numbers, KPI values, buttons and catalog API paths are **references for layout and flow only**, not approved behaviour, not data, not API contracts (precedence level 5).
- PHASE_00 binds **no** catalog page. Step 00.5 is a smoke shell only (CONFLICTS C-16).

## 2. Binding rules (normative for every UI step xx.5)
1. **No mock presented as real.** A screen element shows a value only if it comes from a real backend endpoint of the same commit. No hard-coded numbers, no fixture JSON in production bundles, no MSW/mock service worker outside unit tests.
2. **Unbound = visibly unavailable.** A widget whose endpoint does not exist yet is not rendered, or is rendered as a labelled placeholder `در دست ساخت — به داده واقعی متصل نیست` with no numbers. Placeholders are excluded from acceptance screenshots or explicitly labelled in the report.
3. **Blocked rules surface the decision.** If the API returns `409 RULE_NOT_APPROVED` with `decision_id`, the UI shows `این قاعده هنوز تصویب نشده است (DEC-xxx)` and disables the action; it never computes the rule client-side.
4. **Server is authority.** Buttons are shown/enabled from a server-side permission response (access gate), but hiding is cosmetic: every action is re-checked on the backend (SECURITY_BASELINE §1).
5. **Freshness is explicit.** Any imported/snapshot value (stock, Rahkaran code, tracker) displays `as_of`/source and a stale badge; never labelled real-time (SOURCE_MAPPING §7).
6. **Synthetic data is labelled.** Dev/test/staging seed data is synthetic, marked in-UI with an environment banner (`محیط آزمایشی — داده ساختگی`); production has none.
7. **Port, don't paste.** Catalog HTML/JS is not imported into the app; pages are rebuilt as React components on design-system tokens (RTL, 1440/1180/768/390, mobile cards, loading/empty/error/stale/forbidden/offline states).
8. **Every bound page has a binding sheet** (below) in its phase's xx.1, reviewed with the page owner before xx.5.

## 3. Binding sheet template (one per page, filled in that page's phase)
| Field | Content |
|---|---|
| Page / title / phase | e.g. 46 امنیت و کاربران / PHASE_01 |
| Owner (business) | role that signs UAT |
| Catalog reference | prototype path (read-only reference) |
| Entities | from DATA_TABLE.md |
| Element → endpoint | each table/card/field → `GET /api/v1/...` + JSON pointer |
| Action → endpoint | each button → `POST /api/v1/.../{action}` + permission id + idempotency + If-Match |
| States | loading / empty / error / stale / forbidden / offline text (fa) |
| Blocked elements | element → DEC-xxx |
| Catalog items rejected | elements of the prototype not adopted, with reason |
| Tests | Playwright spec names + 4 viewport screenshots + role allow/deny |

## 4. Catalog-to-module mapping (DRAFT paths → canonical module, CONFLICTS C-09/C-10)
| Catalog group (DRAFT) | Pages | Canonical module prefix (proposal) | Phase |
|---|---|---|---|
| 29_36 `/core/product-codes`, `/core/serials`, `/commercial/order-drafts` | 1,2,4,29,33 | `/identity/...`, `/commercial/...` | 02 |
| 07_08, 09_10, 11_12, 13_20 dies/cliches/jigs/skiving/package | 7–14,17 | `/engineering/...` | 03 |
| 05_06 `/serials/{id}/production-sheet`, `cut-list`; 13_20 BOM/OPC | 5,6,15,16 | `/engineering/bom-revisions`, `/engineering/opc-revisions`, production-sheet under `/engineering` or `/production` (decide in 04.1) | 04 |
| 29_36 planning, 51 | 3,30–33,51 | `/planning/...` | 05 |
| 13_20 warehouse/GAP, 43/44/49, 05_06 `/integrations/wh/imports`, `/erp/materials` | 18–20,24,43,44,49 | `/warehouse/...`, `/imports/...` | 06 |
| 21_28 `/cutting/...`, `/production/...` command style | 21–23,28,48 | `/production/...` (resource + action) | 07 |
| 21_28 `/qa/...`, `/qc/...`, 50 | 24,25,50 | `/quality/...` | 08 |
| 21_28 `/finished-goods/...`, `/dispatch/...` | 26,27 | `/fg/...`, `/dispatch/...` | 09 |
| 29_36 `/costing/...`, `/analytics/...`; 37_38 | 34,35,37,38 | `/costing/...`, `/reports/...` (no free query, C-12) | 10 |
| 29_36 `/admin/health`, `/admin/jobs`; 39,40,42,46 | 36,39,40,42,46 | `/admin/...`, `/platform/...` | 01 (+11) |
| 45_52 AI/rules | 45,47 | `/ai/...` read-only, `/admin/rules` | 11 |
| 52 pilot | 52 | to define (DEC-038) | 13/14 |

## 5. PHASE_00 binding
| UI element (00.5 smoke shell) | Endpoint (docs/api/openapi-draft.yaml) |
|---|---|
| system status chip | `GET /api/v1/health/ready` |
| footer build/version | `GET /api/v1/version` |
| "no access" state demo | `GET /api/v1/access-gate/check` → 401 / DENY |

## 6. PHASE_01 binding sheets (01.1, DRAFT — reviewed with the page owner before 01.5)

Contract: `docs/api/openapi-draft.yaml` 0.5.0-draft (all PHASE_01 operations are `x-aleekhan-status: planned`,
implemented in 01.4). Permissions: `docs/security/PERMISSION_MATRIX_DRAFT.md` (PROPOSED, DEC-049). Catalog pages
are DRAFT, `approved=False`; prototypes were read as text only. Legend: **BOUND** = element → endpoint of this
contract; **BLOCKED (DEC)** = rendered disabled with `این قاعده هنوز تصویب نشده است (DEC-xxx)` when the API
answers `RULE_NOT_APPROVED`; **REJECTED** = catalog element not adopted (reason given). Every page: states
loading / empty / error (Persian message + retry) / stale (if `as_of`) / forbidden (403/404) / offline; RTL;
screenshots 1440/1180/768/390 (C-32); allow/deny Playwright test per role; environment banner on non-production.

### 6.0 Shared shell (all PHASE_01 pages)
| Element | Endpoint / rule | Status |
|---|---|---|
| login form (username, password) | `GET /auth/login` (CSRF cookie) then `POST /auth/login`; error text for 401 is one generic message (no "user not found") | BOUND |
| MFA code step | `POST /auth/mfa/verify` | BLOCKED (DEC-050) |
| forced password change at first login | `POST /auth/password/change` | BLOCKED (DEC-051) |
| user menu (name, logout, my sessions) | `GET /me`, `POST /auth/logout`, `GET /auth/sessions`, `POST /auth/sessions/{session_id}/revoke` | BOUND |
| role-aware navigation | `GET /me/permissions` → show a menu item only if a required action is granted (cosmetic; backend re-checks) | BOUND |
| step-up prompt | any 401 `MFA_REQUIRED` → MFA dialog, then retry with the same Idempotency-Key | BLOCKED (DEC-050) until a factor exists |
| footer version | `GET /version` (public, C-17) | BOUND (PHASE_00) |

### 6.1 Page 36 — سلامت سیستم و Job (owner: IT / مدیریت سیستم; PHASE_01 part per C-34)
Catalog: `29_36_commercial_planning_admin/index.html?page=36`.
| Element | Endpoint → field | Status |
|---|---|---|
| component status chips | `GET /admin/health` → `components[]` | BOUND |
| outbox backlog / dead letters | `GET /admin/health` → `outbox.pending`, `outbox.failed`, `outbox.dead_letter`, `outbox.oldest_pending_at` | BOUND |
| job counters | `GET /admin/health` → `jobs.running`, `jobs.queued`, `jobs.failed_24h` | BOUND |
| security counters | `GET /admin/health` → `security.failed_logins_24h`, `security.locked_users` | BOUND |
| job table (id, type, state, progress, time) + filter | `GET /admin/jobs?state=&job_type=` → `items[]`; `progress` shown only when not null (no invented %); duration computed in UI from `started_at`/`finished_at` | BOUND |
| job type flags (protected) | `GET /admin/job-definitions` → `protected`, `cancellable` | BOUND |
| "پایان امن" (safe cancel) | `POST /admin/jobs/{job_id}/request-cancel` (reason dialog, MFA step-up, If-Match + Idempotency-Key); disabled for `protected` or not `cancellable` | BOUND |
| "توقف اجباری" (force cancel) | — | REJECTED in PHASE_01 (C-31; DEC-024, PHASE_11) |
| KPI "سلامت کلی ۹۶٪" | — | REJECTED (no formula; fabricated number, C-34/C-43) |

### 6.2 Page 39 — تسک‌ها و تأییدها (owner: گردش کار; all units)
Catalog: `37_44_hr_workflow_docs_data/index.html?page=39`.
| Element | Endpoint → field | Status |
|---|---|---|
| inbox list + filters (همه / نیازمند تصمیم / در حال انجام / مسدود) | `GET /workflow/tasks?inbox=mine\|my_units&status=` → `items[]` (subject, status, assignee, due_at, related) ; "نیازمند تصمیم" = `GET /workflow/approvals?inbox=to_decide` | BOUND |
| counters (کارهای من، منتظر تأیید، مسدود، سررسید امروز) | counts derived only from the returned pages with explicit "حداقل" wording, or omitted; no stored KPI endpoint in 0.5.0 | BOUND (derived) — catalog sample numbers REJECTED |
| task detail panel | `GET /workflow/tasks/{task_id}` | BOUND |
| state stepper (ایجاد … بسته‌شدن) | `Task.status` mapped to STATE_TRANSITIONS §4.3 | BOUND |
| start / complete / block / unblock | `POST /workflow/tasks/{task_id}/start\|complete\|block\|unblock` | BOUND |
| "درخواست ارجاع" (reassign) | `POST /workflow/tasks/{task_id}/reassign` (reason) | BOUND |
| "ثبت نتیجه" / close | `POST /workflow/tasks/{task_id}/verify-close` (only for verifier ≠ completer) | BOUND |
| approval card (approve / reject / withdraw) | `GET /workflow/approvals/{approval_id}`, `POST …/approve\|reject\|withdraw` | BLOCKED (DEC-032) for approve/reject; withdraw BOUND |
| approval route display | `Approval.route[]` | BLOCKED (DEC-048) |
| SLA clock / SLA pause | — | REJECTED in PHASE_01 (no approved rule, STATE_TRANSITIONS §4.3) |
| meetings, referrals, notifications panel | — | REJECTED in PHASE_01 (no entity/contract; notification channel not decided) |
| serial references ("سریال ۲۴۵۱") | `Task.related` shown as entity type/id only; serials exist from PHASE_02 | BOUND (generic ref) |

### 6.3 Page 40 — مدیریت اسناد (owner: سرویس اسناد; PHASE_01 part)
Catalog: `37_44_hr_workflow_docs_data/index.html?page=40`.
| Element | Endpoint → field | Status |
|---|---|---|
| document list + type filter (DXF/BOM/OPC/IMG/DOC) | `GET /documents?document_type=&entity_type=&entity_id=` | BOUND (type keys are data, no hard-coded list) |
| breadcrumb "Product → Style → Serial" | `Document.owner_entity` (type/id) | BOUND as generic ref; product/style/serial resolution PHASE_02+ |
| revision table (نسخه، وضعیت، تأییدکننده) | `GET /documents/{document_id}/revisions` → `revision_no`, `status`, `approved_by`, `scan_status` | BOUND |
| hash / size / type | `DocumentRevision.sha256`, `size_bytes`, `media_type` (server-detected) | BOUND |
| upload new revision | `POST /documents/{document_id}/revisions` (multipart) → shows QUARANTINED badge until CLEAN | BLOCKED (DEC-053) |
| download | `GET …/revisions/{revision_id}/content` (attachment; enabled only when CLEAN) | BOUND |
| submit / approve / reject | `POST …/submit-review`, `…/approve`, `…/reject` | submit BOUND; approve/reject BLOCKED (DEC-032) |
| UNC path "Y:\\…" | `Document.legacy_location_ref` as plain text with label "مرجع قدیمی (فقط متن)" | BOUND (text only, C-29) |
| check-out / check-in | — | REJECTED in PHASE_01 (C-46) |
| "فایل با خطای Hash" counter | — | REJECTED (no integrity-run endpoint for documents in 0.5.0) |

### 6.4 Page 42 — پارامترها و چیدمان UI (owner: مدیریت سیستم; PHASE_01 part per C-33)
Catalog: `37_44_hr_workflow_docs_data/index.html?page=42`.
| Element | Endpoint → field | Status |
|---|---|---|
| parameter catalogue table | `GET /admin/parameters` → key, label_fa, datatype, owner_module, classification, active value | BOUND |
| value history | `GET /admin/parameters/{parameter_key}/values` | BOUND |
| define parameter | `POST /admin/parameters` | BOUND |
| propose value (effective_from) | `POST /admin/parameters/{parameter_key}/values` | BOUND |
| publish | `POST …/values/{value_revision_id}/publish` | BLOCKED (DEC-032); BUSINESS_RULE parameters BLOCKED by their own decision id |
| dynamic field list / create / edit label (system key read-only) | `GET/POST /admin/dynamic-fields`, `PATCH /admin/dynamic-fields/{field_key}` | BOUND (DRAFT only) |
| zone designer, ordering, form preview, layout publish/rollback | — | REJECTED in PHASE_01 → PHASE_11 (C-33) |
| counters ("پارامترهای فعال ۲۸" …) | — | REJECTED (sample numbers) |

### 6.5 Page 46 — امنیت و کاربران (owner: مدیریت سیستم / کارفرما)
Catalog: `45_52_ai_security_pilot/index.html?page=46`.
| Element | Endpoint → field | Status |
|---|---|---|
| user list + status filter + search | `GET /admin/users?status=&q=` | BOUND |
| create user | `POST /admin/users` | BLOCKED (DEC-051) (initial credential) |
| user detail / edit | `GET/PATCH /admin/users/{user_id}` | BOUND |
| disable / enable / unlock | `POST /admin/users/{user_id}/disable\|enable\|unlock` (reason, MFA) | BOUND |
| reset password / reset MFA | `POST …/reset-password`, `…/reset-mfa` | BLOCKED (DEC-051 / DEC-050) |
| sessions of user + revoke all | `GET /admin/users/{user_id}/sessions`, `POST …/sessions/revoke-all` | BOUND |
| roles list / role detail with permissions | `GET /admin/roles`, `GET /admin/roles/{role_id}`, `GET /admin/permissions` | BOUND |
| create/edit DRAFT role | `POST /admin/roles`, `PATCH /admin/roles/{role_id}` | BOUND |
| activate role | `POST /admin/roles/{role_id}/activate` | BLOCKED (DEC-049) |
| role assignments (grant with scope + validity, revoke) | `GET/POST /admin/role-assignments`, `POST …/{assignment_id}/revoke`; self-assignment shows a warning and is flagged | BLOCKED (DEC-049) for grant; revoke BOUND |
| "role × action" yes/no table (catalog sample) | `GET /admin/users/{user_id}/effective-permissions` (explain view) | BOUND — catalog sample rows REJECTED |
| security events / access history | `GET /audits?resource_type=user&…` (MFA step-up) | BOUND |
| counters (کاربران فعال ۴۲، ورود ناموفق ۳ …) | `GET /admin/health` → `security.*`; user count only from list paging | BOUND for security.*; sample numbers REJECTED |
| temporary access / Break Glass | — | REJECTED in PHASE_01 → DEC-054 |
| "درخواست بازبینی دسترسی" | — | REJECTED (C-28: role changes are direct grants by owner/admin; review cycle not decided) |

### 6.6 Org tree view (DEC-043; new view inside page 46 or its own route)
| Element | Endpoint → field | Status |
|---|---|---|
| tree (units → positions → holders) with expand/collapse, keyboard navigation (arrow keys, `aria-expanded`), mobile = nested cards | `GET /org/tree?as_of=&root_unit_id=&depth=` → `roots[]` recursively; `truncated` → "بیشتر…" loads the subtree with `root_unit_id` | BOUND |
| "as of" date picker (Jalali display, UTC query) | `as_of` | BOUND |
| unit detail / edit / move / deactivate | `GET/PATCH /org/units/{unit_id}`, `POST …/move`, `POST …/deactivate` | BOUND |
| create unit / position / put a user in a position | `POST /org/units`, `POST /org/positions`, `POST /org/position-assignments` | BLOCKED (DEC-048) (unit types, holder kinds) |
| reports-to line | `Position.reports_to_position_id` | BOUND (display) |
| "approval route follows the tree" indicator | — | BLOCKED (DEC-048) |
| holder names | `holders[].display_name`, visible per `platform.org.read` | BOUND (DEC-048 may restrict) |

### 6.7 Catalog API names → 0.5.0 operations (for traceability)
| Catalog (DRAFT) | 0.5.0 |
|---|---|
| 39 ListTaskInbox / GetPendingApprovals / CreateTask / AssignTask / CompleteTask / RequestReassignment / ApproveTaskClosure | listTasks / listApprovals / createTask / reassignTask / completeTask / reassignTask / verifyCloseTask |
| 39 GetTaskDependencies | `Task.blocked_by` (no dependency graph in PHASE_01) |
| 40 SearchDocumentRegistry / GetDocumentRevisions / ValidateFileHash / SubmitDocumentReview / ApproveRevision | listDocuments / listDocumentRevisions / `DocumentRevision.sha256` (server-computed) / submitDocumentRevision / approveDocumentRevision |
| 40 CheckoutDocument / CheckinDocument | not adopted (C-46) |
| 42 GetParameterCatalog / CreateParameterDraft | listParameters / createParameterDefinition + proposeParameterValue |
| 42 PreviewLayout / ReorderLayoutFields / ValidateLayout / SubmitLayoutApproval / PublishLayoutRevision / RollbackLayout | PHASE_11 (C-33) |
| 46 ListUsers / GetEffectivePermissions / GetSecurityEvents | listUsers / getUserEffectivePermissions / listAuditEvents |
| 46 RequestRoleChange / ExpireTemporaryAccess / RequestBreakGlass | createRoleAssignment (direct, C-28) / `RoleAssignment.valid_to` / DEC-054 |
| 36 admin/jobs, request-cancel, request-force-cancel, admin/health | listJobs, requestJobCancel, — (C-31), getHealthDetail |

## 7. PHASE_02 binding sheets (02.1, DRAFT — reviewed with the page owner before 02.5)

Contract: `docs/api/openapi-draft.yaml` **0.7.0-draft**. Every PHASE_02 operation is `x-aleekhan-status: planned`
and `x-aleekhan-step: '02.4'`, and none is routed yet. Permissions are proposals (`identity.*`, `commercial.*`)
waiting for **DEC-057**. Until then no role holds them, so every page answers 403 for everyone except where a
PHASE_01 role is explicitly extended by DEC-057. Catalog pages are DRAFT, `approved=False`; prototypes were read as
text and images only.

Legend as in §6: **BOUND**, **BLOCKED (DEC)**, **REJECTED**, plus **LATER (PHASE_xx)** = a widget whose data belongs
to a later phase. A LATER widget is not rendered, or shows the placeholder `در دست ساخت — به داده واقعی متصل نیست`
with no number (rule 2). Every page has the states loading / empty / error (Persian message + retry) /
stale (if `as_of`) / forbidden (403/404) / offline, is RTL, has screenshots at 1440/1180/768/390, an allow/deny
Playwright test per role, and the environment banner outside production. Codes and serials are always shown LTR
inside RTL text (`dir="ltr"`, monospace), never with Persian digits, never re-formatted.

### 7.0 Shared elements (all PHASE_02 pages)
| Element | Binding |
|---|---|
| Code display | `Code14` string as returned; copy button copies the exact 14 characters; no thousands separator, no digit conversion |
| Serial display | `serial_number` string as returned; the customer's own serial is shown only as an ExternalRef with its namespace label |
| "Rule not approved" banner | any 409 `RULE_NOT_APPROVED` → `این قاعده هنوز تصویب نشده است (DEC-005)` / `(DEC-006)` / `(DEC-057)` / `(DEC-059)`; the action stays disabled |
| Search box (serial / style / product / PO no.) | `listSerials?q=`, `listProducts?q=`, `listCustomerOrders?external_po_number=` (server-side search, cursor pagination) |
| Dates | ISO date from the API → Jalali display (Asia/Tehran); input in Jalali, sent as ISO |

### 7.1 Page 1 — مرکز کنترل سریال، نمای خلاصه (owner: برنامه‌ریزی; DEC-027 for layout)
Catalog reference: no HTML (`prototype_path: null`); concept image `01_02_concepts/داشبورد_کنترل_سریال_*.png` (layout only).
| Element (concept) | Binding | Status |
|---|---|---|
| Serial header: number, product name, product code, customer/brand, required grade label, quantity, program/week | `getSerial` → `serial_number`, `style`, `product_code`, `customer`, `brand`, `quantity`, `uom`; `required_quality_requirement` (text label only, C-68); program = `program_ref` text | BOUND (after DEC-006 serials exist) |
| Status chip ("در تولید") | `Serial.status` (PHASE_02 values ALLOCATED / CANCELLED only) | BOUND; production states LATER (PHASE_07) |
| "Fast Track" tag | — | LATER (PHASE_05, DEC-014) |
| Product photo | — | REJECTED for PHASE_02 (no approved image source; documents module could hold it later) |
| Stage tracker (مواد و انبار → مهندسی → تأمین → برش → دوخت → کنترل کیفیت → آماده محصول) with WIP/Hold counts | — | LATER (PHASE_03/06/07/08/09); rendered as the placeholder; never with sample numbers |
| Active problems (material shortage, machine failure) | — | LATER (PHASE_06/07) |
| Decisions and tasks | `listTasks` / `listApprovals` filtered by `resource = serial` (PHASE_01 operations) + `listChangeRequests?serial_id=` | BOUND (change requests); tasks/approvals BOUND |
| Overall progress %, produced/remaining/FG/shipped counts | — | LATER (PHASE_07/09; Quantity Ledger, not a text state) |
| Material readiness %, complete/shortage/hold/awaiting counts | — | LATER (PHASE_06) |
| Current location (line, station counts, last record) | — | LATER (PHASE_07) |
| Quality standard and grade split | — | LATER (PHASE_08, DEC-019) |
| Bottom navigation (خانه، برنامه‌ریزی، ثبت، گزارش‌ها، بیشتر) | shared shell navigation of PHASE_01; "ثبت" opens page 29 if `commercial.order.manage` is held | BOUND (shell) |
| Notifications badge | PHASE_01 notifications are not implemented (01.2 note) | REJECTED until a notification endpoint exists |

### 7.2 Page 2 — مرکز کنترل سریال، تب سفارش (owner: بازرگانی + برنامه‌ریزی; DEC-027)
Catalog reference: no HTML; concept image `01_02_concepts/داشبورد_مدیریت_تولید_سریال_*.png` (layout only).
| Element | Binding | Status |
|---|---|---|
| Order header (order no., customer PO no., customer, brand, order type, order date, requested due date, status, current version) | `getCustomerOrder` | BOUND |
| Lines table (line no., style, style revision, product code, quantity + uom, due date, line status, serial) | `getCustomerOrder.lines[]` | BOUND |
| Serial snapshot of this line (what was committed) | `listSerialSnapshots` (latest + history) | BOUND (after DEC-006) |
| Order version history (v1 at confirm, one per applied change) | `listCustomerOrderVersions`, `getCustomerOrderVersion` (diff rendered client-side between two images) | BOUND |
| External references (Rahkaran project code, contract no., customer style/serial) | `listExternalRefs?target_type=customer_order&target_id=` and per line/serial | BOUND (namespaces: DEC-058) |
| Timeline (created, validated, confirmed, allocated, changes) | `getSerialTracking.events[]` (audit-backed, ids + times only) | BOUND |
| Actions: validate, reopen, confirm, release to plan, cancel (DRAFT/VALIDATED), allocate serial, request change | `validateCustomerOrder`, `reopenCustomerOrder`, `confirmCustomerOrder` (BLOCKED DEC-057/DEC-006), `releaseCustomerOrderToPlan` (BLOCKED DEC-057), `cancelCustomerOrder`, `allocateSerial` (BLOCKED DEC-006/DEC-057), `createChangeRequest` (BLOCKED DEC-059) | BOUND / BLOCKED as listed |
| Price, margin, invoice | — | LATER (PHASE_10); never in PHASE_02 |

### 7.3 Page 4 — ردیابی محصولات و استایل‌ها / Product 360 (owner: مهندسی + برنامه‌ریزی)
Catalog reference: `04_product_style/product_style_360.html` + `README_FA.md` (DRAFT).
| Element (catalog) | Binding | Status |
|---|---|---|
| Product profile (class path, product no., name, unit, status, product codes) | `getProduct`, `listProductCodes?product_id=` | BOUND (class levels and segment values BLOCKED DEC-005: shown as labels only) |
| Style list in the side column | `listProductStyles` | BOUND |
| Style revisions (colour, material text, hardware) | `listStyleRevisions` | BOUND |
| Serial table/cards "رنگ و جنس واقعی هر سریال" | `getStyleTracking.serials[]` (each with its own snapshot attributes, not the current style attributes) | BOUND (after DEC-006) |
| KPIs: related serials, active serials, number of orders | `getStyleTracking.counts` (`serials_total`, `serials_active`, `orders_total`: counts computed by the server from the same commit) | BOUND |
| KPIs: WIP, risk | — | LATER (PHASE_07 Quantity Ledger; PHASE_05 risk) |
| Filters: customer, material, colour, period, status, search | server filters of `getStyleTracking` (`customer_id`, `status`, `from`/`to`); material/colour = text match on snapshot attributes | BOUND (material/colour masters LATER PHASE_04/06) |
| Distribution chart and event history | history = `getSerialTracking` per serial; distribution chart only over the counts above | BOUND (no WIP distribution) |
| Buttons "خروجی Excel", "تنظیم ستون‌ها", "ایجاد محصول" | "ایجاد محصول" → `createProduct` (if permitted); Excel export and column settings | BOUND (create) / REJECTED in PHASE_02 (export: no approved export policy; CSV formula injection rule SECURITY_BASELINE) |
| Similar styles | `findSimilarStyles` (suggestion with reasons; never a merge, C-71) | BOUND |

### 7.4 Page 29 — ثبت سفارش و کدگذاری (owner: بازرگانی / Core; serial with planning approval)
Catalog reference: `29_36_commercial_planning_admin/index.html?page=29` (+ `app.js`, read as text).
| Element (catalog) | Binding | Status |
|---|---|---|
| Wizard step 1: customer/brand, order type, customer program, customer PO no., customer representative, required grade | `listCustomers`, `listCustomerBrands`, `createCustomerOrder` (`order_type`, `program_ref`, `external_po_number`, `required_quality_requirement`); duplicate-PO warning from the create/validate response | BOUND; **representative name REJECTED** (customer contact, DEC-028; C-54); grade list BLOCKED (DEC-019, text only) |
| Wizard step 2: nature, product type, sub-group, product no., style no., 14-digit preview | `listProductClasses` (labels), `listProducts`, `listProductStyles`; `validateProductCode` for an entered code; `previewProductCode` | BOUND for choosing an existing product/style/code; **preview BLOCKED (DEC-005)**: the catalog's fixed segment string and `padStart` logic are REJECTED (C-50/C-51) |
| Wizard step 3: quantity, order date, requested due date, colour, main material, hardware colour | `addCustomerOrderLine` (`quantity`, `uom`, `requested_due_date`); colour/material/hardware = attributes of the chosen style revision (`createStyleRevision` if new, engineering approval) | BOUND |
| Wizard step 4: checklist before sending to planning | `validateCustomerOrder` (server-side checks; the response lists failed checks) then `confirmCustomerOrder` | BOUND / confirm BLOCKED (DEC-057, DEC-006) |
| KPI "کد ۱۴رقمی نمونه" | — | REJECTED (a sample code shown as data; rule 1) |
| KPI "آمادگی فرم ۸۲٪", "مرحله ۲ از ۴" | wizard step counter is client state; readiness % REJECTED (no formula) | step counter BOUND (client) / % REJECTED |
| "بررسی استایل‌های موجود" table with verdicts | `findSimilarStyles` | BOUND (suggestions only) |
| Main action "بررسی و ارسال به برنامه‌ریزی" | `validateCustomerOrder` → `confirmCustomerOrder` → (planning) `allocateSerial` | BLOCKED (DEC-057, DEC-006) |
| Double-click protection | one `Idempotency-Key` per wizard submission, kept across retries (ID-04) | BOUND |

### 7.5 Page 33 — تغییرات سفارش و مهندسی (PHASE_02 part per C-61; PHASE_05 adds impact)
Catalog reference: `29_36_commercial_planning_admin/index.html?page=33`.
| Element (catalog) | Binding | Status |
|---|---|---|
| Request list (id, kind, serial, reason, state) | `listChangeRequests` (`kind`, `status`, `order_id`, `serial_id` filters) | BOUND |
| Before/after comparison | `getChangeRequest.items[]` (`old_value`, `new_value`) | BOUND |
| "تحلیل اثر موردنیاز" | `getChangeRequestImpact`: PHASE_02 part = affected lines, serials, snapshots, order version; sections `materials`, `wip`, `capacity`, `cost` answer `available: false` | BOUND (identity/order) / LATER (PHASE_05/06/07/10) |
| Approval gates (engineering, warehouse/supply, planning and QA) | PHASE_02 = one approval per request (`decideChangeRequest`); multi-gate routing per module later (DEC-048 "each module approves its route in its phase") | BLOCKED (DEC-057 approver, DEC-059 kinds); extra gates LATER |
| ECR/ECO cases (pattern change R4 → R5) | — | LATER (PHASE_03/04) |
| Cancellation with WIP disposition | `createChangeRequest(kind=CANCEL_ORDER / CANCEL_LINE)`; disposition | BLOCKED (DEC-059); disposition LATER (PHASE_05/07) |
| KPIs (open requests 14, needing impact 5, applied 23, cancellations 2) | counts from `listChangeRequests` with `status` filter (`page.total` is not in the contract; counts only if 02.4 adds a `counts` endpoint) | REJECTED as shown (sample numbers); BOUND later only from a server count |
| "پیشنهاد تصمیم" / "ثبت تصمیم روی درخواست" | `decideChangeRequest`, then `applyChangeRequest` | BLOCKED (DEC-057, DEC-059) |

### 7.6 Catalog API names → 0.7.0 operations (traceability)
| Catalog (DRAFT) | 0.7.0 operation |
|---|---|
| `POST /commercial/order-drafts` | `createCustomerOrder` (+ `addCustomerOrderLine`) |
| `POST /core/serials/allocate` | `allocateSerial` (`POST /identity/serials`) |
| `POST /core/product-codes/preview` | `previewProductCode` (BLOCKED DEC-005) |
| `GET /core/styles/similar` | `findSimilarStyles` (`GET /identity/style-suggestions`) |
| `POST /change/requests` | `createChangeRequest` |
| `GET /change/requests/{id}/impact` | `getChangeRequestImpact` |
| `POST /change/requests/{id}/decision` | `decideChangeRequest` (+ `applyChangeRequest`) |
| handoff `/product-codes/validate` | `validateProductCode` |
| handoff `/revisions` | `listCustomerOrderVersions`, `listStyleRevisions`, `listSerialSnapshots`, `listCodeRuleRevisions` |

## 8. PHASE_03 binding sheets (03.1, DRAFT — reviewed with the page owners before 03.5)

Contract: `docs/api/openapi-draft.yaml` **0.9.0-draft**. Every PHASE_03 operation is `x-aleekhan-status: planned`,
`x-aleekhan-step: '03.4'`; none is routed yet. Permissions are proposals (`engineering.*`, `supply.tool_fabrication.*`,
`toolroom.*`, `commercial.cliche_artwork.approve`) waiting for the PHASE_03 permission matrix (N-1; until then every
page is 403 for everyone). Fidelity targets: the employer's sign-off of 2026-12-03 (`docs/ui/MOCKUP_SIGNOFF.md`) —
pages 7, 8 (`07_08_die_extract_registry/index.html`), 9, 10 (`09_10_die_detail_supply/index.html`), 11, 12
(`11_12_cliche/index.html`) are interactive HTML; **pages 13, 14, 17: `13_20_engineering_supply/index.html` has no
`assets/` in the handoff, so it does not render — the contact sheets `previews/contact_engineering.jpg` (13 top-left,
14 top-right) and `previews/contact_release_warehouse_supply.jpg` (17 top-left) are the targets (hand-authored
fidelity specs, like pages 1/2).** The sidebar overlap in the page-13 image is a capture flaw, not a target.

Legend as in §6/§7: **BOUND** (real endpoint of the same commit), **BLOCKED (DEC)** (rendered in place, action
disabled with «این قاعده هنوز تصویب نشده است (DEC-xxx)»), **LATER (PHASE_xx)** (same place, «در دست ساخت — به داده
واقعی متصل نیست», no number), **REJECTED** (not adopted, reason given). Every page: loading / empty / error (+ retry) /
stale (`as_of`) / forbidden (403/404) / offline states, RTL, screenshots 1440/1180/768/390, role allow/deny tests.
**G-1 applies to every page:** table headers + cells and KPI card titles + numbers centred; titles, explanations and
forms right-aligned. Codes (die Code14, cliche code, SHA-256, entity handles) are shown LTR (`dir="ltr"`), never
converted to Persian digits, never re-formatted.

### 8.0 Shared elements (all PHASE_03 pages)
| Element | Binding |
|---|---|
| Page tabs of the catalogue (7 ↔ 8; 9 ↔ 10; 11 ↔ 12; 13–20 strip) | links between built pages; tabs of pages outside PHASE_03 (15, 16, 18–20) render as LATER (PHASE_04/06) |
| «نمونه طراحی» / «محیط آزمایشی طراحی UI» badges of the mockup | REJECTED (they label the prototype); the environment banner of MOCK_UI_BINDING rule 6 is used instead |
| Owner line («مالک داده: انبارک» etc.) | static text from §5 of PHASE_03_DISCOVERY (ownership), not data |
| Source / freshness chips | `as_of` of the projection or the import batch; stale badge |
| Physical-copy cards (pages 9, 12, 13) | `listToolLocations?tool_kind=&tool_id=` (projection) — BOUND if N-3 = toolroom in PHASE_03, else LATER (PHASE_06) |
| «درخواست بررسی فیزیکی از انبارک» buttons | PHASE_01 `createTask` with the tool as context (C-101) — BOUND |

### 8.1 Page 7 — استخراج و شناسایی تیغه از DXF (owner: مهندسی)
| Element (mockup region) | Binding | Status |
|---|---|---|
| Header actions «راهنمای فرآیند», «خروجی فهرست», «+ اسکن جدید» | help = static; export = CSV of `listDieCandidates` for the run (client-side, labelled «پیش‌نویس»); new scan = `registerDxfArtifact` + `startDieExtraction` | BOUND (export only as preview, T15) |
| KPI «فایل نمونه DXF» | count of registered artifacts in the filter (`listDxfArtifacts`) | BOUND (real count; mockup value rejected, C-84) |
| KPI «موجودیت‌های مدل» | `getExtractionRun.entity_count` of the selected run | BOUND |
| KPI «چندخطی‌های لایه برش» | `getExtractionRun.candidate_count` with the note «کاندیدا ≠ تیغه» | BOUND (label adapted: candidates of rule V1, C-77) |
| KPI «کد جدید صادرشده» | number of die codes reserved from this run | BLOCKED (DEC-008) — shows «—» + banner |
| §1 source and settings: file/path, product code, method (manual / watched folder), drop zone | manual upload via PHASE_01 documents (`createDocument` + `uploadDocumentRevision`, CLEAN after the scan) → `registerDxfArtifact` (purpose, style revision); watched folder | manual BOUND; watched folder LATER (N-5, C-85) |
| «بررسی نمونه موجود» / «تنظیم پایش خودکار» | select a registered artifact / — | BOUND / LATER (N-5) |
| §2 geometry preview (layer, units, sample paths) | `getDieCandidate.bounding_box`, `geometry_types`, `source_layer`, `ExtractionRun` units; a preview image rendered server-side from the real DXF in 03.3/03.5 (never the mockup schematic) | BOUND (preview image only from the real file) |
| §3 table «موارد شناسایی‌شده برای بررسی مهندسی» (select, DXF path id, layer, geometry type, match state, Rahkaran code, engineering decision) | `listDieCandidates?extraction_run_id=` → handles, `source_layer`, `geometry_types`, `status`, `linked_die_id` → die code, `triage_decision`; «ارسال موارد انتخابی برای بررسی» = `triageDieCandidate` per row | BOUND; Rahkaran code column BLOCKED (DEC-007/008) until a tracker link exists |
| §4 control steps 1–4 | static guidance; step 4 «تخصیص کد» shows the DEC-008 banner | BOUND (text) / BLOCKED (DEC-008) |
| §5 implementation status (script not found) | REJECTED as content (it describes the prototype); replaced by the run's warnings and coverage note (T05) | — |

### 8.2 Page 8 — بانک تیغه‌ها و کدگذاری راهکاران (owner: مهندسی; code rule DEC-008)
| Element | Binding | Status |
|---|---|---|
| KPI «ردیف‌های نمونه مرجع» | tracker entries imported (`listDieTrackerEntries` count) | BOUND after the tracker import (03.6); before: empty state |
| KPI «قالب کد راهکاران — ۱۴ رقم» | static fact of the contract (Code14 string) | BOUND (text) |
| KPI «شرح‌های قابل تطبیق» | count of entries with both descriptions / with a difference (`match_status`) | BOUND |
| KPI «وضعیت موجودی واقعی — نامشخص» | projection summary or «نیازمند تأیید انبارک» | BOUND (N-3) / LATER |
| §1 list (14-digit code, product code, type, Aleekhan desc., Rahkaran desc., state, file) + search + type filter | `listDies` (+ `die_code`, `erp_status`) joined with tracker entries; search `q` | BOUND |
| «+ درخواست کد جدید» | `issueDieCode` | BLOCKED (DEC-007, DEC-008) |
| §2 selected die card (code, product, type, descriptions, storage place, health) | `getDie`, tracker entry, `physical_summary` | BOUND; place/health via projection (N-3) |
| «درخواست بررسی شرح» / «استعلام انبارک» | `reconcileDieTrackerEntry` / PHASE_01 task | BLOCKED (DEC-008) / BOUND |
| §3 steps of coding; §4 unit responsibilities | static text (ownership table, §5 of PHASE_03_DISCOVERY) | BOUND (text) |

### 8.3 Page 9 — پرونده فنی و سوابق تیغه (owner: مهندسی)
| Element | Binding | Status |
|---|---|---|
| Header «+ نسخه فنی جدید», «درخواست ساخت تیغه ←» | `createDieRevision`; link to page 10 with `createToolFabricationRequest` | BOUND |
| KPI code / related product / type / file state | `getDie` (`die_code` or «کد ندارد»), `original_product_id`, `die_type`, current revision status | BOUND (code BLOCKED for new dies, DEC-008) |
| Technical view and files (preview, photo, DXF, cut sample) | DXF artifact of the current revision (real preview only; «geometry from the real DXF, never the schematic», sign-off row 9); photo / cut sample = PHASE_01 documents linked to the die | BOUND |
| Technical identity card (code, type, descriptions, product, style, current revision, DXF, L×W, tolerance, approver, date) | `getDie` + `listDieRevisions` (current) | BOUND; empty fields stay «در انتظار تأیید» |
| Description standardisation (raw kept, Persian suggestion, engineer approval) | raw `description_original` + `description_fa`; Finglish→Persian suggestion is a later helper (no AI in PHASE_03) | BOUND (manual edit in DRAFT) / suggestion LATER (PHASE_11) |
| Relations to products/styles/serials table + «+ ثبت ارتباط» | `listDieCompatibilities` / `proposeDieCompatibility` / `approveDieCompatibility`; serial usage LATER (PHASE_07) | BOUND / serial column LATER |
| Physical copies card (count, place, health, last issue) | projection | BOUND (N-3) |
| Revision / history / approvals tabs | `listDieRevisions`, `listAuditEvents` (`resource_type=engineering.die`), conflicts of the tracker entry | BOUND |

### 8.4 Page 10 — درخواست ساخت و پیگیری تأمین تیغه (owner: تأمین; need by مهندسی)
| Element | Binding | Status |
|---|---|---|
| KPI awaiting review / in fabrication / awaiting toolroom receipt / delay risk | `getToolFabricationCounts` (server counts; «ریسک تأخیر» definition as note, N-6) | BOUND |
| Six-stage flow (need approval → request → follow-up → ready → physical receipt → ready for use) | `ToolFabricationRequest.status` of the selected request (STATE_TRANSITIONS §6.8) | BOUND (accepted at sign-off) |
| List (request no., die code/file, product code, request type, supplier, promise date, state, action) + filters all / in progress / at risk | `listToolFabricationRequests` (`status`, `tool_kind`, `at_risk`) | BOUND |
| Rahkaran reconciliation card (purchase doc no., last sync, ordered / received qty) | official purchase/receipt documents from the Rahkaran import | LATER (PHASE_06/12, DEC-030/DEC-033); received qty from the toolroom BOUND |
| Selected request card (who needs, follow-up owner, reference die, product, physical shortage, new-code state) | `getToolFabricationRequest` + projection; new-code state BLOCKED (DEC-008) | BOUND / BLOCKED |
| Follow-up form (state, supplier promise date, note) | `addFabricationFollowUp`, `addSupplierPromise`, `announceFabricationReady` | BOUND |
| «درخواست کنترل انبارک» | PHASE_01 task | BOUND |
| Promise and delivery history | `getToolFabricationRequest.promises[]`, `follow_ups[]`, receipts | BOUND |
| «+ ثبت درخواست ساخت» dialog | `createToolFabricationRequest` (needs approved revision + similar-check note) then `approveToolFabricationRequest` | BOUND |

### 8.5 Page 11 — بانک کلیشه‌ها و کنترل مشخصات (owner: مهندسی; artwork approval بازرگانی)
| Element | Binding | Status |
|---|---|---|
| Header «دریافت اطلاعات Excel», «بررسی مغایرت‌ها», «+ ثبت کلیشه جدید» | cliche import through the PHASE_01 import framework (dry run, preview, apply) in 03.6; conflict list; `createCliche` | BOUND (import apply of DISPUTED rows follows ENG-04 rule; resolution BLOCKED DEC-009) |
| KPI cards (4) | registry rows, duplicate codes, open conflicts, records without a confirmed physical count (C-102); the per-brand cards of the mockup are REJECTED (brand names, C-97) | BOUND (generic) |
| Filters brand / state (duplicate / no duplicate) | `listCliches?brand_id=&conflict=&status=` | BOUND |
| Table (code, brand/customer, mark, dims cm, size, model, registered count, data control, file) | `listCliches` (`source_row_count` labelled «تعداد ردیف منبع، نه موجودی») | BOUND |
| Conflict centre (same code different dims) | `listClicheConflicts`; «مشاهده … کد تکراری» = filter | BOUND; resolution BLOCKED (DEC-009) |
| Process relations (Commercial / Engineering / Supply / Toolroom) + «باز کردن پرونده نمونه» | static ownership text; link to page 12 for the selected cliche | BOUND |

### 8.6 Page 12 — پرونده فنی و گردش تأیید کلیشه (owner: مهندسی + بازرگانی)
| Element | Binding | Status |
|---|---|---|
| Header actions «بازگشت به بانک», «نسخه فنی جدید», «ارسال برای تأیید بازرگانی», «درخواست ساخت» | page 11 link; `createClicheRevision`; `submitClicheRevision` → `approveClicheRevisionTechnically` (customer approval becomes PENDING); `createToolFabricationRequest` (tool_kind CLICHE) | BOUND |
| Identity strip (brand, mark, duplicate flag, 6-stage flow) | `getCliche` + revision states (STATE_TRANSITIONS §6.4) | BOUND |
| Preview and technical file (image, design file, hot-stamp place in DXF, approved revision) | artwork document revision, placement DXF artifact + note, current revision | BOUND (real image only) |
| Main specs card (code, brand, mark, model, L, W, size, rows in Excel, product codes using it, Rahkaran code) | `getCliche`; products using it from packages (LATER until packages exist); Rahkaran code: none for cliches unless DEC-009/030 says so | BOUND / LATER |
| Requirements and approval checklist (code check, size vs image, commercial approval, placement on DXF, physical stock) | computed from revision state + `customer_approval` + conflict + projection | BOUND |
| «تأیید نهایی طرح توسط بازرگانی» | `recordClicheCustomerApproval` (Commercial role, MFA) | BOUND (role N-1) |
| History / documents / commercial approval / use in serials tabs | audit query, revisions, artwork approvals; use in serials LATER (PHASE_07) | BOUND / LATER |
| Physical copies card | projection | BOUND (N-3) |

### 8.7 Page 13 — مدیریت مقر و جیگ (owner: مهندسی) — target: contact sheet (top-left)
| Region (contact sheet) | Binding | Status |
|---|---|---|
| Header + actions «ایجاد پیش‌نویس مقر», «قواعد و کنترل‌ها», «منبع و مالک داده» | `createJig` / `createJigRevision`; rules + owner = static text | BOUND |
| KPI cards (readiness for the line, valid revision, awaiting fit/mount, …) | counts from `listJigs` (status) and projection; «آمادگی برای خط» = ACTIVE + copy AVAILABLE | BOUND (definitions shown as notes) |
| Filters (status, search) | `listJigs?status=&style_revision_id=` | BOUND |
| «کنترل‌های پیش از تأیید» (QA gate list) | revision validation result of `submitJigRevision` (pattern revision match, physical state, pattern change → review) | BOUND |
| Schematic panel + facts (pattern no., source file, approval) | jig DXF preview from the real artifact; pattern DXF artifact; revision approver | BOUND (no schematic image) |
| Table (jig, revision, technical file, technical state, location/holder, operation, action) | `listJigs` + current revision + projection (location) | BOUND |
| Linked tasks / warnings | PHASE_01 tasks with the jig as context; REVIEW_REQUIRED flag | BOUND |
| Process path (engineering → toolroom → supply → planning) | static ownership text | BOUND (text) |

### 8.8 Page 14 — نقشه و عملیات لیویس (owner: مهندسی) — target: contact sheet (top-right)
| Region | Binding | Status |
|---|---|---|
| Header + «افزودن ناحیه» | `createSkivingPlan` / `createSkivingRevision` (regions) | BOUND |
| KPI cards (piece, defined regions, regions without approval, revision) | `getSkivingPlan`, current revision `regions.length`, revision status/no. | BOUND |
| «کنترل‌های پیش از تأیید» (F11 = 1.1 mm, several regions per piece, override needs reason) | regions validation; F label shown as entered, the mm value as entered; no conversion (C-96, N-4) | BOUND (no conversion) |
| Piece schematic with regions | preview from the skiving DXF artifact if linked; otherwise «نقشه از فایل DXF ثبت نشده» (never the mockup drawing) | BOUND |
| Regions table (region, operation type, target thickness, width, order, action) | `SkivingRevision.regions[]` | BOUND |
| Linked tasks / warnings; process path (pieces → material → engineering approval → OPC) | tasks; OPC step LATER (PHASE_04) | BOUND / LATER |

### 8.9 Page 17 — بسته فنی و آزادسازی مهندسی (owner: مهندسی; Planning reads) — target: contact sheet (top-left)
| Region | Binding | Status |
|---|---|---|
| Header + «بررسی سازگاری» | `checkTechnicalPackage` | BOUND |
| KPI cards (approved items x/y, compatibility check, package no., target serial) | package items states; check result; `package_no`; serial = opened-from filter only (C-91) | BOUND |
| Filters (serial / product, state, search) | `listTechnicalPackages?style_revision_id=&status=`; serial filter resolves the serial's style revision | BOUND |
| «کنترل‌های پیش از تأیید» (package immutable after release; change needs scope + effectivity; only released packages go to the warehouse) | package rules (STATE_TRANSITIONS §6.7) | BOUND (text + state) |
| Manifest card (BOM, OPC, pattern, skiving rows with ticks) | `getTechnicalPackage.items[]`; **BOM / OPC rows show «در دست ساخت — فاز ۴»** (sign-off row 17) | BOUND / LATER (PHASE_04) |
| Items table (technical source, revision/reference, state, control result, action) | `items[]` + check problems | BOUND |
| «درخواست تأیید» / «ایجاد Revision بسته» / release | `submitTechnicalPackage` → `approveTechnicalPackage`; new package revision = `createTechnicalPackage` with parent; `releaseTechnicalPackage` | BOUND / release BLOCKED (dependency PHASE_04, N-2) |
| Linked tasks / warnings; process path (select revision → check → approve → release) | tasks; path static | BOUND |

### 8.10 Catalogue API names → 0.9.0 operations (traceability, C-95)
| Catalogue (DRAFT) | 0.9.0 operation |
|---|---|
| handoff `/engineering/dxf-imports` | `registerDxfArtifact` + `startDieExtraction` |
| handoff `/engineering/die-candidates` | `listDieCandidates`, `getDieCandidate`, `triageDieCandidate`, `linkDieCandidateToTracker` |
| handoff `/engineering/dies`; 09_10 `GET /engineering/dies/{dieId}` | `listDies`, `getDie`, `createDie`, `updateDie` |
| 09_10 `GET/POST /engineering/dies/{dieId}/revisions`, `/die-revisions/{id}/submit`, `/approve` | `listDieRevisions`, `createDieRevision`, `submitDieRevision`, `approveDieRevision` (+ `rejectDieRevision`) |
| 09_10 `GET /engineering/dies/{dieId}/compatibilities` | `listDieCompatibilities` (+ `proposeDieCompatibility`, `approveDieCompatibility`) |
| 09_10 `POST /engineering/dies/{dieId}/fabrication-needs` | `createToolFabricationRequest` (+ `approveToolFabricationRequest`) |
| 09_10 `GET /warehouse/dies/{dieId}/instances` | `listToolInstances?tool_kind=DIE&tool_id=` (toolroom) / `listToolLocations` (engineering projection) |
| 09_10 `POST /workflow/tasks` | PHASE_01 `createTask` (unchanged) |
| 09_10 `/supply/die-fabrication-orders` (+ `/{id}`, `/follow-ups`, `/supplier-promises`, `/announce-ready`) | `listToolFabricationRequests`, `getToolFabricationRequest`, `acceptToolFabricationRequest`, `addFabricationFollowUp`, `addSupplierPromise`, `announceFabricationReady` |
| 09_10 `POST /warehouse/die-receipts` | `recordToolReceipt` (`/toolroom/tool-receipts`) |
| 09_10 `GET /integrations/rahkaran/reconciliation?entity=die` | not in 0.9.0 (PHASE_06/12, DEC-030) |
| handoff `/engineering/cliches` | `listCliches`, `createCliche`, `getCliche`, `updateCliche`, revisions, conflicts, `recordClicheCustomerApproval` |
| 13_20 `/engineering/jigs`, `/jigs/draft`, `/jigs/validate` | `listJigs`, `createJig`, `getJig`, `createJigRevision` (draft), `submitJigRevision` (validation runs at submit) |
| 13_20 `/engineering/skiving`, `/draft`, `/validate` | `listSkivingPlans`, `createSkivingPlan`, `createSkivingRevision`, `submitSkivingRevision` |
| 13_20 `/engineering/releases`, `/draft`, `/validate` | `listTechnicalPackages`, `createTechnicalPackage`, `checkTechnicalPackage`, submit/approve/reject/`releaseTechnicalPackage` |

## 9. PHASE_04 binding sheets (04.1, DRAFT — reviewed with the page owners before 04.5)

Contract: `docs/api/openapi-draft.yaml` **0.11.0-draft**. Every PHASE_04 operation is `x-aleekhan-status: planned`,
`x-aleekhan-step: '04.4'`; none is routed yet. Permissions are proposals (`material.*`, `engineering.bom*`,
`engineering.opc*`, `engineering.time_*`, `engineering.production_sheet.*`) waiting for the PHASE_04 permission matrix
v4.0 (PERMISSION_MATRIX_DRAFT §12, proposal N-1; until then every page is 403 for everyone). Fidelity targets: the
employer's sign-off (`docs/ui/MOCKUP_SIGNOFF.md` rows 16–19) — pages 5 and 6 (`05_06_prd_listgh/production_sheet.html`,
`desktop.png` / `listGH_desktop.png`, 2026-12-08) are interactive HTML; **pages 15 and 16: `13_20_engineering_supply/
index.html` has no `assets/` in the handoff, so the contact sheet `previews/contact_engineering.jpg` (15 bottom-left,
16 bottom-right, 2026-12-10) is the target** (hand-authored fidelity spec, like pages 13/14/17). Sign-off amendments
that bind: G-1 on every page; page 5 demo values are placeholders (real order/BOM data only); page 6 column order and
titles from listGH, rows link to part, pattern, material and the approved PHASE_03 die; page 15 codes only from
Rahkaran, never guessed; page 16 times only from recorded time study, never demo values, and OPC does not assign the
production line (Planning).

Legend as in §6–§8: **BOUND**, **BLOCKED (DEC)**, **PENDING (N-x)** (same rendering as BLOCKED, naming the proposal),
**LATER (PHASE_xx)**, **REJECTED**. Every page: loading / empty / error (+ retry) / stale (`as_of`) / forbidden
(403/404) / offline states, RTL, screenshots 1440/1180/768/390, role allow/deny tests. Codes (material codes,
product Code14, die Code14, SHA-256, form codes such as `FO-BG-03-07`) are shown LTR and never re-formatted.
Quantities are shown with their unit; `null` renders «نامشخص», never 0 (C-129). Durations are shown as separate
person / machine / setup / wait figures, never one total (TIME-02).

### 9.0 Shared elements (all PHASE_04 pages)
| Element | Binding |
|---|---|
| Page tabs (5 ↔ 6 ↔ «انبار و جداسازی (WH)» ↔ «تیغه‌ها و کد راهکاران»; 13–20 strip) | links between built pages; WH tab = LATER (PHASE_06); dies tab = PHASE_03 page 8 (BOUND) |
| «نمونه طراحی» / «نمونه نمایشی» / «پیش‌نویس UI — بدون اتصال به دیتابیس» badges | REJECTED (they label the prototype); environment banner of rule 6 instead |
| Mockup info banner («این نمونه با الهام از هدر و ستون‌های فایل‌های اصلی Planning, WH …») | REJECTED as content; replaced by the source/freshness chip of the real revision (`as_of`, origin SYS/IMP/LEG) |
| «QA Gate — کنترل‌های پیش از تأیید» panel (15, 16) | `problems[]` of `validateBomRevision` / `validateOpcGraph` (`CheckProblem`, severity BLOCKING/WARNING) | 
| «مسیر فرآیند و مالکیت» stepper (15: DXF → AutoBOM → بازبینی → تأیید; 16: نمونه‌سازی → زمان‌سنجی → مهندسی → Planning) | static text from PHASE_04_DISCOVERY §5; the «AutoBOM» step renders LATER (C-125) |
| «تسک‌ها و هشدارهای مرتبط» | PHASE_01 tasks with the revision as context — BOUND |
| «منبع و مالک داده» / «قواعد و کنترل‌ها» header buttons | static ownership text / link to the approved rule revisions (waste rules, time policy) |

### 9.1 Page 5 — برگه تولید پویا PRD.Form (owner: مهندسی content; Planning issues — N-6)
| Element (mockup region) | Binding | Status |
|---|---|---|
| Title «برگه تولید سریال …», brand / product type / line subtitle, chips (Form Code, Aleekhan Code, product code, style, order qty) | `previewProductionSheet` (serial) → `header` (serial, order, style revision, product Code14, quantities from PHASE_02); form code = header field of the issued sheet | BOUND (preview); issued header PENDING (N-6) |
| Line «خط تولید / WBS02» header field | PHASE_05 assignment, not OPC (sign-off row 19) | LATER (PHASE_05) — «نامشخص» |
| «مشاهده لیست قطعات» | navigate to page 6 of the same serial | BOUND |
| «چاپ برگه» | `downloadProductionSheetPdf` of an ISSUED sheet only (server-side PDF, immutable snapshot) | PENDING (N-6) until issued |
| «خروجی JSON نمونه» | REJECTED (prototype export) | — |
| «ثبت نسخه پیشنهادی» | `issueProductionSheet` (Planning, from an APPROVED BOM + released package) | PENDING (N-6) + release BLOCKED (N-2) |
| Card «سفارش و شناسنامه تولید» (customer style code, contract no., season, cut count, product name, WBS) | PHASE_02 order / style fields via `header`; unknown fields «ثبت نشده» (real nulls, not demo text) | BOUND |
| Card «وضعیت بازبینی و چاپ» (sheet revision, material count, data status) | `sheet_revision`, `material_rows` count, `issuable` + `warnings[]` | BOUND |
| Orange note «هر متریال واحد مصرف، ضریب، پرت، جنس، رنگ، چاپ و فینیش مستقل دارد …» | static rule text (DEC-031 recommendation (a)) | BOUND (text) |
| «جدول پویای متریال‌ها» (role, material, colour, print, finish, consumption unit, unit consumption, standard waste %) | `material_rows[]` (`ProductionSheetMaterialRow`) generated from the APPROVED BOM revision; read-only on the sheet (edits happen in page 15) | BOUND (read-only) |
| Chips «خرجکار: 5 / آستر: 2 / بدون محدودیت تعداد / واحد و پرت مستقل» | counts per `role_code` of the real rows; «بدون محدودیت» = static fact (unbounded lines, C-105) | BOUND |
| «+ افزودن متریال جدید / آستر / خرجکار», row ↑ ↓ × buttons | REJECTED on the sheet (the sheet is generated, read-only, C-106); the same actions live in page 15 (`createBomLine`, `reorderBomLines`, `removeBomLine`) | — |
| Footer «ذخیره اصلی باید به Material Master و BOM Revision متصل شود …» | static rule text | BOUND (text) |

### 9.2 Page 6 — فهرست قطعات برش listGH (owner: مهندسی content; Planning issues — N-6)
| Element | Binding | Status |
|---|---|---|
| Header block (form code, serial, brand, order date, order qty, product code, customer representative, Rahkaran project code, product type, line) | same `header` as page 5; line = LATER (PHASE_05); customer representative only if the PHASE_02 commercial scope allows (field-level permission) | BOUND / LATER |
| Note «ترتیب و عنوان ستون‌ها از listGH!B11:M11 …» | column order/titles pinned by the sign-off; the exact header text comes from the private listGH sheet (§7 question B of PHASE_04_DECISION_INPUTS) — until confirmed on Aio-Prog the mockup titles are used | BOUND (titles PROVISIONAL until §7-B answered) |
| Table columns ردیف, چک, قطعات برش چرم, تعداد برش, کروین, چاپ, ترکیب برش, تیغه, توضیحات تیغه, لیست قطعات آستر, جنس آستر, توضیحات | `getProductionSheetCutList` / `previewProductionSheet.cut_rows[]` (`ProductionSheetCutRow`: `row_no`, `part_name_fa`, `cut_qty`, `crop_direction`, `print_label`, `cut_mix_label`, `die_code` (Code14 of the APPROVED PHASE_03 die, LTR), `die_note`, `lining_parts`, `lining_material`, `note`); «چک» = print-only tick box (no stored state); the meaning of «کروین» is asked in §7-B (mapped to `crop_direction` provisionally) | BOUND (read-only) |
| Row → part / pattern / material / die links | `bom_node` (CUT_PART) → `pattern_dxf_artifact_id`, `die_revision_id`, BOM lines of the node | BOUND |
| «+ افزودن قطعه برش», row × | REJECTED on the sheet (read-only); parts are BOM nodes edited in page 15 | — |
| Footer «تعداد ردیف‌های قطعات محدود نیست …» | static fact | BOUND (text) |

### 9.3 Page 15 — ویرایشگر BOM و کنترل معنایی (owner: مهندسی و طراحی) — target: contact sheet (bottom-left)
| Region | Binding | Status |
|---|---|---|
| Header actions «افزودن متریال», «قواعد و کنترل‌ها», «منبع و مالک داده» | `createBomLine` on the selected DRAFT revision; rules = approved waste rules (`listWasteRules`); owner = static | BOUND (line add only on DRAFT) |
| KPI «پوشش کد معتبر ۹۶٪» | resolved lines / all lines of the revision (`line_count`, `unresolved_line_count`) | BOUND (real ratio; mockup value rejected) |
| KPI «Revision R6» | `revision_no` + `status` | BOUND |
| KPI «مغایرت نام و کد ۱» | count of `BOM_MATERIAL_CODE_NAME_CONFLICT` problems of `validateBomRevision` | BOUND |
| KPI (4th, cut off in the sheet) | count of BLOCKING problems | BOUND |
| Filters (status, search name/code/Revision, product/serial) | `listBomRevisions?style_revision_id=&status=&q=` | BOUND |
| QA Gate list («کد ۲۲۸۸ صرفاً نمونه قاعده کاربر است…», «مصرف و پرت هر ردیف باید مستقل باشد», «جایگزین تأییدشده با انحراف موردی فرق دارد») | `validateBomRevision.problems[]`; static rule lines | BOUND |
| BOM tree (style → assemblies → parts → materials) | `listBomNodes` (`parent_node_id`, `node_kind`, `qty_per_parent`) | BOUND |
| Tree footer facts (pattern source, quantity unit «۱ عدد محصول», OPC link «R4 در انتظار بررسی», BOM state) | `pattern_dxf_artifact_id` → PHASE_03 DXF; `output_uom` (PIECE/PAIR, DEC-058); OPC revision of the same style; `status` | BOUND |
| Lines table (code, standard title, role, unit consumption, unit, waste, actions) | `listBomLines` (`material_code_snapshot` LTR, `material_id` → name, `role_code`, `net_qty`, `qty_uom`, `waste_rate` + `waste_source`); unknown quantity «نامشخص» | BOUND |
| Row «بررسی», «+ افزودن ردیف نمایشی», «اجرای کنترل نمایشی» | `getBomRevision` detail / `createBomLine` / `validateBomRevision` | BOUND |
| Material picker (code from Rahkaran only) | `listMaterials?q=` + `suggestMaterialMatch` (suggestions only; a free-text line stays `resolution=UNRESOLVED`) | BOUND (sign-off: never guessed) |
| Waste from a rule / waste library | waste source RULE requires an APPROVED rule (`approveWasteRule`) | BLOCKED (DEC-031) — LINE / UNKNOWN only |
| Submit / approve / reject | `submitBomRevision`, `approveBomRevision`, `rejectBomRevision` (MFA, maker ≠ checker) | BOUND |
| Legacy import (BOM-xxxx workbook) | `createBomImport` (staging + `unmapped` cells), `applyBomImport` | create BOUND; apply BLOCKED (DEC-031) |
| BOM ↔ DXF reconciliation badge | `getBomDxfReconciliation` (counts + differences; verdict) | PENDING (N-4) for the verdict, counts BOUND |
| Aggregate for an order quantity, comparison with the parent revision | `getBomAggregate?quantity=`, `compareBomRevisions` | BOUND |
| «مسیر فرآیند»: AutoBOM step | automatic consumption from DXF geometry | LATER (C-125) |

### 9.4 Page 16 — مسیر عملیات و OPC (owner: مهندسی و طراحی; times from time study) — target: contact sheet (bottom-right)
| Region | Binding | Status |
|---|---|---|
| Header «افزودن عملیات», «قواعد و کنترل‌ها», «منبع و مالک داده» | `createOpcOperation` on a DRAFT revision; rules = operation templates (`listOperationTemplates`) | BOUND |
| KPI «عملیات استاندارد ۷» | `operation_count` | BOUND |
| KPI «زمان نفر ۷۸ دقیقه» | sum is REJECTED as a single figure; shown as `person_min_per_unit` from PUBLISHED standards only, with the count of operations without a standard | BOUND (per-type, published only) — otherwise «استاندارد منتشرشده ندارد» |
| KPI «زمان انتظار ۲۰ دقیقه» | `wait_calendar_min` of published standards (separate, calendar minutes) | BOUND / «نامشخص» |
| KPI «خطاهای وابستگی ۰» | count of `OPC_DEPENDENCY_CYCLE` / `OPC_OPERATION_UNREACHABLE` problems (`validateOpcGraph`) | BOUND |
| Filters (product code / serial, status, search) | `listOpcRevisions?style_revision_id=&status=&q=` | BOUND |
| QA Gate («زمان کار و زمان انتظار جدا هستند», «عملیات می‌تواند چند منبع هم‌زمان بخواهد», «OPC مالک خط فیزیکی نیست؛ برنامه‌ریزی خط را تعیین می‌کند») | `validateOpcGraph.problems[]` + static rules; `OPC_LINE_ASSIGNMENT_FORBIDDEN` | BOUND |
| Dependency graph (nodes, finish-to-start edges) | `listOpcOperations` (`predecessor_ids`) + `createOpcDependency` / `removeOpcDependency`; layout computed client-side from the real DAG | BOUND |
| Graph footer facts (Style, OPC revision, approver, time source «زمان‌سنجی», final assignment «Planning توسط») | `opc_no`, `revision_no`, `decided_by`; time source = `TimeStandard.time_study_id`; line assignment = static text (PHASE_05) | BOUND / LATER (PHASE_05) |
| Operations table (sequence, operation, time, resource, predecessor, state, actions) | `listOpcOperations` (`seq_label`, `title_fa`, `standard` → `DurationSet` per type, `resource-requirements`, `predecessor_ids`, state of the standard) | BOUND; times only from `resolveTimeStandard` (PUBLISHED) — never demo values |
| Shoe route (pair) | `output_uom=PAIR`; `shoe_route_confirmed` flag; submit refuses `SHOE_ROUTE_NOT_CONFIRMED` | BOUND (flag) |
| Approve OPC revision / approve template | `approveOpcRevision`, `approveOperationTemplate` | BLOCKED (DEC-010) |
| Time-study capture (link «زمان‌سنجی» from an operation) | time-study screens (`createTimeStudy`, `recordTimeObservation`, `evaluateTimeStudy`, `createTimeStandardDraft`) — no catalogue page; a sub-view of page 16 (§9.5) | BOUND (capture) |
| Approve / publish a standard, time policy | `approveTimeStandard`, `publishTimeStandard`, `approveTimePolicy` | BLOCKED (DEC-011) |

### 9.5 Not in the catalogue (PHASE_04 screens without a mockup)
Time-study capture and review, material alias / UOM conversion approval and the legacy BOM import staging view have
no catalogue page. They follow the shared layout of the approved pages (G-1, RTL, same components) and are listed
for the employer's look-and-feel confirmation in 04.5; no new visual design is invented.

### 9.6 Catalogue API names → 0.11.0 operations (traceability)
| Catalogue (DRAFT) | 0.11.0 operation |
|---|---|
| 05_06 `GET /serials/{serialId}/production-sheet` | `previewProductionSheet` (draft view) / `getProductionSheet` (issued) |
| 05_06 `POST /serials/{serialId}/production-sheet/draft` | REJECTED (the sheet is generated, not drafted; C-106, C-135) — `issueProductionSheet` (N-6) |
| 05_06 `PATCH/POST /production-sheets/{id}/material-lines`, `/material-line-order` | REJECTED on the sheet; `updateBomLine`, `createBomLine`, `reorderBomLines` on the BOM revision |
| 05_06 `POST /production-sheets/{id}/validate` | `previewProductionSheet.issuable` + `warnings[]`; `validateBomRevision` |
| 05_06 `POST /production-sheets/{id}/submit` | REJECTED (approval is on BOM/OPC/package; issue = N-6) |
| 05_06 `POST /production-sheets/{id}/print` | `downloadProductionSheetPdf` (issued snapshot) |
| 05_06 `GET /serials/{serialId}/cut-list`, `POST .../cut-list/items` | `getProductionSheetCutList`; items = BOM nodes (`createBomNode`) |
| 05_06 `GET /erp/materials?query=` | `listMaterials?q=`, `suggestMaterialMatch` |
| 05_06 `GET /dies?productCode=` | PHASE_03 `listDies` (unchanged) |
| 05_06 `POST /integrations/wh/imports`, `GET /imports/{id}/unmapped-cells` | not in 0.11.0 (WH import PHASE_06); BOM workbook staging = `createBomImport` / `getBomImport.unmapped` |
| 13_20 `GET /engineering/boms`, `/boms/:id`, `POST /boms/draft`, `/boms/validate` | `listBomRevisions`, `getBomRevision`, `createBomRevision`, `validateBomRevision` |
| 13_20 `GET /engineering/opc`, `/opc/:id`, `POST /opc/draft`, `/opc/validate` | `listOpcRevisions`, `getOpcRevision`, `createOpcRevision`, `validateOpcGraph` |
| 13_20 error `BOM_MATERIAL_CODE_NAME_CONFLICT`, `OPC_DEPENDENCY_CYCLE` | refusal reasons under `STATE_TRANSITION_NOT_ALLOWED` (`planned_phase04.refusal_reasons`) |

## 10. PHASE_05 binding sheets (05.1, DRAFT — reviewed with the page owners before 05.5)

Contract: `docs/api/openapi-draft.yaml` **0.13.0-draft**. Every PHASE_05 operation is `x-aleekhan-status: planned`,
`x-aleekhan-step: '05.4'`; none is routed yet. Permissions are proposals (`planning.*`, `resource.*`,
`maintenance.*`) waiting for the PHASE_05 permission matrix v5.0 (PERMISSION_MATRIX_DRAFT §13, proposal N5-1; until then
every page is 403 for everyone). **No mockup of this phase is signed off** (`docs/ui/MOCKUP_SIGNOFF.md` has no row for
pages 3, 30, 31, 32, 51): page 3 = `03_planning/planning_control_tower.html` (+ `planning_*.png`), pages 30–33 =
`29_36_commercial_planning_admin/index.html?page=30…33` (`previews/`), page 51 = `45_52_ai_security_pilot/index.html?page=51`.
The orchestrator asks the employer for a sign-off of each page (with the REJECTED rows below) before 05.5; the fidelity
target is ≥ 95 % on every page and width (employer 2026-12-18; DEC-061; G-1 on every page).

Legend as in §6–§9: **BOUND**, **BLOCKED (DEC)**, **PENDING (N5-x)** (same rendering as BLOCKED, naming the proposal),
**LATER (PHASE_xx)**, **REJECTED**. Every page: loading / empty / error (+ retry) / stale (`as_of`, input age) /
forbidden (403/404) / offline states, RTL, screenshots 1440/1180/768/390, role allow/deny tests. Times are shown in
Jalali + Asia/Tehran; minutes are labelled «نفر-دقیقه» / «ماشین-دقیقه» and never summed together; `null` renders
«نامشخص — تقویم/زمان تأییدشده ندارد», never 0. **No SWU figure** is shown while DEC-012 is open (cards show minutes,
C-151). Every scenario screen shows its kind badge (WHAT_IF «سناریو — تعهد نمی‌سازد», WHAT_IF_UNVERIFIED «بدون زمان
تأییدشده — فقط مقایسه», COMMIT_CANDIDATE, REPAIR) and its solver status with the gap («قابل‌اجرا، بهینگی اثبات نشده —
فاصله …٪»), never «بهینه» after a time limit (TC14). Every commitment date carries the `unverified_constraints` chips
(«مواد/کیفیت/پیشرفت هنوز بررسی نشده»).

### 10.0 Shared elements (all PHASE_05 pages)
| Element | Binding |
|---|---|
| «داده نمایشی» badge, sample dates (۱۴۰۵/۰۸/۰۸), «آخرین محاسبه نمایشی ۱۱:۴۵», «نمای آزمایشی» | REJECTED (prototype labels); environment banner of rule 6 + real `as_of` |
| Scenario / horizon bar («روزانه / هفتگی / ماهانه», date) | query parameters `from` / `to` of the read models | 
| Filters customer / line / status | `listDemands`, `listLineInstances`, commitment `status` filter; customer from PHASE_02 (`identity.customer.read`) |
| Decision inbox items (FastTrack, transfers, scenario approvals, calendar / skill approvals) | `getPlanningControlTower.decisions_pending` + PHASE_01 tasks / approvals with the record as context |
| Solver job state | `getScenarioRun` (+ page 36 job type `capacity_solve`, PHASE_01) |

### 10.1 Page 3 — اتاق کنترل برنامه‌ریزی (owner: برنامه‌ریزی) — target: `planning_control_tower.html`
| Element (mockup region) | Binding | Status |
|---|---|---|
| Header actions «ویرایش چیدمان» | layout editing | LATER (PHASE_11, C-33) |
| «اجرای سناریو» | navigate to page 32 (`createCapacityScenario` / `startScenarioRun`) | BOUND |
| «بازبرنامه‌ریزی» | `startScheduleRepair` on the committed version (MANUAL trigger, reason) | BOUND |
| KPI «سریال‌های فعال 351» | `getPlanningControlTower.active_serial_count` | BOUND (real count; mockup value rejected) |
| KPI «بار برنامه امروز 164 SWU / ظرفیت قابل استفاده ۱۸۰ SWU» | `line_load[]` person-min demand / available (labelled minutes) | BOUND as minutes; SWU BLOCKED (DEC-012) |
| KPI «تحقق برنامه امروز 78٪ ▲۶٪» | actual vs plan | LATER (PHASE_07: no execution events) |
| KPI «تعهدهای در خطر 8 / ۳ مورد بحرانی» | `commitment_counts.at_risk` / `late` | BOUND (AT_RISK threshold open, STATE_TRANSITIONS §8.9 — until decided only LATE) |
| KPI «کسری‌های بحرانی 4» | material shortages | LATER (PHASE_06, C-190) |
| Gantt «برنامه زمان‌بندی خطوط و ایستگاه‌ها» (rows serial / line, bars plan) | `getOperationSchedule` (committed version) | BOUND |
| Gantt legend «اجرای واقعی», «انحراف» | actual bars | LATER (PHASE_07, C-191) |
| Gantt legend «مسدود به علت کسری» | `blocked_reason_codes` (tool / calendar / standard reasons in PHASE_05; material LATER) | BOUND (PHASE_05 reasons) |
| «بار و ظرفیت خطوط — تقاضا ÷ ظرفیت قابل تخصیص» (bars per line) | `line_load[]` demand / available person-min (and machine-min) | BOUND; line names from `resource_line` (no mockup names, C-153) |
| «گلوگاه‌ها و محدودیت‌ها» (CNC-02 breakdown, hardware shortage, skilled workforce overload) | `bottlenecks[]` + open downtimes (`listDowntimes`) | BOUND (machines / skills); shortage row LATER (PHASE_06) |
| «سریال‌های در معرض خطر» table (serial, customer, product / style, stage, commitment, forecast, risk) | `listCommitments?status=…` + `listDemands`; «مرحله» (stage) = next scheduled operation (actual stage LATER) | BOUND (stage = planned) |
| «تصمیم‌های لازم» (FastTrack 2451, hardware decision, operator move) | `decisions_pending[]` → FastTrack / transfer screens; material decision LATER | BOUND / LATER |
| «وضعیت تعهدها» (28 / 20 / 5 / 3) | `commitment_counts` | BOUND |
| Mobile bottom nav (خانه، برنامه‌ریزی، هشدارها، کارها) | shell navigation (PHASE_01) | BOUND |

### 10.2 Page 30 — برنامه سفارش فصل/ماه/هفته (owner: برنامه‌ریزی)
| Element | Binding | Status |
|---|---|---|
| Program selector (season / month / week) | `listPlanningPrograms`, `getPlanningProgram`, `listProgramVersions` | BOUND; kinds / week start PENDING (N5-7) |
| New version / copy | `createProgramVersion` | BOUND |
| Forecast lines (customer, product, style, forecast qty) | `listForecastLines`, `createForecastLine`, `updateForecastLine`, `removeForecastLine` | BOUND |
| Submit / approve / reject version | `submitProgramVersion`, `approveProgramVersion`, `rejectProgramVersion` | approve PENDING (N5-7) |
| «سفارش قطعی», «مصرف Forecast», remaining, total demand | `getAggregateDemand` rows (`firm_qty`, `forecast_consumed_qty`, `forecast_remaining_qty`, `total_demand_qty`) | BOUND (rule version shown; null rule = preview only) |
| «پیش‌نمایش مصرف» / apply | `previewForecastConsumption`, `applyForecastConsumption` | preview BOUND; apply PENDING (N5-6) |
| «BOM تجمیعی» / material requirement | `getProgramMaterialRequirements` (gross, unit per row) | BOUND (gross only) |
| «موجودی آزاد مجاز», «رزرو همین برنامه», «نیاز خالص» | stock netting | LATER (PHASE_06; DEC-015 / DEC-016, C-163) |
| «تأمین: مشاهده تقاضای خرید» permission note | supply reads the gross requirement | BOUND (read) |

### 10.3 Page 31 — زمان‌بندی تفصیلی و صف عملیات (owner: برنامه‌ریزی)
| Element | Binding | Status |
|---|---|---|
| Gantt of operations within the batch / serial (operation, line, start, end) | `getOperationSchedule` (committed) or `listRunAllocations` (a selected run) | BOUND |
| «بار استاندارد» (`capacity_required_minutes`) | `person_min` / `machine_min` per allocation (separate) | BOUND (never one figure) |
| «اولویت / Fast Track» (`priority_mode`) | `priority_mode` + `listFastTrackRequests` / `createFastTrackRequest` | BOUND; approve BLOCKED (DEC-014) |
| «منطقه فریز» | `frozen` flag; horizon from the rule set | BOUND (flag); horizon PENDING (N5-5) |
| «پیش‌بینی تحویل» vs committed date | `getRunImpact.commitments[]` (scenario date vs committed) | BOUND |
| Ready / blocked markers | `blocked_reason_codes` (PHASE_05 reasons) | BOUND; material / QC LATER |
| «سناریوی بازبرنامه‌ریزی» / «Apply» (disabled in the mockup) | `startScheduleRepair`, `approveScenarioRun`, `applyScenarioRun` | apply BLOCKED (DEC-013) + PENDING (N5-2) |
| Supervisor «پیشنهاد منابع» | `proposeResourceTransfer` (line supervisor, own line) | BOUND (proposal; N5-1 role) |

### 10.4 Page 32 — سناریوساز ظرفیت و منابع (owner: برنامه‌ریزی)
| Element | Binding | Status |
|---|---|---|
| Scenario list / create (kind badge) | `listCapacityScenarios`, `createCapacityScenario`, `updateCapacityScenario` | BOUND |
| Status chips «مصوب», «پیشنهادی», «بدون زمان معتبر», `SnapshotAt`, `DataAge` (TC/05 card) | run `rule_set_status`, demand `standard_coverage`, `queued_at`, `getRunImpact.input_age_seconds` | BOUND |
| 4 KPIs (person-min load / available, machine-min load / available, deliverable capacity, expected delay) | `getAvailableCapacity`, `screenCapacity`, `getRunImpact` | BOUND (minutes) |
| «خط مبدأ / خط مقصد», employees, machine, start, slider «انتقال تعداد نیرو» | `proposeResourceTransfer` (explicit members / machines, not a count slider — C-155) | BOUND (slider REJECTED: transfers name resources) |
| «افزایش خالص SWU» (`net_swu_delta`) | `net_effect.person_min_delta` / `machine_min_delta` | BOUND as minutes; SWU BLOCKED (DEC-012) |
| «اثر تعهد» (commitment diff before approval) | `getRunImpact.commitments[]` | BOUND |
| Run / cancel / progress | `startScenarioRun` (202), `getScenarioRun`, `cancelScenarioRun` | BOUND |
| Constraint table (Machine, Skill, Tool, Material, QA, Calendar; evidence) | `listRunViolations` (code, severity, owner module) | BOUND; Material / QA rows LATER (PHASE_06 / 08) |
| «تأیید برنامه‌ریزی» (planner only) | `approveScenarioRun` (planning manager ≠ creator), `approveResourceTransfer` | BOUND; transfer approve PENDING (N5-8) |
| «اعمال» | `applyScenarioRun` | BLOCKED (DEC-013) + PENDING (N5-2) |
| Scenario-only estimates for operations without a standard | `listPlanningEstimates`, `createPlanningEstimate`, `approvePlanningEstimate` (WHAT_IF_UNVERIFIED only) | BOUND |
| «Download report» with watermark and input hash | export | LATER (C-199; on-screen hash BOUND) |
| HR «مالک مهارت/حضور» | roster / skills / absences screens (§10.7) | PENDING (N5-3) |

### 10.5 Page 33 — کنترل تغییرات سفارش و مهندسی (PHASE_05 part; PHASE_02 part in §7.5)
| Element | Binding | Status |
|---|---|---|
| «تحلیل اثر» capacity section | `getChangeRequestImpact` capacity section filled from the committed schedule (+ optional WHAT_IF run) — additive change in 05.4 (C-184) | BOUND (05.4) |
| Materials / WIP / cost sections | — | LATER (PHASE_06 / 07 / 10) |
| Cancellation after release with WIP disposition | DEC-059 C-A follow-up | PENDING (N5-10); disposition LATER (PHASE_07) |
| Planning gate in the approval chain | PHASE_02 `decidePlanningChangeRequest` (unchanged) | BOUND (PHASE_02) |

### 10.6 Page 51 — نگهداری ماشین‌ها و کالیبراسیون (PHASE_05 part; owner: نگهداری و تعمیرات, N5-4)
| Element (45_52 `DATA_MODEL.md` §51 / `API_CONTRACT.md` §51) | Binding | Status |
|---|---|---|
| Machine list / detail (`machine_id`) | `listMachines`, `getMachine`, `registerMachine`, `updateMachine`, `retireMachine`, `approveMachineSlots` | register / slots PENDING (N5-4) |
| `GetMachineCalendar` | `getMachineCalendar` | BOUND |
| `RecordMachineDowntime` (`maintenance_type`, `reported_at`, `estimated_recovery`) | `recordDowntime`, `updateDowntime` | BOUND |
| `ReleaseMachineToProduction` (`actual_recovery`) | `releaseMachineToProduction` | BOUND |
| `capacity_impact` (ResourceCalendarDelta) | `getAvailableCapacity` before / after + affected committed operations (repair suggested) | BOUND |
| `GetMaintenanceQueue`, `OpenMaintenanceOrder`, spare parts | maintenance orders | LATER (PHASE_07) |
| `GetCalibrationAlerts`, `instrument_calibration_until` | calibration | LATER (PHASE_07 / 08, C-158) |

### 10.7 Not in the catalogue (PHASE_05 screens without a mockup)
Calendar revision editor (shifts, breaks, week pattern, rotation, exceptions), planning roster / skills / planned
absences / shift assignments, line instances. They follow the shared layout of the signed-off pages (G-1, RTL, same
components) and are listed for the employer's look-and-feel confirmation in 05.5; no new visual design is invented.

### 10.8 Catalogue API names → 0.13.0 operations (traceability, C-149)
| Catalogue / handoff (DRAFT) | 0.13.0 operation |
|---|---|
| 29_36 `GET /planning/programs` | `listPlanningPrograms` (+ `getPlanningProgram`, `listProgramVersions`) |
| 29_36 `POST /planning/programs/{id}/versions` | `createProgramVersion` |
| 29_36 `GET /planning/aggregate-demand` | `getAggregateDemand` (per program version) |
| 29_36 `POST /planning/forecast-consumption/preview` | `previewForecastConsumption` (+ `applyForecastConsumption`) |
| 29_36 `GET /planning/operation-schedule` | `getOperationSchedule` |
| 29_36 `POST /planning/replanning/scenarios` | `startScheduleRepair` / `createCapacityScenario` |
| 29_36 `POST /planning/scenarios/{id}/apply` | `applyScenarioRun` |
| 29_36 `POST /planning/capacity-scenarios/compute` | `screenCapacity` (level A, synchronous) / `startScenarioRun` (finite capacity, asynchronous, C-150) |
| 29_36 `POST /planning/capacity-scenarios` | `createCapacityScenario` |
| 29_36 `POST /planning/capacity-scenarios/{id}/approve` | `approveScenarioRun` (+ `approveResourceTransfer`) |
| TC/04 `GET /planning/capacity/available` | `getAvailableCapacity` |
| TC/04 `POST /planning/capacity/scenarios/{id}/solve` | `startScenarioRun` |
| TC/04 `GET /planning/capacity/scenarios/{id}/results` | `getScenarioRun`, `listRunAllocations`, `listRunViolations`, `getRunImpact` |
| TC/04 `POST /planning/capacity/scenarios/{id}/approve` | `approveScenarioRun` |
| STATE_EVENT `/planning/demands`, `/planning/scenarios` | `listDemands`, `listCapacityScenarios` |
| 45_52 `GetMachineCalendar`, `RecordMachineDowntime`, `ReleaseMachineToProduction` | `getMachineCalendar`, `recordDowntime`, `releaseMachineToProduction` |
| 45_52 `GetMaintenanceQueue`, `GetCalibrationAlerts`, `OpenMaintenanceOrder` | not in 0.13.0 (PHASE_07) |
| 29_36 `GET /change/requests/{id}/impact` (page 33) | PHASE_02 `getChangeRequestImpact` (capacity section added in 05.4) |

## 11. PHASE_06 binding sheets (06.1, DRAFT — reviewed with the page owners before 06.5)
Pages 18, 19, 20, 24 (PHASE_06 part), 43 (PHASE_06 part), 44 (PHASE_06 part) and 49, the shared elements (snapshot
`as_of` and freshness chip, G-1 centre alignment) and the catalogue API names → 0.16.0 operations are in
`docs/discovery/PHASE_06_DISCOVERY.md` §9. None of these mockups has a sign-off row in `docs/ui/MOCKUP_SIGNOFF.md` yet.
