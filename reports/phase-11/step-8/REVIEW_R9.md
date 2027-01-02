VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)
PHASE/STEP: PHASE_11 / 11.8, round r14 (REV-1290..1293, viewing managers on page 36, three repeats by the system)
COMMIT: c2835d03 (a1d4a126..c2835d03; work commit 2b39a323). The content of the merge is out of scope, except the decision log rows.

## Answers to the five questions

1. **REV-1290..1293 are closed.**
   - 1290: the age is checked again when the question starts, before the provider is asked and before anything is reserved. It ends as `QUEUE_TIMEOUT` without a booking.
   - 1291: lines, balances and machine bottlenecks are cut at the limit and marked. The texts say "per list".
   - 1292: the change from 503 to 409 is right. A destroyed or lost key never comes back, so "try again" was wrong. An absent or damaged file and an unusable directory stay 503, and the same `Idempotency-Key` works afterwards.
   - 1293: the published fields are read once.
2. **The PHASE_05 page is unchanged.** Own comparison of the old module (from a1d4a126) with the new one in one database, with few lines and with more than 50: the same JSON, byte for byte, and no `truncated`. Only the call of the assistant has the new key.
3. **Three repeats, no double effect.** Own test: repeats exactly at 5, 10 and 20 minutes, not one microsecond earlier and not after 24 hours. Four sweeps at the same moment make one repeat each time.
   After the fourth dead run nothing follows for 29 hours; it stays `FAILED / RUN_STALE`, and page 36 shows `HOUSEKEEPING_FAILING`. A later run of the same job makes the repeat needless.
4. **The button is gone; one list of jobs is still there.** A reader with only `platform.ops.health.read` has two buttons left, «راهنمای صفحه» and «مالکیت و منبع داده», both only information. The server answers 403 for jobs, definitions, queues, dead letters and every action.
   But the block «کارهای نگهداری دوره‌ای» names every housekeeping job with its state, for him too: REV-1294.
5. **Contract 0.20.0, docs, TRACE_MAP and OPEN_ITEMS match the code**, except REV-1296. The two limits in OPEN_ITEMS (20 busiest resources; 503 when a question with a destroyed key is confirmed) are stated openly.

## Own runs (logs not stored; PostgreSQL 16, one database at a time)

| What | Result |
|---|---|
| pytest: PHASE_11 integration, notes, limits, fields, texts, assistant, races, keys, rules, monitoring, API contract and flows, permissions, schema; PHASE_05 flows and PII | 1002 passed |
| Own tests (removed): chain of four runs with times and 4 concurrent sweeps; a repeat made outside the sweep; later run; PHASE_05 before/after; health answer of `management_viewer` | as described above |
| Own faults (reverted): later run ignored; self-test shown to all; repeats of a person not followed | 2 caught, the third not (REV-1295) |
| vitest, 4 files of PHASE_11; own render of page 36 as viewing manager | 75 passed; 2 buttons |
| ruff check and format, mypy (618 files), makemigrations --check, tsc, eslint of the changed files | clean |

Not rerun: Playwright, page fidelity, the rest of PHASE_05, migrations up/down (no migration in this round). For these the r14 logs were only read.

## CHECKS

- R01 ✔ only PHASE_11, plus one optional argument in `planning/read_models.py`, stated in the report
- R02 ✔ the number three is from the card of 07:25 UTC; waits and 24 hours are marked as own reading (`jobs/recovery.py:36`)
- R03 ✔ no migration; `makemigrations --check`: no changes
- R04 ✔ UNIQUE `retry_of` and row lock; 4 concurrent sweeps give 1 repeat
- R05 ✔ contract `0.20.0-unmerged` and its tests pass
- R06 ✔ `management_viewer`: 200 for the two health reads, 403 for the rest; no grant was added
- R07 ✔ page 36 rendered as viewing manager; page 45 screenshots at four widths are in the repository. No screenshot of page 36 as viewing manager
- R08 ✔ no right was widened; the gateway stays OFF
- R09 ✔ PHASE_05 keeps its module and its answer; the assistant reads through `control_tower`
- R10 ✔ 1002 backend and 75 frontend tests; 21 of 21 faults in `r14-deliberate_faults.log`
- R11 ✔ `QUEUE_TIMEOUT`, `RUN_STALE`, `HOUSEKEEPING_FAILING` are visible; runbook updated
- R12 ✔ docs, trace map and open items updated, except REV-1296
- R13 ✔ no key, text or personal data in the range; the secret scan log is clean (read, not rerun)
- R14 n/a (employer)

ISSUES:
- REV-1294 [P2] `frontend/src/pages/OpsPage.tsx` (`HousekeepingBlock` in `HealthPanel`), `GET /admin/health` (`jobs.housekeeping`) — The card says «فهرست کارها و دکمه‌ها را نه», but the viewing manager still sees the list «کارهای نگهداری دوره‌ای»: one line per job with state, last success and error code, with the technical name, because he may not read the definitions. The server sends him this list too. The card also says «مثل امروز», and the list is there today, so both readings are possible; the record says neither, and the test is called "…and_nothing_else". — Repro: open page 36 with only `platform.ops.health.read` and a health answer with `housekeeping`; the vitest stub has none, so the test cannot see it. — Fix: hide the lines for readers without `platform.ops.job.read` (page, and better also the answer) and keep the number of alerts; or record it as own reading and ask. — Regression test: the viewer test with `housekeeping` in the stub, and the health answer of `management_viewer`.
- REV-1295 [P3] `backend/platform_core/tests/test_phase11_integration.py:211-217` — "A repeat by a person counts too" is not held by a test: the repeat "by hand" is made with `requested_by=None`, like one of the system. The rule is also not in the list of own readings (`PHASE_11_ENGINE.md` section 14), although it leaves the system fewer than three repeats. — Repro: let `_attempt` stop at a run with `requested_by`; all 31 tests pass. — Fix: use a real person in the test, as the first repeat; name the rule as own reading. — Regression test: that one.
- REV-1296 [P3] `docs/discovery/PHASE_11_DECISION_INPUTS.md` (N11-1), `docs/discovery/PHASE_11_DISCOVERY.md` («As delivered»), `frontend/src/pages/OpsRuntime.tsx` (`dead-forbidden`) — The paper says "Nothing was changed" and two lines later that the self-test button is now hidden; "Our reading, not his word: none is needed" is hard to understand. The page tells the viewing manager that the right to see failed events waits for the employer's decision, although for him it is decided. — Repro: read; open page 36 as viewing manager. — Fix: say what changed; give a plain "no access" text. — Regression test: text check in the viewer test.

EMPLOYER ATTENTION:
- یک پرسش کوتاه: مدیران بیننده در پایین صفحه ۳۶ هنوز نام و وضعیت کارهای نگهداری دوره‌ای را می‌بینند (بدون دکمه). پیشنهاد ما: فقط تعداد هشدارها را ببینند، نه فهرست را.
- سیستم کار نگهداری نیمه‌کاره را تا ۳ بار خودش تکرار می‌کند (۵، ۱۰ و ۲۰ دقیقه بعد). این زمان‌ها را ما گذاشته‌ایم.
