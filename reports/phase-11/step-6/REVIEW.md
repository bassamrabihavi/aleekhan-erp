VERDICT: PASS

(advisory; PHASE_11 is not formally started, so this is no formal step status and no Gate)

PHASE/STEP: PHASE_11 / 11.6 Integration, preparatory part. COMMIT: 7ff3578 (base 54d0ec9; report commit f7e5d8e)
REVIEWED: 2026-12-24, in the worktree /tmp/wt11, PostgreSQL 127.0.0.1:5433. My own test files were temporary and are removed; my databases and roles are dropped.

## CHECKS
- R01 scope ✔: `git diff --name-only 54d0ec9 HEAD`: no `handoff/`, migration, status file or contract file. Items not built are listed in REPORT section 4.
- R02 no invented rule ✔ with a question: lease, pauses, number of repeats and timers are marked TECHNICAL DEFAULT. The automatic repeat (`recovery.py:79`) is put to the employer in REPORT section 6.
- R03/R04 data integrity ✔: own runs with real processes, see below.
- R05 tests ✔: re-run `test_phase11_integration.py`, `_monitoring.py`, `_events.py` = 62 passed (24 + 35 + 3). ruff, format and mypy clean (600 files). The other groups of the report were not re-run; their logs were not all checked.
- R06/R08 permissions ✔: no new permission, grant or endpoint. All five timer commands ran under a role holding only `grants.sql`, exit 0, and did their work. This closes the gap "not run as the least-privilege role" of REPORT section 4 for these commands (not for running a question or a simulation).
- R07 UI n/a: four label texts in `labels11.ts`; no screenshots made (stated in the report).
- R09 module ownership ✔: jobs of other modules are filtered out (`recovery.py:47`, `:82`).
- R10 audit/outbox ✔: one event per effect in the crash cases whose events I read; payload = ids, state, reason code.
- R11 rollback ✔: no migration, no data; revert is enough (by reading).
- R12 privacy ✔: event payloads and command output have codes, counts and times only. No secret found in the diff by a text search.
- R13 operations ✔ with REV-1191 to REV-1194.
- R14 n/a: the employer, at the Gate.

## OWN CASES
| Case | Result |
|---|---|
| Unit of work rolled back while the run lock is held | lock kept; free after the end; nested use on one connection also right |
| Database session of a real `run_housekeeping` process ended from outside | process exits 1, run stays RUNNING, one sweep closes it, events QUEUED, RUNNING, FAILED |
| Connection lost inside a batch, error passed on | FAILED / JOB_FAILED once |
| Connection lost inside a batch, error swallowed, sweep with lease 0 | closed once as RUN_STALE; the late runner stops at its checkpoint and changes nothing |
| Connection lost inside a tool of a question, sweep with lease 0, then more passes | one message sent in all, charged once, reservation back to 0, one `finished` event |
| Connection lost while the provider works | the test's assertions hold: one message sent, reservation back to 0 |
| Three dead runs, three `--queued` processes at once, twice | 3 closed, 3 repeated, 3 done; 6 runs in all |
| Retention: answered (with note), refused, failed, cancelled, unconfirmed, waiting, dead RUNNING, live RUNNING, empty conversation, mixed conversation; assistant ON and stopped | everything over 90 days deleted, with notes and placeholders; the 89.9-day question and its title kept; the live one kept and reported as AI_TEXTS_OVERDUE + RUN_SLOW, deleted after it ended |
| Exit codes | `job_status --fail-on warn` = 1 with reasons; `outbox_status` warn and critical = 0 when healthy |

- Clock: leases and pauses use the database clock (`statement_timestamp()`), not the host clock.
- Units: read only. All are templates; no install or enable command is in the diff. With the assistant OFF the two assistant commands send nothing (repository test re-run).
- Not tried: a real systemd, a database failover, a pooler, real provider traffic, a dead simulation beyond the repository test.

## ISSUES
None is P0 or P1.

- REV-1191 [P2] `backend/platform_core/ops/health.py:232` (with `ops/heartbeat.py:50`) — `job_status --fail-on warn` can no longer reach exit 0 with the shipped units: `run_dxf_extractions` has a silence window but no unit, so `RUNNER_NEVER_SEEN` stays. `docs/ops/JOB_MONITORING.md` says the warning ends when "every timer has run once". An alarm that is always on hides new ones. — repro: one good heartbeat for every other timed runner and a good run of all housekeeping jobs, then `job_status --fail-on warn` = exit 1, `RUNNER_NEVER_SEEN`. — expected: a unit template for the drawing runner (with its module), or say in the operations document that the warning stays until IT adds one. Before the timers are installed. — regression test: every runner with a window has a unit, or is a named exception that does not raise the alarm.
- REV-1192 [P3] `backend/platform_core/ai/retention.py:73` — `purge_all` runs `sweep()` first and unprotected. One question that cannot be closed stops the whole deletion, every hour. `AI_TEXTS_OVERDUE` shows it after 3 hours. No natural trigger was found. The same pattern is in `ai/runner.py:131` and `jobs/recovery.py:51`, against "One bad run does not stop the queue" (engine notes, section 11). — repro: a dead RUNNING question whose booking raises (injected) and a 91-day-old unconfirmed question: the purge aborts, the old text stays. — expected: a failure of one row is logged and the rest goes on; exit code 1. — regression test: yes.
- REV-1193 [P3] `backend/platform_core/ops/liveness.py:42` — after a lost connection inside a transaction Django opens a new session, and the process works on without its locks. A live run can then be closed after its lease, and its runner is shown as `RUNNER_LOST` ("its process is gone"). No double effect was found: the late runner stops at the next check. REPORT section 1 and the engine notes say "never touched"; only the module text names the exception. — repro: end the session inside `transaction.atomic()`, then read `runner_states` one hour ahead: `lost=True` in a live process. — expected: name the exception in the engine notes and under `RUNNER_LOST`, or stop at the next checkpoint when the lock is gone. — regression test: if the code changes.
- REV-1194 [P3] `backend/platform_core/rules/simulation.py:168` — `fail_stale` also counts a run that another sweep closed, so `stale_failed` can be too high with two passes. The row and the event are right; the repository test accepts it (`max(closed) == 1`). Found by reading. — expected: count only what this call closed, as `recovery.close_dead` does. — regression test: the sum over parallel sweeps is 1.

## EMPLOYER ATTENTION
- وقتی سیستم به‌خاطر هزینه غیرعادی دستیار را متوقف می‌کند، پیامی به شما نمی‌رسد. چطور خبر داده شود؟
- اگر یک کار نگهداری نیمه‌کاره قطع شود، سیستم خودش آن را تکرار می‌کند (در کل حداکثر ۳ اجرا). تأیید می‌کنید؟
- متن پرسش‌ها پس از ۹۰ روز حذف می‌شود، ولی نسخه رمزشده آن تا ۱۲ ماه در پشتیبان‌ها می‌ماند. آیا مهلت ۹۰ روز شامل پشتیبان هم هست؟
- کاری که گیر کرده ولی هنوز زنده است فقط نمایش داده می‌شود و کسی آن را به‌زور متوقف نمی‌کند (DEC-024 باز است).
