VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)
PHASE/STEP: PHASE_11 / 11.8, round r15 (REV-1294..1296)
COMMIT: 87cc8915 (07a57d2e..87cc8915; work commit 909a3713)

## Answers

1. **REV-1294 is closed.** `GET /admin/health` sends `jobs.housekeeping` only to a reader with `platform.ops.job.read`, checked with the same permission and scope as the detail of a job. Everybody else gets `housekeeping_alerts`, the same number as IT sees. The page hides the lines a second time by itself.
   - **Other readers:** in the delivered catalogue three roles may read the health. Owner and IT also read jobs and keep the list; only `management_viewer` loses it.
   - **Contract:** `housekeeping` is optional in `HealthDetail.jobs`, so the shorter answer is valid. The test checks the answer of all three roles against the contract.
   - **Other consumers:** in the repository only page 36 reads the field. `job_status`, the subsystem measurement and the queues use `housekeeping_health()` or their own queries, not this answer, and are unchanged.
   - The state of «کارهای نگهداری» as one part of the system stays visible for him, with its reasons. That is a summary, not a list of jobs.
2. **REV-1295 is closed.** The new test uses a real person for the first, second and third repeat. My fault of the last review, which passed then, now fails.
3. **REV-1296 is closed.** The papers say what was taken away and that it is our stricter reading. Viewing managers read «شما به این فهرست دسترسی ندارید.»; IT still reads the reason.
4. **Docs** match the code, except one old sentence: REV-1297.

## Own runs (logs not stored; PostgreSQL 16, one database)

| What | Result |
|---|---|
| pytest: PHASE_01 ops, contract and flows; events between modules; PHASE_11 integration, monitoring, permissions, privacy, planned contract | 312 passed |
| Own fault (reverted): `_attempt` stops at a repeat by a person | caught |
| vitest `phase01`, `phase11`, `phase11b` | 95 passed |
| ruff check and format, mypy (618 files), tsc, eslint of the changed files | clean |

Not rerun: Playwright, page fidelity, the secret scan and the full PHASE_01 set (the r15 logs were read: 21 and 5884 passed). No migration in this round.

## CHECKS

- R01 ✔ small; the change in the PHASE_01 module is named in the report
- R02 ✔ the stricter reading is marked as ours, with the way back (`PHASE_11_DECISION_INPUTS.md`, N11-1)
- R03 ✔ no model change, no migration
- R04 ✔ `recovery.py` unchanged; a repeat by a person is held by a test
- R05 ✔ the answer is valid with and without the list; no required field was removed
- R06 ✔ `ops_views.py:123` checks on the server; no grant changed
- R07 ✔ `phase11-page36-manager-*` at four widths; the 1440 one looked at: no list, no job button
- R08 ✔ less data than before, for one role; nobody gets more
- R09 ✔ the change is in the module that owns the operation
- R10 ✔ 312 backend and 95 frontend tests; 13 of 13 faults in `r15-deliberate_faults.log`
- R11 ✔ the number of alerts stays visible for every reader; `job_status` unchanged
- R12 ✔ docs, trace map and open items updated, except REV-1297
- R13 ✔ no secret or personal data in the range; secret scan log clean (read, not rerun)
- R14 n/a (employer)

ISSUES:
- REV-1297 [P3] `docs/api/API_RUNTIME.md:208` — The API notes still describe `jobs.housekeeping` as if every reader of the health got it. `OPEN_ITEMS.md` part b, 5 lists only the sentence in `openapi-draft.yaml`. — Repro: read section 12. — Fix: one sentence there, or add this file to the same line in `OPEN_ITEMS.md`. — Regression test: none needed.

EMPLOYER ATTENTION:
- فقط برای اطلاع: مدیران بیننده در صفحه ۳۶ دیگر فهرست کارهای نگهداری را نمی‌بینند، فقط تعداد موارد نیازمند بررسی را. این برداشت سخت‌گیرانه‌تر ماست؛ اگر فهرست را هم می‌خواهید، برگرداندنش ساده است.
