VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.6 follow-up (09.6e)   COMMIT: 4eaac57c, base b183b816
REVIEWED: 2027-01-02, tree at cef90330 (planning files unchanged since 4eaac57c), throw-away database. New findings REV-1959 and 1960: 2 x P3; no P0/P1/P2.

REV-1956 is closed. REV-1957 is closed for every new horizon; what is left is REV-1959. REV-1958 is closed once the log folder is committed.

## EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1956 | closed | `solver.py` `started`, `_most_started`, `solve`. Log 01: both repros fail on the old code. Probe: 150 random cases with fixed work (past, now, after the horizon), waits, chains and dates: always OPTIMAL, no defect in `check_plan`. In the 57 cases where the forced model has a plan: every started serial planned, same objective value. In the other 93: as many started serials as the best forced subset |
| REV-1957 | closed for new horizons | `scenarios.py:92-102`, used by new scenario and repair. Own run: the three API cases pass. Rest: REV-1959 |
| REV-1958 | closed, see R12 | (a) log 11 exists now: 10 passed. (b) log 16: 407 passed. (c) the report names the tree of 1003-1006. Log 1004 (ended at its limit) is repeated in 1004a and 1004b: 4 + 5 = all 9 tests passed |

## THE FIRST STEP
- It cannot make the run INFEASIBLE: the number it demands comes from a plan it found, and not-started serials can always be left out. All frozen work is in its model, also that of serials without open work.
- Time: at most half of the limit, the second step gets the rest. Probe with 30 started and 15 new serials: limits of 1 s and 4 s ended after 1.01 s and 4.01 s, status FEASIBLE, never OPTIMAL.
- The gap of the run is never below the gap of the first step (`solver.py`, end of `solve`), and a stop in the first step gives no plan. Both are tested.
- The reason for a step and not a weight (`MODEL_TOO_LARGE`) is right: one more level multiplies the objective.

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = a temporary test, deleted afterwards.

- R01 ✔ Three files of planning, two test files, notes, report. Nothing in `handoff/`, `control/`, `docs/api/`.
- R02 ✔ with REV-1960. The behaviour since 05.3 is restored, no new rule; section 41 leaves the decision to the employer.
- R03 ✔ No migration. Migrations of PHASE_03 to 06: logs 1003, 1004a, 1004b, 1005, 1006. Rehearsal (log 13) and drill (log 12) ended PASS on 0f9ed872; no migration has changed since.
- R04 n/a No write changed.
- R05 ✔ Own: 47 tests of the pure engine, plus 2 probes. Own: `test_phase09_machine_out_of_use.py` passed.
- R06 ✔ Refusal is 400 `VALIDATION_FAILED` / `INVALID` with the field; an existing code. The text for the shared contract is in section 41.
- R07 n/a No page changed.
- R08 ✔ No permission, secret or personal data in diff and logs.
- R09 ✔ Files of PHASE_05 are changed; the notes name them for the owner.
- R10 n/a
- R11 ✔ Time limit kept, stop works in both steps.
- R12 ✔ Log 17: 100 passed; log 02: 90 passed. Log 03 has 3 failures of the new test itself, which pass in 05 and in my run. The folder `step-7-merge2/` is still untracked in git although the report cites it: commit it.
- R13 ✔ with REV-1959. Docstrings, notes and the closed open point agree with the code.
- R14 n/a Left to the employer.

## ISSUES
- REV-1959 [P3] `planning/scenarios.py:92-102`, notes section 41 (last point) — **a schedule version that already has seconds is now a dead end when its machine is out of use.** Only horizons of new scenarios are checked. The next one must be on a whole minute, so it is shifted against the old version, and the run fails as in REV-1957. Before this step a planner could still choose the same second. Section 41 says such a version "is repaired with a horizon given in the request"; that is not true here.
  Repro (probe): version applied with a horizon on second 30, work frozen, machine RETIRED, new scenario on second 0 → `IntegrityError ck_planning_resource_allocation_resource_exists`.
  P3: the page always sent whole minutes and there are no production data.
  Fix: before go-live check that no version or open scenario has seconds (one query in the rollout list), and correct the sentence. Test: that query in the drill, or the repro answered with a readable refusal.
- REV-1960 [P3] `planning/solver.py` `started`, `planning/snapshot.py:357`, notes section 41 — **"started" means "has a frozen operation in the committed plan", not "production has begun".** With a freeze of 0 minutes that is an operation marked frozen or planned to start before now. A serial the shop floor began early, without a frozen operation, has no precedence; one whose planned start has passed without anybody starting has it. This was so since 05.3, so it is no defect of this step, but the question to the employer says "work in progress".
  Fix: say in section 41 and in the card what counts as started. No code before the answer. Test: none now.

## EMPLOYER ATTENTION
- تصمیم (پیش‌فرض ساخته‌شده: بله): وقتی ظرفیت برای همه کافی نیست، کاری که در برنامه قطعی شروع شده بر سفارش‌های شروع‌نشده مقدم است.
- نکته همان تصمیم: «شروع‌شده» امروز از روی برنامه تشخیص داده می‌شود، نه از روی ثبت واقعی تولید. اگر ثبت واقعی تولید باید ملاک باشد، جداگانه گفته شود.
