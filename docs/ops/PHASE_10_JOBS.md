# PHASE_10 scheduled jobs: runbook (step 10.6)

To be merged into `JOB_MONITORING.md` when PHASE_10 is merged. Times marked TD are technical defaults; IT confirms them.

| Job type | What it does | One transaction per |
|---|---|---|
| `pay_effect_sweep` | writes the pay record of every approved change whose start date has come | person |
| `certificate_expiry_sweep` | VALID certificates after their last valid day become EXPIRED | certificate |
| `quote_expiry_sweep` | ISSUED quote revisions after their last valid day become EXPIRED | revision |

The day is the date in Tehran. The last valid day still counts as valid. The jobs run as the system, need no permission and decide
nothing: a pay change was approved by three people before, and the pay value is copied encrypted, never read.

## Run
- Timer: `ops/systemd/aleekhan-phase10-jobs.timer` calls `ops/jobs/run_phase10_jobs.sh` every 5 minutes (TD).
- A pass (`manage.py run_phase10_jobs`) runs a job when due records are ready, or when it has not succeeded yet on this day. Otherwise it
  writes nothing.
- `run_housekeeping --all` runs the three jobs as well. This is harmless: a second run finds nothing to do.
- Server switched off for some days: the first pass applies everything that is due, with the original start dates.

## Look
- `run_phase10_jobs --status`: due records, how many of them failed and how many wait, running and dead runs, time of the next attempt. Runs nothing.
- `job_status`: the jobs are in the list of housekeeping jobs and in the block `phase10_jobs`. Page 36 shows them too.

| Result of a pass | Meaning |
|---|---|
| `SUCCEEDED`, `NOTHING_DUE` | in order |
| `FAILED` | see the code below; exit code 1 |
| `WAITING_FOR_RETRY` | all due records failed before and their waiting time is not over, or the last run failed as a whole. The exit code is 0: watch `job_status` |
| `ALREADY_RUNNING` | another run is active, or it died less than 30 minutes ago (TD) |
| `CANCELLED` | somebody stopped it on page 36; it runs again after the waiting time |
| `NOT_RUN` | the job could not start, for example no database, or 1006 is not applied; exit code 1 |

| Code | Meaning | What to do |
|---|---|---|
| `PAY_SWEEP_INCOMPLETE`, `SWEEP_INCOMPLETE` | some records failed, all others are done | the log names their ids and the type of the error: `sweep ...: record <id> failed: <type>` |
| `JOB_FAILED` | the whole job failed | the log names the type of the error |
| `RUN_STALE` | the process died; the run was closed after 30 minutes | nothing; the next pass continues |

Reasons in `job_status`: `HOUSEKEEPING_FAILING` (the last run failed), `HOUSEKEEPING_OVERDUE` (no success for 26 hours: is the timer
running?), `PHASE10_JOB_STALE` (a dead run that no pass has closed yet: is the timer running?), `PHASE10_JOB_FAILING` (due records that failed,
whatever run came later), `PHASE10_JOB_NOT_STARTED` (records are ready, it is after 01:00 in Tehran (TD) and no run started since
midnight: the timer is stopped).

- When the timer stops during the day, after a run of that day, no reason appears before 01:00 of the next day. Look at `pending`
  minus `waiting`: above 0 for longer than some minutes means that nothing runs.
- `pending: null` = this database role may not read the due records (the read-only role). It does not mean "nothing due": ask with the
  application role.
- A record that kills the whole process each time (not only an error) leaves no failure of its own: the runs end `RUN_STALE`, the job
  waits longer each time, and the records after it wait too. Look for the last record in the audit before the run ended.
- While an approved pay change is due but not applied, a labour rate run of that person's group is refused (`LABOUR_DATA_PENDING`).

## Retry and recover
- Every failed record has its own waiting time; all others are handled at the next pass. While one is left, each run ends FAILED
  (`PHASE10_JOB_FAILING`). Only a run that failed as a whole, was cancelled or died makes the job wait.
- Retry is automatic: after 5, 10, 20, 40, 80, 160 minutes, then every 4 hours (TD), without end. Records that are done are not touched
  again.
- To run at once after the cause is fixed: `manage.py run_housekeeping pay_effect_sweep`. It tries every due record, also a waiting one.
- A change whose cancellation nobody decided before its start date takes effect; the cancellation then says LAPSED (10.3m).
- Never write a pay record or a status by hand; the database refuses most of it and the audit would be missing.
- The logs, audit rows, events and job rows of these jobs hold ids, codes and counts, never a value or a name.
- A run stopped between creation and start stays `QUEUED`. It blocks nothing and can be cancelled on page 36.

## Labour rate runs and other writes
A run calculates before it takes the write lock (10.3e); other writes wait only while it is stored. Measured with 300 people: a run takes
0.5 s with groups of 30 and about 5 s with groups of 60, another write waited 0.25 s at most (`reports/phase-10/step-3e/logs/perf_after.json`).

| Answer | Meaning | What to do |
|---|---|---|
| `LABOUR_RUN_BUSY` | another run is calculating | send it again after some seconds |
| `LABOUR_DATA_CHANGED` | group, pay, calendar or an earlier run changed meanwhile | send it again |
| `LABOUR_RUN_TIME_LIMIT` | more than 20 s (technical default); nothing was stored | try at a quiet hour; if it comes again, tell the developers: the limit is in the code |
| 429 | more than 6 runs a minute by one person (`ALEEKHAN_RATE_LABOUR_RUN`) | wait a minute |

## Backup and restore of pay
- **The keys are not in the backup.** Without the key that a row names (`salary_value_key_ref`) its pay is lost for good. Keep every key of
  `ALEEKHAN_DATA_KEYS` that a row names, old ones too, in the secret store and in a second place, apart from the database backups.
  Names in use: `SELECT DISTINCT salary_value_key_ref FROM hr_pay_record UNION SELECT DISTINCT proposed_salary_value_key_ref FROM
  hr_pay_change_request`.
- After a restore, read the pay of one person on the page (it is logged). A wrong or missing key gives an error, never a wrong value.
- Whoever has a backup **and** the keys can read all pay.
- The dump is taken by the backup role (`ops/db/backup_role.sql`); the read-only role cannot.
- Rehearsal: `ops/backup/phase10_drill.sh <output-dir>` on throw-away databases (needs `PGHOST`, `PGPORT`, `PGUSER`, `PYTHON`).

## Rollback
**Take a backup first, every time.** A way back that stops in the middle has already undone the steps before, and some of these drop columns: the label "estimated time" of every estimate (1011) and the
operation of a time line (1014) do not come back when you migrate forward again. Once a deputy of the production manager or the owner was ever named this is the ordinary case: every way back to 1009 or further then
stops only at 1010 (REV-1567).

With PHASE_10 rows the rollback stops by itself; no row is lost (1011 drops the label of estimated times, 1014 the operation of a time line) and `migrate` leads back to the newest version:

| Stops at | While there is | Message |
|---|---|---|
| 1015 (nothing is undone yet) | another role holds the right of a deputy (the message names it: take the right from that role first) | `PHASE10_DEPUTY_ROLLBACK_REFUSED` |
| 1014 (1015 is already undone) | an estimate uses the time of a style group | `PHASE10_GROUP_TIME_ROLLBACK_REFUSED` |
| 1013 (1015 and 1014 are already undone) | somebody is or was the deputy of the HR manager | `PHASE10_DEPUTY_ROLLBACK_REFUSED` |
| 1012 (1015 to 1013 are already undone) | a cancellation of a pay change | `PHASE10_CANCELLATION_ROLLBACK_REFUSED` |
| 1010 | somebody is or was the deputy of the production manager or the owner; 1015 to 1011 are already undone: **the labels of estimated times are gone** | `PHASE10_DEPUTY_ROLLBACK_REFUSED` |
| 1005 (1006 is already undone: **the jobs are gone**) | a labour rate run or an overhead line | `PHASE10_LABOUR_ROLLBACK_REFUSED` |
| 1004 | a person with a new role | `PHASE10_MATRIX_ROLLBACK_REFUSED` |
| 1003 | any row of the phase | `PHASE10_ROLLBACK_REFUSED` |

So a used PHASE_10 goes back only by restoring a backup from before. After a refused rollback run `migrate` at once: until then no approved
pay change takes effect.

Stop the timer first. `migrate platform_core 1005` removes the three job types and their runs; everything the jobs wrote stays. Without the
jobs, approved pay changes with a later start date do not take effect, and
labour rate runs of their groups are refused from that date on. With the new code on 1005, `run_housekeeping --all` ends with an error at
the first PHASE_10 type; the earlier types have run by then.
