# Error codes — PHASE_00 / 00.3 (PHASE_01 codes added in 01.3)

Status: DRAFT (part of the Gate-0 contract). Source of truth in code: `backend/platform_core/engine/errors.py`.
Contract: `docs/api/openapi-draft.yaml` (`components.schemas.ErrorCode`, `components.schemas.Problem`,
`x-aleekhan-conventions.error_codes`).

## Rules

1. **Codes and HTTP statuses are stable.** Clients branch on `code` only. Persian text (`message_fa`) and
   `title`/`detail` may change.
2. Every error response is `application/problem+json` (RFC 9457) with: `type`
   (`https://errors.aleekhan.invalid/<CODE>`), `title`, `status`, `code`, `message_fa`, `request_id`, optional
   `detail`, `decision_id` (only with `RULE_NOT_APPROVED`) and `errors[]` (`field`, `code`, optional
   `message_fa`; at most 100 items).
3. No stack traces, SQL, hostnames, secrets or personal data in any field. Engine `detail` texts are
   generic. Publisher/driver exception text is never stored or returned.
4. A record outside the caller's scope is reported as `NOT_FOUND` (404), not `ACCESS_DENIED` — this prevents
   enumeration (BOLA/IDOR, SEC-01).
5. Adding, removing or renumbering a code is a breaking contract change: update `errors.py`,
   `openapi-draft.yaml`, this file and `backend/platform_core/tests/golden/error_codes.golden.json` in one
   reviewed commit. Tests enforce that the four agree:
   `test_error_catalogue_golden`, `test_catalogue_matches_openapi_enum_and_status_mapping`,
   `test_to_problem_matches_openapi_problem_schema`.

## Catalogue

| Code | HTTP | Exception class | When | `message_fa` |
|---|---|---|---|---|
| `VALIDATION_FAILED` | 400 | `ValidationFailed` | Input invalid (field details in `errors[]`); malformed `If-Match` / `Idempotency-Key` | مقدار ورودی معتبر نیست. |
| `AUTHENTICATION_REQUIRED` | 401 | `AuthenticationRequired` | No authenticated principal (any mutating request without a user) | برای این کار باید وارد سامانه شوید. |
| `MFA_REQUIRED` | 401 | `MfaRequired` | Step-up MFA needed (PHASE_01, DEC-003/DEC-042) | برای این کار تأیید هویت دومرحله‌ای لازم است. |
| `ACCESS_DENIED` | 403 | `AccessDenied` | Authenticated but the role/action is not allowed | شما مجوز انجام این کار را ندارید. |
| `NOT_FOUND` | 404 | `NotFound` | Missing record, or record outside the caller's scope | مورد درخواستی پیدا نشد. |
| `METHOD_NOT_ALLOWED` | 405 | `MethodNotAllowed` | HTTP method not supported on the route | این نوع درخواست برای این مسیر مجاز نیست. |
| `PRECONDITION_REQUIRED` | 428 | `PreconditionRequired` | Update without `If-Match` | نسخه رکورد (If-Match) ارسال نشده است؛ ابتدا رکورد را دوباره بارگذاری کنید. |
| `VERSION_CONFLICT` | 412 | `VersionConflict` | `If-Match` is stale or weak (optimistic concurrency) | این رکورد در این فاصله توسط کاربر دیگری تغییر کرده است؛ آن را دوباره بارگذاری کنید. |
| `IDEMPOTENCY_KEY_REQUIRED` | 428 | `IdempotencyKeyRequired` | Mutating request without `Idempotency-Key` | کلید یکتای درخواست (Idempotency-Key) ارسال نشده است. |
| `IDEMPOTENCY_KEY_REUSED` | 422 | `IdempotencyKeyReused` | Same key, different request (method, endpoint or body) before expiry | این کلید یکتا قبلاً برای درخواست دیگری به کار رفته است. |
| `IDEMPOTENCY_IN_PROGRESS` | 409 | `IdempotencyInProgress` | Same key + same request while the first one is still running; also a holder whose lease was taken over | همین درخواست هنوز در حال پردازش است؛ کمی بعد دوباره تلاش کنید. |
| `RULE_NOT_APPROVED` | 409 | `RuleNotApproved` | The action depends on a business rule whose decision (`decision_id`, `DEC-###`) is not approved | قاعده کسب‌وکاری این کار هنوز تصویب نشده است و سامانه آن را انجام نمی‌دهد. |
| `STATE_TRANSITION_NOT_ALLOWED` | 409 | `StateTransitionNotAllowed` | Transition not listed in the state machine | این تغییر وضعیت از وضعیت فعلی مجاز نیست. |
| `SOURCE_READ_ONLY` | 409 | `SourceReadOnly` | Any attempt to write to an external source system (every PHASE_00 source is READ_ONLY; Rahkaran write-back needs its own ADR) — `integration.sources.require_writable` | این سامانه منبع فقط‌خواندنی است؛ نوشتن در آن (مثلاً راهکاران) مجاز نیست. |
| `SOURCE_DISABLED` | 409 | `SourceDisabled` | Import from a source whose `is_enabled` is false | دریافت داده از این منبع فعلاً غیرفعال است. |
| `INVALID_CREDENTIALS` | 401 | `InvalidCredentials` | Login / MFA / password-change ceremony failed: unknown user, wrong password, disabled or locked account, expired one-time password, wrong MFA code - always the same answer (no enumeration) | نام کاربری یا رمز عبور نادرست است یا این حساب در دسترس نیست. |
| `NETWORK_POLICY_DENIED` | 403 | `NetworkPolicyDenied` | INTERNAL_ONLY / operator account used from outside the factory network (EXTERNAL, UNKNOWN or VPN; DEC-042, DEC-052) | ورود با این حساب فقط از شبکه داخلی کارخانه مجاز است. |
| `PASSWORD_CHANGE_REQUIRED` | 403 | `PasswordChangeRequired` | Session of a user whose one-time or expired password must be changed first (DEC-051); only the password change is accepted | ابتدا باید رمز عبور خود را تغییر دهید. |
| `SELF_APPROVAL_FORBIDDEN` | 403 | `SelfApprovalForbidden` | Maker-checker (DEC-032): the decider is the requester / uploader / proposer / completer, or the grantee or grantor of a role assignment | تصمیم درباره درخواستی که خودتان ثبت کرده‌اید یا به خودتان مربوط است مجاز نیست. |
| `PASSWORD_POLICY_VIOLATION` | 422 | `PasswordPolicyViolation` | New password breaks DEC-051 (`errors[].code`: MIN_LENGTH, MAX_LENGTH, UPPERCASE_REQUIRED, DIGIT_REQUIRED, SYMBOL_REQUIRED, RECENTLY_USED); the password is never echoed | رمز عبور با سیاست رمز سازمان سازگار نیست. |
| `FILE_TYPE_NOT_ALLOWED` | 415 | `FileTypeNotAllowed` | Upload outside the DEC-053 allow-list, magic bytes not matching the type, OOXML with macros, parser bomb (`errors[].code`: TYPE_NOT_ALLOWED, MAGIC_MISMATCH, MACRO_CONTENT, CONTAINER_TOO_COMPLEX, EMPTY_FILE, FILENAME_INVALID) | نوع این فایل مجاز نیست یا محتوای آن با نوع اعلام‌شده نمی‌خواند. |
| `FILE_NOT_RELEASED` | 409 | `FileNotReleased` | Download / review of a revision whose scan status is not CLEAN, or whose bytes were purged (STATE_TRANSITIONS 4.6) | این فایل هنوز از بررسی امنیتی عبور نکرده یا رد شده است و قابل دانلود نیست. |
| `JOB_PROTECTED` | 409 | `JobProtected` | Cancel of a protected or non-cancellable job type (migrations, backup, restore; DEC-024 list in PHASE_11) | این کار پس‌زمینه محافظت‌شده است و لغو آن مجاز نیست. |
| `RATE_LIMITED` | 429 | `RateLimited` | Too many requests (with `Retry-After`, step 00.4) | تعداد درخواست‌ها زیاد است؛ کمی بعد تلاش کنید. |
| `PAYLOAD_TOO_LARGE` | 413 | `PayloadTooLarge` | Body above the size limit | حجم داده ارسالی بیش از حد مجاز است. |
| `DEPENDENCY_UNAVAILABLE` | 503 | `DependencyUnavailable` | A required dependency (DB, cache, broker) is down | یکی از سرویس‌های لازم در دسترس نیست؛ کمی بعد تلاش کنید. |
| `INTERNAL_ERROR` | 500 | `InternalError` | Anything unexpected (including `EngineContractError`, which is a programming error, not a client error) | خطای داخلی رخ داد؛ موضوع ثبت شد. |

The eight PHASE_01 codes (`INVALID_CREDENTIALS` .. `JOB_PROTECTED`) are new in 01.3 (OpenAPI draft
`0.5.2-draft`; additive). Seven of them were `x-aleekhan-conventions.planned_error_codes` in 0.5.1;
`PASSWORD_CHANGE_REQUIRED` is new (the session contract of DEC-051 needs a distinct answer so the UI can route
to the password change). `NETWORK_POLICY_DENIED` and `PASSWORD_CHANGE_REQUIRED` depend on the caller's network /
credential state and are therefore *transient* for idempotency (never stored for replay, like
`AUTHENTICATION_REQUIRED` / `MFA_REQUIRED`).

`IDEMPOTENCY_IN_PROGRESS` is new in 00.3 (OpenAPI draft bumped to `0.2.0-draft`). `SOURCE_READ_ONLY` and
`SOURCE_DISABLED` are new in 00.6 (OpenAPI draft `0.4.0-draft`; additive, no existing code changed). The brief's working names
`CONFLICT_VERSION` and `PERMISSION_DENIED` correspond to the already-published OpenAPI codes
`VERSION_CONFLICT` and `ACCESS_DENIED`; the published names were kept to avoid breaking the 00.1 contract.

## Exception hierarchy

```
AleekhanError (code, http_status, message_fa, detail, errors, decision_id, to_problem(request_id))
├── ClientError (4xx)
│   ├── ValidationFailed, AuthenticationRequired, MfaRequired, AccessDenied, NotFound, MethodNotAllowed,
│   │   PreconditionRequired, VersionConflict, IdempotencyKeyRequired, IdempotencyKeyReused,
│   │   RateLimited, PayloadTooLarge,
│   │   InvalidCredentials, NetworkPolicyDenied, PasswordChangeRequired, SelfApprovalForbidden,
│   │   PasswordPolicyViolation, FileTypeNotAllowed (01.3)
│   └── ConflictError (409)
│       └── IdempotencyInProgress, RuleNotApproved (decision_id required), StateTransitionNotAllowed,
│           SourceReadOnly, SourceDisabled (00.6), FileNotReleased, JobProtected (01.3)
└── ServerError (5xx)
    └── DependencyUnavailable, InternalError
EngineContractError (RuntimeError) – engine misuse by code; mapped to INTERNAL_ERROR by the API layer.
```

Mapping exceptions to HTTP responses (DRF exception handler, `X-Request-ID`, `Retry-After`) is step 00.4.

## Row-level import codes (00.6, not API error codes)

Staging rows carry machine codes in `error_codes[]` (pattern `^[A-Z][A-Z0-9_]{2,63}$`): `EMPTY_ROW`,
`DUPLICATE_PAYLOAD` (structural, `integration/imports.py`) plus codes returned by per-source validators (none
approved in PHASE_00). Rows refused before staging are reported as `VALIDATION_FAILED` with `errors[].code`:
`SENSITIVE_FIELD`, `DUPLICATE_POSITION`, `OUT_OF_RANGE`, `TOO_LARGE`, `NOT_JSON`, `NOT_AN_OBJECT`, `INVALID`;
file-level `EMPTY_FILE`; `TIMEZONE_REQUIRED` for a naive `source_as_of`. See docs/integration/README.md.

## RULE_NOT_APPROVED

`platform_core.engine.rules.require_approved_rule(decision_id, rule=...)` (and the `@rule_gated(...)`
decorator, and `StateMachine.rule_gates`) raise `RULE_NOT_APPROVED` with `decision_id` until the decision is in
`APPROVED_RULE_DECISIONS`. That registry is an in-code constant (changeable only by a reviewed commit, no
environment toggle) and is **empty in PHASE_00** — guarded by `test_no_business_rule_approved_in_phase_00`.
It stays empty in PHASE_01 / 01.3: the PHASE_01 decisions (DEC-032, DEC-048..054) are platform/security policy
whose values are OWNER_POLICY parameters, not business rules; BUSINESS_RULE parameters stay blocked by their
own decision id.

## Database-guard refusals (01.3)

`platform_core.engine.dbrules.db_rules()` maps an `IntegrityError` raised by a named DB guard (`ck_*`, `ex_*`,
`immutable_column`, `append_only`, `terminal_immutable`) to 409 `STATE_TRANSITION_NOT_ALLOWED` and a duplicate
(`uq_*`) to 400 `VALIDATION_FAILED`, with the rule name (upper case) as `errors[].code`. The DB message text is
never copied into the response.

## PHASE_02 refusal reasons (02.3 domain engine)

No new top-level code (the OpenAPI `ErrorCode` enum is unchanged). Every PHASE_02 refusal is one of the stable
codes above, and the precise reason is the machine code in `errors[].code` (PHASE_01 style). Source of truth:
`backend/platform_core/product_identity/refusals.py` (`Reason`, `REASON_CODE`); golden:
`backend/platform_core/tests/golden/phase02_refusals.golden.json`. Adding a reason is additive; renaming or removing
one breaks clients that branch on it.

| Top-level code | `errors[].code` reasons |
|---|---|
| `VALIDATION_FAILED` (400) | `REQUIRED`, `INVALID`, `SEGMENT_FORMAT` (a code segment is not 2/4 ASCII digits as text), `CODE_FORMAT` (not `02` + 12 digits), `STYLE_0000_LEGACY_ONLY` (DEC-005 amendment 2026-11-13: style 0000 is history only, never built or issued), `BELT_SEGMENTS_REQUIRED`, `BELT_SEGMENTS_NOT_ALLOWED`, `PRODUCT_NO_EXHAUSTED` (max + 1 > 9999), `STYLE_NO_EXHAUSTED`, `DUE_BEFORE_ORDER_DATE`, `QUANTITY_NOT_POSITIVE`, `QUANTITY_UNCHANGED`, `DUE_DATE_UNCHANGED`, `DUPLICATE_ITEM`, `ITEMS_NOT_ALLOWED`, `DUPLICATE_PO_NUMBER` (DEC-058 warning not acknowledged), `DUPLICATE_CUSTOMER_NAME` (warning not acknowledged), `UNKNOWN_WARNING`, `BRAND_OF_OTHER_CUSTOMER` (DEC-058), `REPRESENTATIVE_NAME_INVALID` (DEC-058: a name only) |
| `STATE_TRANSITION_NOT_ALLOWED` (409) | `STATE_NOT_ALLOWED`, `MASTER_NOT_ACTIVE` (also `field=product_id` when a style is activated or a code issued under a product that is not ACTIVE — DEC-005 amendment 2026-11-18, REV-0293), `ORDER_HAS_NO_LINES`, `LAST_LINE_CANCEL` (use CANCEL_ORDER), `PRODUCT_NO_TAKEN`, `CODE_ALREADY_ISSUED`, `CODE_IN_REGISTRY`, `CODE_NOT_RESERVED`, `CODE_OF_OTHER_STYLE`, `GOLDEN_CASES_INSUFFICIENT` (< 20 per family), `GOLDEN_CASE_MISMATCH`, `GOLDEN_CASE_OUT_OF_SCOPE`, `RELEASED_KIND_NOT_ALLOWED` (DEC-059), `CANCEL_AFTER_RELEASE` (DEC-059 C-A), `ORDER_ON_HOLD`, `ORDER_NOT_ON_HOLD`, `ORDER_ALREADY_ON_HOLD`, `STALE_BASE_VERSION`, `PLANNING_APPROVAL_REQUIRED`, `PLANNING_APPROVAL_NOT_APPLICABLE`, `PLANNING_ALREADY_APPROVED`, `LINE_NOT_IN_ORDER`, `EXTERNAL_REF_EXISTS` (02.4), `RULE_REVISION_NOT_ACTIVE` (02.4), `OPEN_CHANGE_REQUEST_EXISTS` (DEC-059 amendment 2026-11-17: one SUBMITTED/APPROVED change request per order), `CHANGE_REQUEST_EXPIRED` (open change request past its 30-day `expires_at`, waiting for the sweep); plus the DB-guard rule names of `db_rules()` |
| `SELF_APPROVAL_FORBIDDEN` (403) | `CONFIRMER_IS_CREATOR` (DEC-057), `DECIDER_IS_REQUESTER`, `DECIDER_IS_PLANNING_APPROVER`, `PLANNING_APPROVER_IS_REQUESTER`, `PLANNING_APPROVER_IS_DECIDER` (DEC-059 amendment 2026-11-12), `APPROVER_IS_MAKER` (DEC-005 Q-A) |
| `RULE_NOT_APPROVED` (409, `decision_id` = `DEC-005`) | `NO_ACTIVE_CODE_RULE`, `TYPE_NOT_IN_RULE_SCOPE`, `RULE_SPEC_NOT_IMPLEMENTED` |
| `IDEMPOTENCY_KEY_REUSED` (422) | `IDEMPOTENCY_PAYLOAD_MISMATCH` (REV-0220: an allocation / issue key reused for another line or style) |

Order of checks in every use case: permission (403; PHASE_02 grants are SCOPE over all customers) -> fresh MFA
(401) -> record lookup under a row lock (404) -> version (412) -> maker-checker (403) -> state machine (409) ->
business rules. The engine registry
`APPROVED_RULE_DECISIONS` stays empty: the DEC-005 gate of code issuing is the ACTIVE, employer-approved
`CodeRuleRevision` row (maker-checker + MFA), not an in-code switch.

02.4 (2026-11-14): `STYLE_NO_COLLISION` is **removed** - the DEC-005 amendment of 2026-11-14 (REV-0232) gives a
colliding style the first free number after count + 1 instead of refusing it. It was never served by an API.
The contract lists every reason with its top-level code in `x-aleekhan-conventions.phase02_refusal_reasons`
(test `test_api_phase02_contract.py::test_contract_conventions_name_the_phase02_rules`).

02.4 rework 1: `GOLDEN_FIELD_NOT_ALLOWED` (400 `VALIDATION_FAILED`) - a golden case input the server gate does not
accept (harness-only `legacy_disputed` / `belt_width_source`, or any unknown key), REV-0240.

Employer decision 2026-11-14: `SERIAL_ALLOCATED_AT_CONFIRM` is **removed** together with `allocateSerial`
(never part of an accepted contract).

## PHASE_03 refusal reasons (03.3 domain engine)

No new top-level code. Source of truth: `backend/platform_core/engineering/refusals.py` (`Reason`, `REASON_CODE`,
`REASON_DECISION`); golden: `backend/platform_core/tests/golden/phase03_refusals.golden.json` (reason -> top-level
code + DEC-### of a `RULE_NOT_APPROVED` reason). The toolroom and supply use cases use the same catalogue.

| Top-level code | `errors[].code` reasons |
|---|---|
| `VALIDATION_FAILED` (400) | `REQUIRED`, `INVALID`, `QUANTITY_NOT_POSITIVE`, `QUARANTINED_EXCEEDS_RECEIVED`, `PHYSICAL_TAGS_MISMATCH`, `DIMENSION_FORMAT` (a positive decimal as text, max 3 decimals; never a float), `CLICHE_CODE_FORMAT` (C-87: alphanumeric + dash, max 32), `DIE_CODE_FORMAT` (14 ASCII digits as text), `SEGMENT_FORMAT`, `RULE_VERSION_UNKNOWN` (extraction rule), `PURPOSE_NOT_APPROVABLE` (DEC-029: PATTERN / DIE / JIG / SKIVING only), `DXF_PURPOSE_MISMATCH`, `DOCUMENT_NOT_DXF`, `SERIAL_REQUIRED`, `MOVEMENT_KIND_INVALID`, `CONDITION_INVALID`, `LOCATION_REQUIRED`, `LOCATION_NOT_ALLOWED`, `DUPLICATE_ITEM`, `ITEM_KIND_INVALID` |
| `STATE_TRANSITION_NOT_ALLOWED` (409) | `STATE_NOT_ALLOWED`, `DOCUMENT_NOT_CLEAN` (SEC-03), `STYLE_REVISION_REQUIRED`, `ARTIFACT_NOT_CURRENT`, `DIE_NOT_LINKED`, `DIE_NOT_USABLE`, `DIE_PRODUCT_REQUIRED`, `DIE_MATERIAL_REQUIRED`, `TRACKER_ENTRY_ALREADY_LINKED`, `LINK_EXISTS`, `DIE_CODE_ALREADY_ISSUED`, `DIE_CODE_OF_OTHER_DIE` (the reuse key - die name keyed as Excel COUNTIFS, exact text, case-insensitive, REV-0333 - already has its one code), `DIE_CODE_IN_REGISTRY` (the proposed code exists, or the (product number, material, name) key is already in the register - cancelled or under another product type: an engineer decides, never a duplicate), `DIE_CODE_SEQUENCE_EXHAUSTED` (> 99), `DIE_CODE_NOT_CANCELLED` / `DIE_CODE_ALREADY_REISSUED` / `REISSUE_CODE_CHANGED` (explicit re-issue of a cancelled reservation, DEC-008 amendment 2026-12-08 / REV-0335: only a CANCELLED engine-issued code, once, and only while the live formula still gives that code for the die's key), `GOLDEN_RUN_INCOMPLETE`, `RULE_HAS_NO_TYPE_SEGMENT`, `GOLDEN_SOURCE_MISMATCH` / `GOLDEN_BATCH_NOT_APPLIED` (03.6, REV-0334: the golden run comes only from an APPLIED `legacy_die_tracker_xlsx` batch whose hash is the rule's `source_workbook_sha256`), `RUN_NOT_FAILED` / `RUN_ALREADY_RETRIED` / `EXTRACTION_ATTEMPTS_EXHAUSTED` / `RETRY_PARSER_CHANGED` (03.6, DEC-073 (a) PROVISIONAL: only a FAILED extraction run is re-queued, once, as attempt n + 1 of at most 3, and only while the parser version is unchanged), `CLICHE_CODE_CONFLICT`, `CLICHE_DISPUTED` (DEC-009), `CLICHE_CUSTOMER_NOT_APPROVED` (C-88), `CLICHE_CONFLICT_CODES_REQUIRED`, `TOOL_REVISION_NOT_APPROVED`, `TOOL_NOT_ACTIVE`, `OPEN_FABRICATION_REQUEST_EXISTS`, `RECEIPT_EXCEEDS_REQUEST` (no double count), `TOOL_OF_OTHER_REQUEST`, `LOCATION_INACTIVE`, `FIT_NOT_POSSIBLE`, `OPEN_CHANGE_EXISTS`, `CHANGE_TARGET_NOT_APPROVED`, `CHANGE_REQUIRED` (the current revision is in a RELEASED package), `PACKAGE_HAS_PROBLEMS` (one `errors[]` entry per problem code), `STALE_PARENT`; plus the 0031 DB-guard rule names of `db_rules()` |
| `SELF_APPROVAL_FORBIDDEN` (403) | `APPROVER_IS_MAKER`, `DECIDER_IS_REQUESTER`, `ACTIVATOR_IS_MAKER` (DEC-008 rule activation), `CONFIRMER_IS_ISSUER` (SoD of `engineering.die_code.issue`), `RESOLVER_IS_RAISER`, `ARTWORK_DECIDER_IS_ENGINEERING_APPROVER` (C-88). DXF approval has none (DEC-029: the registrant may approve). |
| `RULE_NOT_APPROVED` (409) | `NO_ACTIVE_DIE_CODE_RULE`, `TYPE_SEGMENT_NOT_MAPPED`, `RULE_SPEC_NOT_IMPLEMENTED` (DEC-008); `PACKAGE_RELEASE_BLOCKED` (DEC-063 REJECTED, `message_fa` «در دست ساخت — فاز ۴»); `CLICHE_RESOLUTION_NOT_DECIDED` (DEC-009: only KEEP_AS_SEPARATE is decided); `SKIVING_F_CONVERSION_NOT_DECIDED` (DEC-065 OPEN); `WATCHED_FOLDER_NOT_DECIDED` (DEC-066 OPEN); `AT_RISK_NOT_DECIDED` (DEC-067 OPEN) |
| `IDEMPOTENCY_KEY_REUSED` (422) | `IDEMPOTENCY_PAYLOAD_MISMATCH` (die-code issue, fabrication request, receipt, movement, inspection) |

DB guard names of 03.6 (migration `0038_dec073_dxf_run_retry`, raised by the database, mapped like the 0031 names):
`ck_engineering_dxf_run_attempt_range` (attempt 1..3), `ck_engineering_dxf_run_attempt_chain` (attempt > 1 has a
predecessor), `ck_engineering_dxf_run_retry_of_failed` (a re-queued run continues a FAILED run of the same input with
attempt + 1), `ck_engineering_dxf_run_attempt_frozen` (attempt / predecessor never change).

DXF extraction failures are not API errors: a FAILED run stores a stable `error_code` (`DXF_NOT_READABLE`,
`DXF_TOO_LARGE`, `DXF_TOO_MANY_ENTITIES`, `DXF_TIME_LIMIT`, `DXF_RULE_UNKNOWN`, `SOURCE_HASH_MISMATCH`,
`PARSER_VERSION_CHANGED`, `SOURCE_UNIT_MISMATCH`, `SOURCE_BYTES_UNAVAILABLE`, `DXF_PARSE_FAILED`) and publishes no
candidate (T12). Order of checks: permission (403) -> fresh MFA (401) -> row lock (404) -> version (412) ->
maker-checker (403) -> state machine (409) -> business rules.

03.4 (HTTP, contract 0.10.0-draft): every reason above reaches the client unchanged as `errors[0].code` under its
top-level code (`x-aleekhan-conventions.phase03_refusal_reasons` == `REASON_CODE`, pinned by
`test_api_phase03_contract`). No new top-level code. Two non-error markers: `NEAR_DUPLICATE_DIE_NAME` is a
WARNING in the 201 body of `reserveDieCode` (REV-0339; never a refusal, never changes the sequence) and
`DIE_CODE_FORMAT` appears in the `reasons` of the side-effect free `validateDieCode` result. REV-0340: the die-name
sequence key uses `str.casefold` - the documented deviation from Excel (German `ß` folds to `ss`, final sigma folds)
is pinned in `test_phase03_name_key.py`; Persian / Arabic letters, digits and ASCII compare as with `lower()`.

## PHASE_04 refusal reasons (04.3 domain engine)

No new top-level code. Source of truth: `backend/platform_core/engineering/phase04_refusals.py` (`R4`,
`REASON_CODE`, `REASON_DECISION`); golden: `backend/platform_core/tests/golden/phase04_refusals.golden.json`
(49 reasons). Material master, BOM, OPC, time study / standards, release guard and production sheet use the same
catalogue. Rule gates (`RULE_NOT_APPROVED`) cite the decision. The decisions are
APPROVED (employer 2026-12-17); the approved options themselves keep these actions closed: DEC-010 (a) (routes are
approved style by style, no generic template approval), DEC-011 (a) (time policy / standard approval and
publication stay closed until the employer and Production sign the method sheet), DEC-031 (a) (no waste-rule
library approved, no BOM import mapping confirmed), DEC-077 (a) (BOM / DXF reconciliation stays outside release
until golden samples exist).

| Top-level code | `errors[].code` reasons |
|---|---|
| `VALIDATION_FAILED` (400) | `REQUIRED`, `INVALID`, `QUANTITY_FORMAT`, `BOM_TREE_INVALID`, `UOM_GROUP_MISMATCH`, `OPC_EDGE_OUTSIDE_REVISION`, `OBSERVATION_INVALID_INTERVAL`, `OBSERVATION_QUANTITY_INCONSISTENT`, `OBSERVATION_IDENTITY_FORBIDDEN`, `WAIT_HAS_PERSONS`, `RATING_NOT_ALLOWED`, `MATERIAL_CHANGE_NEEDS_NO_RESTUDY` |
| `STATE_TRANSITION_NOT_ALLOWED` (409) | `STATE_NOT_ALLOWED`, `BOM_MATERIAL_CODE_NAME_CONFLICT`, `BOM_LINE_UNRESOLVED`, `BOM_QUANTITY_UNKNOWN`, `WASTE_SOURCE_UNKNOWN`, `WASTE_VALUE_NOT_APPROVED`, `BOM_EMPTY`, `PART_DIE_NOT_USABLE`, `UOM_CONVERSION_NOT_APPROVED`, `REVISION_IMMUTABLE`, `OPEN_REVISION_EXISTS`, `MATERIAL_NOT_LIVE`, `ALIAS_TAKEN`, `OPC_DEPENDENCY_CYCLE`, `OPC_EMPTY`, `SHOE_ROUTE_NOT_CONFIRMED`, `STUDY_NOT_COLLECTING`, `STUDY_NOT_CLOSED`, `STUDY_CLOSED`, `STUDY_HAS_NO_SAMPLE`, `OBSERVATION_IMMUTABLE`, `NO_APPROVED_STANDARD`, `STANDARD_SAMPLE_STALE`, `SAMPLE_RULE_NOT_MET`, `ESTIMATE_CANNOT_REPLACE_MEASURED`, `TIME_POLICY_NOT_APPROVED`, `OPC_NOT_APPROVED`, `RELEASE_HAS_PROBLEMS`, `PACKAGE_NOT_RELEASED`, `OUTPUT_UNIT_MISMATCH` |
| `SELF_APPROVAL_FORBIDDEN` (403) | `APPROVER_IS_MAKER`, `PUBLISHER_IS_APPROVER`, `DECIDER_IS_PROPOSER`, `DECIDER_IS_OBSERVER` |
| `ACCESS_DENIED` (403) | `OBSERVER_NOT_OF_STUDY` |
| `RULE_NOT_APPROVED` (409) | `TEMPLATE_APPROVAL_CLOSED` (DEC-010), `TIME_METHOD_NOT_APPROVED` (DEC-011), `WASTE_RULE_NOT_APPROVED` (DEC-031), `BOM_IMPORT_MAPPING_NOT_APPROVED` (DEC-031), `RECONCILIATION_RULE_NOT_DECIDED` (DEC-077) |
| `IDEMPOTENCY_KEY_REUSED` (422) | `IDEMPOTENCY_PAYLOAD_MISMATCH` |

`RELEASE_HAS_PROBLEMS` carries one more `errors[]` entry per problem (`NO_APPROVED_BOM`, `NO_APPROVED_OPC`,
`TIME_VALUE_NOT_PUBLISHED`, the BOM / OPC problem reasons above, the PHASE_03 package problem codes).
`STUDY_CLOSED` (REV-0422): an exclusion request or decision on an observation of a CLOSED study (the sample set
is frozen at close). `STANDARD_SAMPLE_STALE` (REV-0422): approving a standard whose stored `sample_set_hash` no
longer equals the study's current included sample set (draft a new revision).
DEC-011 signed method sheet (migrations `0062_dec011_matrix_v63` / `0063_dec011_time_method`): `RATING_NOT_ALLOWED`
(a time policy names an operator rating other than `UNRATED`), `SAMPLE_RULE_NOT_MET` (a MEASURED standard needs at
least 3 included measurements from 3 different study-local operator numbers per measured duration; a wait needs only
the 3 measurements - otherwise draft it as an ESTIMATE «تخمین»), `ESTIMATE_CANNOT_REPLACE_MEASURED` (an estimate
never supersedes a published measured standard), `MATERIAL_CHANGE_NEEDS_NO_RESTUDY` (a material change alone is no
re-study cause); `TIME_METHOD_NOT_APPROVED` (DEC-011) now means "the policy / method differs from the signed sheet"
(the gate "until the sheet is signed" is lifted: DEC-011 is in the reviewed rule registry). DB CHECKs:
`ck_engineering_time_observation_operator_no`, `ck_engineering_time_standard_basis`,
`ck_engineering_time_standard_allowance`, `ck_engineering_time_standard_restudy_cause`.
DEC-011 signed sheet item 6, style time groups (migration `0064_dec011_style_time_groups`, matrix v6.4,
`engineering/time_groups.py`): **no new reason code**. The group operations answer with existing reasons: 400
`VALIDATION_FAILED` `REQUIRED` (fewer than two distinct member styles, missing name / code, missing `change_reason` on
revision 2+, missing reason on reject) and `INVALID` (code outside `^[A-Z][A-Z0-9_-]{1,31}$`, more than 200 styles, an
unknown style); 409 `STATE_TRANSITION_NOT_ALLOWED` `OPEN_REVISION_EXISTS` (one DRAFT / SUBMITTED revision per code) and
`STATE_NOT_ALLOWED` (lifecycle DRAFT -> SUBMITTED -> APPROVED | REJECTED, APPROVED -> SUPERSEDED; no retire); 403
`SELF_APPROVAL_FORBIDDEN` `APPROVER_IS_MAKER` (the maker or the submitter decides); 409 `RULE_NOT_APPROVED`
`TIME_METHOD_NOT_APPROVED` (DEC-011) on approval if DEC-011 is removed from the reviewed rule registry; 412 / 428 as
for every If-Match write. Reuse never adds a refusal: when no single qualifying source exists the resolution stays 409
`NO_APPROVED_STANDARD`. `OUTPUT_UNIT` is only a label of `time_groups.restudy_differences` (a different output unit
blocks reuse; it is not a re-study cause and not an API code). DB names: `uq_engineering_style_time_group_no`,
`uq_engineering_style_time_group_one_approved`, `uq_engineering_style_time_group_member`,
`ck_engineering_style_time_group_code`, `..._name`, `..._no_pos`, `..._not_own_parent`, `..._change_reason`,
`..._submitted_pair`, `..._decided_by_other`, `..._rejected_reason`, `..._status`, `..._row_version_pos`; triggers
`trg_engineering_style_time_group_no_delete`, `..._a_terminal`, `..._b_immutable`, `..._c_lifecycle`, `..._d_frozen`,
`trg_engineering_style_time_group_member_append_only`, `..._e_draft_only`. Migration-only (operator, not an API code):
`STYLE_TIME_GROUP_ROLLBACK_REFUSED` (the reverse of 0064 while any group row exists).
`NO_APPROVED_STANDARD` (TIME-01 / TC18) is the answer of `resolve_time_standard` when no PUBLISHED standard of the
exact scope exists: never 0, never a family average. DB guard names added in 04.3 (migration
`0043_phase04_engine_guards`): `ck_engineering_package_release_named` (a RELEASED package names its releaser) and
`ck_engineering_package_release_bom_opc` (RELEASED needs an APPROVED BOM and OPC revision of the style revision,
DEC-075 (a) APPROVED); 0042 refuses its own reverse with `PHASE04_MATRIX_ROLLBACK_REFUSED` while a user holds a
v4.0 role. 04.3 rework (REV-0431, migration `0044_package_release_pins`): `ck_engineering_package_released_pinned`
(a release pins the BOM and OPC revision it covered), `ck_engineering_package_release_pin_pair`,
`ck_engineering_package_release_pin_released`, `ck_engineering_package_release_pin_immutable` (the pins never change
after the release; a newer approved revision needs a new release) and `ck_engineering_production_sheet_released`
(now: the sheet's BOM / OPC = the pins of its RELEASED package). `PACKAGE_NOT_RELEASED` is also the engine answer for a
RELEASED package without pins (never a fallback to the currently APPROVED revisions).

## PHASE_05 refusal reasons (05.3 domain engine)

No new top-level code. Source of truth: `backend/platform_core/planning/refusals.py` (`R5`, `REASON_CODE`,
`REASON_DECISION`); golden: `backend/platform_core/tests/golden/phase05_refusals.golden.json` (42 reasons; 05.3 rework 1 added `FORECAST_LINE_OVERLAP`, `APPLY_SCOPE_INCOMPLETE`; 05.4 added
`MACHINE_IN_COMMITTED_SCHEDULE`, `PERIOD_OVERLAP`).
Programs / forecast consumption, calendars, the capacity read model, scenarios, solver runs, apply, transfers,
planning estimates and FastTrack use the same catalogue. The PHASE_05 decisions are PROVISIONAL (DEC-068 default,
2026-12-19): DEC-084..093 (a), DEC-013 / DEC-014 / DEC-034 (a), DEC-012 (b). FastTrack approval stays closed
(`FASTTRACK_RULE_NOT_APPROVED`, DEC-014: no approved cap / ageing / freeze values).

| Top-level code | `errors[].code` reasons |
|---|---|
| `VALIDATION_FAILED` (400) | `REQUIRED`, `INVALID`, `QUANTITY_FORMAT`, `INTERVAL_INVALID`, `HORIZON_TOO_LONG`, `OUTSIDE_HORIZON`, `TIME_LIMIT_OUT_OF_RANGE`, `PERIOD_OUTSIDE_PROGRAM`, `UNIT_MISMATCH`, `FORECAST_LINE_OVERLAP` |
| `STATE_TRANSITION_NOT_ALLOWED` (409) | `STATE_NOT_ALLOWED`, `OPEN_VERSION_EXISTS`, `PROGRAM_VERSION_EMPTY`, `CONSUMPTION_PREVIEW_STALE`, `CALENDAR_REVISION_EMPTY`, `CALENDAR_NOT_APPROVED`, `SCENARIO_NOT_DRAFT`, `SCENARIO_NOT_COMMITTABLE`, `RUN_ALREADY_ACTIVE`, `RUN_NOT_FINISHED`, `RUN_HAS_NO_PLAN`, `RUN_NOT_APPROVED`, `WARNINGS_NOT_ACKNOWLEDGED`, `INPUT_SNAPSHOT_STALE`, `FROZEN_OPERATION_MOVED`, `NO_COMMITTED_SCHEDULE`, `APPLY_SCOPE_INCOMPLETE`, `TRANSFER_EFFECT_NOT_COMPUTED`, `TRANSFER_MEMBER_NOT_ON_DONOR_LINE`, `TRANSFER_MACHINE_NOT_ON_DONOR_LINE`, `TRANSFER_EMPTY`, `ESTIMATE_SCENARIO_NOT_UNVERIFIED`, `FASTTRACK_ALREADY_OPEN`, `FASTTRACK_SERIAL_NOT_IN_DEMAND`, `FASTTRACK_IMPACT_RUN_INVALID`, `MACHINE_IN_COMMITTED_SCHEDULE`, `PERIOD_OVERLAP` |
| `SELF_APPROVAL_FORBIDDEN` (403) | `APPROVER_IS_MAKER`, `DECIDER_IS_PROPOSER`, `APPROVER_IS_SCENARIO_CREATOR` |
| `RULE_NOT_APPROVED` (409) | `FASTTRACK_RULE_NOT_APPROVED` (DEC-014) |
| `IDEMPOTENCY_KEY_REUSED` (422) | `IDEMPOTENCY_PAYLOAD_MISMATCH` |

`INPUT_SNAPSHOT_STALE` (INV-05-15): the snapshot rebuilt at apply with the run's `as_of` no longer hashes to the
stored input hash (also covers "another version was applied meanwhile"). `FROZEN_OPERATION_MOVED`: an operation of
the COMMITTED version inside the freeze window is not carried over unchanged (start, end, line, resources).
`CONSUMPTION_PREVIEW_STALE` (DEC-089 (a)): `applyConsumption` recomputes the preview and refuses another hash.
`FORECAST_LINE_OVERLAP` (REV-0531, DEC-089 (a)): a forecast line overlaps another line of the same program
version - same product and unit, overlapping periods (inclusive dates) and overlapping style and customer scopes
(an empty style / customer overlaps every one). Refused on add / change of a line (`field=period_start`), on
submit and on consumption preview (`field=lines`, e.g. lines copied from a version written before the check), so
an order line matches at most one forecast line and its excess over it is counted once, as firm.
`APPLY_SCOPE_INCOMPLETE` (REV-0532): a COMMIT_CANDIDATE / REPAIR run of a scenario with a demand scope is applied
while an order line outside that scope (and not carried as frozen) holds a current commitment and is still
released demand - the apply would silently supersede that commitment. Plan those order lines in the scenario
(or use an unscoped scenario).
`WARNINGS_NOT_ACKNOWLEDGED`: a run with WARNING / SOFT diagnostics is approved only with `acknowledge_warnings`.
`MACHINE_IN_COMMITTED_SCHEDULE` (05.4, DEC-087 (a)): a machine used in the future by the COMMITTED schedule version
is not retired and its approved slots are not cut below the highest slot that version uses (DB trigger as second
line). `PERIOD_OVERLAP` (05.4, DEC-086 (a)): an absence overlapping a recorded absence of the same member, an
approved skill validity overlapping another approved validity of the same member and resource class, or an active
shift assignment overlapping another active assignment of the member (DB EXCLUDE constraints as second line).

Run outcome codes (`planning_scenario_run.error_code`, not API error codes; the run ends FAILED, nothing of the
result is kept): `RUN_STALE` (RUNNING / CANCEL_REQUESTED past the worker lease, INV-05-16),
`RESOURCE_LOCK_TIMEOUT` (the one short result transaction waited longer than `WorkerPolicy.lock_timeout_ms` for a
resource row, REV-0525), `RESOURCE_DOUBLE_BOOKED` (the independent checker found a defect in the solver plan -
never written, Gate a), `MODEL_INVALID`, `MODEL_TOO_LARGE` (lexicographic weights would overflow the 64-bit
objective), `SOLVER_ERROR`. Stop reasons (TC14): `COMPLETED` (OPTIMAL / INFEASIBLE), `TIME_LIMIT` (FEASIBLE /
UNKNOWN - never reported OPTIMAL), `CANCELLED`, `ERROR`.

Run diagnostics (`planning_constraint_violation.code`, severity HARD / SOFT / WARNING, owner module per code):
`NO_APPROVED_STANDARD`, `OPC_NOT_RELEASED`, `NO_ELIGIBLE_LINE`, `NO_CALENDAR`, `CALENDAR_NOT_APPROVED`,
`CALENDAR_UNAPPROVED_USED`, `CALENDAR_SHORT_DAY_UNSPECIFIED`, `OPERATION_WITHOUT_RESOURCE`, `SKILL_NOT_AVAILABLE`,
`MACHINE_NOT_AVAILABLE`, `TOOL_CAPACITY_NOT_MODELLED`, `CAPACITY_INSUFFICIENT`, `LATE_AGAINST_DUE_DATE`,
`RULE_SET_TECHNICAL_DEFAULT`, `PLANNING_ESTIMATE_USED`, `FASTTRACK_RULE_NOT_APPROVED`, `FASTTRACK_SIMULATED`,
`TIME_STANDARD_IS_ESTIMATE` / `TIME_STANDARD_RESTUDY_REQUIRED` (DEC-011 items 7 / 8: the published standard is an
estimate «تخمین» or is flagged for re-study - used and labelled, the serial is never FIRM; `planning/apply.py`
checks the standards again at apply).
Firm-commit blockers of a run (DEC-085 (a); `firm_commit_blockers`): `SCENARIO_NOT_COMMITTABLE`,
`RULE_SET_NOT_APPROVED`, `CALENDAR_NOT_APPROVED`, `PLANNING_ESTIMATE_USED`, `RUN_HAS_NO_PLAN`.

## PHASE_06 refusal reasons (06.3 domain engine)

No new top-level code. Source of truth: `backend/platform_core/warehouse/refusals.py` (`R6`, `REASON_CODE`,
`GATE_REASON`, `CONTRACT_REASONS` = the 30 reasons of `x-aleekhan-conventions.planned_phase06.refusal_reasons`);
golden: `backend/platform_core/tests/golden/phase06_refusals.golden.json` (62 reasons + 9 gates).
Warehouse ledger (receipt / move / return / reversal / count / opening), QA holds and grades, separations and
reservations, GAP cases, Rahkaran import profiles / workbook import / snapshots, reconciliation and the
requirement run use this catalogue (services under `warehouse/`, `integration/phase06_import.py`,
`integration/reconciliation.py`, `supply/requirements.py`).

**Single rule switch** (`warehouse/gates.py`): every operation of `OPERATION_GATES` (= the contract's
`x-aleekhan-blocked-by`, plus `reverseEntry` DEC-015 and `startRequirementRun` DEC-106, plus - 06.3 R1,
REV-0631 - every operation the DEC-094 packet lists as "blocked while open" gated by its own decision:
`postOpeningBalance` DEC-095, `setLotGrade` and `reserveSeparation` DEC-096, `reserveSeparation` DEC-097,
`closeGapCase` / `cancelGapCase` DEC-098, `allocateGapReceipt` DEC-098 + DEC-096 (06.8 GAP allocation),
`listRawCells` DEC-101) answers 409 `RULE_NOT_APPROVED` with the
decision id and the reason below, and writes nothing, until the decision is in the reviewed registry
`engine/rules._APPROVED_RULE_DECISIONS` (one reviewed line per decision; no env / DB toggle, REV-0010). In 06.3
the registry is empty: DEC-015, DEC-016, DEC-017, DEC-095, DEC-096, DEC-097, DEC-098, DEC-101 and DEC-106 are
closed; opening one of them never opens another.

| Top-level code | `errors[].code` reasons |
|---|---|
| `VALIDATION_FAILED` (400) | `REQUIRED`, `INVALID`, `QUANTITY_FORMAT`, `UOM_MISMATCH`, `HEADER_NOT_MAPPED`, `SHEET_NOT_FOUND`, `WORKBOOK_UNREADABLE`, `MAPPING_INVALID` |
| `STATE_TRANSITION_NOT_ALLOWED` (409) | `STATE_NOT_ALLOWED`, `INSUFFICIENT_AVAILABLE_STOCK`, `NEGATIVE_STOCK_REFUSED`, `RESERVED_STOCK_NOT_FREE`, `LOT_IN_QUARANTINE`, `LOT_ON_QUALITY_HOLD`, `LOT_REJECTED`, `LOT_GRADE_INELIGIBLE`, `LOT_OWNER_INELIGIBLE`, `LOT_EXPIRED`, `LOT_MATERIAL_MISMATCH`, `RESERVATION_EXCEEDS_REQUIREMENT`, `RESERVATION_SUSPENDED`, `ISSUE_EXCEEDS_RESERVATION`, `UOM_CONVERSION_MISSING`, `PACKAGE_NOT_RELEASED`, `BOM_INCOMPLETE`, `SERIAL_NOT_IN_DEMAND`, `SEPARATION_ALREADY_OPEN`, `GAP_UNCONFIRMED_RECEIPT`, `GAP_ALREADY_CLOSED`, `GAP_ALLOCATION_EXCEEDS`, `RECEIPT_ALLOCATED_TO_GAP`, `ENTRY_ALREADY_REVERSED`, `SNAPSHOT_ALREADY_ACCOUNTED`, `SNAPSHOT_OLDER_THAN_CURRENT`, `SNAPSHOT_AS_OF_MISSING`, `SNAPSHOT_CONTROL_TOTALS_FAILED`, `BATCH_NOT_VALIDATED`, `PROFILE_NOT_APPROVED`, `OPENING_BALANCE_EXISTS`, `COUNT_NOT_SUBMITTED`, `COUNT_EMPTY`, `COUNT_STALE`, `RETURN_EXCEEDS_ISSUE`, `GAP_EXCEEDS_SHORTAGE`, `LOCATION_NOT_EMPTY`, `LOCATION_NOT_ACTIVE`, `FINDINGS_STILL_OPEN` |
| `SELF_APPROVAL_FORBIDDEN` (403) | `APPROVER_IS_MAKER`, `SIGNER_IS_CREATOR`, `COUNT_APPROVER_IS_COUNTER` |
| `ACCESS_DENIED` (403) | `QA_RELEASE_NOT_BY_WAREHOUSE`, `RECEIPT_NOT_BY_SUPPLY` |
| `RULE_NOT_APPROVED` (409) | `STOCK_RULE_NOT_APPROVED` (DEC-015), `SNAPSHOT_RULE_NOT_APPROVED` (DEC-016), `UOM_RULE_NOT_APPROVED` (DEC-017), `OPENING_RULE_NOT_APPROVED` (DEC-095), `GRADE_RULE_NOT_APPROVED` (DEC-096), `RESERVATION_RULE_NOT_APPROVED` (DEC-097), `GAP_RULE_NOT_APPROVED` (DEC-098), `RAW_CELL_RULE_NOT_APPROVED` (DEC-101), `REQUIREMENT_RULE_NOT_APPROVED` (DEC-106) |
| `IDEMPOTENCY_KEY_REUSED` (422) | `IDEMPOTENCY_PAYLOAD_MISMATCH` |

`RECEIPT_NOT_BY_SUPPLY` / `QA_RELEASE_NOT_BY_WAREHOUSE` (Gate d): the permission check of
`warehouse.receipt.post` / `qa.material_hold.release` failed (403 with the separation-of-duty reason).
`APPROVER_IS_MAKER` also covers: a QA release by the person who applied the hold, a lot grade set by the lot's
creator, an opening posted by the count approver, a snapshot accounted by its uploader (DB CHECK as second line),
a profile revision decided by its proposer, a count approved by its creator. `COUNT_STALE`: the system figure of a
submitted count line changed before the approval (count again). `RESERVATION_SUSPENDED`: a quality hold suspended
the reservation - it is neither issued nor released until QA decides (06.2 schema: a suspended reservation stays
active while the lot is not RELEASED). `UOM_CONVERSION_MISSING`: no APPROVED PHASE_04 conversion between the BOM /
receipt unit and the stock unit (DEC-017; the PHASE_04 code of the same rule is `UOM_CONVERSION_NOT_APPROVED`).
`SNAPSHOT_CONTROL_TOTALS_FAILED`: a complete unit group of the export does not balance
(opening + inbound - outbound != closing); `BATCH_NOT_VALIDATED` also refuses accounting a batch with row errors.
`IDEMPOTENCY_PAYLOAD_MISMATCH`: a stock posting key reused with another payload (same payload = replay of the first
result, nothing written). 06.3 R1 (REV-0632): the comparison is the full canonical request of the posting kind,
rebuilt from what the first request stored - receipt: received_at (UTC), supply order, external ref, note and per
line material, lot no, lot kind, quantity (stock unit), place, expiry, owner, customer, nominal / usable quantity,
physical tag, supply order line; move: lot, quantity, from, to, reason; return: lot, serial, quantity, place,
remnant flag + usable quantity, reason; reversal: entry, reason; opening: method, count, reason; issue:
separation, items (reservation, quantity), note. A key of one kind is never replayed as another kind.
`SNAPSHOT_OLDER_THAN_CURRENT` (06.3 R1, REV-0634, DEC-016 (c), migration 0055): only a strictly older export is
refused; an export with the same `as_of` is accepted and flagged `SAME_AS_OF`. `INVALID` on `listRawCells`:
`offset` < 0 or `limit` outside 1..100 (REV-0635).

Row-level import codes of the Rahkaran stock profile (`platform_import_staging_row.error_codes`, not API codes):
`ITEM_CODE_MISSING`, `ITEM_CODE_NUMERIC` (a code cell typed as a number may have lost leading zeros, C-127),
`UOM_LABEL_UNDECLARED`, `QUANTITY_NOT_NUMBER`.
