VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open; the employer's card for the cancel is still open)
PHASE/STEP: PHASE_09 / 09.7 follow-up (09.7d)   COMMIT: afc5c925, base f0f48e49 (f0f48e49 itself is also covered)
REVIEWED: 2027-01-02, worktree at afc5c925, throw-away database. New finding REV-1967: 1 x P3; no P0/P1/P2.

The cancel does what section 43 says: only the starter, only before the first line, with a reason, nothing posted. REV-1965 and REV-1966 are closed.
Not covered by this verdict: `drill.sh` and `rollback_rehearsal.sh` were not run with 0911 (the step says so). They have to pass before the Gate.

## EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1965 | closed | Checklist F-2 now names the return after acceptance. Accepted rest, no code |
| REV-1966 | closed | `planning/solver.py` `frozen_uses` merges an overlap of one minute at most; a larger one is a defect in `check_plan`, with a test. Own run of `test_phase05_engine_pure.py`; step-7c log 36: 57 passed |
| REV-1961 [P2] | open, PHASE_07 | Unchanged. To be connected before permissions are seeded |

## PROBES
Temporary tests, deleted afterwards.
- **Starter disabled:** his own request gets 401. Two colleagues with the right get 409, the warehouse manager 403. Way out: a colleague enters a line, submits, the manager rejects. Works, and is named in section 43 "Not covered".
- **A line that says 0:** blocks the cancel (test of the step in `test_phase09_stock_engine.py`, own run). A replaced line was not probed; it is the same row, and the rule only asks whether a line exists.
- **Cancel against the first line, 6 concurrent rounds:** always one winner, the other gets a version conflict. End state is CANCELLED with 0 lines or OPEN with 1 line, never both.
- **Cancel against submit:** not raced by me. An empty count cannot be submitted (409 `COUNT_EMPTY`) and a count with a line cannot be cancelled, so the two are never both allowed. The races of the step passed (log 32).
- **Replay after the cancel:** same key and body gives the identical 200; the same key with another reason gives 422 `IDEMPOTENCY_KEY_REUSED`. The old key of the start returns its stored answer and makes no new count.
- **Second open count of the same person and place:** numbers stay hidden after the first cancel and return only after the second.
- **Audit and event:** audit holds the two states and the reason; the event holds id, location and state. No quantity.
- **Reverse of 0911:** with OPEN (with and without line), SUBMITTED, APPROVED and REJECTED counts it goes back and forward; rows, lines and schema are identical and the cancel works afterwards. With a CANCELLED count it is refused, `PHASE09_ROLLBACK_REFUSED`. A cancelled row refused three direct UPDATEs.

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = see above.

- R01 ✔ Only the cancel, the two findings and the two drafts; nothing in `handoff/` or `control/`.
- R02 ✔ The rule is new and is asked on the employer's card of 2027-01-02, 14:15 UTC. Built ahead with the recommended option, no DEC id yet, disclosed, reversible while no count is cancelled.
- R03 ✔ 0911: three columns, FK, index, CHECKs and guard; forward, back, forward (probe).
- R04 ✔ One transaction, versioned and idempotent; the line guard locks the count row (probe). No stock entry.
- R05 ✔ Own: 197 passed (stock schema, stock engine, pure engines, contract, blind count, the API flow of the cancel, the contract view of the engine).
- R06 ✔ Starter only, in service and in CHECK `ck_fg_count_cancelled_by_starter`; 401, 403 and 409 probed. Contract counted: 45 paths, 52 operations.
- R07 ✔ Log 07: vitest 410 passed. Log 40: E2E 23 + 1 passed, exit 0. Log 41: fidelity 2 passed. I looked at two pictures (390 open, 1440 cancelled); nothing cut off.
- R08 ✔ No quantity in audit, event or answer; no secret or personal data in the diff and logs read.
- R09 ✔ `planning/solver.py` (PHASE_05) changed in f0f48e49 for REV-1966 only, and named.
- R10 n/a
- R11 ✔ for the migration. Drill and rehearsal with 0911 outstanding, see above.
- R12 ✔ Logs 30 to 33: 366 passed and 1 failed, 317, 172, then the failed one passed alone. The failure was a test that did not know `hidden_by_count`. Migration and delivery-engine tests of the step: log only.
- R13 ✔ with REV-1967. Notes section 43 is accurate where I checked it.
- R14 n/a Left to the employer.

## CORRECTION OF MY OWN REVIEWS
Three tests were red on cef90330 and a60e8af9, which I passed as 09.7b and 09.7c. I had not run those files and did not say so. Only the tests were wrong, not the product, so both verdicts stand, but their R12 lines were incomplete.

## DRAFTS (TRACE_MAP.md, PHASE_REPORT.md), wrong claims only
One: REV-1967. Checked and right: 5 passed for the Gate sentence, 4 passed in step-7c log 35, 57 passed in log 36, 16 tables, 51 operations (right for f0f48e49). I did not check every line.

## ISSUES
- REV-1967 [P3] `reports/phase-09/PHASE_REPORT.md:97`, `reports/phase-09/TRACE_MAP.md:150` — **"Each was repeated green; none is open" and "the newest run of every group is green" are wrong for the commit the drafts describe.**
  On f0f48e49 three tests were red, as `step-7d/REPORT.md:25` says. The 388 passed of set S1 (`TRACE_MAP.md:36`, `PHASE_REPORT.md:80`) is from the merge of `beea2c7c`, older than 09.7b.
  Repro: run `test_phase09_delivery_engine.py` and `test_phase09_engine_services.py` at f0f48e49.
  Fix: describe afc5c925 or later, cite step-7d logs 30 to 33 for S1, and name the three red tests. 09.7d, 0911 and 52 operations go in at the same time. No code; the full CI on one commit is the test.

## EMPLOYER ATTENTION
- لغو شمارشی که اشتباه شروع شده: طبق گزینه پیشنهادی ساخته شده و کارت آن هنوز بی‌پاسخ است. فقط شروع‌کننده، فقط پیش از ثبت اولین ردیف و با ذکر دلیل می‌تواند لغو کند.
- اگر شروع‌کننده در دسترس نباشد یا حسابش غیرفعال شده باشد، کس دیگری نمی‌تواند لغو کند. همکارش باید یک ردیف ثبت و ارسال کند و مدیر انبار آن را رد کند. اگر می‌خواهید مدیر انبار هم بتواند لغو کند، در پاسخ همان کارت بگویید.
