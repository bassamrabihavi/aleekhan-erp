# API runtime — PHASE_00 / 00.4, PHASE_01 / 01.4, PHASE_02 / 02.4

Contract: [openapi-draft.yaml](openapi-draft.yaml) (contract-first, hand-written; the backend is tested
against it). Code: `backend/platform_core/api/`. Error codes: [../engine/ERROR_CODES.md](../engine/ERROR_CODES.md).

## 1. Endpoints (all under `/api/v1`)

| Operation | Path | Auth | Notes |
|---|---|---|---|
| `getLiveness` | `GET /health/live` | public | `{"status":"ok"}`, touches no dependency, `Cache-Control: no-store` |
| `getReadiness` | `GET /health/ready` | public | database (`SELECT 1`), migrations (no pending plan), cache (set/get). 200 `ready` / 503 `not_ready` + `Retry-After: 5`. Component names and up/down/unknown only — never hostnames, DSNs, versions or error text |
| `getVersion` | `GET /version` | public | see §6 (C-17) |
| `checkAccess` | `GET /access-gate/check` | `sessionCookie` (PHASE_01) | no principal → 401 `AUTHENTICATION_REQUIRED`. PHASE_00 has no authentication backend, so production always answers 401. With a principal (test harness only): parameters validated (400), decision always `DENY` / `POLICY_NOT_DEFINED`. No code path returns `ALLOW` |

| `listIntegrationFreshness` | `GET /integration/freshness` | `sessionCookie` + `platform.integration.freshness.read` | 00.6, per-source fresh/stale/never, cursor by `source_code`, ETag; [../integration/README.md](../integration/README.md) §5 |
| `listIntegrationConflicts` | `GET /integration/conflicts` | `sessionCookie` + `platform.integration.conflict.read` | 00.6, conflict queue, `status`/`source_code` filters, cursor |
| `getIntegrationConflict` | `GET /integration/conflicts/{conflict_id}` | `sessionCookie` + `platform.integration.conflict.read` | 00.6, ETag = row version, out of scope → 404 |
| `resolveIntegrationConflict` | `POST /integration/conflicts/{conflict_id}/resolve` | `sessionCookie` + `platform.integration.conflict.resolve` | 00.6, `If-Match` + `Idempotency-Key`; records the human decision only (no business write) |

The integration endpoints answer 401 in PHASE_00 production (no authentication backend); their behaviour is
tested through the test-only harness. There are no business endpoints and no users/roles in PHASE_00 (PHASE_01; DEC-003: users only created
inside the system by the owner/admin, never AD/LDAP/SSO).

## 2. Cross-cutting behaviour

- **Request id**: `X-Request-ID` is accepted only as a canonical UUID (36 chars, 8-4-4-4-12 hex, normalised to
  lower case); anything else is replaced by a new UUID4 (never echoed verbatim). Every response carries it;
  every problem body has `request_id`; it is copied into audit/outbox rows (`RequestContext.request_id`).
- **Errors**: every error is `application/problem+json` (RFC 9457 + `code`, `message_fa`, `request_id`),
  including Django-level failures (unknown URL 404, bad `Host` 400, middleware 500). Unknown exceptions and
  `EngineContractError` → 500 `INTERNAL_ERROR` with a generic body. DRF validation errors list field paths and
  machine codes only (submitted values are never echoed).
- **Permissions** (`api/permissions.py`): DRF default is `DenyByDefault` (401 without principal, 403 with).
  `PublicEndpoint` is allowed only for the three probes and the two pre-login operations (contract test).
  `ScopedPermission` = view `required_action` + MFA step-up + record scope through the `ACCESS_POLICY`;
  PHASE_00 policy `DenyAllPolicy` denied all, 01.4 installs `RbacPolicy` (section 9).
  A record outside the caller's scope is **404 `NOT_FOUND`**, indistinguishable from a missing record. There is
  no setting/env toggle that changes the policy; PHASE_01 replaces it in a reviewed commit.
- **Rate limits** (`api/throttling.py`): per client IP for anonymous callers (`anon`), per principal for
  authenticated callers (`principal`, active from PHASE_01), separate per-IP bucket for probes (`health`).
  Exceeded → 429 `RATE_LIMITED` with `Retry-After` (seconds, ≥ 1). All views derive from
  `api/base.AleekhanAPIView`, which **throttles before checking permissions** (DRF's default order would let
  rejected 401/403 requests through unthrottled).
- **Pagination** (`api/pagination.py`): cursor based, `page_size` 1..100 (default 25; out of range → 400,
  no silent clamping), opaque `cursor` ≤ 512 chars (malformed/tampered → 400). Body
  `{"items": [...], "page": {"page_size", "next_cursor"}}`. Views must order by a unique, stable key.
- **ETag / If-Match** (`api/concurrency.py` on `engine/concurrency.py`): `ETag: "<row_version>"`; updates need
  `If-Match` (missing 428, malformed 400, weak/stale 412) and `update_versioned` on a scoped queryset.
- **Idempotency** (`api/idempotent.py` on `engine/idempotency.py`): mutating requests need a UUID
  `Idempotency-Key` (missing 428, malformed 400). Same key + same request → stored response replayed with
  `Idempotent-Replayed: true`. Deterministic 4xx outcomes are stored and replayed too (REV-0012; see
  `docs/engine/README.md` §2). A replayed problem keeps the original `request_id` in its body; the
  `X-Request-ID` header is the current request's id. `ATOMIC_REQUESTS` is off on purpose.
- **Body size**: `ALEEKHAN_MAX_BODY_BYTES` (default 1 MiB) → 413 `PAYLOAD_TOO_LARGE`.
- **Renderers/parsers**: JSON only in every environment (no browsable API, no HTML).

These utilities are proven over HTTP against a **test-only** URLconf
(`backend/platform_core/tests/api_harness.py`, mounted with `pytest.mark.urls`); the production URLconf
(`aleekhan/urls.py`) does not include it, which a contract test asserts.

## 3. Logging

JSON lines on stdout (`api/logging.py`): `ts` (UTC), `level`, `logger`, `msg`, `request_id`, and only the
allowlisted keys `event, method, path, status, duration_ms, error_code, exc_type, component`. One access-log
line per request (`aleekhan.access`; path **without** query string). For exceptions only the type and the
stack frames (`file:line:function`) are logged — never the exception message, locals, SQL parameters,
bodies, headers or query strings. Rule for all code: no secrets or personal data in log messages.

## 4. Environment variables (names only; no values in Git)

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `ALEEKHAN_ENV` | **always** (REV-0011) | — | `dev`, `test`, `staging`, `prod`. Missing/empty → refuse to start. Tests use `aleekhan.settings_test`, which pins `test` explicitly and refuses any other value |
| `DJANGO_SECRET_KEY` | staging/prod | ephemeral in dev/test | |
| `DJANGO_ALLOWED_HOSTS` | staging/prod | `127.0.0.1,localhost` in dev/test | comma separated; `*` refused in staging/prod |
| `ALEEKHAN_BUILD_COMMIT` | staging/prod | `0000000` (= unknown build, dev/test only) | hex git sha, 7–40 chars; shown truncated to 12 |
| `DJANGO_DEBUG` | no | `0` | honoured only in dev/test |
| `ALEEKHAN_RATE_ANON` / `_PRINCIPAL` / `_HEALTH` | no | `60/min` / `600/min` / `120/min` | `<n>/<s\|m\|h\|d>` |
| `ALEEKHAN_RATE_LOGIN_IP` / `_LOGIN_USER` | no | `20/min` / `10/min` | 01.4: `POST /auth/login` per client IP / per attempted username (technical defaults; lockout = DEC-051) |
| `ALEEKHAN_RATE_PAY_WRITE` / `_PAY_VIEW` | no | `30/min` / `30/min` | 10.4: pay writes / reads of a pay value per person, on top of `_PRINCIPAL` (technical defaults, no business rule) |
| `ALEEKHAN_RATE_LABOUR_RUN` | no | `6/min` | 10.3e: labour rate runs per person (technical default) |
| `ALEEKHAN_NUM_PROXIES` | staging/prod behind the proxy: `1` | `0` | trusted reverse proxies for `X-Forwarded-For`; `0` = use `REMOTE_ADDR` only (XFF ignored). REV-0015 (00.7): staging/prod refuse to start with `ALEEKHAN_TRUST_PROXY_TLS_HEADER=1` and `NUM_PROXIES=0` (all clients would share the proxy's rate-limit bucket) |
| `ALEEKHAN_REDIS_URL` | recommended staging/prod | unset → local memory | shared rate-limit counters (see §5) |
| `ALEEKHAN_TRUST_PROXY_TLS_HEADER` | no | `0` | trust `X-Forwarded-Proto: https` from the proxy |
| `ALEEKHAN_SSL_REDIRECT` | no | `1` in staging/prod | `/api/v1/health/*` exempt (internal probes) |
| `ALEEKHAN_HSTS_SECONDS` | no | `31536000` in prod, `0` otherwise | prod refuses < 86400 |
| `ALEEKHAN_HSTS_INCLUDE_SUBDOMAINS` | no | `0` | |
| `ALEEKHAN_MAX_BODY_BYTES` | no | `1048576` | |

`backend/.env.example` lists these names with placeholders (empty = built-in default). REV-0014 was closed at
Gate-0 (2026-11-04) after the employer narrowed the agent read-deny rule to real `.env` files;
`test_settings_env.py::test_env_example_lists_every_settings_variable` now runs and fails if `settings.py` reads
an `ALEEKHAN_*`/`DJANGO_*` name the example does not declare.

`/health/ready` caches the migrations check per process for 10 s (REV-0016, `views.MIGRATIONS_CHECK_TTL_SECONDS`,
TECHNICAL DEFAULT): building the migration executor loads the migration graph from disk. Failures are never
cached. Database and cache checks still run on every call.

## 5. Cache backend

- dev/test: `LocMemCache` (per process). Limits are therefore per worker process.
- staging/prod: set `ALEEKHAN_REDIS_URL` → `django.core.cache.backends.redis.RedisCache`, so all workers share
  one counter per client/principal. The `redis` client library is pinned together with the deployment work
  (00.6/00.7); until then staging/prod without Redis fall back to per-process limits (documented risk).

## 6. `/version` exposure (C-17, decided in 00.4, re-checked in the 00.7 threat model)

Public, because reports and screenshots must be tied to a commit (HOW_REVIEW_WORKS). It returns exactly the
contract fields `api_version` (`v1`), `contract_version` (OpenAPI `info.version`), `build_commit` (short sha
from `ALEEKHAN_BUILD_COMMIT`) and `environment` (`dev|test|staging|production`). No Python/Django/PostgreSQL/OS
versions, hostnames, paths or dependency lists. If the 00.7 threat model decides otherwise, the operation
gets `security: [{sessionCookie: []}]` and leaves `PUBLIC_OPERATIONS` (contract test enforces both together).

## 7. Security settings

DEBUG is forced off in staging/prod; `ALLOWED_HOSTS` from env (required, no wildcard); secure + HttpOnly +
SameSite=Lax session cookie (`aleekhan_session`), secure CSRF cookie, HSTS (prod), SSL redirect, `nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, COOP `same-origin`, CSRF middleware (failure →
403 problem). `manage.py check --deploy` with prod settings leaves only W005 (HSTS include-subdomains) and W021
(HSTS preload), both deliberate for an internal host. Full hardening and scans: 00.7.

## 8. PHASE_01 planned operations (contract 0.5.0-draft, step 01.1)

01.2 update: contract `0.5.1-draft` - the employer APPROVED DEC-032 and DEC-048..054; the 18 formerly blocked
planned operations now carry `x-aleekhan-decided-by` instead of `x-aleekhan-blocked-by` (test
`test_blocked_operations_name_an_open_decision_and_declare_409`); REV-0101 `rejectDocumentRevision` declares the MFA
step-up of `platform.document.approve` (test `test_operations_sharing_a_permission_share_the_mfa_step_up`); enums
aligned with the 01.2 schema (account_kind, position assignment kind, parameter classification). Implemented
paths are unchanged.

`openapi-draft.yaml` 0.5.0-draft adds 97 PLANNED operations on 78 paths (auth, me, admin-identity, org, workflow,
audit, jobs, documents, parameters). They are marked `x-aleekhan-status: planned` + `x-aleekhan-step: '01.4'`
and are **not served**: `test_route_parity_with_openapi` compares the production URLconf with the implemented
paths only and asserts that no planned path is routed; `test_api_contract_planned.py` pins the rules for planned
operations (session security, `x-aleekhan-permission`, Idempotency-Key except the six authentication ceremonies
of `idempotency_exempt`, If-Match on PATCH, 409 on blocked operations, unique operation ids). The only planned
public operations are `getLoginContext` and `login` (CONFLICTS C-26). `CONTRACT_VERSION` in
`platform_core/api/views.py` is `0.5.0-draft`, so `/version` reports the document version; the behaviour of the
eight implemented endpoints is unchanged. New error codes needed later are listed in
`x-aleekhan-conventions.planned_error_codes` and are not part of `ErrorCode` until the engine implements them.

## 9. PHASE_01 implemented (contract 0.6.0-draft, step 01.4)

All 99 PHASE_01 operations are served (`backend/platform_core/api/phase01/`, routes in `phase01/urls.py`); the
`x-aleekhan-status: planned` markers are gone and route parity covers all 88 paths.

- **Authentication**: cookie `aleekhan_session` (random 256-bit token, only its SHA-256 stored; HttpOnly,
  Secure outside dev/test, SameSite=Lax, path `/`), validated per request by `identity.sessions.authenticate`
  (timeouts, network policy, MFA pending, forced password change). A failed authentication is raised by the
  permission check, i.e. after the throttles. No bearer tokens (C-35).
- **CSRF**: `getLoginContext` sets `csrftoken`; `login` and every unsafe method of a session need
  `X-CSRFToken` (Django `CsrfViewMiddleware` logic) -> 403 `ACCESS_DENIED`.
- **Policy**: `ACCESS_POLICY = RbacPolicy` over the APPROVED matrix v1.0 (DEC-049). Action level 403; MFA
  step-up of the permission (DB flag `mfa_step_up`, window 15 min) 401 `MFA_REQUIRED` -> `stepUpMfa`; record
  level 404 (SEC-01) for every `{id}` family, lists filtered with the same rule (`scope_q`, or the per-record
  check of `paginate_filtered` for task / approval inboxes). Session-only operations (`auth`, `me`) use
  `SessionOperation`.
- **Writes**: `Idempotency-Key` checked right after the permission (428/400), If-Match parsed next
  (428/400/412); the row is locked inside the idempotent transaction and the scope is checked BEFORE the
  version (an out-of-scope id never answers 412). Service write + audit + outbox + idempotency record commit
  together. Authentication ceremonies (`login`, `verifyMfa`, `stepUpMfa`, `logout`, `changeMyPassword`, MFA
  enrolment) are exempt (C-27). One-time passwords (`createUser`, `resetUserPassword`) are shown once; the
  idempotency record stores `[REDACTED]` instead (`StoredResponse.secret_free_body`).
- **Rate limits**: `anon` per IP, `principal` per user, plus `login_ip` (20/min) and `login_user` (10/min, key
  = SHA-256 of the normalised username) on `POST /auth/login` - technical defaults; the business rule is the
  DEC-051 lockout. A user has at most 3 live sessions (Q-0101 END_OLDEST_SESSION).
- **Documents (SEC-03)**: multipart upload -> size (413), allow-list + magic + macro check (415), encrypted,
  `WORKING/QUARANTINED` (202); download only CLEAN (409 `FILE_NOT_RELEASED`), always attachment,
  `application/octet-stream`, `nosniff`, sandbox CSP; every download audited. The idempotency hash of an upload
  covers the file digest and metadata, never the bytes.
- **DEC-055**: `POST /workflow/approvals/{approval_id}/bootstrap-approve` (`bootstrapSelfApproveRequest`) - a
  separate operation, so `approveRequest` never accepts maker == checker.
- **Not supported yet (400 `NOT_SUPPORTED`, never silently ignored)**: `RoleAssignmentCreateRequest.valid_from`
  (assignments start now), `OrgUnitCreateRequest.valid_from` / `OrgUnitMoveRequest.effective_from` / tree
  `as_of` other than now (+-5 min, never back-dated), task reassignment to a unit/position, ENUM parameter
  definitions (no allowed-value list in the contract).

## 10. PHASE_01 / 01.5 changes (contract 0.6.1-draft)

- **Policy** runs over the APPROVED matrix **v1.1** (DEC-056, migration `0014`): `owner_admin` reads every approval
  request and holds `platform.workflow.approval.decide`. It is the only TECHNICAL + business-approval pair the
  engine (`policy.counts_for_business_approval`) and the DB guards accept. Maker != checker is unchanged: the
  owner gets 403 `SELF_APPROVAL_FORBIDDEN` on his own requests (DEC-055 bootstrap stays a separate operation).
  Every decision's audit row names the deciding role (`scope.via_role`).
- **CSRF** token rotated after a successful `login` and `verifyMfa` (REV-0123); clients read `csrftoken` before
  every unsafe call.
- `uploadDocumentRevision`: `parent_revision_id` is checked under the document row lock (REV-0120): of two
  concurrent uploads on the same parent exactly one gets 202, the other 409 `STATE_TRANSITION_NOT_ALLOWED`.
- `withdrawRequest` stores its reason (closing note + audit reason, REV-0121); `publishParameterValue` stores the
  optional note as the audit reason (REV-0122).
- `ParameterValueRevision.row_version` (optional, additive): the If-Match of `publishParameterValue`.

## 11. PHASE_01 / 01.6 changes (contract 0.6.2-draft)

- `getHealthDetail` (page 36) returns the optional `integration` object: event delivery lag, `stale` flag,
  aggregates blocked by a dead letter and the events held behind them, open conflicts, compensation records that
  need a human, last acknowledgement (counts only; docs/integration/README.md section 9). Additive.
- Every outbox event follows the event catalogue (docs/integration/EVENT_CATALOGUE.md) and carries provenance
  (`producer`, `build_commit`, `schema_migration`); delivery is ordered per aggregate.
- Policy runs over matrix **v1.2** (DEC-056 extension 2026-11-10, migration `0015`): `owner_admin` also holds
  `platform.document.approve` (approve / reject document revisions: `approveRequest` / `rejectRequest` on a
  `document_revision` request, `approveDocumentRevision` / `rejectDocumentRevision`) and
  `platform.config.parameter.publish` for **BUSINESS_RULE** values (`publishParameterValue`; a TECHNICAL value
  answers 403 `ACCESS_DENIED` for an owner without a BUSINESS publishing role; BUSINESS_RULE values still answer
  409 `RULE_NOT_APPROVED` while their decision is open). Maker != checker unchanged: own request / upload /
  proposal -> 403 `SELF_APPROVAL_FORBIDDEN` (now also for rejecting one's own BUSINESS_RULE proposal).

## 12. PHASE_01 / 01.7 changes (contract 0.6.3-draft)

- `getHealthDetail` (page 36): optional `jobs.housekeeping` (per housekeeping job type: last state, last
  success / failure, `overdue`, `failing`, `max_age_seconds`, error code only) and `jobs.housekeeping_alerts`.
  `integration.blocked_aggregates` counts only aggregates with events waiting behind a dead letter (REV-0130).
  Additive.
- Upload size before parsing (REV-0124): `UploadSizeLimitMiddleware` answers 413 `PAYLOAD_TOO_LARGE`
  (problem+json, with `X-Request-ID`) for a `multipart/form-data` request whose `Content-Length` exceeds
  `document_upload_max_bytes` + 64 KiB, before any byte is read (the CSRF check of the session authentication
  would otherwise parse - and spool - the body first). Proxy limit: docs/ops/DEPLOYMENT_LIMITS.md.
- List endpoints with a per-record check (`paginate_filtered`: task / approval inboxes) read the caller's grants
  and scope facts once per request (`authz.policy.request_cache`; perf evidence
  `reports/phase-01/step-7/logs/perf.json`). Same answers, fewer queries.
- Policy runs over matrix **v1.3** (DEC-056 extension 2, migration `0017`): `owner_admin` also holds
  `platform.document.read` (`listDocuments`, `getDocument`, `listDocumentRevisions`, `getDocumentRevision`; every
  sensitivity) and `platform.document.download` (`downloadDocumentRevision`, CLEAN only -> otherwise 409
  `FILE_NOT_RELEASED`; every download audited). Not business-approval permissions.
- Outbox delivery state `DISCARDED` (migration `0018`, REV-0129) - console only (`manage.py outbox_dead_letter`),
  not exposed by any operation.

## 13. PHASE_02 planned operations (contract 0.7.0-draft, step 02.1)

- 63 operations on 48 paths under `/identity/...` (customers, brands, product classes, products, styles and
  revisions, product codes, code rule revisions, serials, external references, historical order records) and
  `/commercial/...` (customer orders, lines, versions, change requests). All `x-aleekhan-status: planned`,
  `x-aleekhan-step: '02.4'`; none is routed (route parity covers implemented paths only).
- Permissions `identity.*` / `commercial.*` are proposals; no role holds them before DEC-057, so the deny-by-default
  policy answers 403 once 02.4 routes them.
- Blocked (409 `RULE_NOT_APPROVED` + `decision_id`): code preview/issue and code rule revisions (DEC-005), serial
  allocation and order confirmation (DEC-006), change requests (DEC-059), approvals (DEC-057).
- `validateProductCode` and `previewProductCode` are side-effect free POSTs without Idempotency-Key
  (`x-aleekhan-conventions.side_effect_free_operations`); the 14-digit code stays out of URLs and access logs.
- Planned error codes (join `ErrorCode` in 02.3): `SERIAL_ALREADY_ALLOCATED`, `PRODUCT_CODE_TAKEN`,
  `POSSIBLE_DUPLICATE`, `ORDER_VERSION_STALE` (all 409).
- `/version` reports `contract_version` 0.7.0-draft; runtime behaviour of the implemented operations is unchanged.
- Superseded by section 14 (02.4): every operation is implemented; the blocked markers and the four planned
  error codes are gone.

## 14. PHASE_02 implemented (contract 0.8.0-draft, step 02.4)

All 66 PHASE_02 operations (65 since 0.8.2-draft, section 14.2) are served (`backend/platform_core/api/phase02/`, routes in `phase02/urls.py`) on top
of the 02.3 use cases; route parity covers all 139 paths and no path is planned any more. Contract tests:
`test_api_phase02_contract.py` (body specs == request schemas, routed permission == `x-aleekhan-permission`,
seeded matrix == operations + MFA flags, refusal reasons == engine catalogue, real-session 428 / 412 / 400 on
every write, employee 403 on every operation, management_viewer 403 on every write) and
`test_api_phase02_flows.py` (happy path of every operation with response-schema validation, role matrix, MFA,
412, replay, pagination, rate limit, ID-01..ID-04, concurrent confirms and style creations through API clients).

- **Authentication / permission**: session cookie + CSRF as section 9. `ScopedPermission` checks the action of
  matrix v2.1 (DEC-057 + amendments; 403), then the MFA step-up of the permission (401 `MFA_REQUIRED`):
  `identity.product_code.issue`, `identity.code_rule.approve` (approve / reject / activate),
  `commercial.order.confirm`, `commercial.change.decide`, `commercial.change.planning_approve`. The use cases
  check permission, MFA, version and state again inside their unit of work.
- **Record scope**: PHASE_02 records carry no org unit (DEC-057 answer 3: all customers). A record is visible
  only through a GLOBAL-scope assignment of the action: an object otherwise answers 404 and a list is empty.
  Request-level rules answer 404 as well (only the requester submits / withdraws a change request; a line or
  revision id under another order / style).
- **Writes**: `Idempotency-Key` on every mutation except `validateProductCode` / `previewProductCode` (pure,
  `side_effect_free_operations`); `If-Match` = the resource's `row_version` on PATCH and actions; line operations
  send the ORDER's `If-Match` (the order row version covers its lines); `createChangeRequest` sends the order
  version it saw in the body (`order_row_version`). `issueProductCode` uses the HTTP Idempotency-Key as the
  engine's issue key. Deterministic refusals are stored and replayed (section 2).
- **Errors**: stable top-level codes (`VALIDATION_FAILED` 400, `SELF_APPROVAL_FORBIDDEN` 403,
  `STATE_TRANSITION_NOT_ALLOWED` 409, `RULE_NOT_APPROVED` 409 with `decision_id` DEC-005, `VERSION_CONFLICT` 412,
  `IDEMPOTENCY_KEY_REUSED` 422, ...); the precise reason is `errors[0].code`
  (`x-aleekhan-conventions.phase02_refusal_reasons`, 55 reasons, golden `phase02_refusals.golden.json`).
- **Numbers** (DEC-058 amendment 2026-11-14): `CU-` / `SO-` / `CR-` + Jalali year of creation (Asia/Tehran) +
  `-` + at least 6 digits (`TechnicalNumber`), restarting every Jalali year; serials `^[1-9][0-9]*$` from 63001
  (`SerialNumber`, DEC-006); 14-digit codes and segments are text (`Code14`, 2/4-digit patterns).
- **Representative name** (DEC-058, PII): only `getCustomerOrder` returns it, from the engine's `get_order`
  (value for callers who may see it, every such read audited as `commercial.order.representative_read`;
  `[REDACTED]` for management_viewer). Lists never carry it; write responses show `[REDACTED]` when one is
  recorded, so the value never enters an idempotency record, a replay or an access log (logs carry the path
  without query string and never bodies, section 3).
- **Added operations** (additive): `updateCustomerBrand` (PATCH `/identity/customers/{customer_id}/brands/{brand_id}`,
  status + reason), `addCodeRuleGoldenCases` (POST `/identity/code-rule-revisions/{id}/golden-cases`, max 2000 per
  call, counts-only response), `decidePlanningChangeRequest` (POST `/commercial/change-requests/{id}/planning-decision`,
  `{decision: APPROVE | REJECT, note}`; DEC-059 amendments 2026-11-12 / 2026-11-14; one permission
  `commercial.change.planning_approve` for both outcomes; a rejection needs a note and closes the request REJECTED).
- **Decided refusals kept** (conservative, documented in the contract): ~~`allocateSerial` always 409
  `SERIAL_ALLOCATED_AT_CONFIRM`~~ (removed in 0.8.2-draft, section 14.2); a confirmed order is cancelled only by a `CANCEL_ORDER` change
  request; held orders accept only resume or cancel (DEC-059 amendment 2026-11-14); product / style numbers are
  never typed in (computed by the DEC-005 rule); product types and categories are read-only (server import).
- **Search** (`q`): normalised contains (`ي`/`ی`, `ك`/`ک`, half-space -> space, lower case) on both sides; never a
  merge. `findSimilarStyles` ranks deterministically (1.0 same product + similar name, 0.5 similar name).
- **Rate limits / pagination / request id**: unchanged (section 2): `principal` bucket per user, cursor pages of
  1..100, `X-Request-ID` echoed (canonical UUID) and in every problem body.

### 14.1 Rework 1 (contract 0.8.1-draft)
- `addCodeRuleGoldenCases` refuses the harness-only inputs `legacy_disputed` / `belt_width_source` (400
  `GOLDEN_FIELD_NOT_ALLOWED`); the server gate checks and counts every stored case at submit and approve
  (REV-0240). Every code rule revision read carries `golden_summary` (counts only) for the approver.
- `getStyleTracking` / `getSerialTracking`: a block under another read permission the caller lacks is withheld
  (`withheld_sections`; style counts become null) - REV-0242.

### 14.2 Employer decisions 2026-11-14 (contract 0.8.2-draft)
- `allocateSerial` (POST `/identity/serials`) is removed: the path answers 405 for POST; a serial is created only
  by `confirmCustomerOrder` (and an applied ADD_LINE change request) in the same transaction (DEC-006 L-A). The
  reason `SERIAL_ALLOCATED_AT_CONFIRM` is removed. The matrix row `identity.serial.allocate` stays seeded (matrix
  v2.1 unchanged) but reaches no operation.
- Belt products: `createProduct` takes the user-typed 2-digit width (`belt_width_code`, e.g. `35` = 3.5 cm) with
  `buckle_type_code`; both are stored on the product and `product_no` = buckle + width. A missing segment answers
  400 `BELT_SEGMENTS_REQUIRED` naming the missing field; a segment for a non-belt type 400
  `BELT_SEGMENTS_NOT_ALLOWED`. Storage and DB guards already existed (0019 `ck_identity_product_belt_no`, 0020
  `ck_identity_product_belt_scheme`); no migration.

### 14.3 Step 02.5 (contract 0.8.3-draft, additive)
- `listMyDecisionInbox` (`GET /me/decision-inbox`, `api/phase02/inbox_views.py`): the PHASE_02 decisions waiting
  for the caller, shown in the page 39 approval inbox (employer decision 2026-11-15). Session-only and read-only
  (`SessionOperation`, like `/me/permissions`; tag `me`). Each kind needs the caller's GLOBAL grant of the deciding
  permission and excludes the caller's own requests (maker-checker): ORDER_CONFIRM (VALIDATED orders, not the
  creator), CHANGE_DECIDE (SUBMITTED requests, not the requester or the planning approver),
  CHANGE_PLANNING_DECISION (due-date changes without a planning decision, not the requester or the deciding
  manager), CODE_RULE_APPROVE (IN_REVIEW revisions, not the maker). At most 100 items per kind (`truncated`).
  Ids, numbers and times only (no customer or representative name). The owning operation still re-checks
  permission, fresh MFA, maker-checker, state and version. Tests: `tests/test_api_phase02_inbox.py`.
- 10.3t (contract 0.25.0-draft, REV-1530, PROVISIONAL): the same feed has `PAY_CHANGE_DECIDE` and `PAY_CANCELLATION_DECIDE` (`pay_change_request`, PR- number, `requested_at` = when it began
  to wait for this decision; requester always null). `hr.pay.waiting_decisions` chooses them with the condition that both decisions of pay ask too. No MFA, no row in the pay access log. Tests: `tests/test_phase10_pay_inbox.py`.
- No PHASE_02 approval goes through `ApprovalRequest` in this step: the inbox reads the PHASE_02 records directly.

### 14.4 Step 02.6 (contract 0.8.4-draft, additive; matrix v2.2, migration 0027)
- `listIntegrationFreshness`: every item gains `open_conflicts` (count of OPEN conflict items of the source; a
  count only). `platform.integration.freshness.read`: product_data_steward, owner_admin, management_viewer.
- `listIntegrationConflicts` / `getIntegrationConflict` (`platform.integration.conflict.read`) and
  `resolveIntegrationConflict` (`platform.integration.conflict.resolve`, If-Match + Idempotency-Key):
  product_data_steward and owner_admin only (employer decision 2026-11-15). management_viewer -> 403.
- Resolve is maker-checker safe: the user who raised an item can never resolve it (403
  `SELF_APPROVAL_FORBIDDEN`); Planning import items are raised by the SYSTEM actor. Resolving records the
  decision only - no official row changes (a re-import applies any correction).

### 14.5 Step 02.8 Gate follow-up (contract 0.8.5-draft, additive; migration 0029)
- `Approval`, `DecisionInboxItem` and `ChangeRequest` gain `requested_by_name`: the requester's internal platform
  display name next to the id (DEC-032 amendment 2026-11-17, REV-0291). Shown only where the record itself is
  visible (same scope / grant filters as before); no other user data.
- `ChangeRequest.expires_at` and the one-open rule (DEC-059 amendment 2026-11-17, REV-0290): a second submit for
  an order that already has a SUBMITTED / APPROVED request -> 409 `STATE_TRANSITION_NOT_ALLOWED`,
  `errors[].code` = `OPEN_CHANGE_REQUEST_EXISTS`; decide / planning decision / apply of a request past its
  `expires_at` -> 409 with `CHANGE_REQUEST_EXPIRED`. The job `change_request_expiry_sweep` moves it to EXPIRED.

### 14.6 Step 03.1 carried PHASE_02 item (contract 0.8.6-draft, response-only; no migration)
- `getChangeRequestCounts` (page 33 KPI cards), employer KPI definition 2026-11-19 (REV-0299): `open` =
  SUBMITTED + APPROVED-not-yet-applied only (the DEC-059 one-open-request set, `OPEN_CHANGE_STATUSES`); DRAFT is
  not open and is returned separately as the new count `draft`; `cancel_open` uses the same open set. Page 33 shows
  the draft count next to «درخواست‌های باز» (note line), never inside it.

## 15. PHASE_03 / 03.1 (contract 0.9.0-draft, planned only; 0.9.1-draft see 16)
- 85 PLANNED operations (71 paths) for engineering tools and DXF; none is routed (route parity covers implemented
  paths only; `test_api_contract_planned_phase03.py` pins the rules for 03.4). Permission ids are proposals
  (PERMISSION_MATRIX_DRAFT §9): no role holds them before the PHASE_03 matrix decision.
- Blocked: `linkDieCandidateToTracker` (DEC-007), `issueDieCode` (DEC-007, DEC-008), `reconcileDieTrackerEntry`
  (DEC-008), `resolveClicheConflict` (DEC-009), `approveDxfArtifactAsCurrent` (DEC-029) → 409 `RULE_NOT_APPROVED`
  with `decision_id`; `releaseTechnicalPackage` → 409 `RULE_NOT_APPROVED` by dependency (PHASE_04).
- Side-effect free POSTs (no Idempotency-Key): `validateDieCode`, `checkTechnicalPackage`.
- Refusal reasons proposed for 03.3 are listed in `x-aleekhan-conventions.planned_phase03.refusal_reasons` under
  existing top-level codes; `ErrorCode` is unchanged.

## 16. PHASE_03 / 03.2 (contract 0.9.1-draft, planned only)
- Decisions of 2026-12-07: DEC-007, DEC-008, DEC-009, DEC-029, DEC-062, DEC-064 APPROVED; DEC-063 REJECTED.
  `linkDieCandidateToTracker`, `issueDieCode`, `reconcileDieTrackerEntry`, `resolveClicheConflict` and
  `approveDxfArtifactAsCurrent` carry `x-aleekhan-decided-by` instead of `x-aleekhan-blocked-by`; no PHASE_03
  operation is blocked by an open decision (DEC-065 / 066 / 067 stay OPEN and block no operation).
- Guards that stay: `issueDieCode` → 409 `RULE_NOT_APPROVED` while no die-code rule revision is ACTIVE (DB trigger,
  migration 0031); `releaseTechnicalPackage` → 409 `RULE_NOT_APPROVED` by the PHASE_04 dependency (DEC-063).
- Permission ids are matrix v3.0 (DEC-062, migration 0033). `CONTRACT_VERSION` = `0.9.1-draft`.

## 17. PHASE_03 implemented (contract 0.10.0-draft, step 03.4)

All 106 PHASE_03 operations on 92 paths are served (`backend/platform_core/api/phase03/`: `eng_views.py`,
`flow_views.py`, `serializers.py`, `bodies.py`, `common.py`; routes in `phase03/urls.py`) over the 03.3 engine. No
path of the contract is planned any more. `CONTRACT_VERSION` = `0.10.0-draft`. Contract tests:
`test_api_phase03_contract.py` (body specs == request schemas, routed permission == `x-aleekhan-permission`,
seeded matrix v3.0 == operations + MFA flags, refusal reasons == engine catalogue, real-session 428 / 412 / 400
on every write, a random id is 404 / 400 / a record-independent 409 guard - never 500, employee 403 on every
operation, management_viewer 403 on every write, no die-code rule write path) and `test_api_phase03_flows.py`
(pages 7-14, 17 through HTTP with response-schema validation).

- **Permission / MFA / SoD**: matrix v3.0 (DEC-062). `ScopedPermission` checks the action (403), then the fresh
  MFA step-up of the eleven approval permissions (401 `MFA_REQUIRED`). Maker != checker is the engine's
  (`SELF_APPROVAL_FORBIDDEN` with `APPROVER_IS_MAKER`, `CONFIRMER_IS_ISSUER`, `DECIDER_IS_REQUESTER`, ...). Owner
  exceptions (DEC-062 answers): `owner_admin` decides DXF CURRENT, die / cliche / jig / skiving revisions,
  compatibilities, cliche conflicts, change requests, packages and fabrication needs; it does NOT hold
  `engineering.die_code.issue`, `commercial.cliche_artwork.approve` or `engineering.package.release` (403).
- **Record scope**: every PHASE_03 grant is GLOBAL; without a GLOBAL assignment of the action an object is 404 and a
  list is empty.
- **Writes**: Idempotency-Key on every mutation except the side-effect free `validateDieCode` and
  `checkTechnicalPackage`; If-Match (row version) on every action on an existing record (the PACKAGE version for
  package items, the fabrication REQUEST version for `confirmToolFit`, the COPY version for move / inspect - the
  view locks the copy and compares inside the write transaction). The engine runs inside the idempotent
  transaction: audit + outbox + the stored response commit together. Engine use cases with their own key get the
  HTTP key (die-code reservation, fabrication request, receipt, movement, inspection), so a replay never counts
  twice. A use case with nothing to change (same DXF bytes and name, the existing extraction run, no new tracker
  suggestion, an engine replay) still leaves one audit row (`*_same` / `*_none`).
- **Errors**: engine refusals keep their top-level code (`VALIDATION_FAILED` 400, `STATE_TRANSITION_NOT_ALLOWED`
  409, `SELF_APPROVAL_FORBIDDEN` 403, `RULE_NOT_APPROVED` 409 + `decision_id`, `IDEMPOTENCY_KEY_REUSED` 422); the
  precise reason is `errors[0].code` (`x-aleekhan-conventions.phase03_refusal_reasons`, docs/engine/ERROR_CODES.md).
- **Lists**: cursor pagination (page_size 1..100, opaque cursor), deterministic order per list (newest first; die
  codes by code; candidates by run + group; revisions by number; change requests / packages / fabrication requests
  by their technical number). Filters are the page filters (status, purpose, material, product, style revision,
  tool kind, condition, location, `q` search normalised for ی/ي, ک/ك and half-space); an unknown value is 400.
- **Read models without fabricated numbers**: KPI endpoints (`getDxfCounts`, `getDieCounts`, `getClicheCounts`,
  `getJigCounts`, `getToolFabricationCounts`) count stored rows only. Later-phase data is an explicit
  `unavailable` list (`serial_usage` PHASE_07, `rahkaran_reconciliation` PHASE_06, `supplier_master` PHASE_06);
  "at risk" is `{"status": "RULE_NOT_APPROVED", "decision_id": "DEC-067"}` (the `at_risk` list filter answers 409
  `AT_RISK_NOT_DECIDED`); reserved die codes on page 7 are `count: null` + DEC-008 while no rule is ACTIVE; a
  package carries `release_lock` (DEC-063). Physical copies come from the toolroom projection with its `as_of`.
- **Die codes (DEC-008)**: `reserveDieCode` answers 409 `RULE_NOT_APPROVED` `NO_ACTIVE_DIE_CODE_RULE` until a rule
  revision is ACTIVE. No request body carries golden rows (REV-0334). 03.6: the engine records the golden run only from an
  APPLIED `legacy_die_tracker_xlsx` batch (server console `import_die_tracker`) whose SHA-256 is the revision's
  `source_workbook_sha256` (batch, hash and formula-row counts stored; activation refused otherwise:
  `GOLDEN_SOURCE_MISMATCH`, DB CHECK). A cancelled reservation is never re-issued automatically:
  `reserveDieCode` answers `DIE_CODE_IN_REGISTRY`. DEC-008 amendment 2026-12-08 (REV-0335): only the explicit
  `POST /engineering/die-codes/{die_code_id}/reissue` (`reissueDieCode`, `engineering.die_code.issue` =
  engineering_approver, MFA, If-Match of the CANCELLED row, Idempotency-Key = issue key, mandatory `reason`) gives
  the die its code again: a new RESERVED row with the same code (the live formula must still give the same sequence,
  else `REISSUE_CODE_CHANGED`) and `reissue_of` = the cancelled row, which stays CANCELLED; one re-issue per cancelled
  row (`DIE_CODE_ALREADY_REISSUED`); audit `engineering.die_code.reissue` (reason, `reissue_of`) + outbox
  `engineering.die_code.reissued`; the confirmer differs from the re-issuer (SoD). REV-0339: the reservation response carries the
  non-blocking warning `NEAR_DUPLICATE_DIE_NAME` (codes of the same product number whose name differs from the new
  one only by ي/ی, ک/ك, ZWNJ, spaces or case, `engineering.die_codes.near_duplicate_codes`); it is read after the
  reservation and never changes the sequence. REV-0340: the sequence name key keeps `str.casefold` (documented
  deviation from Excel for `ß` / final sigma; Persian, digits and ASCII are identical to `lower()`), pinned in
  `test_phase03_name_key.py`.
- **Die-code rule administration (03.6, DEC-071 (b) PROVISIONAL, DEC-068 default)**: no page; the production path is
  four operations, the writes on `engineering.die_code.issue` (engineering_approver only, fresh MFA step-up -> 401
  `MFA_REQUIRED` / `stepUpMfa`, Idempotency-Key, default per-principal rate limit):
  `POST /engineering/die-code-rules` (`createDieCodeRule`: prefix, `seq_scope` `PRODUCT`, product type -> T list,
  tracker workbook SHA-256; 201 + ETag; unknown type 404, a type listed twice 400 `DUPLICATE_ITEM`; the prefix and
  the type table are never returned), `GET /engineering/die-code-rules/{die_code_rule_id}` (`getDieCodeRule`, ETag),
  `POST .../golden-run` (`recordDieCodeRuleGoldenRun`, If-Match, body `{import_batch_id}` only: the server-side
  reader replays that APPLIED tracker batch; `GOLDEN_BATCH_NOT_APPLIED` / `GOLDEN_SOURCE_MISMATCH`) and
  `POST .../activate` (`activateDieCodeRule`, If-Match; two-person rule: the creator gets 403
  `SELF_APPROVAL_FORBIDDEN` `ACTIVATOR_IS_MAKER`, DB CHECK too; incomplete golden run `GOLDEN_RUN_INCOMPLETE`; the
  previous ACTIVE revision is RETIRED in the same transaction). Each write = one audit row + one outbox event
  (`engineering.die_code_rule.created` / `.golden_recorded` / `.activated`). `DieCodeRule` now also carries
  `golden_skipped`, `golden_formula_rows`, `golden_invalid_code_rows`, `golden_batch_id`, `created_by`,
  `activated_by`. The admin operates them from the API docs page; a rule-admin page is for the polish phase.
- **Extraction**: `startDieExtraction` answers 202 with the QUEUED (or existing; the newest attempt) run; the
  sandboxed parser runs in the 03.6 job runner (`run_dxf_extractions`, job type `dxf_extraction`). Candidates are
  suggestions only (ENG-02). DEC-073 (a) PROVISIONAL (DEC-068 default): `POST
  /engineering/extraction-runs/{extraction_run_id}/retry` (`retryExtractionRun`, permission
  `engineering.extraction_run.retry` = engineering_approver only, matrix v3.2; If-Match = the FAILED run's version;
  Idempotency-Key; empty body) answers 202 with a NEW QUEUED run (`attempt_no` + 1, `retry_of_id` = the failed run,
  same bytes / rule / parser version); the failed run stays FAILED. At most 3 attempts (409
  `EXTRACTION_ATTEMPTS_EXHAUSTED`); `RUN_NOT_FAILED`, `RUN_ALREADY_RETRIED` (one re-queue per failed run),
  `RETRY_PARSER_CHANGED` (use `startDieExtraction`). Audit `engineering.extraction_run.retry` (via role, failed run,
  its error code) + outbox `engineering.extraction_run.requeued`. `ExtractionRun` carries `attempt_no` and
  `retry_of_id`.
- **03.6 read models**: `getDieCounts.tracker` and `getClicheCounts` carry an optional `last_import`
  (`LegacyImportStamp`: batch id, applied at, source file time); the tracker figures count the newest APPLIED tracker
  batch. The tool projection (`listToolLocations`, physical KPIs) is rebuilt by the outbox consumer
  `engineering.tool_location_projection` after each dispatcher pass (eventual consistency; `as_of` shows its age).
- **Not in 03.4**: die-code rule activation / golden run (03.6, above), the extraction job runner (03.6), toolroom
  location master data maintenance, `updateDie` / `updateCliche` (removed: a change is a new revision), the
  watched DXF folder (DEC-066).

## 18. PHASE_04 / 04.1 (contract 0.11.0-draft, planned only)
- 100 PLANNED operations on 79 paths (tags `materials` 11, `bom` 35, `opc` 23, `time-study` 25, `production-sheet` 6;
  `x-aleekhan-step: '04.4'`); none is routed (route parity covers implemented paths only;
  `test_api_contract_planned_phase04.py` pins the rules for 04.4). Prefixes `/materials/` (minimal material master,
  N-3) and `/engineering/`. Permission ids are proposals (PERMISSION_MATRIX_DRAFT §12, v4.0, N-1): no role holds them
  before the PHASE_04 matrix decision.
- Blocked → 409 `RULE_NOT_APPROVED` with `decision_id`: `approveOperationTemplate`, `approveOpcRevision` (DEC-010);
  `approveTimeStandard`, `publishTimeStandard`, `approveTimePolicy` (DEC-011); `applyBomImport`, `approveWasteRule`
  (DEC-031). Waiting for a NEW proposal (`x-aleekhan-pending-proposal`, also 409 `RULE_NOT_APPROVED` until the
  orchestrator registers and the employer decides it): `getBomDxfReconciliation` verdict (N-4), `issueProductionSheet`
  (N-6).
- `releaseTechnicalPackage` (implemented, 03.4) is unchanged and keeps answering 409 `PACKAGE_RELEASE_BLOCKED` until the
  release rule set (N-2) is decided; 04.4 replaces the dependency marker by the N-2 checks (no proposed time or
  consumption in a release, Gate item a).
- Side-effect free POSTs (no Idempotency-Key, no write, no outbox): `suggestMaterialMatch`, `validateBomRevision`,
  `validateOpcGraph`, `evaluateTimeStudy`, `previewProductionSheet`. Removal is an explicit audited action
  (`POST .../remove`); there is no DELETE.
- Quantities are `DecimalText` with their unit (`null` = unknown); waste carries a mandatory source; durations are the
  separate fields of `DurationSet` (person / machine / setup per batch / wait calendar minutes), never a total (TIME-02);
  no cost, price or pay field exists (contract test). Raw observations are append-only; corrections are separate records.
- Refusal reasons proposed for 04.3 are listed in `x-aleekhan-conventions.planned_phase04.refusal_reasons` under
  existing top-level codes; `ErrorCode` and `planned_error_codes` are unchanged. `CONTRACT_VERSION` = `0.11.0-draft`
  (`GET /version`); no implemented operation changed.

## 19. PHASE_04 implemented (contract 0.12.0-draft, step 04.4)
- All 100 PHASE_04 operations on 79 paths are routed (`platform_core/api/phase04/`, tags `materials` 11, `bom` 35,
  `opc` 23, `time-study` 25, `production-sheet` 6); the planned markers are gone and
  `x-aleekhan-conventions.implemented_phase04` replaces `planned_phase04`. `CONTRACT_VERSION` = `0.12.0-draft`
  (additive / compatible: no implemented PHASE_01..03 operation removed or narrowed except the 03.4 release, below).
- Same runtime as 03.4: `ScopedPermission` per action (matrix v4.0, DEC-074, migration 0042; fresh MFA on the 14
  `x-aleekhan-mfa-step-up` operations), GLOBAL record scope (out-of-scope record -> 404, lists empty), problem+json,
  request id, per-principal throttling, cursor pagination (`page_size` <= 100), `ETag` = `row_version` on every
  versioned read, `If-Match` mandatory on state changes (428 missing / 412 stale / 400 malformed). Child rows (BOM
  nodes / lines, OPC operations / dependencies / resource requirements) carry the parent revision version: their edits
  and removals send the revision ETag; creating a child locks the revision row instead (no If-Match).
- Creating POSTs require `Idempotency-Key` (PHASE_02/03 store: same key + same body -> stored response with
  `Idempotent-Replayed: true`, another body -> 422 `IDEMPOTENCY_KEY_REUSED`); a time observation uses the HTTP key as
  its engine observation key (one effect). Side-effect-free POSTs (`suggestMaterialMatch`, `validateBomRevision`,
  `validateOpcGraph`, `evaluateTimeStudy`, `previewProductionSheet`) take no key, write nothing, emit nothing.
- Closed by the approved options -> 409 `RULE_NOT_APPROVED` with the engine reason (`x-aleekhan-closed-by`):
  `approveTimePolicy`, `approveTimeStandard`, `publishTimeStandard` (DEC-011, method sheet not signed),
  `approveOperationTemplate` (DEC-010 (a)), `approveWasteRule`, `applyBomImport` (DEC-031 (a)). The permission check
  still runs first (403 for a role without it).
- Decided: `getBomDxfReconciliation` = DEC-077 comparator report (`part_of_release: false`, verdict MATCH / MISMATCH /
  NO_PATTERN_PIECES, never blocks a release); `issueProductionSheet` = DEC-079 (RELEASED package only, snapshot +
  hash, supersede); `releaseTechnicalPackage` (03.4 endpoint) now runs the DEC-075 release rule set
  (`release.release_technical_package`) instead of answering `PACKAGE_RELEASE_BLOCKED`; problems -> 409
  `RELEASE_HAS_PROBLEMS` with the reasons (`NO_APPROVED_BOM`, `NO_APPROVED_OPC`, ...). `PackageReleaseLock` reports
  `locked: false`, `reason: RELEASE_RULE_SET`.
- Not provided: production sheet PDF (`format=pdf` -> 404, no renderer decided); BOM import dry-run reader (stage only,
  DEC-031 (a)); no CSV / XLSX export exists in PHASE_04 (`implemented_phase04.exports` says so; nothing to
  neutralise against formula injection).
- Body validation: `PHASE04_BODIES` (generated from the contract, parity test) with the new `map` kind (<= 50 keys,
  <= 10 000 bytes JSON) for `sampling_rule` / `impact_rules`.
- Tests: `test_api_phase04_contract.py` (static rules, body parity, routing, seeded permissions and holders = matrix,
  Idempotency-Key / If-Match per write, unknown record 400/404, role x operation HTTP grid incl.
  `time_study_observer` and `production_manager`), `test_api_phase04_flows.py` (DB-backed flows per page),
  `test_api_phase03_flows.py` (release through the 03.4 endpoint); successor of `test_api_contract_planned_phase04.py`.

## 20. PHASE_05 / 05.1 (contract 0.13.0-draft, planned only)
- 99 PLANNED operations on 76 paths (tags `planning-program` 19, `planning-capacity` 24, `planning-schedule` 13,
  `resources` 30, `maintenance` 13; `x-aleekhan-step: '05.4'`); none is routed (route parity covers implemented paths
  only; `test_api_contract_planned_phase05.py` pins the rules for 05.4). Prefixes `/planning/`, `/resources/`,
  `/maintenance/`. Permission ids are proposals (PERMISSION_MATRIX_DRAFT §13, v5.0, N5-1): no role holds them before the
  PHASE_05 matrix decision.
- Blocked → 409 `RULE_NOT_APPROVED` with `decision_id`: `approveCalendarRevision` (DEC-013, DEC-034), `applyScenarioRun`
  (DEC-013), `approveFastTrackRequest` (DEC-014). Waiting for a NEW proposal (`x-aleekhan-pending-proposal`, also 409
  until the orchestrator registers and the employer decides it): `applyScenarioRun` (N5-2), `createWorkforceMember`,
  `proposeMemberSkill`, `approveMemberSkill`, `recordPlannedAbsence` (N5-3), `registerMachine`, `approveMachineSlots`
  (N5-4), `applyForecastConsumption` (N5-6), `approveProgramVersion` (N5-7), `approveResourceTransfer` (N5-8).
- Solver: `startScenarioRun` answers **202** with a `ScenarioRun` (input snapshot + hash, PHASE_01 job run
  `capacity_solve`); `cancelScenarioRun` is the safe cancel (QUEUED → CANCELLED, RUNNING → CANCEL_REQUESTED → CANCELLED
  at the next solver callback); `SolverStatus` keeps OPTIMAL / FEASIBLE / INFEASIBLE / UNKNOWN / MODEL_INVALID apart and
  a time limit is never reported as OPTIMAL (`stop_reason`, `relative_gap`). Only `applyScenarioRun` creates a
  `ScheduleVersion` and commitments; WHAT_IF / WHAT_IF_UNVERIFIED runs are never applicable.
- Side-effect free POSTs (no Idempotency-Key, no write, no outbox): `previewForecastConsumption`, `screenCapacity`.
  Removal is an explicit audited action (`POST .../remove`, `.../cancel`, `.../retire`); there is no DELETE.
- Minutes are `DecimalText` with the unit in the field name (`person_min`, `machine_min`, `available_minutes`), never
  summed into one figure; `null` = unknown (no approved calendar / no published standard), never 0. No SWU field (DEC-012),
  no cost / price / salary / HR field (contract test). Calendar content is local wall time + `Asia/Tehran`; instants UTC.
- Refusal reasons proposed for 05.3 are listed in `x-aleekhan-conventions.planned_phase05.refusal_reasons` under
  existing top-level codes; `ErrorCode` and `planned_error_codes` are unchanged. `CONTRACT_VERSION` = `0.13.0-draft`
  (`GET /version`); no implemented operation changed (`getChangeRequestImpact` gets its capacity section in 05.4,
  additively).

## 21. PHASE_05 implemented (contract 0.14.0-draft, step 05.4)
- 97 of the 99 PHASE_05 operations on 74 paths are routed (`platform_core/api/phase05/`, tags `planning-program` 18,
  `planning-capacity` 23, `planning-schedule` 13, `resources` 30, `maintenance` 13); their planned markers are gone and
  `x-aleekhan-conventions.implemented_phase05` replaces `planned_phase05`. Two stay PLANNED (not routed) with
  `x-aleekhan-planned-reason`: `getProgramMaterialRequirements` (no approved forecast -> material rule; PHASE_06 MRP,
  DEC-015) and `screenCapacity` (no approved Level-A screening formula). `CONTRACT_VERSION` = `0.14.0-draft`.
- Same runtime as 04.4: `ScopedPermission` per action (matrix v5.0, DEC-084 PROVISIONAL, migration 0049; fresh MFA on
  the 17 `x-aleekhan-mfa-step-up` operations = the 9 approval permissions), problem+json with the R5 refusal reasons
  in `errors[].code` (`phase05_refusal_reasons`), request id, per-principal throttling, cursor pagination
  (`page_size` <= 100), `ETag` = `row_version` on versioned reads, `If-Match` mandatory on state changes (428 / 412 /
  400). Forecast lines are versioned by their program version (the version ETag); calendar content by its revision
  (`updateCalendarRevision` replaces the sent sections).
- Record scope: line-bound records (lines, roster, shift assignments, absences, machines, downtimes, committed
  operations, available capacity) are filtered / checked by the line org unit (`line_supervisor` = ORG_UNIT grant of
  `resource_line.org_unit_id`); every other PHASE_05 record needs a GLOBAL grant (object 404, list empty).
- Creating POSTs require `Idempotency-Key` (stored response replay, 422 `IDEMPOTENCY_KEY_REUSED` on another body).
  `previewForecastConsumption` is side-effect free (no key, no write, no outbox; `preview_hash` must be sent to
  `applyForecastConsumption`, a changed preview -> `CONSUMPTION_PREVIEW_STALE`).
- Solver: `startScenarioRun` answers **202** (If-Match on the scenario, the HTTP key is the engine idempotency key) and
  queues the PHASE_01 job `capacity_solve`. Worker without Celery (ADR D4 not wired): `python manage.py
  run_capacity_solves` runs the queued runs (`runs.run_queued`) after failing stale leases (`runs.fail_stale_runs`,
  `RUN_STALE`); `--stale-only` only fails stale runs, `--status` prints the queue as JSON; exit code 1 if a run failed.
  Poll `getScenarioRun`. WHAT_IF runs are never applicable; `applyScenarioRun` needs an APPROVED COMMIT_CANDIDATE /
  REPAIR run with no `firm_commit_blockers`.
- PROVISIONAL (DEC-068 default; `x-aleekhan-provisional-by`): `approveProgramVersion` (DEC-090),
  `applyForecastConsumption` (DEC-089), `approveCalendarRevision` (DEC-013 / DEC-034), `createWorkforceMember`,
  `proposeMemberSkill`, `approveMemberSkill`, `recordPlannedAbsence` (DEC-086), `registerMachine`,
  `approveMachineSlots` (DEC-087), `approveResourceTransfer` (DEC-091), `applyScenarioRun` (DEC-013 / DEC-085). Closed:
  `approveFastTrackRequest` -> 409 `RULE_NOT_APPROVED` (`FASTTRACK_RULE_NOT_APPROVED`, DEC-014; permission + MFA + body
  checked first, no write).
- Aggregate demand (REV-0536): `firm` counts every firm order line matching the forecast line (also those that found
  the line exhausted), `firm_order_count` = their number; a matching order without a ledger row while forecast remains
  is the WARNING `CONSUMPTION_NOT_APPLIED` (`consumption_pending: true`). `Commitment.schedule_version_id` is non-null
  (aligned to the DB, 05.2 gap).
- Privacy: a roster entry is a display label only (no personnel number / national id / phone / salary); planning reads
  name persons by `member_id`; an absence is its interval and kind (no reason). No SWU, cost or price field.
- Not provided in 05.4: the capacity section of `getChangeRequestImpact` (C-184, PHASE_02 operation unchanged);
  FastTrack impact recording (engine only); Celery wiring.
- Tests: `test_api_phase05_contract.py` (static rules, body parity, routing parity, seeded permissions and holders =
  matrix v5.0, If-Match / Idempotency-Key per write, MFA, role x operation grid), `test_api_phase05_flows.py`
  (DB-backed flows per page group, line scope, privacy, rate limit + request id, worker command); successor of
  `test_api_contract_planned_phase05.py`.

## 22. PHASE_05 / 05.6 integration (contract 0.15.0-draft)
- 4 operations added (PHASE_05 total 103, 101 routed): `getPlanningInputFreshness` (`GET /planning/input-freshness`,
  `planning.schedule.read`; `scenario_run_id` also needs `planning.scenario.read` - 403 without it, 404 for an unknown
  run; `Cache-Control: no-store`, no ETag), `listRepairNeeds` / `getRepairNeed` (`planning.schedule.read`, filters
  status / reason / schedule_version_id / serial_id, ETag = `row_version`), `resolveRepairNeed` (`POST
  /planning/repair-needs/{id}/resolve`, `planning.scenario.manage`, If-Match + Idempotency-Key, body
  `RepairNeedResolveRequest` outcome RESOLVED / DISMISSED + reason; a closed need -> 409 `STATE_NOT_ALLOWED`). No new
  permission (matrix v5.0 unchanged).
- Aggregate demand (REV-0539): rows add `forecast_consumed_stale_qty` and `consumption_stale`; a ledger row whose
  order no longer matches the forecast line is not subtracted from the remaining forecast and the WARNING problem
  `CONSUMPTION_STALE` is listed (consumption reversal itself stays undecided, DEC-089).
- `CONTRACT_VERSION` = `0.15.0-draft`. Tests: `test_api_phase05_contract.py` (counts, grid),
  `test_phase05_integration.py` (HTTP contract of the 4 operations), `test_api_phase05_flows.py` (stale consumption).


## 23. PHASE_06 / 06.1 (contract 0.16.0-draft, planned only)
- 81 PLANNED operations on 68 paths (tags `warehouse-stock` 20, `supply-material` 16, `integration-import` 13,
  `warehouse-reservation` 9, `integration-reconciliation` 7, `warehouse-gap` 6, `warehouse-snapshot` 5,
  `material-quality` 5; `x-aleekhan-step: '06.4'`); none is routed (route parity covers implemented paths only;
  `test_api_contract_planned_phase06.py` pins the rules for 06.4). Prefixes `/warehouse/`, `/supply/`, `/qa/`,
  `/integration/`. Permission ids (37) are proposals (PERMISSION_MATRIX_DRAFT §14, v6.0, N6-1): no role holds them before
  the PHASE_06 matrix decision. The two PHASE_05 operations kept planned in 05.4 are unchanged.
- Blocked → 409 `RULE_NOT_APPROVED` with `decision_id`: DEC-015 (`getWarehouseAvailability`, `postMaterialReceipt`,
  `postMaterialReturn`, `postOpeningBalance`, `approveCountAdjustment`, `releaseQualityHold`, `reserveSeparation`,
  `issueSeparation`, `createReconciliation`, `startRequirementRun`), DEC-016 (`accountSourceSnapshot`,
  `createReconciliation`), DEC-017 (`postMaterialReceipt`, `reserveSeparation`, `startRequirementRun`). Waiting for a
  NEW proposal (`x-aleekhan-pending-proposal`, a list; also 409): 19 operations under N6-2 … N6-13.
- Rules visible in the contract: only `postMaterialReceipt` (`warehouse.receipt.post`) creates a receipt / lot / RECEIPT
  entry; no `supply.*` operation returns stock schemas; ETA revisions and delivery notices never close a GAP (WH-04);
  no operation writes to Rahkaran (`requestErpAdjustment` opens a task); snapshots and availability always carry
  `as_of` / freshness (stale banner); operational quantities are `StockQuantityText` (non-negative decimal text) with a
  unit, snapshot values and variances signed `DecimalText`; raw cells keep formula text and cached value apart (WH-05);
  no price / cost / tax / salary field. 8 MFA permissions (one flag per permission). No DELETE.
- Refusal reasons proposed for 06.3: `x-aleekhan-conventions.planned_phase06.refusal_reasons` (30, under existing
  top-level codes); `ErrorCode` and `planned_error_codes` unchanged. `CONTRACT_VERSION` = `0.16.0-draft`
  (`GET /version`); no implemented operation changed.

## 24. PHASE_06 implemented (contract 0.17.0-draft, step 06.4)
- 63 of the 81 PHASE_06 operations are routed (`platform_core/api/phase06/`, 62 URL routes under `/integration/`,
  `/warehouse/`, `/qa/`, `/supply/requirement-runs/{id}`) on the 06.3 engine; their planned markers are gone and
  `x-aleekhan-conventions.implemented_phase06` replaces `planned_phase06` (`phase06_refusal_reasons` = the engine
  catalogue under the existing top-level codes; `ErrorCode` unchanged). 18 stay PLANNED (not routed) with
  `x-aleekhan-planned-reason`: the 13 supply operations (suppliers, requisitions, supply orders, ETA, delivery
  notice: no engine yet, DEC-104), `listRequirementRuns` / `startRequirementRun` (no input assembly from the
  database), `validateImportBatch` (the import validates in one step), `requestErpAdjustment` (no task engine
  path), `updateWarehouseLocation` (no rename / move rule). `CONTRACT_VERSION` = `0.17.0-draft`.
- Same runtime as 05.4: `ScopedPermission` per action (matrix v6.0, DEC-094 APPROVED = `x-aleekhan-decided-by`,
  GLOBAL scope: object 404, list empty), fresh MFA on the 7 MFA permissions, problem+json with the R6 refusal
  reasons in `errors[].code`, request id, per-principal throttling, cursor pagination (`page_size` <= 100), `ETag` =
  `row_version`, `If-Match` on every action on an existing record (428 / 412 / 400), `Idempotency-Key` on every
  POST (replay = the stored response with `Idempotent-Replayed: true`, another body 422 `IDEMPOTENCY_KEY_REUSED`).
  The five postings (`postMaterialReceipt`, `moveStock`, `postMaterialReturn`, `postOpeningBalance`,
  `issueSeparation`) pass the HTTP key to the engine as its idempotency key (their response has no ETag).
- Rule gates = `warehouse/gates.py OPERATION_GATES`: `x-aleekhan-blocked-by` lists the CLOSED decisions of the
  operation (409 `RULE_NOT_APPROVED` with `decision_id`, nothing written), `x-aleekhan-provisional-by` DEC-015 (a)
  - PROVISIONAL (DEC-068 default, decision log 2026-12-22 12:31 UTC) and open in the reviewed registry
  `engine/rules._APPROVED_RULE_DECISIONS` (REV-0636). Usable through DEC-015 alone: `getWarehouseAvailability`,
  `postMaterialReturn`, `approveCountAdjustment`, `releaseQualityHold`, `issueSeparation`, and - with DEC-095
  APPROVED - `postOpeningBalance`. Still closed: DEC-016 (`accountSourceSnapshot`, `createReconciliation`),
  DEC-017 (`postMaterialReceipt`, `reserveSeparation`), DEC-096 (`setLotGrade`, `reserveSeparation`), DEC-097 (`reserveSeparation`), DEC-098
  (`closeGapCase`, `cancelGapCase`), DEC-101 (`listRawCells`). P1 / P2 options not yet asked are named by
  `x-aleekhan-recommended-option` (DEC-099, 100, 102, 103, 105).
- DEC-095 (N6-2) APPROVED option (c) by the employer (2026-12-22 13:33 UTC; `x-aleekhan-decided-by: [DEC-094,
  DEC-095]`, convention `opening_rule`, migration `0056_phase06_unlotted_opening`): `postOpeningBalance`
  `SNAPSHOT_UNLOTTED` (`source_snapshot_id` of the ACCOUNTED snapshot + a WAREHOUSE-level `location_id`) opens,
  once, one `UNLOTTED` lot per material from the matched, balanced closing totals in the base unit (other
  materials are left out and named in the audit record `warehouse.stock_transaction.unlotted_opening`); the lots
  start in QUARANTINE with a hold, carry no grade and never serve a line with a grade requirement; poster !=
  snapshot accountant. `PHYSICAL_COUNT` of an APPROVED OPENING count that names its material group and no single
  place replaces the group: the unlotted lot is closed out by `COUNT_ADJUSTMENT_OUT` (never deleted) and every lot
  of the group ends at exactly its counted quantity; other opening counts are refused while a counted material
  still holds unlotted stock. Posting results carry `entry_count` / `lot_count` (lists capped at 200); ledger
  entries carry `source_snapshot_id`.
  - REV-0641 (migration `0057_phase06_count_entry_mark`): the replacement is refused 409
    `STATE_TRANSITION_NOT_ALLOWED` / `COUNT_STALE` (nothing written; count again) when any ledger entry of a group
    material was recorded after the count was submitted (`warehouse_cycle_count.scope_entry_mark` = the group's
    entry count at submit, append-only ledger). Every ledger posting takes the per-material stock lock
    (`w6common.lock_materials`, advisory, 256 stripes) that the submit and the replacement take for the group.
  - Engineering choices PENDING the employer (not part of the (c) approval): waves by material group only;
    unlotted lots start in QUARANTINE (DEC-099 (a)); the group count is the truth for every lot of the group
    (received lots corrected, uncounted (lot, place) pairs set to 0); the unlotted opening runs once for the whole
    system (a material left out enters only by a physical count).
- Five permissions of matrix v6.0 were WITHHELD (granted to nobody by 0054): `warehouse.receipt.post`,
  `warehouse.issue.post`, `warehouse.opening.post`, `qa.material_hold.release`, `supply.requirement.run`. 06.8:
  matrix v6.1 (0060, DEC-015 (a) APPROVED) grants `warehouse.issue.post` (warehouse officer / manager) and
  `warehouse.opening.post` (owner, warehouse manager); `warehouse.receipt.post` and `supply.requirement.run`
  (DEC-017 open) and `qa.material_hold.release` (DEC-143: the PHASE_08 `quality_manager` role) stay withheld - their
  operations answer 403 to every role.
- 06.8 rule gates (`CONTRACT_VERSION` = `0.19.0-draft`): DEC-015 (a), DEC-016 (c) and DEC-097 (a) are APPROVED and open
  (`x-aleekhan-decided-by`; reservation stays 409 for DEC-017 / DEC-096):
  snapshot accounting (`accountSourceSnapshot`) and reconciliation (`createReconciliation`, sign-off) work; the
  snapshot banner keeps the labelled 24 h `TECHNICAL_DEFAULT` (and names DEC-016 in `blocked_by_decisions`) until the
  employer gives the allowed age.
- 06.8 final wiring (`CONTRACT_VERSION` = `0.20.0-draft`): DEC-096 (a), DEC-098 (a), DEC-017 (b), DEC-101 (a) and
  DEC-106 (a) are APPROVED and open (`x-aleekhan-decided-by`; `blocked_by_decisions` is empty): receipt
  (`postMaterialReceipt`, matrix v6.2 / 0061 grants `warehouse.receipt.post` to warehouse officer / manager),
  reservation (`reserveSeparation`), lot grade (`setLotGrade`), GAP close / cancel and raw cells (`listRawCells`) are
  served. `startRequirementRun` / `listRequirementRuns` stay PLANNED (not routed) and `supply.requirement.run` stays
  withheld; `qa.material_hold.release` stays withheld (DEC-143).
- 06.8 rework 1 (`CONTRACT_VERSION` = `0.21.0-draft`, REV-1100): the employer approved every PROVISIONAL item on
  2026-12-24 08:23 UTC. The six PHASE_05 `x-aleekhan-provisional-by` markers (DEC-034, DEC-090, DEC-087 x2, DEC-091,
  DEC-014) are now `x-aleekhan-decided-by`; no operation carries `x-aleekhan-provisional-by`
  (`test_api_contract.py::test_no_provisional_marker_names_an_approved_decision`). Behaviour unchanged:
  `approveFastTrackRequest` still answers 409 `RULE_NOT_APPROVED` (FASTTRACK_RULE_NOT_APPROVED) because the DEC-014
  FastTrack limit and freeze period are still open; DEC-088 parameter values stay open (TECHNICAL_DEFAULT rule set);
  DEC-034 overtime is not counted until its rule is given (`implemented_phase05.open_parts`).
- PHASE_04 engine, DEC-011 signed method sheet (`CONTRACT_VERSION` = `0.22.0-draft`): time policy approval and
  standard approval / publication are open (DEC-011 in the reviewed rule registry); new `submitTimePolicy`; matrix
  v6.3 (migration 0062) moves `engineering.time_standard.publish` to planning_manager; observations carry the
  study-local `operator_no`; a standard draft names `allowance_class` (and `basis` MEASURED / ESTIMATE «تخمین»); a
  re-study flag names its cause (MATERIAL refused). PHASE_05 never makes an ESTIMATE or a flagged standard FIRM.
- Shared, `CONTRACT_VERSION` = `0.24.0-draft`: `GET /auth/session` has `mfa_fresh_until` (date-time or null), the last moment of a fresh MFA,
  from `authz.policy.mfa_fresh_until`, which the step-up gate asks too; only this answer carries it (REV-1552). The JSON parser
  names a field of a refused text only if the API has such a field, else `body` with `UNKNOWN_FIELD`; all body checks do the same and never repeat an unknown name (REV-1431).
  `standard_coverage` of a firm demand has `with_group_standard`: operations whose time comes from an approved style time group, counted in `with_published_standard` too.
- PHASE_04 engine, DEC-011 signed method sheet item 6 (`CONTRACT_VERSION` = `0.23.0-draft`; migration
  `0064_dec011_style_time_groups`, matrix v6.4): style time groups under `/api/v1/engineering/style-time-groups`.
  `listStyleTimeGroups` (GET, optional `status` filter, paged, newest first), `getStyleTimeGroup` (GET `/{style_time_group_id}`,
  member styles with style number and name only) and `listStyleTimeGroupStyleOptions` (GET
  `/engineering/style-time-group-styles`, the styles a group may name) need `engineering.style_time_group.read`
  (engineering_officer, engineering_approver, planning_manager, production_manager). `createStyleTimeGroup` (POST,
  Idempotency-Key; `group_code` `^[A-Z][A-Z0-9_-]{1,31}$`, `name_fa`, 2..200 distinct `style_ids`, `change_reason`
  required from revision 2) and `submitStyleTimeGroup` (POST `/{id}/submit`, If-Match + Idempotency-Key) need
  `engineering.style_time_group.manage` (engineering_officer). `approveStyleTimeGroup` / `rejectStyleTimeGroup` (POST
  `/{id}/approve` | `/{id}/reject`, If-Match + Idempotency-Key, reject needs a reason) need
  `engineering.style_time_group.approve` (engineering_approver; fresh MFA step-up -> 401 `MFA_REQUIRED`; the maker or
  the submitter -> 403 `SELF_APPROVAL_FORBIDDEN` `APPROVER_IS_MAKER`). One open (DRAFT / SUBMITTED) revision per code
  (409 `OPEN_REVISION_EXISTS`); approving a new revision supersedes the APPROVED one of the same code in the same
  transaction; there is no retire / delete operation. Approval is refused with 409 `RULE_NOT_APPROVED`
  `TIME_METHOD_NOT_APPROVED` if DEC-011 is removed from the reviewed rule registry. owner_admin holds no
  style-time-group permission (DEC-003).
- `resolveTimeStandard`: the answer carries the required field `reuse` (`null` for the exact scope, else
  `TimeStandardReuse`: `style_time_group_id`, `group_code`, `source_style_revision_id`, `source_opc_operation_id`; UI
  label «زمان استاندارد گروه»). A reused value is returned only when the exact scope has no PUBLISHED standard at all,
  the two styles share an APPROVED group, the operations carry the same template `operation_code`, no re-study cause
  differs (resource requirements, operation kind, min / max persons, part shape = PART node pattern DXF SHA-256 + die
  revision, both on record) and the output unit is the same; per source style the newest qualifying style revision
  counts and exactly one source must remain - otherwise 409 `NO_APPROVED_STANDARD` (never an average). PHASE_05
  snapshots carry `time_reuse` on such an operation; it is FIRM only when the source standard is MEASURED and not
  flagged for re-study.
- Rahkaran stays import only: `createImportBatch` reads a CLEAN xlsx document revision (sha256 must match) from the
  encrypted store; raw cells are an offset page (`offset` >= 0, 1 <= `limit` <= 100, `next_offset`); the snapshot
  list and the availability carry the stale banner (`as_of`, `freshness`, `threshold_hours`, `threshold_basis`
  incl. `TECHNICAL_DEFAULT`, `flags` incl. `SAME_AS_OF`, `blocked_by_decisions`). No price / cost / tax field.
- Tests: `test_api_phase06_contract.py` (static rules, gate parity with the engine, body parity, routing parity,
  seeded permissions and holders = matrix v6.0, Idempotency-Key / If-Match per write, unknown record 404, role x
  operation grid), `test_api_phase06_flows.py` (DB-backed flows); successor of
  `test_api_contract_planned_phase06.py`.

## 25. PHASE_06 / 06.6 integration (contract 0.18.0-draft)
- 4 operations added (PHASE_06 total 85, 67 routed): `getWarehouseInputFreshness` (`GET
  /warehouse/input-freshness`, `warehouse.stock.read`, `Cache-Control: no-store`, no ETag), `listWarehouseInputNeeds`
  / `getWarehouseInputNeed` (`warehouse.stock.read`, filters status / reason / target_type / serial_id, ETag =
  `row_version`), `resolveWarehouseInputNeed` (`POST /warehouse/input-needs/{id}/resolve`,
  `warehouse.reservation.confirm`, If-Match + Idempotency-Key, body outcome RESOLVED / DISMISSED + reason; a closed
  need -> 409 `STATE_NOT_ALLOWED`). No new permission (matrix v6.0 unchanged).
- `createImportBatch` may answer 503 `DEPENDENCY_UNAVAILABLE` after the transient retries are used up.
- `listMaterialLots` (REV-0655): `held=true|false` (ON_HOLD and QUARANTINE), `has_expiry=true|false`, `sort=newest|expiry`
  (expiry ascending, lots without expiry last) — server-side, so the filter and the order hold across pages.
- `CONTRACT_VERSION` = `0.18.0-draft`. Tests: `test_api_phase06_contract.py`, `test_phase06_integration.py`.

## PHASE_10 / 10.4, 10.3b to 10.3s (contract of its own: [phase10-planned.yaml](phase10-planned.yaml), 10.18.0-draft)

Code: `backend/platform_core/api/phase10/` over the engines of 10.3. 50 of 51 operations are routed;
`GET /hr/performance-summary` waits for PHASE_07 and is not (404). The merge into `openapi-draft.yaml` is open.

- **Roles**: matrix v10.4, seeded by migrations 1004, 1005, 1007, 1010 and 1013 ([PHASE_10_PERMISSION_MATRIX.md](../security/PHASE_10_PERMISSION_MATRIX.md);
  P10-D1 (a), approved by the employer 2026-12-24). No person is assigned to a new role; without a role every operation answers 403. A pay
  request is decided by the production manager, then the HR manager, then the owner (`owner_admin`). A request about somebody who
  holds one of the three stages himself can be decided by his named deputy (10.3l and 10.3n, P10-D18, P10-D20; matrix document, "A request about a decider himself").
- **Assigning a role that reads pay** (10.3j, P10-D17, PROVISIONAL): the role assignment of PHASE_01 answers `PENDING_APPROVAL` also for `hr_officer` and any
  other role with `hr.payroll.read`; it gives no right until a second person approves (matrix document).
- **Order**: rate limit, session, permission (+ fresh MFA), `Idempotency-Key`, `If-Match`, body, engine. A
  permission held outside the GLOBAL scope gives an empty list and 404 elsewhere (also for the list of pay
  requests, because that refusal is audited).
- **Idempotency** is that of the engine (`commands.run`), not of `api/idempotent.py`. A replay has the status,
  `ETag` and body of the first answer and `Idempotent-Replayed: true`; it needs the present permission and scope.
- **Refusals with an audit row** (10.3k, REV-1462): the row and the refusal stored for the `Idempotency-Key` are one transaction. If it fails, the answer is
  500 and the same request may be sent again.
- **Inactive person** (10.3k, P10-D12): create, submit and `APPROVE` are 409 `PAY_MEMBER_INACTIVE` (`errors[].field` = `member_id`); `REJECT` and withdraw work. The refusal is
  kept for the `Idempotency-Key`: after the person is active again, send a new key. A change approved before takes effect on its day.
- **Pay decisions**: a request that the caller's list hides is 404 like an unknown id, whatever its version or
  stage, and the attempt is audited.
- **`waiting_for`** (10.3l) in list and view of a pay request: `STAGE_HOLDER`, `DEPUTY`, `DEPUTY_MISSING`, `STAGE_HOLDER_MISSING`, or null when there is nothing to decide. It is worked out at each read
  from the roles of that moment; answers of writes do not have it.
- **Deputies** (10.3l, 10.3n): roles `pay_deputy_production`, `pay_deputy_hr` and `pay_deputy_owner`, assigned with the role assignment of PHASE_01. It answers `PENDING_APPROVAL`;
  `bootstrap-approve` is 403 `SELF_APPROVAL_FORBIDDEN` for them. A deputy holds none of the three stages (10.3p, REV-1566): the second of two such assignments for the whole factory is 409
  `STATE_TRANSITION_NOT_ALLOWED` with `PAY_DEPUTY_HOLDS_STAGE` (`errors[].field` = `role_code`), in both orders.
- **Cancelling an approved change** (10.3m, P10-D11): `POST /hr/pay-change-requests/{id}/cancel` with `{reason}` (`hr.payroll_request.create`), then
  `.../cancellation/decide` with `{decision, note}` (`hr.payroll_request.decide` and the management stage or its deputy, fresh MFA). `If-Match` is the version of the
  pay change request; each of the two steps moves it. 409 `PAY_CANCEL_TOO_LATE` from the start date on (Tehran), `PAY_CANCEL_PENDING` while one waits,
  `STATE_NOT_ALLOWED` otherwise. List and view have `cancellation_open`, and `waiting_for` then says who can decide it; the view has `cancellations` with reason and note.
- **Pay**: `POST /hr/pay-change-requests/{id}/view` also answers a decider without `hr.payroll.read`, only while the request waits at
  his stage and is not about himself; otherwise 404. One about himself is not in his list either.
  List and view carry `member_name` (roster label) for whoever may read the request (REV-1262); the answers of writes do not,
  because they are stored for replays.
- A value leaves the server only in the two `POST .../view` operations (purpose in the body, fresh
  MFA, one access-log row per answer). A refused attempt leaves one DENIED audit row, except above the rate
  limit. The body is not logged, cached or hashed without a key; the frames that hold it are marked for error
  reports.
- **Labour rate runs** (10.3b): `POST /hr/labour-rate-runs` (HR officer, fresh MFA) divides the pay of a group for one whole Jalali
  year by its attendance minutes in the Jalali year of `as_of`. Missing data are 400 `LABOUR_*`; only a caller with
  `hr.payroll.read` is told which members (`errors[].field` = `member:<id>`). Every day of the year needs an approved
  calendar, else `detail` names the first missing date. `LABOUR_DATA_PENDING` = the data for this day are not processed yet, try
  again later (a due pay change that the job has not applied; the answer does not say so). The answer has no rate. `GET /costing/labour-rate-runs` gives Finance the
  runs to propose from, without count and minutes.
- **A run does not hold up other writes** (10.3e, REV-1336): it decrypts and compares before the write lock, then takes the lock,
  reads group, pay records, minutes and visible runs again and stores only if they are the same. 409 with nothing stored:
  `LABOUR_DATA_CHANGED`; `LABOUR_RUN_BUSY` (one run calculates at a time in the whole system, the second is refused at once);
  `LABOUR_RUN_TIME_LIMIT` (20 s, technical default). These three are not kept for the `Idempotency-Key`: the same request may be
  sent again.
- **Names for HR and the cost officer** (10.3e, P10-D14): `GET /hr/members` (name, active, approved skills) and `GET /hr/skill-groups`
  need `hr.skill.read`; `GET /costing/skill-groups` needs `costing.rate.propose`. The roster and OPC permissions are not given to
  these roles, because they open far more (matrix document).
- **Hidden labour rates**: `hidden_reason` is `SMALL_GROUP` or `COMPARISON`; then `amount_rial` is absent and `reason` masked for
  everybody without `hr.payroll.read`, and an estimate or quote that uses the rate has no total and no lines, also not the
  overhead line. Such a rate is proposed and approved without seeing the amount.
- **Outdated estimates** (10.3d; P10-D13 decided by the employer 2026-12-24 04:37 UTC, the details are our own choice; `costing/outdated.py`): `getEstimate` has `outdated_kinds`; lists and answers of writes
  do not. `reviewEstimate`, `createQuote`, `createQuoteRevision`, `reviewQuoteRevision` and `issueQuoteRevision` answer 409 with one
  `ESTIMATE_OUTDATED` per kind (`errors[].field` = `outdated:<kind>`). The four quote operations answer 409 `MASTER_NOT_ACTIVE`
  (`customer_id`) for a customer who is not active; an unknown one is still 400 `INVALID`. Order: customer, validity that has ended
  (`QUOTE_EXPIRED`), outdated, renewal.
- **Renewal of an offer** (10.3r, DEC-176 second question, PROVISIONAL): an offer on an estimate from before the last issue, with a later last valid day than the offer
  issued just before it for the same customer, style revision and quantity (in any quote; withdrawn and replaced ones count), is a renewal. One is allowed; the next needs an estimate calculated after it was issued: 409 `QUOTE_RENEWAL_USED` (`estimate_id`) in the four
  quote operations, where the last valid day is given; `issueQuoteRevision` decides. One value: `RENEWALS_WITHOUT_FRESH_ESTIMATE` in `costing/policy.py` (None = without limit, 0 = never).
- **Mark in the list** (10.3f, REV-1374): items of `listEstimates` have `known_outdated`. `true` = outdated for certain: a style, BOM or OPC
  revision, standard, rate or price it uses is replaced or has ended, or the rule has changed. Three queries for the whole page, no calculation.
  `false` is **no** proof: a changed unit conversion, a standard or price that appeared where none was, and other changes of an incomplete estimate, are found by `getEstimate` only.
- **Who reviews an estimate** (10.3h, P10-D16, PROVISIONAL): `review_by` in `getEstimate` and `listEstimates` is `OWNER` when its amounts are hidden from
  the finance manager, else `FINANCE`. `reviewEstimate` by the other one is 403 `ACCESS_DENIED` with `errors[].code` `ESTIMATE_REVIEW_BY_OWNER` or
  `ESTIMATE_REVIEW_BY_FINANCE`, without a cause, and audited. It is decided again inside the review. Answers of writes have no `review_by`.
  The owner's review needs the fresh MFA of `hr.payroll.read` (401 `MFA_REQUIRED`, not kept for the key; 10.3k); the finance manager's needs none.
- **May the caller review it** (10.3k): `may_review` next to `review_by` = the role fits, he did not make it, and it is CALCULATED, COMPLETE and not outdated (in the
  list: not `known_outdated`). A missing fresh MFA does not make it false. Both fields are absent without `costing.margin.read` (commercial officer).
  The owner reads estimates with their amounts (matrix v10.2); those with a hidden rate only with a fresh MFA, and each such read is logged.
- **Time of a style group** (10.3o, DEC-011 item 6): when nothing is published for an operation, the estimate takes the one standard that `engineering/time_groups.py` lets stand in,
  the same as planning. The line then has `style_time_group_id`, `source_id` is the standard of the other style, and `opc_operation_id` the operation of this estimate. `estimated_time` is
  that of the source. If the group, the source or its flag for re-study changes so that another time or none results, the estimate is outdated (`TIME_STANDARD`).
- **Estimated times** (10.3l, DEC-011 item 7): `estimated_time` on estimate, its lines, list items and offer revisions. true = a time standard with the basis ESTIMATE is behind it;
  false = not; null = calculated before 10.3l. It refuses nothing, and it is shown when the amounts are hidden (the lines are not).
- **Basis of an estimate** (10.3f, P10-D15, PROVISIONAL): `GET /costing/estimate-bases` needs `costing.estimate.manage`. Names, numbers and ids of the active
  style revisions with an approved BOM and OPC revision; every word of `q` is part of a name (type, category, product, style) or a number, Persian digits too; in the order of the names; `style_of_revision_id` = the present basis of the style of any
  revision, so from an outdated estimate. `getEstimate` has `basis` (the names) for holders of this permission only.
- **Overhead**: one card with `overhead_driver` = `LABOUR_MINUTE`; its approved rate is charged on the labour minutes of an
  estimate, set-up labour included. Without a rate in force the estimate has the problem `RATE_MISSING`.
- **Set-up and the other components** (rule `p10-standard-cost-4`, approved by the employer 2026-12-24): set-up counts once per order. `Estimate.in_overhead_rate`
  names what the overhead rate pays for (`WAITING`, `TOOLING`, `PACKAGING`, `FIXED_ORDER`): no line, no zero. It follows from
  `rule_version`; empty for older estimates. Everybody who may read the estimate sees it.
- Every answer is `no-store`. Fields that the caller may not see are absent.
- **Known follow-up for the merge, shared code (REV-1124)**: `api/pagination.py` gives 500 on a `page_size` of
  thousands of digits; PHASE_10 checks the length itself until then.
- A body with very deep JSON nesting, NUL or a lone surrogate is 400 since the shared parser of 06.8 (REV-1125 is closed by it).
