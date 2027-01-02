VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3o (merge of PHASE_06 ca52d8e; the cost takes the time of a style group). COMMIT: 890b12c9 (parents bbe9c00a and ca52d8e4); tests run on HEAD 95f4d2c5, which has 10.3p on top and the same backend as 6251afbb. Advisory: work ahead of the formal start.
No P0, P1 or P2. Two P3.

THE MERGE
- Method: the automatic merge was made again and compared with the commit (`--remerge-diff`). 17 files were changed by both sides; every difference to the automatic merge was read.
- Both sides are kept: the event list, its golden file and the pins of phases 01 and 03 to 06. Where a side was dropped, it was a value that 1004 or 1005 changes later (for example `production_manager` 10.1). No assertion of either side went.
- `control/`, `handoff/`, `openapi-draft.yaml` and all migrations below 1001 are equal to ca52d8e. No conflict marker is left.
- Databases built from the three trees: the merge at 0064 equals ca52d8e at 0064 (schema, roles, grants). The merge at 1013 differs from the branch before it only by the two tables of 0064, its three permissions, their grants and version 6.4.
- 1005 now expects 6.4 for `production_manager` and gives 6.4 back: 1005 down equals 1005 up, and 0064 again equals 0064. The other three roles of 6.4 are not touched by PHASE_10.
- The merge onto the branch (a5e9e18e) has no change of its own; the backend after it equals 6251afbb.

CHECKS (own runs, own databases, synthetic data)
- R01 ✔ Merge and the cost rule it makes possible. Two places outside PHASE_10 that do not know group times are reported, not changed (`engineering/release.py:94` confirmed by reading).
- R02 ✔ No new rule: signed DEC-011 item 6 and DEC-167. The choices are in the packet as our own.
- R03 ✔ Estimate and group decision both run in the unit of work, and the database asks for an APPROVED group at the moment of the line. A duplicate line for one operation is refused.
- R04 ✔ 1014 down equals 1013, up equals 1014, and the same after a way back to 0064 and up again. The two guards change only in the named lines. Reverse refused while a line names a group (test).
- R05 ✔ ruff, ruff format, mypy (617 files), makemigrations --check: clean (own run).
- R06 ✔ Finance, commercial officer and manager see no lines and no group for an estimate with a hidden labour rate; the owner does (probe).
- R07 n/a No page in this step; see REV-1592.
- R08 ✔ No new right. Past the engine: wrong group, other operation code, operation of another OPC, replaced group: refused (test).
- R09 ✔ The cost calls `engineering/time_groups.find_reusable`, as planning does. It does not copy its rules.
- R10 ✔ 54 (group time, deputies), 155 (costing), 226 (style groups of PHASE_04, pins, events, schema), 50 (matrix, roles) passed. `roles_check` 415/0, drill 32/0. Own probes: an older revision of the same style gives its time through the group; of two groups the first by code is named, and when it loses the style the estimate stays current; another number of persons gives no time, no total and makes the old estimate outdated. Not repeated: the pytest round trips of phases 03 to 06 (replaced by the comparison above), contracts of phases 03 to 06, frontend.
- R11 ✔ The list of estimates asks no group. A single estimate asks per operation without an own time.
- R12 ✔ Contract, tables, runtime and jobs document match the code.
- R13 ✔ No private data in the PHASE_10 part of the diff.
- R14 n/a Owner acceptance at the Gate.

ISSUES
- REV-1591 [P3] backend/platform_core/migrations/1001_phase10_schema.py:26 — 1001 now needs 0064. A database that already has PHASE_10 on top of 0063 cannot be migrated any more: `InconsistentMigrationHistory`. Repro: database at 1013 from bbe9c00a, then `migrate` with this code. Nothing is changed, but no document says what to do. It concerns only test and demonstration databases. Fix: one paragraph in PHASE_10_JOBS.md: build it anew, or go back to 0063 with the code from before the merge first. Regression test: none.
- REV-1592 [P3] frontend/src/pages/PricingPage.tsx:376 — a line whose time comes from another style looks like one with an own time; `style_time_group_id` is not read. The page of the time studies labels such a time «زمان استاندارد گروه». Fix: the same label in the page step. Regression test: page test with such a line.

EMPLOYER ATTENTION
- بهای محصول اکنون می‌تواند از زمانِ مدل دیگری در همان «گروه زمان مدل» حساب شود، فقط اگر مهندسی آن گروه را تأیید کرده باشد. این همان قاعده‌ای است که امضا کرده‌اید؛ تصمیم تازه‌ای لازم نیست.
