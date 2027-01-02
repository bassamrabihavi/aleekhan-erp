# Integration framework — PHASE_00 / 00.6

Status: DRAFT (part of the Gate-0 platform skeleton). Platform mechanics only: **no business entity, no business
write, no real data, no write to any external system**. Code: `backend/platform_core/integration/`,
`backend/platform_core/engine/consumers.py`, `backend/platform_core/engine/outbox.py`,
`backend/platform_core/api/integration_views.py`. Contract: `docs/api/openapi-draft.yaml` `0.4.0-draft`
(tag `integration`). Error codes: `docs/engine/ERROR_CODES.md`.

Sources of the requirements: `handoff/02_DOMAIN_CONTRACTS/SOURCE_MAPPING_AND_IMPORT.md` (provenance, staging,
dedup/idempotency, freshness, rollback-with-compensation), `STATE_EVENT_AND_API_CONTRACT.md` (event envelope,
idempotent handlers, DLQ visible), `ARCHITECTURE_OVERVIEW_FA.md` (one transaction = write + audit + outbox; never
write another module's tables), ADR-001 (Rahkaran = Excel import / read-only).

All numbers below marked **TECHNICAL DEFAULT** are engineering defaults, not business rules. They are parameters
in code/seed data and must be confirmed (ops in 00.7; snapshot validity by the owner in **DEC-016**, OPEN).

## 1. Tables (migrations `0004_integration`, `0005_integration_triggers`, `0006_seed_integration_sources`)

| Table | Purpose | Key constraints |
|---|---|---|
| `platform_integration_source` | registry of source systems (metadata only) | `uq_integration_source_code`; `ck_integration_source_read_only` (`direction = 'READ_ONLY'`); decision id `^DEC-[0-9]{3}$`; threshold > 0; `last_success_at` ⇔ `last_success_batch` |
| `platform_import_batch` | one received file per (source, SHA-256) + provenance | `uq_import_batch_source_sha256`; sha256 hex; size > 0; actor consistency; status timestamps; error rows ≤ rows; trigger `trg_import_batch_provenance` (source, sha256, size, name, actor, request, received_at immutable) |
| `platform_import_staging_row` | staged rows (sheet, row number, JSON payload, payload SHA-256, status, row error codes) | `uq_staging_row_position` (batch, sheet, row); payload object; `ERROR` ⇒ codes non-empty; trigger `trg_staging_row_payload` (payload/position immutable) |
| `platform_conflict_item` | conflict queue | `uq_conflict_item_conflict_id`; partial unique `uq_conflict_item_open_key` (source, kind, key WHERE OPEN); resolution columns consistent with status |
| `platform_inbox_event` | consumer dedupe | `uq_inbox_event_consumer_event`; UPDATE rejected |
| `platform_compensation_record` | permanent-failure record per consumer + event | `uq_compensation_record_consumer_event`; append-only trigger |

All versioned tables use the 0002 `platform_touch_row` trigger (`row_version + 1`, `updated_at`). Rollback:
`migrate platform_core 0003` drops all of the above (tested with synthetic data); full `zero` round-trip with
empty schema diff: `backend/scripts/db_roundtrip.sh`.

Seeded sources (metadata, no files, no passwords):

| code | kind | policy decision (apply / supersede / compensate) | staleness threshold |
|---|---|---|---|
| `rahkaran_excel` | EXCEL_FILE | DEC-016 (snapshot validity, re-import policy) | 24 h — **TECHNICAL DEFAULT** |
| `legacy_planning_xlsm` | XLSM_FILE (data only, never executed) | DEC-025 (explicit sheet/VBA map) | 7 days — **TECHNICAL DEFAULT** |
| `legacy_wh_xlsm` | XLSM_FILE (data only, never executed) | DEC-025 | 7 days — **TECHNICAL DEFAULT** |

`threshold_basis = TECHNICAL_DEFAULT` is stored and returned by the API until the owner approves a value
(`OWNER_APPROVED`).

## 2. Import batch (`integration/imports.py`)

```
RECEIVED ──stage_rows──▶ STAGED ──validate_batch──▶ VALIDATED ──apply*──▶ APPLIED ──compensate*──▶ COMPENSATED
   │                        │                          │  └──supersede*──▶ SUPERSEDED
   └──────reject_batch──────┴──────────────────────────┴──▶ REJECTED
* = gated by the source's policy decision → 409 RULE_NOT_APPROVED in PHASE_00
```

- `receive_file(ctx, source_code=, content=bytes|stream, original_name=, source_as_of=)`: streams the content
  through SHA-256, counts bytes, keeps **nothing** of the content (object storage is a later phase). Stores the
  basename only (directories, control and bidi characters removed; ZWNJ kept), actor, request/correlation id,
  `source_as_of` (claimed snapshot time, must be timezone-aware). Limits: empty file → `VALIDATION_FAILED`
  (`EMPTY_FILE`); > 50 MiB → `PAYLOAD_TOO_LARGE` (**TECHNICAL DEFAULT**); disabled source → `SOURCE_DISABLED`.
- **Idempotent**: same source + same SHA-256 → the existing batch (`created=False`), audit
  `platform.integration.batch.receive_duplicate`, no second event, freshness not refreshed. Race safe through
  the unique constraint (race test: 6 concurrent importers → 1 batch, 1 event, 5 duplicate audits). A different
  source or different bytes is a different batch. A corrected file is a new batch; batches are never edited.
- `stage_rows(ctx, batch_id, rows)`: RECEIVED → STAGED. Each row: `row_number ≥ 1`, sheet ≤ 100 chars, unique
  (sheet, row), payload JSON object ≤ 16 KiB canonical (**TECHNICAL DEFAULT**), ≤ 200 000 rows per batch. Rows with
  a sensitive key (password, secret, token, salary, wage, payroll, …; `engine/redaction.py`) are refused and
  **nothing** is stored (DEC-028: no salary/contact data). Errors list field paths and codes, never values.
- `validate_batch(ctx, batch_id, validators=())`: STAGED → VALIDATED. Structural row codes `EMPTY_ROW`,
  `DUPLICATE_PAYLOAD` (second and later identical payloads), plus codes from optional per-source validators
  (none approved in PHASE_00). Row status `PENDING_REVIEW` or `ERROR`. If at least one row is valid the
  source's `last_success_at` / `last_success_batch` / `last_as_of` are updated in the same transaction.
- `reject_batch(ctx, batch_id, reason=)`: identified USER + reason (≤ 500 chars).
- `apply_batch`, `supersede_batch`, `compensate_batch`: check the transition, then
  `require_approved_rule(source.policy_decision_id)` → `RULE_NOT_APPROVED` (`decision_id` DEC-016 / DEC-025).
  There is no apply implementation; staged data never reaches a business table in PHASE_00. Row statuses
  `MATCHED` / `APPROVED` exist in the schema for later phases and are unreachable now.
- **PHASE_02 / 02.6 — apply with a registered owner.** `SOURCE_APPLY_POLICIES` (in code, reviewed commits only)
  names the sources whose batches an owning module may apply, the APPROVED decision behind it and the owner.
  Today exactly one: `planning_catalogue_xlsm` (migration `0026`, policy DEC-005, owner
  `platform_core.product_identity`: product types / categories from `Sorce` and the legacy 14-digit code
  registry; units per DEC-058). Every other source (Rahkaran DEC-016, legacy order / serial migration
  DEC-025 / DEC-035 on `legacy_planning_xlsm`) still answers `RULE_NOT_APPROVED`; supersede and compensate stay
  gated for all sources.
  - `apply_batch(ctx, batch_id, applier=)`: VALIDATED → APPLIED in **one** transaction: the owner's applier writes
    its own tables (and raises conflict items), then the batch row + audit `platform.integration.batch.apply` +
    event `platform.integration.batch_applied` (ids + counts).
  - **Compensation** = rollback: an exception anywhere leaves no official row and no conflict item; the batch
    stays VALIDATED with all its staging rows, and the same batch is applied again on the next run.
  - **Retries**: `apply_batch_with_retry` retries transient DB failures (SQLSTATE 40001 / 40P01 / 55P03) with the
    outbox backoff function (`engine/outbox.backoff_delay`; TECHNICAL DEFAULT 4 attempts, 0.5 s × 2ⁿ, cap 8 s,
    jitter 25 %). A permanent error is not retried. When it gives up, a separate unit of work records audit
    `platform.integration.batch.apply_failed` (outcome FAILED) + event `platform.integration.batch_apply_failed`
    (attempts + error code only).
  - **Freshness**: the batch's `source_as_of` is the file mtime (UTC); `last_success_at` advances at validate
    (unchanged rule, §5). `GET /integration/freshness` shows it per source.
  - **Size limit (TECHNICAL DEFAULT, 02.6 fix1)**: the server-side Planning commands accept a workbook up to
    `MAX_PLANNING_WORKBOOK_BYTES` = 128 MiB (`product_identity/planning_import.py`; the registered baseline is
    about 70 MB). The generic upload limit `imports.MAX_FILE_BYTES` (50 MiB) is unchanged; the Planning path
    passes its own `max_bytes` to `receive_file`. The SHA-256 is streamed from disk first (wrong or oversized
    file refused before loading), then the bytes are read into memory once and re-checked
    (`FILE_CHANGED_WHILE_READING`).
  - **Sorce layout (02.6 fix2)**: 2 header rows by default (`--sorce-header-rows`; row 1 drives the category
    column -> type detection); types = the first contiguous block of column E only (details: DATA_TABLE 02.6).
  - **Conflict queue**: the applier raises items on `platform_conflict_item` (source `planning_catalogue_xlsm`);
    `GET /integration/conflicts?source_code=planning_catalogue_xlsm` lists them (§6/§7).

Every transition is one unit of work: state + audit (`platform.integration.batch.*`) + outbox event
(`platform.integration.batch_received|batch_staged|batch_validated|batch_rejected`; payload = ids, source code,
counts, hash — no row data).

### How WH-01 (phase 6, "snapshot imports twice → single accounted snapshot") will use it
The warehouse module imports a `ListData` snapshot through `receive_file(source_code="rahkaran_excel", …)`. A
second import of the same file returns the same batch (`created=False`), so the module must account a snapshot
only when it handles `platform.integration.batch_validated` for that batch — exactly once thanks to the inbox
(`process_once`). A *different* file covering the same `as_of` is a new batch; whether it supersedes the earlier
one is DEC-016 (re-import policy) and stays `RULE_NOT_APPROVED` until decided. WH-01 itself is not implemented
here (phase 6).

## 3. Retries and backoff (`engine/outbox.py`)

Delivery stays *at least once* (00.3 design). Additions in 00.6:

- `INTEGRATION_POLICY` (**TECHNICAL DEFAULT**): `max_attempts = 8`, `base = 5 s`, `factor = 2`, `cap = 30 min`,
  `jitter = 250 ‰` (each delay shortened by 0–25 %), `lease = 5 min`, `batch = 50`. Delays without jitter:
  5, 10, 20, 40, 80, 160, 320 s → 8th failure = `DEAD_LETTER` after ≈ 10.6 min of back-off. Golden:
  `tests/golden/integration_backoff.golden.json`. (The 00.3 generic default `OutboxPolicy()` is unchanged.)
- Deterministic tests: `OutboxPolicy.jitter_source(key, attempt) -> int in [0, 2^64)` (default
  `sha256(event_id:attempt)`), and `now=` on `claim_batch`, `mark_failed`, `dispatch_once`, `recover_stale`
  (explicit clock instead of the database clock).
- `last_error` stores a safe code only: `HANDLER_FAILED:<consumer>:<ExceptionClass>`, `LEASE_EXPIRED`, … never an
  exception message.

## 4. Consumers, inbox and compensation (`engine/consumers.py`)

- `EventHandler(consumer, event_types, handle, compensation_doc, compensate=None)`; `compensation_doc` is
  mandatory (state what compensation means, or "none needed: …").
- `process_once`: `INSERT … ON CONFLICT (consumer, event_id) DO NOTHING` into `platform_inbox_event` and the
  handler's writes in one transaction. Redelivery → skipped; handler exception → both rolled back → retried.
  Race test: 6 workers given the same event at once → handler runs once.
- `RegistryPublisher(registry)` is the `OutboxPublisher` for in-process consumers. It runs every subscribed
  handler; one failing consumer makes the event retry, already-processed consumers are skipped by the inbox
  (no double effect). Events without subscribers are acknowledged. Race test: 4 dispatchers × 40 events × 2
  consumers → 80 inbox rows, each handler once per event.
- Compensation (mechanism only): `dispatch_once(..., on_dead_letter=publisher.on_dead_letter)` (also
  `recover_stale`). For each subscribed consumer **without** an inbox row for the dead event, one
  `platform_compensation_record` (unique per consumer + event) + audit `platform.integration.compensation.record`
  + outbox `platform.integration.compensation_recorded` (causation = dead event) in one transaction; the hook runs
  in a savepoint. Outcomes: `MANUAL_REQUIRED` (no hook), `COMPLETED`, `HOOK_FAILED` (class name only; hook writes
  rolled back). Idempotent (locks the outbox row; a second call records nothing and does not rerun the hook).
  A failing compensation never stops the dispatcher (`DispatchStats.compensation_errors`);
  `sweep_dead_letters(publisher)` records what is missing. Replay of a dead letter (00.3,
  `replay_dead_letter`) keeps the compensation record.
- PHASE_00 registers **no** real consumer; tests use synthetic consumers only.

## 5. Freshness (`integration/freshness.py`, `GET /api/v1/integration/freshness`)

`never` (no successful import) / `fresh` (`now − last_success_at ≤ threshold`; a future timestamp counts as age
0) / `stale`. "Successful" = a batch VALIDATED with at least one valid row; duplicates do not refresh. Response per
source: `source_code, name_fa, kind, direction, is_enabled, freshness, last_success_at, last_as_of,
staleness_threshold_seconds, threshold_basis, policy_decision_id`, plus `checked_at`. Cursor pagination by
`source_code`; strong `ETag` over items + page (not `checked_at`); `Cache-Control: no-cache`. UI rule (SOURCE_MAPPING
§7): show `as_of`/freshness; never present stale or `TECHNICAL_DEFAULT`-judged data as real time.

Monotonic provenance (REV-0601, 00.7): `validate_batch` locks the source row (`SELECT … FOR UPDATE`) and
advances `last_success_at / last_success_batch / last_as_of` only if the batch is not older
(`imports.supersedes_freshness`): a dated batch replaces an undated or not-newer `last_as_of`; an undated batch
replaces only an undated one; `last_success_at` never decreases. A batch that does not advance freshness is
still VALIDATED; its audit row carries `freshness_advanced=false`. **Basis = import time** (`last_success_at`),
a TECHNICAL DEFAULT until **DEC-016** decides whether the snapshot date (`source_as_of`) should drive staleness;
until then the UI must show `last_as_of` next to `fresh`.

## 6. Conflict queue (`integration/conflicts.py`)

`OPEN → RESOLVED | DISMISSED` (terminal; a recurrence opens a new item - except the Planning
`legacy_code_disputed` items, whose RESOLVED / DISMISSED decision carries over to later imports, see the
Planning import section below).
- `raise_conflict(ctx, source_code=, kind=, key=, details=, batch_id=)`: idempotent while OPEN (partial unique
  index; race test: 6 raisers → 1 item). `details` redacted (`[REDACTED]` for sensitive keys), ≤ 8 KiB,
  identifiers only. Event `platform.integration.conflict_raised` (catalog `DataConflictRaised`).
- `resolve_conflict(ctx, scoped_queryset, conflict_id, expected_version=, outcome=, note=)`: identified USER,
  `If-Match` version, outcome `RESOLVED|DISMISSED`, note 1–500 chars. Item + audit (`reason` = note) + event
  `platform.integration.conflict_resolved` in one transaction. **No business write**: the owning module reacts to
  the event in its own phase.

## 7. API (all deny by default)

| Operation | Permission (`required_action`) | Notes |
|---|---|---|
| `GET /integration/freshness` | `platform.integration.freshness.read` | scope = sources |
| `GET /integration/conflicts` | `platform.integration.conflict.read` | `status`, `source_code` filters (cannot widen scope) |
| `GET /integration/conflicts/{conflict_id}` | `platform.integration.conflict.read` | ETag = row version; out of scope → 404 |
| `POST /integration/conflicts/{conflict_id}/resolve` | `platform.integration.conflict.resolve` | `If-Match` + `Idempotency-Key`; 409 if not OPEN |

PHASE_00 production: no authentication backend and `DenyAllPolicy` → 401 for everybody (tested). Behaviour behind
the permission is tested via the TEST-ONLY harness (`tests/api_harness.py`, synthetic principal, explicit actions
via `X-Test-Actions`). Real roles for these actions come from the PHASE_01 permission matrix (Admin/IT; data
steward for conflicts — to be confirmed, DEC-032 PROPOSED). There is no upload endpoint: imports are invoked by
server-side code only (the upload page belongs to the owning phase, with SEC-03 quarantine).

## 8. Known limits / not in this step

- No worker process (Celery/Redis) is wired: `dispatch_once` / `recover_stale` / `sweep_dead_letters` are library
  calls; scheduling and job monitoring are 00.7 (security & ops) / PHASE_01 (Jobs page).
- No file storage. 02.6 adds one workbook reader for the Planning catalogue only
  (`product_identity/planning_import.py`: openpyxl `read_only` / `data_only` / `keep_vba=False`, in-memory
  decryption, cached values, no formula text); a general parser (sandboxed worker, ExcelSourceRecord with
  cell/formula/cached value) still belongs to the owning phases (06 / 12) and DEC-025/DEC-035.
- 02.6 fix3 (matrix v2.2, DEC-057 amendment 2026-11-15, migration `0027`): the integration actions are in the
  permission catalogue and the views authenticate with the session cookie. `product_data_steward` and
  `owner_admin`: freshness, conflict list / detail / resolve; `management_viewer`: freshness only, with the
  per-source `open_conflicts` count (contract 0.8.4-draft), never the items. Resolve refuses the user who raised
  the item (403 `SELF_APPROVAL_FORBIDDEN`).
- No file quarantine/scan (SEC-03, PHASE_01; tooling 00.7).
- Denied/failed attempts inside a rolled-back unit of work leave no audit row (known 00.3 limit).
- Freshness thresholds and the re-import / supersede policy wait for **DEC-016**; legacy workbook mapping for
  **DEC-025**.

## 9. PHASE_01 / 01.6 — platform events between modules

Scope: only the platform's own sources/events (identity, roles, org, workflow, documents, parameters, jobs and the
00.6 integration framework). No business module exists yet; Rahkaran stays read-only and is not touched here; no
real data. Modules still never write each other's tables: the only channel is the outbox event + an in-process
consumer (`RegistryPublisher`) in the consuming module's own unit of work. PHASE_01 registers **no** production
consumer; the pipeline is tested with synthetic consumers only.

| Concern | Mechanism | Code / evidence |
|---|---|---|
| Event catalogue | every event type, producer module, aggregate type, version(s), payload JSON Schema, sensitivity S1 | `engine/events.py`, `docs/integration/EVENT_CATALOGUE.md`, golden `tests/golden/event_catalogue.golden.json` |
| Producer contract | `UnitOfWork.emit` refuses an uncatalogued type, a wrong aggregate type, a non-current version or a payload that does not match (unknown / missing / wrongly typed key) - inside the transaction, so the business write rolls back | `tests/test_integration_events.py::test_emit_refuses_*`; the full suite runs every emit site through the check |
| Synthetic namespace | `platform.synthetic.*` is accepted uncatalogued (payload unchecked) only when `ALEEKHAN_ENV` is `test` or `dev` (engine tests, `ops/db/roles_check.sh`, `ops/backup/drill_seed.py`); staging / prod refuse it | `test_emit_refuses_*` |
| Provenance | `producer`, `build_commit`, `schema_migration` columns on `platform_outbox_event` (migration `0016`), also on `EventEnvelope.provenance`; `''` = written before 0016 | `test_golden_flow_*`, `test_handler_sees_the_provenance_*` |
| Staging / dedupe | consumer inbox `platform_inbox_event` (00.6, unique consumer + event id) - unchanged | `test_integration_consumers.py` |
| Versioning | consumer accepts N and N-1 (upcaster in the spec); older / invalid -> dead letter at once (permanent `PublishError`), newer -> retried with backoff | `test_consumer_accepts_n_and_upcasts_n_minus_1`, `test_unsupported_old_version_*` |
| Retries / backoff / jitter | `INTEGRATION_POLICY` (00.6, TECHNICAL DEFAULT) - unchanged; `PublishError(permanent=True)` skips the remaining attempts for poison events | `test_incompatible_payload_is_dead_lettered_at_once_with_compensation` |
| Dead letter / conflict queue | DEAD_LETTER rows + `platform_compensation_record` (`MANUAL_REQUIRED` / `HOOK_FAILED` / `COMPLETED`) per consumer; data conflicts of imported sources stay in `platform_conflict_item` (section 6) | 00.6 tests + the above |
| Compensation | `EventHandler.compensate` hook, run in a savepoint on dead letter (00.6) - unchanged; no PHASE_01 consumer has a side effect to undo | - |
| Ordering | per aggregate: a row is claimed only when no earlier row of the same aggregate is undelivered (`OutboxPolicy.per_aggregate_order`, default on; partial index `ix_outbox_event_agg_open`). Outbox ids follow commit order because every unit of work holds the audit chain lock until commit. A DEAD_LETTER head blocks its aggregate until replayed (owner or IT, `it_ops`) or discarded by the owner (01.7; roles REV-0133); other aggregates flow | `test_a_failing_event_holds_back_*`, `test_dead_letter_head_blocks_*`, race `test_concurrent_dispatchers_keep_per_aggregate_order_with_retries` |
| Freshness | `ops.monitoring.integration_health`: `lag_seconds` (oldest undelivered event), `stale` (> 900 s, TECHNICAL DEFAULT), `blocked_aggregates`, `held_events`, `open_conflicts`, `compensation_open`, `last_acked_at`; in `GET /admin/health` (`integration`, contract 0.6.2-draft), page 36 and `manage.py outbox_status` (reasons `DELIVERY_STALE`, `ORDERING_BLOCKED`) | `test_lag_and_stale_flag`, `test_health_endpoint_exposes_integration_freshness`, vitest page 36 |

Contract items (not invented here; need a contract change in a later step / phase):
- **Dead-letter replay / discard over HTTP**: the main contract has no operation. Since 01.7 (REV-0129) both exist on
  the server console, reason required, audited: `manage.py outbox_dead_letter replay|discard`. Roles
  (employer decision 2026-11-10, REV-0133): `replay` - ACTIVE `owner_admin` or `it_ops`; `discard` - ACTIVE
  `owner_admin` only
  (`ops.dead_letters`; engine `outbox.replay_dead_letter` / `outbox.discard_dead_letter`). DISCARDED is a new
  terminal delivery state (migration 0018) that no longer holds later events of its aggregate back
  (`outbox.SETTLED`). The HTTP operations of page 36 are built in PHASE_11 (`docs/api/planned/phase-11.yaml`, DEC-139; not merged into the main contract, no permission granted). Counts on page 36 and through `outbox_status`.
- **Compensation resolution**: `MANUAL_REQUIRED` records have no "resolved" state; resolution belongs to the
  consuming module's phase.
- **Worker process**: still no Celery/worker (unchanged since 00.6); `dispatch_once` / `recover_stale` /
  `sweep_dead_letters` are library calls; the health component `worker` is reported `unknown` honestly.

## 10. PHASE_02 / 02.7 — Planning import operations

### Console operator rules (REV-0262, REV-0266)
- The server console commands (`import_planning_catalogue`, `load_code_rule_golden`, `legacy_serial_guard`) are
  run by an identified operator with **his own account**. `load_code_rule_golden --maker` takes the operator's
  OWN user id; the command refuses an unknown (`MAKER_NOT_FOUND`) or non-ACTIVE user (`MAKER_NOT_ACTIVE`) and a
  user without `identity.code_rule.manage` (`ACCESS_DENIED`). Never name another person: the maker of a rule
  revision can never approve it (maker-checker), so another person's id would both misattribute the draft and
  bar that person from approving it (DEC-005 Q-A: the employer approves; he therefore never acts as the maker).
- The same transaction writes an audit row `identity.code_rule.console_load` (actor = the maker; scope `origin:
  console`, `command`, `source_batch_id`, `operator_rule: own_account_only`; after: status and case count),
  sharing the request id with the engine's `identity.code_rule.create` / `golden` rows.
- `--source-sha256` must be the SHA-256 of an **APPLIED** `planning_catalogue_xlsm` batch
  (`SOURCE_BATCH_NOT_APPLIED` otherwise): golden cases come only from a workbook that was imported and applied.
  The revision stores that batch's hash.

### Disputed legacy values (REV-0261; DECISION_LOG 2026-11-15)
- One `legacy_code_disputed` item per sheet and **distinct value** (key `<sheet>!value:<24 hex of SHA-256>`,
  value-free), with `row_count`, `cell_refs` (at most 100, `cell_refs_truncated`) and the first cell / staging
  row. Order rows identical to an earlier one (validation `DUPLICATE_PAYLOAD`) are counted on the item of their
  value. The decision of the steward / owner on the item applies to every row carrying that value. Baseline:
  224 distinct values over 634 order rows (02.6 real run; the orchestrator re-checks the counts on the next real
  import - counters `legacy_values_disputed` / `legacy_rows_disputed`).
- An item that is already OPEN keeps its first details when a later file brings the same value (one OPEN item
  per key). After it is closed - RESOLVED (02.8 REV-0271, DECISION_LOG 2026-11-16) or DISMISSED (DEC-005
  amendment 2026-11-17, REV-0292) - a later file with the same value opens **no** new item: the earlier decision
  is reused (counters `legacy_values_disputed_reused` / `legacy_rows_disputed_reused`, audit
  `identity.product_code.legacy_disputed_reused` with the item reference and its status).

### Freshness and failed applies (REV-0265)
- `planning_catalogue_xlsm` (a source with an apply policy) is fresh only after a successful APPLY, in the apply
  transaction; validation alone never advances it (audit `freshness_deferred_to_apply`). A failed apply leaves
  it `never` / `stale` and is reported by `outbox_status` / `job_status` (`IMPORT_APPLY_FAILED`,
  docs/ops/JOB_MONITORING.md). Sources without an apply policy keep the PHASE_00 rule (fresh at validation).

## 11. PHASE_03 / 03.6 — engineering legacy imports, projection consumer, DXF job runner

### Legacy workbooks (DEC-007 C, DEC-008 B, DEC-009 A)
- Console only, by an identified operator: `manage.py import_die_tracker <file outside the repo> --expected-sha256
  <intake hash> [--dry-run]` and `manage.py import_cliche_book ...`. Same file guards as the Planning import
  (outside the repo, hash checked while streaming, password only from `ALEEKHAN_SRC_PASSWORD`, no macro / formula
  ever run; the tracker's formula view is used only for the *presence* of a formula in `Sheet3!M`).
- Pipeline = PHASE_01 framework: receive (one batch per file hash) -> stage -> validate -> `--dry-run` (the owning
  applier runs in a transaction that is always rolled back: preview counts, batch stays VALIDATED) or apply
  (`apply_batch_with_retry`: transient SQLSTATEs retried with backoff; a failure rolls back and is recorded as
  `batch_apply_failed`, the batch stays VALIDATED and can be applied again). The same file again = "already
  applied". Freshness advances only at apply (apply policies registered for both sources).
- Never destructive: existing registry codes / cliches are never changed by an import; differences become conflict
  items (`legacy_die_code_already_registered`, `legacy_die_code_conflicting_rows`, `tracker_code_invalid`,
  `cliche_code_format`, `cliche_row_without_code`, `cliche_dimension_invalid`, `value_too_long`) or DISPUTED
  cliche variants + one cliche conflict (ENG-04). Conflict details carry cell references only, never values.
- The tracker batch is the only golden source of a die-code rule revision (REV-0334): an engineering approver runs
  the golden run with the batch id; the batch hash must equal the revision's `source_workbook_sha256`.

### Tool location projection (REV-0337)
- Owner: Engineering (`engineering/projection.py`, consumer `engineering.tool_location_projection`), events
  `toolroom.receipt.posted`, `toolroom.instance.moved`. The handler rebuilds the tool's row from the toolroom copies
  (idempotent, order-independent); the inbox dedupes per (consumer, event). Compensation: none needed (read model);
  a dead letter is recorded (MANUAL_REQUIRED) and `run_outbox_dispatcher --rebuild-projection` repairs every row.
- Delivery: `manage.py run_outbox_dispatcher` (one pass; `--drain`; `--loop --interval N` as a service) with
  `INTEGRATION_POLICY` (lease recovery first, exponential backoff + jitter, DEAD_LETTER + compensation records).
  Events nobody subscribes to are acknowledged. Until a pass runs, engineering pages show the previous projection
  with its `as_of` (eventual consistency); toolroom pages read the copies directly.

### DXF extraction job runner (ENG-01)
- `manage.py run_dxf_extractions` (systemd timer): each QUEUED run under its own job run (`dxf_extraction:<run id>`,
  page 36 / `job_status`); stored-bytes reads retried on transient I/O errors (3 attempts, 1 s x 2^n, cap 10 s,
  TECHNICAL DEFAULT); permanent errors fail at once with the stable run code; candidates are published in one
  transaction or not at all (T12); RUNNING longer than 30 min -> `RUN_STALE`. `--status` prints queue counts / ages.
- Known limit: a FAILED run is final (no FAILED -> QUEUED edge); the same (artifact, rule, parser) cannot be queued
  again until the parser version changes - re-queueing needs a decision (reported in 03.6).

### Handoff event names (catalogue mapping)
| Handoff name | Catalogue event type |
|---|---|
| DieCandidateExtracted | `engineering.die_candidate.extracted` |
| DieTrackerLinked | `engineering.die_tracker_link.confirmed` |
| TechnicalPackageReleased | not emitted: release is locked (DEC-063) |
| ImportBatchValidated | `platform.integration.batch_validated` |
| DataConflictRaised | `platform.integration.conflict_raised` |

## 12. PHASE_04 / 04.6 — material master import, legacy BOM dry run, Gate (b) harness

Decisions applied (APPROVED 2026-12-17): DEC-076 (a) (read-only Rahkaran item list import by the system operator;
the steward verifies items and approves aliases / conversions), DEC-031 (a) (legacy BOM columns are mapped only
after engineering confirms the column map on a dry run - **apply stays closed**), DEC-077 (a) (Gate (b) rule).
Migration `0045_phase04_integration` enables `rahkaran_item_list_xlsx` and `legacy_bom_xlsx` (both stay
`READ_ONLY`), seeds the job type `bom_import_dry_run` and adds `engineering_bom_import_column_map`.

### Rahkaran item list -> minimal material master (`material/rahkaran_import.py`)
- Console only, by the operator with the export **outside the repository**:
  `manage.py import_rahkaran_items <export.xlsx> --expected-sha256 <intake hash> --layout <layout.json> [--dry-run]`.
  Same file guards as the PHASE_02/03 books (hash streamed, `keep_vba=False`, cached values, password only from
  `ALEEKHAN_SRC_PASSWORD`). Prints ids and counts only. Nothing is ever written to Rahkaran (ADR-001).
- **Layout file (never guessed)**: the real header texts are read on Aio-Prog (PHASE_04_DECISION_INPUTS §7 C) and
  written into a JSON kept next to the export (outside the repo):
  `{"layout_version", "sheet" (null = first), "header_row", "columns": {"code", "name", "unit", "kind"?: <header
  title>}, "units": {<source unit label>: {"code": "M2", "label_fa", "unit_group": COUNT|LENGTH|AREA|WEIGHT|VOLUME}},
  "kinds"?: {<source kind label>: LEATHER|LINING|HARDWARE|ADHESIVE|THREAD|PACKAGING|OTHER}}`. Unknown keys / values
  are refused (`LAYOUT_INVALID`). The unit declarations become `material_uom` rows (SYS) the first time they are
  used; the unit group of an existing code is never changed.
- Pipeline = §2 framework: receive (one batch per file hash) -> stage -> validate (row codes `CODE_MISSING`,
  `NAME_MISSING`, `UNIT_MISSING`, `DUPLICATE_PAYLOAD`) -> `--dry-run` (rolled back preview) | apply
  (`apply_batch_with_retry`: SQLSTATE 40001/40P01/55P03 retried with backoff; anything else fails at once). One apply
  of this source at a time (transaction advisory lock), so two files never race on a code. Apply policy
  `rahkaran_item_list_xlsx` (DEC-076, owner `platform_core.material`): freshness advances **only at apply**;
  a failed apply rolls back everything (items, units, conflicts = compensation), is recorded
  (`batch_apply_failed`) and shown by `job_status` / `outbox_status` (`IMPORT_APPLY_FAILED`); the next run applies
  the same batch.
- Result per code: new -> `IMPORTED_UNVERIFIED` (provenance IMP: batch, staging row, sheet, cell, raw cells,
  `rahkaran_item_list.v1`; `as_of` = file time). Same code + same folded name + same unit -> unchanged. Same code +
  another name (file or master) -> new variant `DISPUTED` and the live item -> `DISPUTED`
  (`material.item.status_changed`), never merged (C-127). A code only DISPUTED in the master is never made live by a
  later file. Live items missing from the file are counted only (retiring = DEC-016, OPEN). Kind label not mapped /
  no kind column -> `OTHER` (counted `kind_unclassified`).
- Conflict queue (source `rahkaran_item_list_xlsx`, value-free keys `code:<24 hex>` / `unit:<24 hex>` / cell refs):
  `item_code_numeric` (a numeric code cell may have lost leading zeros - never padded), `item_unit_unknown` (one per
  distinct undeclared unit label, with row count), `unit_declaration_mismatch`, `item_code_name_mismatch`,
  `item_code_unit_mismatch` (the live base unit is never changed), `value_too_long` (code > 32, name > 200; never cut).

### Legacy BOM workbook dry run (`engineering/bom_workbook_import.py`)
- `POST /engineering/bom-imports` (04.4) records a CLEAN xlsx document as a STAGED import. The dry run reads it:
  `manage.py bom_import_dry_run <bom_import_id>` (system actor, job run `bom_import_dry_run:<id>:<n>`, page 36).
  Stored bytes are read with the DXF runner's retrying loader (transient I/O: 3 attempts, 1 s x 2^n, cap 10 s,
  TECHNICAL DEFAULT); purged bytes / wrong hash / unreadable workbook -> import `FAILED` with the code
  (`engineering.bom_import.failed`); a transient failure beyond the retries writes nothing (import stays STAGED,
  job FAILED) and the next run reads it.
- Per sheet the header row (most text cells in the first 30 rows) gets a **proposed** map: exact folded matches of
  the role catalogue labels / display prefixes (+ optional number = display order, the fixed «خرجکار 1/2/3»
  columns) and of the handoff listGH labels; everything else `null`. Every data row is staged (source
  `legacy_bom_xlsx`, batch stays VALIDATED - no apply policy, `apply_batch` answers `RULE_NOT_APPROVED`
  DEC-031); cells above the header and of unmapped columns go to `unmapped_cells` (≤ 5000, rest counted). One unit
  of work: PROPOSED `engineering_bom_import_column_map` + import STAGED -> VALIDATED + `engineering.bom_import.validated`.
  A re-run returns the same map; a slow run swept as stale (REV-0471) returns STAGED / RUN_STALE and records nothing.
- Decision: `bom_workbook_import.decide_column_map` (engineering.bom.approve, fresh MFA, not the person who staged the
  import, reason, If-Match) -> CONFIRMED / REJECTED (final; DB triggers) + `engineering.bom_column_map.confirmed|rejected`.
  **No HTTP operation exists for it in the contract** (contract item for a later step); a confirmation applies
  nothing: `applyBomImport` stays 409 `BOM_IMPORT_MAPPING_NOT_APPROVED`.

### Events / projections
No PHASE_04 event is consumed by another module in this step: the PHASE_03 release lock lives in the engineering
module itself (DEC-075 release + pins are engineering tables), BOM validation reads the material master at read
time (`MATERIAL_NOT_LIVE` for a DISPUTED / RETIRED material, no copy to keep fresh), and Planning / Supply /
Warehouse consumers belong to PHASE_05/06. The new events are catalogued (EVENT_CATALOGUE.md) and delivered by
`run_outbox_dispatcher`; events without subscribers are acknowledged (§4).

### Gate (b) harness
`tests/test_phase04_gate_b_golden.py` + `engineering/gate_b_extract.py`: SKIPPED with the reason without
`ALEEKHAN_PRIVATE_DIR` (never faked). How to run it on Aio-Prog: `docs/integration/GATE_B_AIO_PROG.md`.

## 13. PHASE_05 / 05.6 — planning input consumer, repair-need queue, input freshness

Module: `backend/platform_core/planning/integration.py` (+ `integration_models.py`, migration
`0050_phase05_integration`). Registered in `integration/dispatcher.py` next to the PHASE_03 consumer; delivered by
`run_outbox_dispatcher` (at least once, inbox dedupe per consumer and event, `INTEGRATION_POLICY` retries with
exponential backoff + jitter, DEAD_LETTER after the last attempt, per-aggregate ordering).

### Consumer `planning.input_freshness` (only the relevant sources)
| Upstream event | Signal kind | Can raise a repair need of the COMMITTED schedule |
|---|---|---|
| `commercial.order.released` | `ORDER_RELEASED` | no (new demand: freshness only) |
| `commercial.order.changed`, `identity.serial.snapshot_added` | `ORDER_CHANGED` | yes, per committed serial of the order (`ORDER_CHANGED`) |
| `commercial.order.cancelled` | `ORDER_CANCELLED` | yes, per committed serial (`ORDER_CANCELLED`) |
| `identity.serial.cancelled` | `SERIAL_CANCELLED` | yes, if the serial is committed (`SERIAL_CANCELLED`) |
| `engineering.package.released` | `PACKAGE_RELEASED` | no |
| `engineering.package.superseded` | `PACKAGE_SUPERSEDED` | yes, only when the current route of the style revision differs from the committed one (`PACKAGE_SUPERSEDED`) |
| `engineering.time_standard.published` | `STANDARD_PUBLISHED` | no |
| `engineering.time_standard.superseded` / `.revalidation_flagged` | `STANDARD_SUPERSEDED` / `STANDARD_REVALIDATION` | yes, per committed serial whose operations use the standard |
| `toolroom.receipt.posted`, `toolroom.instance.moved` | `TOOL_AVAILABILITY` | no (tools are not a solver constraint in PHASE_05, C-167) |
| `engineering.{die,jig,cliche}_revision.{approved,superseded}` | `TOOL_REVISION` | no |
| `supply.tool_fabrication.promise_recorded` | `TOOL_PROMISE` | no |

The handler writes ONLY Planning tables: one `planning_input_signal` row per event (staging, append-only, UNIQUE
(source event, delivery)) and, when the committed version is hit, one `planning_repair_need` per (version, reason,
serial) (partial UNIQUE while OPEN). Other modules' tables are read only (the snapshot builder's reads); a committed
schedule, operation instance or commitment is never changed. A redelivered event is a no-op (inbox + signal
UNIQUE); concurrent raises of the same need lose the UNIQUE race inside a savepoint and are skipped.

### Compensation (dead letter) and the conflict queue
- A dead-lettered event gets a `DEAD_LETTERED` GLOBAL signal (`compensate` hook, compensation record COMPLETED):
  every freshness answer is `INPUT_UNKNOWN` until the event is replayed (`replay_dead_letter`) and processed, or
  (05.7, REV-0560) the owner discards the dead letter (`discard_dead_letter`, owner only, audited with a reason):
  the discard is the acknowledgement that the input will never arrive, so the input no longer counts as lost
  (freshness leaves `INPUT_UNKNOWN`, `PLANNING_INPUT_LOST` clears) while the `INPUT_DELIVERY_FAILED` need stays OPEN
  for the planner. For an event that can invalidate the committed schedule, the need `INPUT_DELIVERY_FAILED` is
  raised on the committed version.
- A repair need is never auto-repaired. The planner (`planning.scenario.manage`) starts a REPAIR scenario or closes
  the need with `POST /planning/repair-needs/{id}/resolve` (`outcome` RESOLVED / DISMISSED + reason, If-Match,
  Idempotency-Key); events `planning.repair_need.raised|resolved|dismissed`.
- Applying a new committed version closes the OPEN needs of the superseded version (`VERSION_SUPERSEDED`) and
  re-raises those that still apply on the new version (`carried_from`).

### Freshness read model
`GET /planning/input-freshness[?scenario_run_id=]` (no-store): committed version state `NO_COMMITTED_SCHEDULE` /
`INPUT_UNKNOWN` / `REPAIR_NEEDED` / `PENDING_DELIVERY` / `CHANGED_SINCE_COMMIT` / `CURRENT`; per run `INPUT_UNKNOWN` /
`INPUT_CHANGED` / `PENDING_DELIVERY` / `CURRENT` (signals since the run snapshot). Apply stays protected by the input
hash (`INPUT_SNAPSHOT_STALE`); this view only shows staleness early.

Evidence: `backend/platform_core/tests/test_phase05_integration.py`.

## 14. PHASE_06 / 06.6 — warehouse input consumer, input-need queue, Rahkaran import retries

**Consumer `warehouse.material_inputs`** (`backend/platform_core/warehouse/integration.py`, registered in
`integration/dispatcher.py`). It writes only warehouse tables and reads other modules read-only:

| Upstream event | Signal kind | Input need (conflict queue) |
|---|---|---|
| `commercial.order.released` | ORDER_RELEASED | none (freshness only) |
| `commercial.order.changed`, `identity.serial.snapshot_added` | ORDER_CHANGED | per open separation of the order's serials |
| `commercial.order.cancelled` | ORDER_CANCELLED | per open separation and per open GAP case of the order's serials |
| `identity.serial.cancelled` | SERIAL_CANCELLED | per open separation and per open GAP case of the serial |
| `engineering.package.released` | PACKAGE_RELEASED | none |
| `engineering.package.superseded` | PACKAGE_SUPERSEDED | per open separation whose BOM revision is no longer the current released one |
| `material.uom_conversion.approved` / `material.item.status_changed` | CONVERSION_APPROVED / MATERIAL_STATUS | none |
| `material.uom_conversion.retired` | CONVERSION_RETIRED | per open separation with an open line that uses the conversion |
| `planning.schedule_version.committed`, `planning.program_version.approved/superseded` | SCHEDULE_COMMITTED / PROGRAM_VERSION | none (marks the last requirement run as changed) |

- Staging: one `warehouse_input_signal` per event, append-only, UNIQUE (source_event_id, delivery).
- Conflict queue: `warehouse_input_need`, partial UNIQUE (reason, target_type, separation, gap_case) while OPEN; a
  concurrent raise is absorbed by a savepoint + the UNIQUE (race test with 4 threads -> 1 need).
- Idempotency: inbox `process_once` + the signal UNIQUE. Retries: exponential backoff from `INTEGRATION_POLICY`, then
  dead letter.
- Compensation: a dead letter becomes a `DEAD_LETTERED` GLOBAL signal and freshness reads `INPUT_UNKNOWN` until a
  replay; for the kinds that raise needs, a GLOBAL `INPUT_DELIVERY_FAILED` need is raised. A separation, reservation,
  GAP case or requirement run is **never changed automatically**: a person resolves or dismisses the need with a
  reason (`warehouse.reservation.confirm`, If-Match + Idempotency-Key).
- The consumer opens no decision gate; every engine refusal (`RULE_NOT_APPROVED`) stays as it is.
- Freshness read model (`input_freshness()`): `INPUT_UNKNOWN` / `ACTION_NEEDED` / `PENDING_DELIVERY` / `CURRENT`, the
  last requirement run (`INPUT_UNKNOWN` / `INPUT_CHANGED` / `CURRENT`: signals or a newer ACCOUNTED snapshot since
  it was computed) and the Rahkaran queue below.

**PHASE_06 events with a delivery guarantee.** All 52 PHASE_06 events (+ the 3 `warehouse.input_need.*` and
`platform.integration.import_failed`) are written in the same transaction as the change (outbox, S1). Downstream
consumers are not built in 06.6: reservation / GAP / separation events are proposed for Planning (C-246), stock
issue / return for PHASE_07; the consumer never consumes PHASE_06's own events.

**Rahkaran import (read-only).** `integration/phase06_import.import_stock_workbook_with_retry` runs each attempt in
its own transaction; a transient database error (40001 / 40P01 / 55P03) is retried with `APPLY_RETRY_POLICY`
(exponential backoff + jitter). A business refusal is never retried. When the attempts are used up the failure is
recorded (audit `platform.integration.import.failed` + event `platform.integration.import_failed`) and the API
answers 503 `DEPENDENCY_UNAVAILABLE`. After a snapshot is staged, its UNMATCHED / DISPUTED / MISMATCH lines become one
PHASE_00 conflict item per (kind, snapshot) (`rahkaran_line_unmatched` / `rahkaran_line_disputed` /
`rahkaran_balance_mismatch`). The Rahkaran queue (`rahkaran_queue()`) lists the snapshot banner, import freshness,
failures since the last success, staged-not-accounted snapshots, open conflicts and open reconciliation findings.
Accounting a snapshot stays behind DEC-016 (409 `RULE_NOT_APPROVED`).

**Public read for other modules (PHASE_08 request).** `warehouse.reads.lot_quality_status(caller, *,
material_lot_id)` returns the lot's `quality_status`, `has_active_hold` and the sorted `active_hold_kinds`
(`qa.material_hold.read`; 403 before the lot lookup, 404 unknown lot, 400 malformed id). It reads only and decides
nothing; PHASE_08 calls it instead of reading `MaterialLot` / `QualityHold`.

**Import-profile revision decision guard (0059).** `trg_integration_import_profile_revision_d_decision_only`: an
UPDATE that changes `status` may change only `status`, `decided_by_id`, `decided_at`, `decision_reason` and the
row metadata; approving / rejecting / retiring and rewriting the content in the same statement is refused
(`ck_integration_import_profile_revision_decision_only`). Edits of a PROPOSED revision stay allowed.

Evidence: `backend/platform_core/tests/test_phase06_integration.py`, `test_phase06_reads.py`,
`test_phase06_schema.py` (decision guard), `test_phase06_migrations.py` (0058 / 0059 round trips).
