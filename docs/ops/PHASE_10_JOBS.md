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
- A pass (`manage.py run_phase10_jobs`) runs a job when it has not succeeded yet on this day, or when due records exist. Otherwise it
  writes nothing.
- `run_housekeeping --all` runs the three jobs as well. This is harmless: a second run finds nothing to do.
- Server switched off for some days: the first pass applies everything that is due, with the original start dates.

## Look
- `run_phase10_jobs --status`: due records, running and dead runs, failed attempts, time of the next attempt. Runs nothing.
- `job_status`: the jobs are in the list of housekeeping jobs and in the block `phase10_jobs`. Page 36 shows them too.

| Result of a pass | Meaning |
|---|---|
| `SUCCEEDED`, `NOTHING_DUE` | in order |
| `FAILED` | see the code below; exit code 1 |
| `WAITING_FOR_RETRY` | the last run failed; the waiting time is not over. The exit code is 0: watch `job_status` |
| `ALREADY_RUNNING` | another run is active, or it died less than 30 minutes ago (TD) |
| `CANCELLED` | somebody stopped it on page 36; it runs again after the waiting time |
| `NOT_RUN` | the job could not start, for example no database, or 1006 is not applied; exit code 1 |

| Code | Meaning | What to do |
|---|---|---|
| `PAY_SWEEP_INCOMPLETE`, `SWEEP_INCOMPLETE` | some records failed, all others are done | the log names their ids and the type of the error: `sweep ...: record <id> failed: <type>` |
| `JOB_FAILED` | the whole job failed | the log names the type of the error |
| `RUN_STALE` | the process died; the run was closed after 30 minutes | nothing; the next pass continues |

Reasons in `job_status`: `HOUSEKEEPING_FAILING` (the last run failed), `HOUSEKEEPING_OVERDUE` (no success for 26 hours: is the timer
running?), `PHASE10_JOB_STALE` (a dead run that no pass has closed yet: is the timer running?).

## Retry and recover
- Retry is automatic: after 5, 10, 20, 40, 80, 160 minutes, then every 4 hours (TD), without end. Records that are done are not touched
  again.
- To run at once after the cause is fixed: `manage.py run_housekeeping pay_effect_sweep`. It does not wait.
- Never write a pay record or a status by hand; the database refuses most of it and the audit would be missing.
- The logs, audit rows, events and job rows of these jobs hold ids, codes and counts, never a value or a name.
- A run stopped between creation and start stays `QUEUED`. It blocks nothing and can be cancelled on page 36.

## Rollback
Stop the timer first. `migrate platform_core 1005` removes the three job types and their runs; everything the jobs wrote stays. Without the
jobs, approved pay changes with a later start date do not take effect.
