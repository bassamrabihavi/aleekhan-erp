VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.6, second review R2 (advisory: work ahead of the formal start) COMMIT: a5f5efa (parent 3e17340), checked at 1b502d4

REV-1281 to REV-1286 are fixed. No P0, P1 or P2 is open. One new P3 in a document.

EARLIER ISSUES:
- REV-1281 ✔ fixed. The waiting time belongs to the failed record (one audit row `platform.ops.job.record_failed` per attempt: id, sweep, error type). My case again: after 7 failures of one person a healthy change is `EFFECTIVE` in the next pass and the failed one is not tried early (still 7 attempts). The run stays FAILED, so the failure stays visible. When the audit row itself cannot be written, the run ends `JOB_FAILED`; nothing is lost silently.
- REV-1282 ✔ fixed. `LABOUR_DATA_PENDING` while an approved change with a start day up to `as_of` has no pay record; a later start and an unapproved request do not refuse. The text says nothing about pay; members are named only to a reader of pay. The page has its own words for it.
- REV-1283 ✔ fixed. `PHASE10_JOB_FAILING` stays after a cancelled run; a dead `CANCEL_REQUESTED` run is closed `RUN_STALE`. `finish_stale` keeps its old behaviour for the other callers (new argument with the old default).
- REV-1284 ✔ fixed. A run stopped at its limit of pages reports its failures.
- REV-1285 ✔ fixed. Runbook completed, and `PHASE10_JOB_NOT_STARTED` one hour after midnight. The remaining gap (timer stops after the run of the day) is written down.
- REV-1286 ✔ fixed; see REV-1287 for what happened since.

CHECKS:
- R01 ✔ only the six issues and the read-only role (judged in 10.7). R03 ✔ no migration. R04 ✔ own transaction per record as before. R06 ✔ one new refusal reason, in the contract and in the page.
- R08 ✔ the new audit row holds the id of the person or record, the sweep and the type of the error; no message, value or name.
- R11 ✔ the jobs and every engine write of the phase also work with the rights of `grants.sql` (10.7 review). The read-only role gets `pending: null`, not a false 0.
- R12 ✔ own runs at 1b502d4: jobs, labour, HR and costing services, metrics, outdated estimates 192 passed, twice, once with every unit of work under the application role; jobs of PHASE_01 / 03, monitoring, security, labour perf 46 passed. ruff, format, mypy (jobs, hr, management) clean.
- R13 ✘ (P3) REV-1287. R05, R09, R10 ✔ unchanged. R02 ✔ times are technical defaults. R07 n/a. R14 n/a.
- Shared code: `run_job` got an optional batch function and tells a sweep when the limit stops it; the nine earlier jobs pass neither and behave as before.

ISSUES:
- REV-1287 [P3] docs/integration/PHASE_10_EVENTS.md:88, 94-96 — the text says that an outdated estimate may still be quoted, that an offer may be issued to a deactivated customer and that both are "not decided, nothing built". Since the employer's answer of 2026-12-24 and step 10.3d (301ad81) both are refused at draft, review and issue. — Repro: compare with `costing/outdated.py` and the packet, "Built in 10.3d". — Expected: say that it is a check in the engine. "No consumer needed" stays right. — No test.

EMPLOYER ATTENTION:
- پرسش‌های قبلی درباره برآورد قدیمی و مشتری غیرفعال دیگر باز نیستند (پاسخ کارفرما و گام 10.3d).
- هنوز باز: تغییر حقوق کسی که رفته است (P10-D12) و سن مجاز داده (P10-D7).
- تا واحد IT زمان‌بند را نصب نکند، تغییر حقوق با تاریخ آینده خودبه‌خود اعمال نمی‌شود؛ محاسبهٔ نرخ آن گروه هم تا آن زمان رد می‌شود.

---

# R1 (first review, commit 7c68303)

VERDICT R1: PASS
PHASE/STEP: PHASE_10 / 10.6, part without PHASE_07 and 09 (advisory: work ahead of the formal start) COMMIT: 7c68303 (parent a80d198), reports b6c3fa0

No P0 or P1. Due pay changes are written once and never early. Two P2 concern what happens while a change is due but not yet applied:
REV-1281 and REV-1282 must be fixed before rates from real pay are used, 10.7 at the latest.

CHECKS:
- R01 ✔ Diff holds the three sweeps, their schedule, 1006, runbook and pins. `control/`, `docs/api/openapi-draft.yaml` and shared registers are untouched. What is left out is listed in the report.
- R02 ✔ Times are marked as technical defaults. P10-D7 and P10-D12 stay open and are not decided in code. No invented age or price.
- R03 ✔ `1006` seeds three job types only. Own run of down and up: types and their runs go, other runs and audit rows stay (`test_the_job_types_go_and_come_back_with_1006`). Under 1005 a pass answers `NOT_RUN`. `makemigrations --check` clean. Down and up of the whole schema passed.
- R04 ✔ One transaction per person, certificate or revision, looked at again after the audit chain lock and under the row lock (`hr/pay.py:361`, `hr/skills.py:273`, `costing/quotes.py:347`). Own test with a real process: SIGKILL while it waited on the third of four persons left 2 records and no half one; two whole passes at once then gave 4 records, 4 `pay_record.create` and 4 `take_effect` audit rows. Never early: the day is the database clock in Tehran and trigger `1002:772` refuses an early record as well.
- R05 ✘ (P2) A labour rate run uses the old pay while a due change waits: REV-1282.
- R06 n/a No API change. The sweeps run as the system and decide nothing; drafts, waiting, rejected and withdrawn requests stay as they were.
- R07 n/a No UI.
- R08 ✔ Log lines, audit, events, job rows, command output and `job_status` hold ids, types, codes and counts; the exception text is never logged. The system opens no pay value (test replaces `vault.unseal`). No secret in script, units or logs.
- R09 ✔ No write to a table of another module; the job tables are used through `jobs/service.py`.
- R10 ✔ "No consumer needed" holds: `hr`, `costing` and `analytics` read the owning tables when they calculate, a stored result names its sources, and nothing in PHASE_10 is a copy that an event would have to refresh. The event families of the golden file were read against the table; two reasons are missing or wrong: REV-1286.
- R11 ✘ (P2) One bad record delays the changes of everybody else: REV-1281. Otherwise in order: units and script follow the existing worker, one pass per host, 20 minutes limit below the 30 minutes lease. Own test: the pass and `job_status` work under a role with the privileges of `ops/db/grants.sql`, `job_status` also under the read-only role. That gap of the report is therefore small; `roles_check.sh` itself is still to be extended in 10.7.
- R12 ✔ Own runs, all passed: jobs, PHASE_01 / 03 jobs, HR services and races, events 116; PHASE_10 matrix, engine services and races, 0029 86; schema with 0030-0033 down and up 54; labour, monitoring and step-7 ops of PHASE_01 to 05 89. `ruff check`, `ruff format --check`, `mypy` (jobs, hr, costing, management) clean. Not repeated: the long migration files of PHASE_04 to 06 (report log 2).
- R13 ✔ Runbook, events and tables updated; merge list given. Corrections: REV-1285, REV-1286.
- R14 n/a Owner acceptance at the Gate.

SHARED CODE: `run_job` behaves as before for the nine earlier job types: same states, same code `JOB_FAILED`, one more log line with the type of the
error. A run that somebody else closed no longer ends in an exception. Changed tests of other phases: only the migration head, and two
assertions that now name 1005 itself; the check in the PHASE_10 schema test became stricter. The reason is good in each case.

ISSUES:
- REV-1281 [P2] backend/platform_core/jobs/phase10.py:114 — the waiting time belongs to the whole job, not to the record that fails. While one person cannot be processed, all other changes that become due wait too, up to 4 hours after the seventh failure, on every day until the cause is fixed. The same holds for certificates and quotes. The runbook does not say so. — Repro: one failing person, 7 failed passes, then a healthy change due today: `WAITING_FOR_RETRY`, stage stays `APPROVED`, next attempt in 3:59:59. — Expected: let due records that have not failed yet run at once (for example, run when something became due since the last attempt, or retry only the failed ids later). — Regression test required: a healthy change that becomes due during the waiting time takes effect in the next pass, and the failed one keeps its waiting time.
- REV-1282 [P2] backend/platform_core/hr/labour_runs.py:198 — a labour rate run reads only pay records. An approved change whose start day has come but which the sweep has not written yet is ignored without a word, and the wrong rate is stored for good. This code is from 10.3b, but 10.6 decides how long the gap lasts: 5 minutes in normal operation, hours with REV-1281, up to a day or longer without the timer, which IT has not installed. — Repro: four members, pay doubled from 2020-01-15, approved, not applied; run as of 2020-02-01 uses the pay of 2020-01-01 and is not refused. After the sweep the same run gives 2.0 times the amount. — Expected: refuse the run while a member has an APPROVED change with a start day up to `as_of` (name the member only to a reader of pay, as the other refusals do; no amount). — Regression test required: refused before the sweep, right amount after it, and no refusal for a change that starts after `as_of`.
- REV-1283 [P3] backend/platform_core/ops/monitoring.py:556, jobs/phase10.py:98 — two ways in which an unsolved failure leaves the alarm. (a) A run that failed and is followed by a cancelled one is no longer `failing`; with a success on the day before, `job_status` can say ok for up to 26 hours although `pending` is 1 and `failed_attempts` is 2. (b) A process that dies after a cancel request stays `CANCEL_REQUESTED` for ever; it is neither counted as running nor as dead and is never closed. It blocks nothing. — Repro: failed run, then cancel; and a run left in `CANCEL_REQUESTED` with a clock 3 hours later: no reason `PHASE10_JOB_STALE`. — Expected: a PHASE_10 reason while `pending > 0` and `failed_attempts > 0`; close dead `CANCEL_REQUESTED` runs too. — Regression test required: both cases.
- REV-1284 [P3] backend/platform_core/jobs/service.py:341, jobs/sweeps.py:65 — a sweep reports its failures only when it reaches the end. When `max_batches` is used up first, the run ends `SUCCEEDED` with failed records. With 100 pages of 500 this needs 50,000 due records, so it is theory in this factory. — Repro: page 1, `max_batches=3`, three due persons, the first fails: `SUCCEEDED`, pending 1. — Expected: a run that stopped at the limit with failures ends FAILED. — Regression test required: this case.
- REV-1285 [P3] docs/ops/PHASE_10_JOBS.md:18, 40 — missing for IT: when the timer stops, `job_status` stays ok for up to 26 hours although changes are due; look at `pending`. After a rollback to 1005 with the new code, `run_housekeeping --all` ends with an error at the first PHASE_10 type (the earlier types have run by then). Also the effect of REV-1281 until it is fixed. — Expected: three sentences in the runbook, or a warning when something is due for longer than a technical limit. — No test for text; a test if a warning is built.
- REV-1286 [P3] docs/integration/PHASE_10_EVENTS.md, table of other phases — `identity.*` is explained with "permissions are read at every request", which is not the reason for `identity.style*` and `identity.product*`: an estimate is made for a style revision in any state (`costing/estimates.py:240`), and nobody is told when that revision is replaced. `platform.document.*` is missing, although a certificate and a training record can name a document. No consumer follows from either. — Expected: two rows; add the style revision to open question (a). — No test.

EMPLOYER ATTENTION:
- تصمیم باز: اگر BOM، OPC، زمان، قیمت یا نسخه استایلِ یک برآورد عوض شده باشد، آیا هنوز می‌توان آن را بازبینی کرد و پیشنهاد قیمت داد؟ امروز ممکن است و هشداری نیست.
- تصمیم باز: آیا پیشنهاد آماده را می‌توان برای مشتریِ غیرفعال‌شده صادر کرد؟ امروز ممکن است.
- تصمیم باز (P10-D12): تغییر حقوقِ تأییدشدهٔ کسی که رفته است، امروز اعمال می‌شود.
- تصمیم باز (P10-D7): داده از چه سنی «قدیمی» حساب شود؟
- تا واحد IT زمان‌بند را نصب نکند، تغییر حقوق با تاریخ شروعِ آینده خودبه‌خود اعمال نمی‌شود.
