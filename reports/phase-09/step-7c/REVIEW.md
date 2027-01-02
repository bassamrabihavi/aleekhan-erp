VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open; DEC-188 is PROVISIONAL)
PHASE/STEP: PHASE_09 / 09.7 follow-up (09.7c)   COMMIT: a60e8af9, base dd004922
REVIEWED: 2027-01-02, tree at a60e8af9, throw-away database. New findings REV-1965 and 1966: 2 x P3; no P0/P1/P2.

REV-1959, 1960, 1962, 1963 and 1964 are closed. REV-1961 [P2] stays open at PHASE_07 and has to be connected before permissions are seeded.
Not covered by this verdict: log 35 (perf of phases 05 and 09) was still running (2 tests passed so far). It has to end green.

## EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1959 | closed | `snapshot.frozen_times`, `runs.py`, `apply.py`: exact times are written. Log 04: 3 new tests fail on the old code. Own run of the tests; probes below |
| REV-1960 | closed | Section 41 says what "started" means |
| REV-1961 | open, named | Checklist 2.4 and F-2, notes section 42. Owner PHASE_07 |
| REV-1962 | closed | `blind.py` `_goods`, `stock`, `_entry`, `returns`. Own run: returned goods are shown and the counter closes the return; goods of a release in the same quarantine stay hidden. Rest: REV-1965 |
| REV-1963 | closed | `fgDialogs.tsx:59`, a warning without a number; vitest |
| REV-1964 | closed | 12 pictures; I looked at three (store 1440, dispatch 390, move dialog 390): "پنهان" with the reason and the number of the count, nothing cut off |

## PROBES ON THE ROUNDING
- 200 random cases with frozen chains on half and quarter minutes, one-minute work, waits and open work behind them; in 116 of them frozen uses were merged. Always OPTIMAL, no defect in `check_plan`, and no open work starts before the exact end of its frozen predecessor or overlaps exact frozen time of the same person.
- Frozen work takes no part in working windows, set-up or dependencies of its own (`solver._op` returns early), so the extra minute cannot make it infeasible there. Windows are rounded inwards, so nothing is gained.
- Commitments: same date, firmness and status before and after for a version with seconds. By the code the rounded end can never move the date: one microsecond is taken off before the day is read.
- Impact of transfers counts a frozen operation up to one minute longer at each end. Information only; accepted.
- A run approved before this change: with seconds it is refused on apply, 409 `INPUT_SNAPSHOT_STALE`, and a new run passes; on whole minutes the old run is applied as before.

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = a temporary test, deleted afterwards.

- R01 ✔ Only the five findings; nothing in `handoff/`, `control/`, `dispatch/`.
- R02 ✔ No new business rule. What "started" should mean is left to the employer.
- R03 ✔ No migration; log 10: no changes detected.
- R04 ✔ Frozen work is copied exactly, twice in a row (own). The apply stays one transaction.
- R05 ✔ with REV-1966. Own: pure engine and machine tests passed; log 31: 106 passed.
- R06 ✔ `decided_parts` is a number again in contract, code and client. Own: contract tests passed.
- R07 ✔ Own: `phase09.test.tsx` 49 passed. Logs 32 to 34: lint, typecheck, 409 passed. Log 40: E2E exit 0. Log 41: fidelity 2 passed, exit 0 (the report says only "see log").
- R08 ✔ with REV-1965. No secret or personal data in diff and logs.
- R09 ✔ Files of PHASE_05 changed and named in the notes.
- R10 n/a
- R11 ✔ except log 35, see above. Rollback described.
- R12 ✔ Own: 84 tests passed (blind, contract, machine, pure engine) plus 4 probes. Log 30: 72 passed.
- R13 ✔ with REV-1965.
- R14 n/a Left to the employer.

## ISSUES
- REV-1965 [P3] `docs/security/PHASE_09_SECURITY_CHECKLIST.md` F-2, notes section 42 — **a return after acceptance can be calculated too, not only a refused one.** F-2 names the refused quantity of a line. For goods that the customer had accepted first, accepted pieces of the shipment line minus delivered pieces of the serial is what came back. If all of it was good and lies in the counted place, that is the book quantity of this new release.
  Repro (probe): 4 delivered, 3 came back, all good, closed into `b`; `wo` starts a count of `b`. Stock and return show null. `getShipment` → `received_qty: 4`; `getSerialCloseout` and `listOpenCommitments` → `delivered_qty: 1`. So 3.
  Same kind as the rest already accepted in F-2, and hiding customer figures would stop the dispatch. Fix: name it there. No code, no test.
- REV-1966 [P3] `planning/solver.py` `frozen_uses`, used by `check_plan` — **the independent checker no longer sees a real overlap of frozen work.** Every overlap is merged, not only the shared minute. Before, two frozen uses of one person that overlap were INFEASIBLE in the model and `OVERLAP` in the checker.
  Repro: uses 0-100 and 40-140 of one person → one block 0-140, no defect.
  Not worse than P3: the database refuses such rows in a version and in a run (EXCLUDE of 0047), so this needs damaged data.
  Fix: merge only when the overlap is one minute at most, and let the checker report a larger one. Test: this repro gives a defect; the existing test of the shared minute stays green.

## EMPLOYER ATTENTION
- چیز تازه‌ای برای تصمیم نیست. همان دو مورد قبلی باز است: تأیید DEC-188، و اینکه «کار شروع‌شده» از روی برنامه تشخیص داده شود یا از روی ثبت واقعی تولید.
