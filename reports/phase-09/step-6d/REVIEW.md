VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.6 follow-up (09.6d), and the conflict solutions of the merge 595ef2d8   COMMIT: 0f9ed872, base b3fdae8d
REVIEWED: 2027-01-02, detached worktree at 0f9ed872, throw-away database. New findings REV-1956 to 1958: 1 x P2, 2 x P3; no P0/P1.

REV-1951 and REV-1952 are closed. The merge lost nothing of either side. REV-1956 is a side effect of the fix for REV-1952 and is not described in section 41: close it, or have it decided, before planning is used with real orders.
Not covered by this verdict: log 1004 (PHASE_04 migrations) was still running, and drill and rehearsal have not been repeated with 0910. All of them have to end green.

## EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1951 | closed | 0910. Own run of `test_phase09_machine_out_of_use.py`; log 01: the cases for retired and slots fail on the old code with the IntegrityError of the finding. Probe: 3 slots cut to 1 approved, run and apply pass with the same rows. Rest: REV-1957 |
| REV-1952 | closed | `solver.py` `build`, `_extract`. Own run of the tests. Probe: 250 random cases with fixed work (past, now, after the horizon), waits, loose predecessors and serials without a line: always OPTIMAL and no defect in `check_plan`; the old code was INFEASIBLE in 196 of them. Side effect: REV-1956 |
| REV-1953 | closed | `roles_check.sh:48-49`. Own: `foo`, `test_`, `aleekhan` and a name one letter short are refused (exit 2) before the first DROP |
| REV-1954 | closed, one rest | The report of 09.7 says now that log 31 failed and that logs 01-06 are older than the commit. The repeat it names does not exist yet: REV-1958 |

## THE GUARDS OF 0910
- The exception is narrow: only MACHINE, only when the machine is out of use, only with the same serial, operation, machine, slot, start and end as in the base version, and only when the run lists that operation as frozen. Everything else falls through to the unchanged check of 0047 with its lock. State of the run, estimate and version are checked before it.
- The machine is read without a lock first. That is safe: if it is retired after that read, the old check reads it again with `FOR SHARE` and refuses.
- `line_id` and the minutes of the row are not compared. Harmless, and the docstring names exactly what is compared.
- The reverse is byte for byte the text of 0047 (test in log 02). That it is not refused is right: no data is lost, and the consequence is in `ROLLBACK.md`.

## THE MERGE (own: `git show --remerge-diff 595ef2d8`, every changed file outside the migrations; 0900 and the golden file by their statistics)
- `snapshot.py`: both conditions are there. Frozen operations count as FIRM only with a standard that is published, measured and not flagged for re-study. Right by DEC-085 (a) and DEC-011 items 7 and 8.
- `ActionError.tsx`: `fields` and `says` (theirs), `reasons` and `title` (ours) all work; `says` goes first. `errorLabels.ts`: `REASON8_AT` first, `REASON8` before `REASON9`. Own: 8 vitest files of PHASE_04, 07, 08 and 09, 172 passed.
- `test_phase08_matrix.py`: their step to 0808 replaces ours and does the same; no assertion is lost except the one that only checked our own step.
- Migration tests of PHASE_03 to 06 and `test_phase06_matrix.py`: only the name of the last migration and the comment differ. No PHASE_07 or PHASE_08 file of theirs differs from beea2c7c (checked: production, quality, engineering, warehouse, `labels08.ts`).

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = a temporary test, deleted afterwards.

- R01 ✔ Planning, one migration, tests, ops and notes. Nothing in `handoff/`, `control/`, `docs/api/` (own).
- R02 ✔ with REV-1956. Nothing else is decided on behalf of the employer; the open points 1 and 3 of section 41 are left to him.
- R03 ✔ Logs 02, 05, 07 and 08: migrations up and down for PHASE_05, 08 and 09. Logs 1003, 1005, 1006: 5, 5 and 9 passed. 1004 open.
- R04 ✔ The apply stays one transaction. A serial that is left out gets no commitment and no date (`without_open_work`; own run), and an apply that does not name its order is refused with `APPLY_SCOPE_INCOMPLETE`.
- R05 ✔ with REV-1956. Own: 62 tests passed (machine, delivery planning, PHASE_05 pure) plus 2 probes.
- R06 ✔ No contract change; log 05: 209 passed.
- R07 n/a No page changed in 09.6d.
- R08 ✔ No permission, secret or personal data in the diff and logs.
- R09 ✔ 0910 only reads the machine table. It replaces two functions of PHASE_05; that is named in the notes.
- R10 n/a
- R11 ✔ with REV-1958. Rollback described; drill and rehearsal scripts expect 0910, their run is outstanding.
- R12 ✔ with REV-1958. Log 06 has one failure (count of functions), fixed and repeated in log 10.
- R13 ✔ Section 41 is honest, except for REV-1956.
- R14 n/a Left to the employer.

## ISSUES
- REV-1956 [P2, new in this step] `planning/solver.py:211-214` and the objective (`unscheduled`, all serials weigh the same) — **work in progress has lost its precedence when not everything fits.** Since PHASE_05 (2bee9795) a serial with frozen work had to be planned (`p == 1`). Now it competes with new serials on equal terms, also when it fits. It is then left out, and with the apply it loses its commitment, in favour of work that nobody has started. Notes section 41 speaks only of work that does not fit.
  Repro (probe on `_syn_snapshot`, 480 minutes, only P1 has the skill; serial WIP with one frozen operation in the past and one open one):
  - WIP needs 400, two new serials need 200 each. Before: WIP planned, both new ones out. Now: both new ones planned, **WIP out**.
  - WIP needs 300 and is late already (due -10), one new serial needs 300 and is on time. Before: WIP planned. Now: **WIP out**, the new one planned, because a late serial costs more.
  Not P1: the run names the serial as HARD `CAPACITY_INSUFFICIENT`, and a second person approves it.
  Fix: keep the precedence and still never become INFEASIBLE: a weight of its own above `unscheduled` for serials that have both fixed and open work. If the new behaviour is wanted, the employer decides it and section 41 says so (DEC-088 names an order of the goals, but not this case). Test: both repros, and the case of REV-1952 stays OPTIMAL.
- REV-1957 [P3, disclosed as open point 2 of section 41, now tried] `planning/snapshot.py:148`, `runs.py:477`, 0910 — a horizon that starts on another second of the minute than the base version shifts frozen work by less than a minute. With a retired machine the run then fails as in REV-1951. Repro (probe): plan applied, work frozen, machine RETIRED, next scenario with `horizon_from` + 30 seconds → `IntegrityError ck_planning_resource_allocation_resource_exists` out of `execute_run`. The page sends whole minutes, so only the API reaches this.
  Fix: refuse a horizon that is not on a whole minute, in `scenarios._horizon`. Test: the repro through the service, 422 with the field.
- REV-1958 [P3] evidence — (a) `reports/phase-09/step-7/REPORT.md` names log 11 in `step-7-merge2/logs/` as the repeat of log 31; there is no such file. (b) "vitest 407 passed" in the report of 09.6d has no log. (c) Logs 1003-1006 were started at 11:13 UTC, before the commit (11:32), and their first line calls the tree "merge of beea2c7c", while the report says "already with 0910". Fix: add the two logs, and name the tree of 1003-1006 in the report. No code test needed.

## EMPLOYER ATTENTION
- یک تصمیم لازم است: وقتی ظرفیت برای همه کافی نیست، آیا کاری که تولیدش شروع شده بر سفارش‌های شروع‌نشده مقدم است؟ پیشنهاد: بله، مقدم باشد. از این گام به بعد دیگر مقدم نیست (REV-1956).
- وقتی خطی بسته می‌شود، کار نیمه‌تمام همان خط هنوز روی همان خط برنامه‌ریزی می‌شود و هشداری داده نمی‌شود (یادداشت‌ها، بخش ۴۱، مورد باز ۱). پیشنهاد: تا تصمیم برنامه‌ریز، با ذکر دلیل از برنامه کنار گذاشته شود.
