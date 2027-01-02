# Job / outbox monitoring (PHASE_00 / 00.7)

PHASE_00 has one kind of background work: the transactional outbox (`platform_outbox_event`) dispatched by
`engine.outbox.dispatch_once` / `recover_stale` and consumed through the inbox (docs/integration/README.md).
Workers (Celery, ADR-001) are wired in a later phase; the monitoring contract exists now.

## `manage.py outbox_status`

Read-only (plain SELECTs, no locks, works with the `app` or `ro` role).

```bash
cd backend
python manage.py outbox_status            # human readable
python manage.py outbox_status --json     # one JSON object for a scraper
python manage.py outbox_status --fail-on warn      # exit 1 when verdict >= warn (cron / systemd timer)
```

Fields: `counts` per delivery state (PENDING, DISPATCHED, ACKED, FAILED, DEAD_LETTER), `due_now` (PENDING/FAILED
with `next_attempt_at <= now`), `oldest_due_age_seconds`, `oldest_pending_age_seconds`, `stale_dispatched`
(DISPATCHED older than the lease - the dispatcher crashed), `dead_letters`, `oldest_dead_letter_at`,
`last_dispatched_at`, `last_acked_at`, `open_conflicts` (integration conflict queue), `lease_seconds`,
`verdict` + `reasons`. It never prints payloads, error texts, actor ids or hostnames.

Verdicts (TECHNICAL DEFAULT thresholds, `platform_core/ops/monitoring.py`; ops to confirm on staging):

| Verdict | Reason code | Meaning / action |
|---|---|---|
| critical | `DEAD_LETTER_PRESENT` | an event exhausted its retries: owner or IT replays (`manage.py outbox_dead_letter replay`) or compensates (`consumers.record_compensation`) |
| warn | `STALE_DISPATCHED` | a dispatcher died holding a lease: run `recover_stale` (the dispatcher loop does it) and check the worker |
| warn | `DUE_BACKLOG` | the oldest due event waited > 15 min: dispatcher not running or too slow |
| ok | - | - |

## How to monitor (staging/prod, TECHNICAL DEFAULT)

- systemd timer or cron every minute on the app host: `manage.py outbox_status --json --fail-on warn`;
  non-zero exit -> alert (mail / chat) to IT; JSON appended to the job log for trends.
- Health probes: `/api/v1/health/live` (process) and `/api/v1/health/ready` (database, migrations, cache) for the
  reverse proxy / Docker healthcheck. Queue state is deliberately NOT on the public probes (operational
  information); an authenticated ops page arrives with PHASE_01 roles.
- Logs: JSON lines on stdout (`platform_core/api/logging.py`), with `request_id`; collected by Docker.
- Backups: see docs/ops/BACKUP_RESTORE.md section 2 (age of the newest backup).

## 01.6 additions (integration freshness)

`outbox_snapshot` / `outbox_status --json` carry an `integration` object (also served on page 36 by
`GET /admin/health`): `lag_seconds` (age of the oldest PENDING / FAILED / DISPATCHED event), `stale`
(lag > 900 s, TECHNICAL DEFAULT `DELIVERY_STALE_AFTER`), `blocked_aggregates` (aggregates with a DEAD_LETTER
event), `held_events` (undelivered events behind such a head - per-aggregate ordering), `open_conflicts`,
`compensation_open` (MANUAL_REQUIRED / HOOK_FAILED records), `last_acked_at`. New reasons:

| Verdict | Reason code | Meaning / action |
|---|---|---|
| warn | `DELIVERY_STALE` | consumers are behind by more than 15 min (dispatcher stopped or a consumer keeps failing) |
| critical (with `DEAD_LETTER_PRESENT`) | `ORDERING_BLOCKED` | later events of an aggregate wait behind a dead letter: replay it after the cause is fixed |

## 01.7 additions (housekeeping jobs, dead letters, orphan files)

### Housekeeping job monitoring
`ops.monitoring.housekeeping_health` - one entry per housekeeping job type (`jobs.service.HOUSEKEEPING_TYPES`,
seeded by migrations 0011, 0018 and 0029): newest run state, last success / failure, `overdue` (no SUCCEEDED run
within `HOUSEKEEPING_MAX_AGE` = 26 h, TECHNICAL DEFAULT for a daily schedule; a type that never ran is
overdue - PHASE_01 has no scheduler, so this is the honest answer) and `failing` (newest finished run FAILED,
machine `error_code` only). Shown on page 36 («کارهای نگهداری دوره‌ای») and in `GET /admin/health`
(`jobs.housekeeping`, `jobs.housekeeping_alerts`, contract 0.6.3-draft, additive). Since 2027-01-02 the lines per job
(`jobs.housekeeping`) are sent only to a reader with `platform.ops.job.read`; the viewing managers get the number of alerts.

```bash
python manage.py job_status                  # one line per job type + verdict ok|warn
python manage.py job_status --json           # one JSON object for a scraper
python manage.py job_status --fail-on warn   # exit 1 on warn (cron / systemd timer -> alert)
python manage.py run_housekeeping --all      # run every housekeeping job once (job-run lifecycle, audited)
python manage.py run_housekeeping audit_integrity_check
```

| Verdict | Reason code | Meaning / action |
|---|---|---|
| warn | `HOUSEKEEPING_FAILING` | the newest run of a job type FAILED: read the job run on page 36 (code only), fix, run again |
| warn | `HOUSEKEEPING_OVERDUE` | a job type had no success in 26 h: the timer is not running or the job keeps failing |

TECHNICAL DEFAULT schedule until the Celery worker (ADR-001) is wired: a systemd timer once a day at night on
the app host runs `manage.py run_housekeeping --all` (each job is idempotent, batched, safely cancellable at
its checkpoints); a second timer every 15 min runs `manage.py job_status --json --fail-on warn` and
`manage.py outbox_status --json --fail-on warn` and alerts IT on a non-zero exit.

### Change-request expiry (`change_request_expiry_sweep`, migration 0029)
DEC-059 amendment 2026-11-17 (REV-0290): an order change request that stays SUBMITTED / APPROVED past its
`expires_at` (submit + `approval_request_expiry_days`, 30 days - the DEC-032 period) is moved to EXPIRED by
`commercial.changes.expire_due` (system actor, batches of 500, row skipped while someone else holds its lock;
audit `commercial.change_request.expire` + event `commercial.change_request.expired`). Same lifecycle and
schedule as `approval_expiry_sweep` (`run_housekeeping --all`).

### Orphan upload cleanup (`document_orphan_cleanup`, migration 0018)
An upload writes the encrypted bytes first and then the rows; when that transaction fails, the bytes are
deleted again (`upload_revision`), but a crash between the two can leave bytes with no
`platform_stored_object` row (01.4 report section 7). `documents.service.purge_orphans` removes such files:
only names the storage module writes (`<key[:2]>/<43-char key>` and `<key>.part`), only files older than
`ORPHAN_GRACE` = 24 h (TECHNICAL DEFAULT, far longer than any request), the row is re-checked inside the unit
of work, the file is deleted only after the audit row (`platform.document.object.orphan_purge`: key, size,
kind - never content) is committed. Idempotent; storage not configured = nothing to do. Other files in the
storage folder are never touched.

### Dead letters (REV-0129, REV-0133) - server console; replay: owner or IT, discard: owner only
```bash
python manage.py outbox_dead_letter list [--json]   # event id, type, aggregate type, time, attempts, held_behind
python manage.py outbox_dead_letter replay  --user <username> --event-id <uuid> --reason "<why>"
python manage.py outbox_dead_letter discard --user <username> --event-id <uuid> --reason "<why>"
```
`replay`: DEAD_LETTER -> PENDING (after the cause is fixed). `discard`: DEAD_LETTER -> DISCARDED (terminal, new in
0018): the event is never delivered and later events of the same aggregate are released, so a poison event
(e.g. SCHEMA_VERSION_UNSUPPORTED) no longer blocks its aggregate forever. `replay` needs an ACTIVE `owner_admin` or
`it_ops` holder, `discard` an ACTIVE `owner_admin` (employer decision 2026-11-10, REV-0133; `--owner` is kept as
an alias of `--user`). Both need a reason and are audited as that user (`platform.outbox.replay` / `platform.outbox.discard`). A compensation
record of the dead letter stays open for the consuming module. The main contract has no HTTP operation; the planned contract
of PHASE_11 (`docs/api/planned/phase-11.yaml`, not merged, nobody holds the permissions) has the same two moves for page 36.

`blocked_aggregates` (REV-0130) now counts only aggregates with events really waiting behind a dead letter (=
the OpenAPI description); a dead letter with nothing behind it shows in `dead_letters` / `DEAD_LETTER_PRESENT`.

## 02.7 additions (PHASE_02 imports and events)

Command output only; `GET /admin/health` and its contract are unchanged.

- **Import apply health** (`ops.monitoring.import_health`): one entry per source an owning module applies
  (`integration.imports.SOURCE_APPLY_POLICIES`, today `planning_catalogue_xlsm`). `apply_failed` = VALIDATED
  batches with a recorded failed apply (audit `platform.integration.batch.apply_failed`, event
  `platform.integration.batch_apply_failed`; the apply rolled back, staging is kept); `awaiting_apply` =
  VALIDATED batches without a failure; `open_conflicts`; `last_apply_failed_at` / `last_applied_at`. Counts and
  times only, never a value or an exception text.
- **Reason `IMPORT_APPLY_FAILED`** (verdict `warn`) in both `manage.py outbox_status` (`imports` block) and
  `manage.py job_status` (`imports` block): the operator re-runs `import_planning_catalogue` with the same file
  and hash; the same batch resumes and, once APPLIED, no longer counts as failed.
- **Freshness of an applied source** (REV-0265): `planning_catalogue_xlsm` counts as fresh only after a
  successful APPLY (not at validation); after a failed apply it stays `never` / `stale` and the failure is
  shown by the reason above.
- **Event families** (`outbox_status` `event_families`, text lines `events.<family>`): undelivered and
  dead-letter counts per family of the event catalogue - `identity`, `commercial`, `platform.integration`,
  `platform.workflow`, ... (zero when idle); types outside the catalogue (synthetic test / drill events) are
  counted under `other`.

| Verdict | Reason code | Meaning / action |
|---|---|---|
| warn | `IMPORT_APPLY_FAILED` | a Planning batch failed to apply and is not applied yet: read the error code in the audit row, fix, re-run the import |

## 03.7 additions (PHASE_03 jobs, events and runbook)

Command output only again; `GET /admin/health` and its contract are unchanged (its generic `jobs` counts already
include the `dxf_extraction` job runs).

- **DXF extraction queue** (`ops.monitoring.dxf_extraction_health`; `outbox_status` and `job_status` block
  `dxf_extraction`, text line `dxf_extraction: ...`): `queued`, `running`, `stale_running` (RUNNING longer than the
  runner lease, `dxf_jobs.RUNNER_POLICY.lease`, TECHNICAL DEFAULT 30 min), `oldest_queued_age_seconds`,
  `oldest_running_age_seconds`, `failed_24h`, `awaiting_retry` (FAILED, attempt < 3, not re-queued yet; DEC-073 (a)
  PROVISIONAL), `last_succeeded_at`. Counts, ages and times only - never an artifact name, a hash or a text.
- **PHASE_03 events**: `engineering`, `toolroom` and `supply` are families of `event_families` (zero when idle). A
  dead letter of the tool location projection consumer (`engineering.tool_location_projection`, REV-0337) is
  `critical` (`DEAD_LETTER_PRESENT`) and leaves one open compensation record (`integration.compensation_open`,
  outcome `MANUAL_REQUIRED`).
- The two tracker / cliche sources are applied sources (`SOURCE_APPLY_POLICIES`): a failed apply is reported by the
  02.7 reason `IMPORT_APPLY_FAILED` (`imports.legacy_die_tracker_xlsx`, `imports.legacy_cliche_xlsx`).

| Verdict | Reason code | Meaning / action |
|---|---|---|
| warn | `DXF_RUN_STALE` | a DXF run is RUNNING longer than the lease: the runner died mid-parse. The next `run_dxf_extractions` pass fails it `RUN_STALE` (nothing was published); an engineering approver may re-queue it |
| warn | `DXF_QUEUE_BACKLOG` | the oldest QUEUED run waits longer than 15 min (TECHNICAL DEFAULT): the runner timer is not running or not keeping up - check the timer / service and its log |

Evidence: `backend/platform_core/tests/test_phase03_step7_ops.py`.

### Runbook: PHASE_03 commands (TECHNICAL DEFAULT schedule; IT confirms on staging)

Until the Celery worker of ADR-001 is wired there is no scheduler in the application (PHASE_02 checklist 6.3,
CARRIED): every job below runs from a systemd timer (or service) on the app host, **as the runtime DB role**
(least privilege; `ops/db/roles_check.sh` runs each of them as that role). Output is JSON with counts and machine
codes only; the exit code is for the timer / monitoring agent.

| Command | Schedule | Retry | Failure handling |
|---|---|---|---|
| `manage.py run_outbox_dispatcher` | timer every 1 min (one pass), or a service with `--loop --interval 5` | built in: each pass first recovers DISPATCHED rows whose lease expired, then retries due events with exponential backoff + jitter (`INTEGRATION_POLICY`) | after the last attempt the event is DEAD_LETTER + one compensation record per consumer that did not process it (`outbox_status` critical `DEAD_LETTER_PRESENT`). Fix the cause, then `run_outbox_dispatcher --rebuild-projection` repairs every tool location projection row from the toolroom copies; replay / discard of the dead letter: section "Dead letters" above (owner / IT, audited) |
| `manage.py run_dxf_extractions` | timer every 1 min; `--status` for a look without running anything | built in: a transient read error (`OSError`, timeout, connection) is retried 3 times with backoff (1 s x 2^n, max 10 s); permanent errors (purged bytes, hash / parser / unit mismatch, unreadable file) are not retried. Each pass first fails stale RUNNING runs (`RUN_STALE`) | a failed run publishes nothing (all-or-nothing) and is FAILED with a stable code; its job run is FAILED with the same code; exit code 1 when a run of the pass failed. An engineering approver may re-queue a FAILED run once per attempt, at most 3 attempts (`POST /engineering/extraction-runs/{id}/retry`, DEC-073 (a) PROVISIONAL); a parser change needs a new run instead |
| `manage.py import_die_tracker <path> --expected-sha256 <hash> [--dry-run]` | on demand only (console, DEC-072 (a) PROVISIONAL): when engineering delivers a new tracker file; never on a timer | the apply retries transient DB failures (`APPLY_RETRY_POLICY`); the same file again is a no-op (`already_applied`) | the file must be outside the repository and match the intake hash; an encrypted book needs `ALEEKHAN_SRC_PASSWORD` in the environment (never an argument, never printed). A failed apply rolls back (batch stays VALIDATED, `IMPORT_APPLY_FAILED`): fix the cause and run the same command again - the same batch resumes. Disputed values go to the conflict queue, never overwritten. Run `--dry-run` first and compare the counts |
| `manage.py import_cliche_book <path> --expected-sha256 <hash> [--dry-run]` | on demand only (console), like the tracker | same as the tracker | same as the tracker; a code on rows with different data becomes DISPUTED variants + one cliche conflict, resolved on page 11 by an engineering approver |

Operator rule (unchanged since 02.7): the console imports run under the operator's own server account; the file
hash comes from the intake record (DEC-037) and the batch id printed by `import_die_tracker` is what an engineering
approver gives to the die-code rule golden run.

## 04.7 additions (PHASE_04 jobs, imports and runbook)

Command output only again; `GET /admin/health` and its contract are unchanged (its generic `jobs` counts already
include the `bom_import_dry_run` job runs).

- **Legacy BOM dry run** (`ops.monitoring.bom_dry_run_health`; `outbox_status` and `job_status` block
  `bom_dry_run`, text line `bom_dry_run: ...`): `staged` (STAGED imports not read yet) and
  `oldest_staged_age_seconds`, `running`, `stale_running` (a RUNNING `bom_import_dry_run` job run older than the
  runner lease, `dxf_jobs.RUNNER_POLICY.lease`, TECHNICAL DEFAULT 30 min), `retry_needed` (STAGED imports whose
  newest finished dry-run job run FAILED - a transient read error), `failed_24h` (imports FAILED in the last 24 h,
  by `failure_code`; permanent, not an alarm), `awaiting_decision` (PROPOSED column maps waiting for an
  engineering approver), `last_succeeded_at`, `lease_seconds`. Counts, ages and codes only - never a cell value,
  a file name or a hash.
- **Rahkaran item list** (`rahkaran_item_list_xlsx`, DEC-076): an applied source since 04.6
  (`SOURCE_APPLY_POLICIES`), so `import_health` lists it (apply failed / awaiting apply / open conflicts / last
  applied); a failed apply is the 02.7 reason `IMPORT_APPLY_FAILED` (`imports.rahkaran_item_list_xlsx`). The
  legacy BOM source (`legacy_bom_xlsx`) has no apply policy (apply closed, DEC-031) and is shown by `bom_dry_run`
  only.
- **PHASE_04 events**: `material` and `engineering` are families of `event_families` (zero when idle).

| Verdict | Reason code | Meaning / action |
|---|---|---|
| warn | `BOM_DRY_RUN_STALE` | a dry-run job run is RUNNING longer than the lease: the console process died mid-read (or is still reading a very large workbook); the import stays STAGED. Run `bom_import_dry_run <id>` again: it first finishes the stale job run FAILED `RUN_STALE` (04.7), then reads the workbook. 04.8 (REV-0471): the close is race-safe - a run is closed only if it is still RUNNING and older than the lease, re-checked under its row lock (`jobs.service.finish_stale`, `SKIP LOCKED`), so two concurrent runs close it once and neither fails |
| warn | `BOM_DRY_RUN_RETRY_NEEDED` | a STAGED import's newest dry run FAILED with a transient error (I/O, DB connection): fix the cause and run `bom_import_dry_run <id>` again - the same import resumes; a second success returns the same map |

Evidence: `backend/platform_core/tests/test_phase04_step7_ops.py`.

**Slow run swept as stale (04.8, REV-0471).** If a dry run was legitimately slower than the lease and a second
`bom_import_dry_run <id>` swept it meanwhile, the slow run does not record its result and does not raise: the
import's STAGED -> VALIDATED edge and the job run SUCCEEDED commit in one unit of work, so a swept run rolls its
recording back and returns `STAGED` with `failure_code` `RUN_STALE` (the console prints its JSON result with these values, no
error; the job run stays FAILED `RUN_STALE`). Action: none needed if the second run succeeded (it recorded the map); otherwise run
`bom_import_dry_run <id>` once more. If the slow run was overtaken by a second run that finished first, it returns
the winner's map (`already`). Invariant kept: every VALIDATED import has a SUCCEEDED dry-run job run (checked by
`ops/backup/drill_verify_phase04.py`). Evidence: `backend/platform_core/tests/test_phase04_step8_stale_sweep.py`.

### Runbook: PHASE_04 commands (TECHNICAL DEFAULT; IT confirms on staging)

| Command | Schedule | Retry | Failure handling |
|---|---|---|---|
| `manage.py import_rahkaran_items <path> --expected-sha256 <hash> --layout <layout.json> [--dry-run]` | on demand only (console, DEC-076 (a)): when the steward delivers a new Rahkaran item export; never on a timer | the apply retries transient DB failures (`APPLY_RETRY_POLICY`); the same file again is a no-op | the file **and the layout JSON** must be outside the repository (`PATH_INSIDE_REPOSITORY`), the file must match the intake hash, the layout is strict (`LAYOUT_INVALID`, never guessed); an encrypted export needs `ALEEKHAN_SRC_PASSWORD` in the environment (never an argument, never printed). Only the layout's columns are read (no price / supplier / stock column). A failed apply rolls back (`IMPORT_APPLY_FAILED`); run the same command again. A renamed code becomes a dispute, never an overwrite. Rahkaran stays read-only (source direction `READ_ONLY`, DB CHECK) |
| `manage.py bom_import_dry_run <bom_import_id>` | on demand (console) after a legacy BOM workbook was uploaded and scanned CLEAN | transient read errors: run again (`BOM_DRY_RUN_RETRY_NEEDED`); permanent errors FAIL the import with a stable `failure_code` | the dry run stages rows and proposes a column map; nothing is applied (`applyBomImport` stays `RULE_NOT_APPROVED`, DEC-031). An engineering approver confirms or rejects the map (maker != checker); the decided map is final |

Operator rule (unchanged): console imports run under the operator's own server account and as the runtime DB role
(`ops/db/roles_check.sh` runs a Rahkaran import, BOM / OPC approval, observations and a BOM dry run as that role).

## 05.6 additions (capacity solver worker scheduling, planning input freshness)

`run_capacity_solves` (05.4) had no schedule; 05.6 adds the worker entry point and its monitoring block.

- **Script** `ops/jobs/run_capacity_solves.sh [--status | --stale-only]`: one pass at a time per host (`flock -n` on
  `$ALEEKHAN_LOCK_DIR/aleekhan-capacity-solves.lock`; an overlapping start prints `{"skipped": "PASS_ALREADY_RUNNING"}`
  and exits 0), then `manage.py run_capacity_solves` (fail stale leases `RUN_STALE`, execute up to the worker batch of
  QUEUED runs). Exit 1 when a run of the pass FAILED; any other argument exits 2. Env `ALEEKHAN_APP_DIR`, `PYTHON`,
  `ALEEKHAN_LOCK_DIR`; the DB connection comes from the service environment only.
- **systemd templates** (TECHNICAL DEFAULT, every minute; IT confirms on staging): `ops/systemd/aleekhan-capacity-solves.{service,timer}`
  and `ops/systemd/aleekhan-outbox-dispatcher.{service,timer}` (the dispatcher delivers the planning input events).
- **`job_status` block `capacity_solve`** (`ops.monitoring.capacity_solve_health`): queued / running / stale runs, the
  oldest queued age, failed in 24 h, dead-lettered planning inputs, open repair needs. Counts and ages only.

| Verdict | Reason code | Meaning / action |
|---|---|---|
| warn | `CAPACITY_SOLVE_STALE` | a run is RUNNING longer than its lease: the worker died; the next pass fails it `RUN_STALE` - check the timer is active |
| warn | `CAPACITY_SOLVE_BACKLOG` | a run waits QUEUED longer than 15 min (`CAPACITY_QUEUE_BACKLOG_WARN`): the timer is not running or the batch is too small |
| warn | `PLANNING_INPUT_LOST` | an upstream event relevant to planning is dead-lettered: fix the cause and replay it (`replay_dead_letter`); until then freshness reads `INPUT_UNKNOWN` |

Evidence: `backend/platform_core/tests/test_phase05_integration.py` (job_status block, script `--status`, flock skip,
real pass, bad argument).


## 05.7 additions (lost planning input discarded, monitoring alias, solver DoS bounds)

- **Discard path of `PLANNING_INPUT_LOST` (REV-0560).** Two ways close a lost planning input:
  1. *replay* (IT or owner, `manage.py outbox_dead_letter replay ...`): the event is delivered, the signal becomes
     PROCESSED, freshness leaves `INPUT_UNKNOWN`;
  2. *discard* (owner only, `manage.py outbox_dead_letter discard ... --reason ...`; audited `platform.outbox.discard`
     with the reason): the owner states the event will never be delivered. The lost input is then **acknowledged**:
     it no longer counts in `planning_inputs_lost`, freshness leaves `INPUT_UNKNOWN` and `PLANNING_INPUT_LOST`
     clears. The business consequence stays with the planner: the `INPUT_DELIVERY_FAILED` repair need raised by the
     compensation stays OPEN (freshness `REPAIR_NEEDED`, page 31) until it is resolved (for example by a REPAIR
     scenario) or dismissed with a reason; the DEAD_LETTERED signal row stays (append-only evidence).
  Before discarding, check with the planner which order / serial / standard the event was about (`outbox_status`
  lists families only; the event id is in the dead-letter list of the console).
- **`capacity_solve_health(using=...)` (REV-0561)**: every count of the block, including the lost inputs, is read
  from the same database alias (`job_status --database`).
- **Solver DoS bounds** (TECHNICAL DEFAULTS, IT confirms on staging): horizon <= 92 days, time limit 1..300 s
  (default 30 s), one active run per scenario, per-principal rate limit on `startScenarioRun`, worker batch 5 per
  pass; the systemd template of the worker sets `MemoryMax=4G`, `CPUQuota=200%`, `TasksMax=64` - a pass killed by
  a limit leaves its run RUNNING; the next pass fails it `RUN_STALE` after the lease (`CAPACITY_SOLVE_STALE` meanwhile).
  A persistent `CAPACITY_SOLVE_BACKLOG` with many runs of one user: talk to the planning manager (the queue is
  audited per user); a per-user queue cap is a proposal in docs/security/PHASE_05_SECURITY_CHECKLIST.md section 0.

Evidence: `backend/platform_core/tests/test_phase05_step7_ops.py`.


## 06.7 additions (warehouse input consumer, Rahkaran stock import retries)

06.6 left the `job_status` block of the warehouse open; 06.7 adds it (command output only, `/admin/health` unchanged).

- **`job_status` block `warehouse_inputs`** (`ops.monitoring.warehouse_inputs_health`, plain SELECTs on the
  `--database` alias). Delivery side of the consumer `warehouse.material_inputs`: `undelivered` (its upstream event
  types not delivered yet), `retrying` (FAILED, will retry) with `max_attempts_retrying`, `dead_letters`,
  `lost_inputs` (dead-lettered, neither replayed nor discarded by the owner), `oldest_undelivered_age_seconds`,
  `open_input_needs` / `delivery_failed_needs` (the warehouse queue of page 49, counted only), `last_signal_at`.
  Import side (`import`): `failures_since_success` (give-up records `platform.integration.import_failed` of the
  `rahkaran_excel` source after its last success), `failures_24h` per machine error code (`SQLSTATE_40P01`, ...),
  `last_failed_at`, `last_failed_attempts`, `last_success_at`, `retry_max_attempts` (the TECHNICAL DEFAULT policy).
  A retry series that succeeded leaves no record (the batch is the evidence); only give-ups are visible. Counts,
  ages, attempts and codes only - no id, hash, item code or label.

| Verdict | Reason code | Meaning / action |
|---|---|---|
| warn | `WAREHOUSE_INPUT_LOST` | an upstream event of the warehouse consumer is dead-lettered: fix the cause and replay it (`outbox_dead_letter replay`), or the owner discards it with a reason; until then the freshness of page 49 reads `INPUT_UNKNOWN` and an `INPUT_DELIVERY_FAILED` input need is open |
| warn | `WAREHOUSE_INPUT_BACKLOG` | the oldest undelivered upstream event waits longer than 15 min (`WAREHOUSE_INPUT_BACKLOG_WARN`): the outbox dispatcher timer is not running or not keeping up |
| warn | `RAHKARAN_IMPORT_FAILED` | a Rahkaran stock import gave up after its retries (transient DB failure: deadlock / lock timeout / serialization) since the source's last success: the data officer retries the upload with the same Idempotency-Key once the database is healthy; nothing was written by the failed attempts |

- **REV-0661**: the give-up record survives the HTTP 503: it is written by its own unit of work after the request
  transaction rolled back (`phase06_import.import_failure_survives`), so a failed browser upload is visible here and in
  the freshness queue (`IMPORT_FAILED`). **REV-0662**: inside an outer transaction a serialization failure (40001) is
  not retried (one attempt, then 503); the client's retry runs at top level.

Evidence: `backend/platform_core/tests/test_phase06_step7_ops.py`.

## 11.6 additions (runners of PHASE_11, dead and slow runs, assistant)

PHASE_11 is not formally started. The units are templates; nothing is installed or enabled.

| Unit (`ops/systemd/aleekhan-*.{service,timer}`) | Command | Every |
|---|---|---|
| `rule-simulations` | `run_rule_simulations` | minute |
| `ai-requests` | `run_ai_requests` (assistant OFF: sends nothing, needs no provider) | minute |
| `ai-retention` | `run_ai_retention` (texts older than the approved 90 days, then the keys of finished months; DEC-137) | hour |
| `housekeeping-queued` | `run_housekeeping --queued` (dead runs, their repeats, waiting repeats) | minute |
| `housekeeping` | `run_housekeeping --all` | day, 02:30 |
| `dxf-extractions` | `run_dxf_extractions` (PHASE_03; it had no unit, REV-1191) | minute |
| `job-status` | `job_status --json --fail-on warn` (looks only) | 5 minutes |
| `outbox-status` | `outbox_status --json --fail-on warn` (looks only) | 5 minutes |
| `ai-key-copy` | `ops/backup/copy_ai_keys.py`, not a command of the program (`BACKUP_RESTORE.md` 12); before the first timer run once by hand with `--first-run` | hour |

**Who is told: nobody yet.** A warning makes `job-status`, `outbox-status` or `ai-key-copy` a failed unit (`systemctl --failed`, `journalctl -u ...`). IT connects its
own alarm, for example with `OnFailure=` in a drop-in file; no receiver is decided, and the program sends nothing.

All are `oneshot`, so a timer never starts a second pass beside the first. They have no time, memory or CPU limit, because such a limit
would stop a running job by force, and the employer wants safe stop only (DEC-024, 2026-12-30). The older units `capacity-solves` and
`outbox-dispatcher` do have limits; whether they stay was not on his card and is an open question.

**Repeats by the system.** A housekeeping run whose process died is repeated at most 3 times after the first run (employer, 2027-01-02 07:25 UTC, extension of DEC-139), 5, 10 and 20 minutes after the end
of the one before (technical defaults). A repeat by a person counts as one of the three. If the last one dies too, it stays `FAILED / RUN_STALE` on page 36 and `HOUSEKEEPING_FAILING` here, until a later run succeeds: look for the cause in the service log.

**`job_status`** has three more blocks, all counts, times and codes only: `runners`, `queues` (`housekeeping`, `rule_simulation`,
`ai_request`), `assistant`. `outbox_status` has `assistant` too. All reasons are `warn`; `--fail-on warn` exits 1.
**A new server therefore warns until every timer has run once** (every runner with a window has a unit; a test holds that). That is intended: a missing timer must not look healthy.

| Reason code | Meaning / action |
|---|---|
| `RUNNER_NEVER_SEEN` | a runner never ran: install and enable its timer |
| `RUNNER_SILENT` | no pass within its window (minute timers 15 min, retention 3 h, daily 26 h): check the timer |
| `RUNNER_LOST` | the last pass broke off and its process is gone, or it lost its database session and gave no sign since: read the service log; the next good pass clears it |
| `RUNNER_SLOW` | a pass gave no sign for 30 min but its process is alive: look at it. Nothing stops it |
| `HOUSEKEEPING_QUEUE_BACKLOG`, `RULE_SIMULATION_QUEUE_BACKLOG`, `AI_REQUEST_QUEUE_BACKLOG` | the oldest waiting run is older than 15 min: check the runner |
| `..._RUN_STALE` | the process of a run died; the next pass ends it. If the code stays, the runner is missing |
| `..._RUN_SLOW` | a run is over its time but alive: left alone |
| `AI_GATEWAY_COST_STOP` | the system stopped the assistant after an impossible cost report. **Tell the owner**: only he turns it on again, and the program sends him nothing |
| `AI_TEXTS_OVERDUE` | texts of the assistant are more than 3 h over their time: run `manage.py run_ai_retention`, check its timer |
| `AI_KEYS_OVERDUE` | the key of a month should have been destroyed more than 3 h ago (90 days after the end of the month, UTC), so texts in old backups can still be opened. Run `manage.py run_ai_retention` and read its numbers: `failed` = a text could not be deleted, clear that first; `keys_in_use` = a text still needs the key; `titles_closed` = that many titles of conversations in use do not open (damaged), so they could not be sealed again with the new key. Archive such a conversation; its key goes after its last question has expired (`BACKUP_RESTORE.md` 12) |
| `AI_KEY_STORE_UNUSABLE` | the key directory is missing, not mounted, not writable or open to others, it is not the one of this database (a month that the database knows is not there), or the key file of a kept text is damaged or open to others. No new key is made; with an unusable directory no text can be stored, read or sent, and no key destroyed. Check `ALEEKHAN_AI_KEY_DIR`, the mount, owner and mode 0700. Run `manage.py` as the user of the program: for another user, root too, the directory counts as foreign and this code appears. One bad or lost file: the table «A key that is damaged or lost» in `BACKUP_RESTORE.md` 12, with the way on when there is no copy (`--key-lost`, by a named person). **Never make a key by hand** |

**Exit code 1 of a runner** also means: a dead run could not be closed. It is counted in `failed`, named in the service log by id, and tried again at
the next pass; the other runs and the deletion go on. `run_ai_retention` also ends with 1 when the key directory, or a key that a living title needs, cannot be used
(`key_store_failed` = the number of such months, or 1 for the directory; the other months go on); the texts are deleted all the same.

`run_dxf_extractions` still judges a dead run by its start time (30 min). The timer never overlaps passes; do not start it by hand beside a running one.

An assistant that is OFF or was stopped by the owner is no reason.

**Backups.** The dumps of `BACKUP_RESTORE.md` (30 daily, 12 monthly) still hold the encrypted texts after 90 days. After a restore the
hourly pass deletes them again. Since 11.7 the key of a month is destroyed 90 days after its end, and then these dumps cannot be
opened any more (employer, 2026-12-24). `job_status` shows it under `assistant`: `keys_overdue`, `key_store`
(`NOT_NEEDED` while the assistant was never turned on and no directory is named, `OK`, `UNUSABLE`). The copy of the key directory is not watched by the program; its own unit fails with exit code 1.

Evidence: `test_phase11_integration.py` (killed and slow processes), `test_phase11_monitoring.py`, `test_phase11_events.py`.

## 11.7 additions (privacy of logs, load of the PHASE_11 jobs)

**Log of the program.** A failed question or simulation is logged with the type of the error and the places in the code, never with its text
(`test_phase11_step7_privacy.py` crashes an adapter on purpose and searches the log). The line names the record by id (`ai_request_id`, `simulation_id`; for a run that could not be closed
`run_kind` and `run_id`), so it can be found in the database.

**Log of PostgreSQL.** The program sends values inside the statement, and PostgreSQL's default settings write a **refused** statement
into its own log, with the value. That can be a value of a confidential (S2) dynamic field. Slow-statement logging does the
same for accepted ones. Texts of the assistant are sealed before they reach the statement. IT sets on every server, before real data:

```
log_min_error_statement = panic          # not the statement of an error; the error itself is still logged
log_error_verbosity = terse              # not the DETAIL line with the failing row
log_statement = none
log_min_duration_statement = -1          # measure slow statements with pg_stat_statements, it stores no values
log_parameter_max_length_on_error = 0
```

Measured on a cluster of its own (`reports/phase-11/step-7/logs/pg_server_log.log`): with the default settings the refused value is in the
log twice, with these settings never; the error itself stays visible in both. The setting is for the whole server, so it concerns every
phase; until it is set, the server log is as confidential as the database.

**Load** (`reports/phase-11/step-7/logs/perf_phase11.json`, one machine, synthetic): the hourly retention reads the table of questions once,
also when nothing is to delete, so its cost grows with all questions ever asked. The first run after a long stop deletes in batches of 500 and
can be broken off at any time. The project has no target for either.
