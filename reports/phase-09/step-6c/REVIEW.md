VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.6 follow-up (09.6c)   COMMIT: aebcb80e, base eccad197
REVIEWED: 2027-01-02, detached worktree at 350c4b9b (its only later change in `backend/` is that of 09.7), throw-away database. New findings REV-1951 and REV-1952: 2 x P2, both older than this step; no P0/P1.

REV-1947, 1948 and 1949 are closed. REV-1951 and 1952 have the same effect as REV-1948 had, from two other causes: one serial with started work stops the plan of everybody. Both should be closed before planning is used with real orders.

## EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1947 | closed | `planning/programs.py` `valid_consumption` and `demand_buckets`; own run: the repro (25; 20 and 10 took 20 and 5; the first lowered to 10) gives 25, 22 of REV-1941 stays 22, 200 random cases, one case with real orders |
| REV-1948 | closed for the reported causes (standard, route, package, people) | `planning/snapshot.py` `_fixed_ops`, `_open_work`, `carried_only`; own run of `test_phase09_delivery_planning.py`; log 05: 8 new tests fail on the old code, one of them with `a frozen operation is not carried over unchanged`. Rest: REV-1951, REV-1952 |
| REV-1949 | closed | notes section 37, question 3 says that nothing takes the operations out; `test_frozen_work_stays_in_the_plan_when_it_is_long_past` |

## THE CHANGED PHASE_05 EXPECTATION IS RIGHT
`test_program_versions_forecast_consumption_and_aggregate_demand`: forecast 25; three orders of 10 took 10, 10 and 5; one of the first two is cancelled. By INV-05-01 the demand is the larger one of forecast and present orders: max(25, 20) = **25**. The old 30 counted 5 pieces twice: the order that had found only 5 left orders 10, and covers 5 more of the forecast now. The aim of REV-0539 is kept: the cancelled order no longer reduces the forecast, and `CONSUMPTION_STALE` is still reported. The only change is how much is stale (5, not 10). No business rule was invented; the ledger is not written.

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = a temporary test, deleted afterwards.

- R01 ✔ Ten files, all planning and its tests (`git show --stat`, own). Nothing in `handoff/`, `control/`, `docs/api/`, `STATE_TRANSITIONS.md` or the migrations.
- R02 ✔ DEC-085 (a) kept: never FIRM on a standard that is no longer published (`_standards_published`, own test). DEC-089 kept: no reversal in the ledger. When frozen work leaves the plan stays an open question.
- R03 ✔ No schema change.
- R04 ✔ The apply is one transaction as before. Stale runs are refused before `carried_only` is read (`apply.py`: hash check, then `_refuse_incomplete_scope`), so a run of version 1 or 2 gives `INPUT_SNAPSHOT_STALE` and not a crash (read; version 1 also own test).
- R05 ✔ with REV-1951 and REV-1952. Own: 56 passed (`test_phase09_delivery_planning.py`, `test_phase05_engine_pure.py`, `test_api_phase05_flows.py`, two-orders test).
- R06 ✔ No contract change. A carried serial has no date in both impact views (own test).
- R07 n/a No UI change.
- R08 ✔ No permission, secret or personal data in the diff, report and logs.
- R09 ✔ Planning reads `TimeStandard` and the OPC tables; no write to a table of another module.
- R10 n/a
- R11 ✔ Rollback described. A run that is approved and not applied has to be made again once; disclosed.
- R12 ✔ Own runs on the exact content of the commit; ruff and mypy clean. Logs 30 and 31 name the tree eccad197 with changes that were not yet committed, so they do not prove the commit by themselves. The failed run in log 02 is the changed expectation and is explained.
- R13 ✔ Notes sections 37 and 38. The four open points are honest; the points 3 and 4 need a finding and a test, not only a note (REV-1952, REV-1951).
- R14 n/a Left to the employer.

## ISSUES
- REV-1951 [P2, older than this step] `planning/solver.py` (`_extract`, fixed operations), `planning/runs.py` (storing the allocations), guard `phase05_allocation_resource_check` in 0047 — **after a machine that did planned work is retired, every later run fails.** The machine may be retired as soon as its work is past (`register.retire_machine`, `_used_in_future`), but the past work is copied into each new run, and the guard refuses a row of a retired machine. There is no way back: RETIRED is final. Notes section 38, point 4, has it as "read, not tried"; now it is tried.
  Repro (probe): `_two_op_world`, plan applied, work frozen, machine set to RETIRED, new run → `IntegrityError ck_planning_resource_allocation_resource_exists` out of `execute_run`; no plan for any serial, and no reason that a user understands. By reading, the same happens when the approved slots of a machine are lowered below a slot that it used earlier.
  Fix: follows the employer's answer to question 3 (past work leaves the plan), or the guard accepts an allocation that repeats a frozen one of the committed version. Test: the repro for run and apply, and the one for slots.
- REV-1952 [P2, older than this step] `planning/solver.py:199-203` (`m.add(p == 1)` for a serial with fixed work) — **one serial in work whose open operations do not fit into the horizon makes the whole run INFEASIBLE.** A serial that is not started is only left out with a reason.
  Repro (probe on `_syn_snapshot`): serial OLD with one fixed operation and one open operation that is longer than the horizon → INFEASIBLE, nothing scheduled, also not S1 and S2. The same long operation in a serial without fixed work → OPTIMAL, the others are planned.
  Fix: as in REV-1948: keep the fixed work, leave the open work out, name the reason (HARD), no commitment. Test: the repro, pure and through the apply.

## EMPLOYER ATTENTION
- یک پاسخ لازم است: عملیات انجام‌شده چه زمانی از برنامه بیرون برود؟ امروز هیچ‌وقت بیرون نمی‌رود، و به همین دلیل با بازنشسته‌کردن هر ماشینی که قبلاً کار کرده، برنامه‌ریزی کامل متوقف می‌شود (REV-1951).
- پیش از استفاده واقعی از برنامه‌ریزی، REV-1951 و REV-1952 باید رفع شوند. هیچ‌کدام حاصل این گام نیست.
