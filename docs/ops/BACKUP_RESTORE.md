# Backup and restore (PHASE_00 / 00.7)

Decisions: **DEC-004** RPO 1 h / RTO 4 h, monthly restore drill. **DEC-045 A**: first drill in a local test
environment, repeated on staging once the in-company server exists (DEC-002/DEC-042, Ubuntu 24.04 + Docker
Compose). Acceptance case **OPS-01** ("backup restore drill: data and hash verified", minimum phase 12) - the
PHASE_00 drill proves the procedure early; it does not close OPS-01.

Everything marked TECHNICAL DEFAULT below is an engineering default, not an approved business rule; the
employer/IT confirm it before production (SECURITY_BASELINE 4: "backup RPO/RTO formally approved before
production").

## 1. What is backed up

| Item | How | Notes |
|---|---|---|
| PostgreSQL database (all platform tables, audit, outbox, integration staging) | `pg_dump -Fc` (logical, custom format) | one consistent snapshot per dump (MVCC); restore with `pg_restore --single-transaction --exit-on-error` |
| Point-in-time recovery for RPO 1 h | WAL archiving (`archive_mode=on`, `archive_command` to the backup volume) + a nightly base backup (`pg_basebackup`) | TECHNICAL DEFAULT design for staging/prod; not configured in PHASE_00 (no server yet) |
| Uploaded source files (later phases) | object storage / volume snapshot | not stored in PHASE_00 (only hashes, docs/integration/README.md) |
| Keys of the assistant's texts (`ALEEKHAN_AI_KEY_DIR`, PHASE_11) | **not here.** One copy on another machine, without history | never with the dumps, snapshots or server backup (section 12) |
| Configuration | deployment repo + secret store | secrets are never in backups of the repository |

## 2. Schedule and retention (TECHNICAL DEFAULT, to confirm with IT)

- Logical dump: hourly (meets RPO 1 h even without WAL archiving) - keep 48 hourly, 30 daily, 12 monthly.
- WAL archiving: continuous; base backup nightly; keep 7 days of WAL.
- Restore drill: monthly (DEC-004) with `ops/backup/drill.sh`-style verification against a copy of the
  latest real backup **on the staging server** (never on a developer machine: real data stays in the company).
- Monitor: backup job exit code + age of the newest backup file (alert if older than 90 minutes).

## 3. Encryption and integrity of backups (TECHNICAL DEFAULT)

- Every backup file gets a SHA-256 next to it (`<file>.sha256`); the drill re-verifies the hash before
  restoring.
- Encrypt at rest before the file leaves the database host: `age` (recommended: small, auditable, public-key
  recipients) or `gpg --encrypt` with the backup public key, e.g.
  `pg_dump -Fc ... | age -r <backup-public-key> > aleekhan-YYYYmmddHH.dump.age`.
  The private key is held offline by the employer/IT (not on the database server, never in Git).
- Backup volume: separate disk / host, write-only for the backup job, not mounted by the app containers.
- Backups contain personal and business data: same classification as the production database
  (SECURITY_BASELINE 2); restore tests with real data only on the staging server.

## 4. Restore procedure (production)

1. Declare the incident, stop writers: scale the web/worker containers to 0 (or maintenance mode).
2. Pick the backup (newest good, or point in time), verify `sha256sum -c <file>.sha256`, decrypt.
3. Restore into a NEW database (never over the damaged one): `createdb aleekhan_restore_<date>`;
   `pg_restore --single-transaction --exit-on-error -d aleekhan_restore_<date> <dump>`
   (PITR: restore the base backup + `recovery_target_time`).
4. Run `ops/db/grants.sql` (privileges for the app/readonly roles) and verify:
   `manage.py migrate --check`, `manage.py outbox_status`, row counts of key tables, audit triggers enabled
   (`pg_trigger.tgenabled = 'O'`), `/api/v1/health/ready` = ready.
5. Point the application at the restored database (rename databases or change `PGDATABASE`), start, smoke
   test, record the incident with times (RTO measurement) and the backup sha256.
6. Outbox: events that were PENDING at backup time are re-dispatched; consumers are idempotent (inbox,
   `docs/integration/README.md`), so duplicates are discarded.

## 5. The drill script (`ops/backup/drill.sh`)

```bash
set -a; . <test DB env file outside the repo>; set +a     # libpq env; password never printed
PG_BIN=<postgres 17 bin dir> bash ops/backup/drill.sh reports/phase-00/step-7/logs/drill
```

Throw-away databases `aleekhan_drill_src` / `aleekhan_drill_restored` (refuses other prefixes). Steps: migrate,
seed SYNTHETIC labelled rows through the real write path (`ops/backup/drill_seed.py`, refuses any database not
named `aleekhan_drill_*`), fingerprint every public table (row count + md5 of the ordered rows) plus triggers
and functions, `pg_dump -Fc`, sha256, drop the source, re-verify sha256, restore into a new database, compare
fingerprints, `migrate --check`, check the audit append-only trigger still rejects DELETE, read through the
application (`outbox_status`), drop everything. Output: `drill_report.json`, `drill_report.md`,
`fingerprint_before.txt`, `fingerprint_after.txt`, `fingerprint_diff.txt`. The dump itself lives in a temp
directory and is deleted (only its hash and size are reported).

**Limits of the PHASE_00 drill:** tiny synthetic dataset on the local portable PostgreSQL 17 (no Docker on the
work machine), so its timings prove the procedure, not production RTO; RPO is a property of the schedule/WAL
archiving above and is not demonstrated by one dump. Repeat on staging with production-sized data (PHASE_01/12).

## 6. PHASE_01 / 01.7 drill additions

- The seed (`ops/backup/drill_seed.py`) also writes one labelled row set in the PHASE_01 tables (user with a
  random credential that is never printed, org unit + position + holder, role assignment, task, approval
  request, document + stored object + revision (metadata only), housekeeping job runs with an audit integrity
  run, and one outbox event in the 0018 state DISCARDED).
- Extra checks after restore: PHASE_01 rows present, migrations `0011`-`0018` recorded, the audit hash chain
  verifies (`audit_chain.check_chain`), the application reads the restored DB through `job_status`.
- Throw-away names may also start with `test_aleekhan_drill` (`DRILL_PREFIX=test_aleekhan_drill`), so every
  database of the drill is a `test_*` database.
- Document bytes live on the encrypted volume, not in PostgreSQL: they are backed up with the volume snapshot
  (section 1); after a restore of the DB only, run `manage.py run_housekeeping document_orphan_cleanup` only
  if the volume is newer than the DB (bytes without a row older than 24 h are removed, audited) - never the
  other way round.
- Rollback rehearsal of the PHASE_01 migrations: docs/ops/ROLLBACK.md section 3a.

## 7. PHASE_02 / 02.7 drill additions

- The seed also writes a labelled PHASE_02 row set through the PHASE_02 engine and the Planning import (synthetic
  people / catalogue from `platform_core.devtools`, not the test package since 02.8 REV-0275): confirmed and released orders (serials from the gapless counter,
  serial snapshots, order versions), an applied quantity change request, CU- / SO- / CR- numbers
  (`platform_number_counter`), an APPLIED Planning import of a tiny synthetic workbook (staging rows, legacy
  codes, conflict items) and one Planning batch whose apply failed. `DRILL_SKIP_PHASE02=1` leaves them out.
- `ops/backup/drill_verify_phase02.py` (read-only, `[test_]aleekhan_drill_*` only, counts and booleans only)
  runs before the dump and after the restore: the issued serials are exactly `63001 .. next_value - 1` (no gap,
  no duplicate), confirmed lines and serials are paired one to one, snapshots are contiguous from version 1,
  every order has all its versions, every applied change request has its version, every issued year-format
  number has a counter row at or above it, the Planning batch is APPLIED with staging rows and codes, the failed
  apply is still visible. The counts must be identical before and after.
- Extra checks: migrations `0019`-`0028` recorded; `job_status` still reports `IMPORT_APPLY_FAILED`.
- Rollback rehearsal of the PHASE_02 migrations: docs/ops/ROLLBACK.md section 3b.

## 8. PHASE_03 / 03.7 drill additions

- The seed also writes a labelled PHASE_03 row set through the PHASE_03 engine and the server-side readers
  (synthetic workbooks / drawings from `platform_core.devtools`, written to a temporary directory outside the
  repository and deleted at once): an APPLIED die-tracker import (register rows with row number and formula flag,
  supply log, LEGACY code registry), a cliche book with one conflicting code (DISPUTED variants + one conflict), an
  ACTIVE die-code rule whose golden run read an APPLIED tracker batch (0037), two DXF extraction runs executed by
  the job runner (one SUCCEEDED with candidates, one FAILED) and the FAILED one re-queued as attempt 2 (DEC-073 (a),
  0038). `DRILL_SKIP_PHASE03=1` leaves them out; `DRILL_SKIP_PHASE03_RETRY=1` leaves out only the attempt 2.
- `ops/backup/drill_verify_phase03.py` (read-only, `[test_]aleekhan_drill_*` only, counts and booleans only) runs
  before the dump and after the restore: every SUCCEEDED run published exactly its `candidate_count` and has a
  SUCCEEDED `dxf_extraction` job run, every FAILED run has an error code and no candidate, the attempt chain is
  valid (attempt 1 without predecessor, attempt n continues a FAILED run of the same input with n - 1, at most 3,
  one re-queue per failed run), the tracker batch is APPLIED with register rows, LEGACY codes are 14 digits, the
  ACTIVE rule's golden batch is APPLIED with the rule's hash and nothing skipped, every OPEN cliche conflict has two
  DISPUTED variants. The counts must be identical before and after.
- Extra checks: migrations `0029`-`0038` recorded; `job_status` still sees the re-queued attempt
  (`dxf_extraction.queued = 1`).
- Rollback rehearsal of the PHASE_03 integration migrations: docs/ops/ROLLBACK.md section 3c.

## 9. PHASE_04 / 04.7 drill additions

- The seed also writes a labelled PHASE_04 row set through the PHASE_04 engine and the server-side readers
  (`platform_core.devtools.phase04_engine.seed_phase04`; synthetic workbooks written to a temporary directory
  outside the repository and deleted at once): an APPLIED Rahkaran item import (DEC-076, items with provenance),
  an APPROVED BOM (one root, lines resolved, maker != checker) and an APPROVED OPC (acyclic, shoe route
  confirmed), a COLLECTING time study with two observations and one correction (no operator identity, DEC-080),
  and a legacy BOM workbook read by the `bom_import_dry_run` job run (VALIDATED, one PROPOSED column map; never
  applied, DEC-031). `DRILL_SKIP_PHASE04=1` leaves the set out; `DRILL_SKIP_PHASE04_MAP=1` leaves the import
  STAGED (no dry run, no map); `DRILL_SKIP_PHASE04_V40_ROLES=1` assigns no v4.0 role.
- `ops/backup/drill_verify_phase04.py` (read-only, `[test_]aleekhan_drill_*` only, counts and booleans only) runs
  before the dump and after the restore: the Rahkaran source is read-only and applied, items have provenance, the
  APPROVED BOM has one root and complete lines, the APPROVED OPC is acyclic (recursive CTE), observations belong
  to their study and have no operator column, corrections are gapless, the legacy BOM source was never applied,
  every column map sits on a VALIDATED import whose staging batch has the import's SHA-256 and a SUCCEEDED
  dry-run job run, matrix v4.0 has 25 permissions and only `production_manager` publishes. The counts must be
  identical before and after (`VERIFY_EXPECT_MAP=0` when the seed has no map).
- Extra checks: migrations `0039`-`0045` recorded; `job_status` still sees the column map awaiting engineering's
  decision (`bom_dry_run.awaiting_decision = 1`).
- Rollback rehearsal of the PHASE_04 migrations: docs/ops/ROLLBACK.md section 3d.
- 04.8 (REV-0471): the invariant "every column map sits on a VALIDATED import ... with a SUCCEEDED dry-run job
  run" also holds when a slow dry run is swept as stale by a second run: the swept run rolls back its own recording
  (import stays STAGED, the run returns `failure_code` `RUN_STALE`, job run FAILED `RUN_STALE`); see
  docs/ops/JOB_MONITORING.md "Slow run swept as stale". A restored database may therefore show a STAGED import
  with a FAILED `RUN_STALE` job run and no map: run `bom_import_dry_run <id>` again (no data was lost).
- 04.8 (REV-0461): the 0045 reverse is refused while any `bom_import_dry_run` job run exists (ROLLBACK.md 3d).

## 10. PHASE_05 / 05.7 drill additions

- The seed also writes a labelled PHASE_05 row set through the PHASE_05 engine
  (`platform_core.devtools.phase05_engine.seed_phase05`; synthetic only, year 2030, no factory value): a released
  order of two lines, an APPROVED package / BOM / OPC with PUBLISHED synthetic standards and the package released,
  a line with an APPROVED calendar (maker != approver), a roster entry with a shift assignment and an APPROVED skill,
  a machine, a MONTH program version with a forecast line, a COMMIT_CANDIDATE run solved by the worker entry
  (`runs.execute_run`), approved by a second person and applied (COMMITTED version, TENTATIVE commitments), a
  planned absence, a planned service downtime, and - after draining the outbox - the planning input signals and the
  OPEN `ORDER_CHANGED` repair needs of a synthetic order change. `DRILL_SKIP_PHASE05=1` leaves the set out;
  `DRILL_SKIP_PHASE05_SIGNALS=1` does not drain the outbox (0050 tables empty); `DRILL_SKIP_PHASE05_V50_ROLES=1`
  assigns no role created by matrix v5.0 (the run is approved by `owner_admin`).
- `ops/backup/drill_verify_phase05.py` (read-only, `[test_]aleekhan_drill_*` only, counts and booleans only) runs
  before the dump and after the restore: one COMMITTED version from an approved, non-WHAT_IF run decided by another
  person; no WHAT_IF output committed; no two committed allocations of one resource / slot overlap; committed rows
  belong to their version; no FIRM commitment under a TECHNICAL_DEFAULT rule set; calendars and skills decided by
  another person; no HR / contact / reason column in the roster tables; signals point to outbox events; OPEN repair
  needs only on the COMMITTED version; matrix v5.0 = 29 permissions, apply held by `planning_officer` and
  `planning_manager` only; the `capacity_solve` job type exists. Counts identical before / after
  (`VERIFY_EXPECT_SIGNALS=0` when the seed did not drain the outbox).
- Extra checks: migrations `0046`-`0050` recorded; `job_status` reads the `capacity_solve` block after the restore
  (no queued run, no lost input, the open repair needs visible).
- Rollback rehearsal of the PHASE_05 migrations: docs/ops/ROLLBACK.md section 3e.

## 11. PHASE_06 / 06.7 drill additions

- The seed also writes a labelled PHASE_06 row set (`platform_core.devtools.phase06_engine.seed_phase06`; synthetic
  only, year 2030, no factory value): an APPLIED synthetic item import (PHASE_04 engine path), an import profile and
  a mapping revision proposed by a data integration officer and approved by a warehouse manager, a synthetic Rahkaran
  stock workbook imported through `import_stock_workbook_with_retry` (VALIDATED batch, raw cells - the price column
  mapped `IGNORED_SENSITIVE` is never stored -, staging rows, a STAGED snapshot, a conflict item for the code that is
  not in the master), a location tree created through the engine, two received lots (the receipt operation is gated
  by DEC-017: builder ledger rows, the 0052 triggers post the balances), a move and a QA hold through the engine, a
  blind cycle count approved by another person (one `COUNT_ADJUSTMENT_OUT` entry) and - after draining the outbox -
  the warehouse input signals of the 06.6 consumer. `DRILL_SKIP_PHASE06=1` leaves the set out;
  `DRILL_SKIP_PHASE06_SIGNALS=1` does not drain the outbox; `DRILL_SKIP_PHASE06_V60_ROLES=1` writes builder rows only
  (no v6.0 role holder); `DRILL_WAREHOUSE_CONSUMER=0` drains the PHASE_05 seed without the warehouse consumer.
- `ops/backup/drill_verify_phase06.py` (read-only, `[test_]aleekhan_drill_*` only, counts and booleans only) runs
  before the dump and after the restore: every lot balance equals its ledger sum; no negative stock, no reservation
  beyond stock; the Rahkaran sources are READ_ONLY; one Rahkaran batch per file hash and every snapshot of a
  VALIDATED batch; raw cells kept while no cell carries the price header; APPROVED profile revisions and counts
  decided by another person; input signals point to outbox events and needs to signals; matrix v6.0 = 37
  permissions, the five WITHHELD permissions granted to nobody, no warehouse role releases a QA hold. Counts
  identical before / after (`VERIFY_EXPECT_SIGNALS=0`, `VERIFY_SCOPE=stock` for builder-only seeds).
- Extra checks: migrations `0051`-`0059` recorded; `job_status` reads the `warehouse_inputs` block after the restore
  (no lost input, no import failure).
- Rollback rehearsal of the PHASE_06 migrations: docs/ops/ROLLBACK.md section 3f.

## 12. PHASE_11 / 11.7 (preparatory; the phase is not formally started)

### What the drill adds

- The seed also writes one PHASE_11 life through the engine (`ops/backup/drill_phase11.py`, `DRILL_PHASE11=1`; synthetic
  only): a rule and a form layout published and put back by a second person, a field retired by two people, field values of class S1 and S2, a
  simulation and a question of the assistant run by their own commands (scripted test provider, nothing is sent), a note, a secret of the second factor.
  Open decisions are opened in the process of that script only, never in the program.
- `ops/backup/drill_verify_phase11.py` runs before the dump and after the restore (read-only, counts and booleans only):
  every publication by a person who is no author, one publication per scope, golden cases, every text sealed with a named
  key, a deleted text leaves nothing, an answer has a source, spending within the ceiling, the switch ON only with its
  decisions, a field retired and a tool allowed by two people, and every guard of `ops/backup/phase11_guards.txt` present and
  enabled. A missing guard is named under `broken_guards` and the drill fails. After a change of the PHASE_11 migrations the list is
  written again (`drill_verify_phase11.py --guards`); a test compares it with the migrated database.
- Migrations `1101`-`1104` are recorded, row counts are identical.
- The plain text of the dump holds **no text of the assistant, no data key and no key of a month** (searched as text, hex, base64 and base64url, with and without padding; the scan first proves that it finds each spelling).
- The key of the month is destroyed by `run_ai_retention` with the clock ahead, and **the same dump is restored a second time**: no text opens,
  every list names them, the second factor still opens with the data key, and the retention deletes the closed texts.

### Three things that never lie together: the dump, the data keys, the key directory

| What | Opens | Where | Copy |
|---|---|---|---|
| dump | nothing alone | backup volume | 48 hourly, 30 daily, 12 monthly (section 2) |
| data keys (`ALEEKHAN_DATA_KEYS`) | MFA secrets, stored files | secret store of the server | in another place; an old key stays as long as a dump that uses it |
| **key directory** (`ALEEKHAN_AI_KEY_DIR`), one key per month | the texts of the assistant (title, question, sent question, references, answer, note) | its own directory on the server, mode 0700, user of the program | **exactly one, always the present state, no history** (below) |

The database knows only the **name** of a key (`ai-2026-12`). The drill proves each side: without the directory, or with other keys of
the same names, the restored texts stay closed; with it they open. The data keys do not open them, and the key
directory does not open MFA secrets or files. Whoever loses one of the two loses what it seals, also with a perfect dump.

- **Not sealed**, so readable in every dump: values of dynamic fields (S1 **and S2**), customer data, orders, reasons typed by
  people. For them only the encryption of the backup file itself helps (section 3). It is not set up yet (CARRIED OPEN).

### After a restore, before people work again

A restored database has the state of the moment of the backup. For PHASE_11 that means:

1. Turn the assistant off (`disableAiGateway`; the owner). The backup may be from a time when it was on.
2. Run `manage.py run_ai_retention`: texts whose 90 days ended since the backup are back. The drill measures exactly this.
3. Compare the tool permissions and the roles with the list the owner keeps: a permission that was revoked **after** the backup is
   active again.
4. The cost counter is the old one too. What was spent after the backup is known only to the provider: compare with its account
   before the owner turns the assistant on again.
5. Rules and layouts published after the backup are gone: publish them again, by two people.

### Texts older than 90 days in older backups: a key per month, destroyed (option B)

**Decided by the employer, 2026-12-24 04:37 UTC (extension of DEC-137): «بله، با کلید جداگانه».** Every month has its own key; once it is
destroyed, the old texts in backups cannot be read either. Built in 11.7. The other options (A accept and say so, C leave the assistant
out of the monthly dumps, D keep no dump longer than 90 days) were not chosen and are not built.

**How long exactly.** A month is a calendar month **in UTC**. Its key is destroyed 90 days after the month has ended, because its last text
may be from the last day. Example: the key of December goes on 31 March. In the running system a text is deleted after 90 days; **in an
old backup it can be opened until its key is gone, so up to 31 days longer** (a text of 1 December: deleted on 1 March, closed for good on
31 March).

**What the program does.** The key is made with the first text of the month. `run_ai_retention` (hourly) deletes the texts, then destroys
a key only if all of this is true: the month is over, 90 days have passed since its end, no row in the database has a text under
it, and this pass could delete every text it had to. The destruction is in the audit (`platform.ai_retention.destroy_key`), with the
name of the key only. An empty file `ai-YYYY-MM.destroyed` stays, so the name never gets a new key. It holds nothing secret; leave it.

**A long conversation.** A title lives as long as a question of its conversation, which can be longer than the key of its month. When that
key is due, the same pass first seals every title that is still in use again, with the key of today; then the old key goes. The title stays
readable in the program, the old copy of it in a backup does not. The audit notes how many titles, never which text
(`platform.ai_retention.reseal_titles`). The database allows this one change of a stored title only: title and key name together, to a later
month, nothing else (`phase11_ai_title_guard`, migration 1102). A title that does not open (damaged) is left as it is and stops no other
one, but **its key stays**, and with it every text of that month in old backups: `titles_closed` and `keys_in_use` in the output of the
command, `AI_KEYS_OVERDUE` in the monitoring. It ends when the last question of that
conversation has expired: archive it, so nobody asks a new one.

#### The key directory: what IT does

1. An own small **encrypted** volume (LUKS). **Not** in: snapshots of the volume or of the virtual machine, the backup of the
   whole server, the backup volume of the dumps, a versioned or synchronised cloud folder. One forgotten copy opens the old texts
   again; the drill shows that on purpose.
2. The mount point must be **useless while the volume is not mounted**, and the volume gets its owner **after** mounting:

   ```bash
   # one chain on purpose: if the mount fails, the bare mount point must not become usable (REV-1232)
   install -d -m 0000 -o root -g root /var/lib/aleekhan/ai-keys &&
     mount /var/lib/aleekhan/ai-keys &&
     chown aleekhan:aleekhan /var/lib/aleekhan/ai-keys &&
     chmod 0700 /var/lib/aleekhan/ai-keys
   ```

   Then `ALEEKHAN_AI_KEY_DIR=/var/lib/aleekhan/ai-keys` in `/etc/aleekhan/app.env`. Web and all timers run as the same user. The program
   refuses a directory that is missing, a link, open to others, not writable, or inside the stored files; then no text is stored and the
   assistant cannot be turned on. Second barrier: while a month that the database knows is not in the directory, the
   program makes **no new key** and reports `AI_KEY_STORE_UNUSABLE`. That holds for destroyed months too: their `.destroyed` files must be there. Only on a server that never stored a text is an empty directory right,
   so check the mount before the first use.
3. **One copy on another machine**, not the one with the dumps. Without a copy, a dead disk closes all texts of the last months.
   The copy is a directory of that machine, mounted here (NFS or sshfs over an encrypted connection), mode 0700, on an encrypted volume of its own,
   without history, snapshot or backup. **Once, by hand, with both volumes mounted and looked at**, connect the two:
   `copy_ai_keys.py --first-run <key directory> <copy>`, with the paths of the command below. It writes the same `copy-id` file (a random word, no secret) into both, and into the copy also `copy-machine`,
   a hash of the machine id of this server. Then every hour, after
   `run_ai_retention`:

   ```bash
   # as root of the server; template ops/systemd/aleekhan-ai-key-copy.{service,timer}
   python3 /opt/aleekhan/ops/backup/copy_ai_keys.py /var/lib/aleekhan/ai-keys /mnt/aleekhan-ai-key-copy
   ```

   **Do not use `rsync --delete` or another mirror instead** (REV-1231): it would delete the good copy of a key that has just been lost here, or
   replace it by a damaged one. The script deletes a key in the copy only when its `.destroyed` file is here, copies only whole keys (32 bytes),
   and never replaces a good key by another one. It changes **nothing** while one of the two is not mounted, or while the two do not carry the same
   `copy-id` (REV-1243): then it is the directory of another server, or an empty one after a loss. `--first-run` is refused for a
   copy that is connected already, and for one that holds keys of which none is the same here. Exit code 1 means: read its line, then the table below.

   **A test server, staging or any other machine that was filled from the real key directory or its copy: delete the file `copy-id` there first, and
   never mount the real copy on it** (REV-1253). It carries the same `copy-id`, so that file does not tell it from the real server. The script also
   refuses because of `copy-machine`, but a cloned machine that kept its machine id (`/etc/machine-id`) passes, and `--first-run` by hand
   would connect it: then a key that is destroyed on the test server later is deleted from the real copy. `--first-run` stops only if a key would leave the copy
   at once, because it is already destroyed here (REV-1262).

   | In `faults` | Meaning |
   |---|---|
   | `DAMAGED_ON_THE_SERVER` | the file here is no whole key; a good one in the copy was kept |
   | `MISSING_ON_THE_SERVER` | the copy has a key or a `.destroyed` file that is not here; it was kept |
   | `DESTROYED_IN_THE_COPY` | an old copy brought a destroyed key back here; it was not copied |
   | `ANOTHER_KEY_IN_THE_COPY` | two different keys of one month. The run stopped before it copied or removed anything, for all months. Change nothing; find out which one opens the texts |
   | `UNREADABLE_IN_THE_COPY` | the file in the copy cannot be opened (rights, disk, no plain file). It may be a good key, so it was not replaced. Repair the volume of the copy, never the file here |
   | `NOT_WRITTEN` | the copy could not be written |

   Watch the exit code: a copy that is one day behind keeps destroyed keys one day longer. The program does not watch it. Run the
   script once by hand before real data. It was tested with real directories, but not with a real mount of another machine.
4. **Never** delete, rename or make a key by hand. The two repairs below are the only exceptions.

#### A key that is damaged or lost

The months go on independently: one bad file does not stop the destruction of the others, and a bad file that no text needs is destroyed
when it is due, like a good one. Look at the directory **as the user of the program**, the mount first.

**Every repair starts by stopping the two timers**, and ends by starting them again after `run_ai_retention` ended with exit code 0:

```bash
systemctl stop aleekhan-ai-key-copy.timer aleekhan-ai-retention.timer
```

| Found | Do |
|---|---|
| volume not mounted, wrong directory | mount it. Nothing else; no text and no key is lost |
| a file is open to others or has another owner | `chown aleekhan:aleekhan` and `chmod 0600` for this file. Find out who could read it |
| a `.destroyed` file is missing | bring it back from the copy; it is empty. No copy: the last line |
| the script says that the key directory has no `copy-id` | is it the right volume, with its keys? Then bring the file `copy-id` back from the copy. If it is empty: the last lines of "After a restore" |
| this server is new and takes over (the script speaks of another server) | first be sure that it is not a test server. The old one is off for good; bring the key directory back, then once `--first-run`, before `run_ai_retention` runs |
| `--first-run` says that a key of the copy is destroyed in this directory | on a test server: unmount the copy. On the real server, only if that month was really destroyed (audit `platform.ai_retention.destroy_key`): put an empty file `ai-YYYY-MM.destroyed` into the copy by hand, then `--first-run` again |
| the copy is lost or on a new disk | mount the new empty volume, then once `--first-run`; it takes over the `copy-id` of the server |
| a file is damaged (not 32 bytes), or missing without a `.destroyed` file | bring **this file** back from the copy, same name, owner `aleekhan`, 0600 |
| the same, and there is **no good copy** | `manage.py run_ai_retention --key-lost ai-YYYY-MM --user <username> --reason "..."` for each month |

`--key-lost` is final, so it is done by a person: `--user` is an active user with the role `owner_admin` or `it_ops`, and the audit names him. If the month
is not missed, the refusal names the months that are. It writes the `.destroyed` file and an audit record (`platform.ai_retention.declare_key_lost`, with the reason), removes a
damaged file, and lets the program make new keys again. The texts of that month stay closed; their rows are deleted after their 90 days. The
program refuses it for a key that can be read, for a wrong owner or mode, and for a month it does not miss. It cannot know whether the volume is
only not mounted: check that first. If it was said by mistake while the volume was away, nothing is lost: after mounting, the key opens its texts, and
if the file is really damaged later, the command works again. If it was the key of the **running** month, new texts can be stored from the next month (UTC) on.

**What «destroyed» does not mean.** The program removes the file. It does not overwrite the blocks on the disk, and it could not promise
that: an SSD writes to other cells, and some file systems and storage systems keep old blocks. Somebody with the raw disk
could find the 32 bytes. That is why the volume must be encrypted, must have no snapshot, and should pass deleted blocks on to the disk
(`fstrim.timer`). When a disk leaves the company, its LUKS header is wiped (`cryptsetup erase`) or the disk is destroyed. The same
holds for the machine with the copy.

**What the backup scripts do.** Only `copy_ai_keys.py` copies the key directory, and only to the place named to it: `drill.sh` dumps the database only, and
there is no production backup job yet. Whoever writes that job must keep step 2.

#### After a restore

| Situation | What happens | What to do |
|---|---|---|
| older dump beside the present key directory | texts whose key is gone do not open. Lists work: a title or note says «متن باز نمی‌شود: کلید آن دیگر وجود ندارد» (a damaged key file, which may come back from the copy: «متن فعلاً باز نمی‌شود: فایل کلید آن خراب است»), a question looks like a deleted one. Its sources are hidden, it cannot be confirmed, and the runner never sends it (`AI_TEXT_KEY_MISSING`). `AI_TEXTS_OVERDUE` can show until the next line is done | `manage.py run_ai_retention`: deletes these rows' texts and records the destruction again, as `late` |
| the dump is from before the assistant was first turned on | no period is entered in it. The approved 90 days count: keys are destroyed when due, not earlier, and `AI_KEYS_OVERDUE` works | nothing |
| the dump lacks the newest rows | nothing is destroyed early: the time decides first, not the rows | nothing |
| key directory lost too | stop both timers, then bring back the whole copy, the `.destroyed` files and `copy-id` too (owner, 0700, files 0600) | without a copy: new directory, `--first-run` with an empty copy, then `--key-lost` for each month the program misses (above). Texts stay closed, no new text can be stored **in the same month** (a lost key is never replaced by another one of its name) |
| an old copy brought a destroyed key back | not used where its `.destroyed` file is there; the next pass destroys it again and records it | check why an old copy existed |
| a row names a data key of the server (from before 11.7) | does not open, is deleted after 90 days | there are no real ones; the assistant was never on |

With this, the texts of the last three to four months are in the backups and can be opened; that is what a backup is for.
