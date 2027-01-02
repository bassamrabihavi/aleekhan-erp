# PHASE_10 / 10.3o — merge of ca52d8e (accepted PHASE_06, DEC-011 rule 6); the cost takes the time of a style group
1. IDENTITY: branch head bbe9c00 merged with ca52d8e in the index, **not committed**. Synthetic data only.
2. MERGE: both sides kept in 13 files (events head, event golden, pins of phases 01 and 03 to 06). 1001 depends on 0064. `control/`, `handoff/`, `openapi-draft.yaml` and all migrations below 1001 equal ca52d8e.
   Role versions: 1005 now takes `production_manager` from 6.4 (was 6.3) and gives 6.4 back. No other role of ours is in v6.4. The drill goes down to 0064.
3. WHAT THE COST DID WITH A STYLE THAT TAKES ITS TIME FROM A GROUP, before this step
   - It did not find the standard: `TIME_STANDARD_MISSING`, the estimate stays INCOMPLETE, no wrong price. Planning found it. The reason was our own guard of 1002: a standard of another style is refused "until its rule exists".
     The rule exists now (DEC-011 signed, DEC-167 confirmed), and a time that is approved was reported as missing (INV-10-06). So this was built, with a migration.
4. NOW
   - The cost takes exactly the time that planning takes (`time_groups.find_reusable`): only if nothing at all is published for the operation itself, and only if exactly one source is left.
   - The line names the standard of the other style with its number (`source_id`), the group (`style_time_group_id`, new) and the operation of this estimate (`opc_operation_id`, now stored; also for a line without a time).
   - `estimated_time` is that of the source, in engine and database: an ESTIMATE source is labelled and not refused, as decided for own times.
   - Outdated (`TIME_STANDARD`): group without the source, a second source, source replaced or flagged for re-study, an own time published, a group approved after an estimate without a time. Not outdated: a new revision of the group that leaves the same time.
   - The list of estimates does not find a changed group by itself (`known_outdated`); the single estimate, the review and every step of an offer do. That was so for new standards already.
5. MIGRATION `1014_phase10_group_time`: two nullable columns, one CHECK, two partial unique constraints for one, two guards of 1002. The database takes a time of another style only with an APPROVED group of both styles and the same
   operation code. No row changed. Reverse: refused while a line names a group; otherwise the guards of 1002 byte for byte. The operation of a time line goes with its column, also when a longer way back is refused further down.
   **Number: 1014 was meant for part 2; the merge has to stand alone, so part 2 is 1015.**
6. NOT OURS, REPORTED: `engineering/release.py` (time view of the package) and `api/phase05/program_views.py` (`committable` of a demand) still ask only for the own standard, so they show a style with a group time as without one, while the scheduler uses it.
7. KNOWN LIMITS: our own choices are in the packet ("DEC-011 item 6"). Not run: full suite, e2e, performance, general drill and rollback rehearsal. The first runs failed and are kept: two tests of mine read lines from an answer that has none; four
   tests and one check of the drill expected 1013 to be the newest migration or knew no new column.
8. ROLLBACK: migrate to 1013 and revert, while no estimate uses the time of a group.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy (615 files), makemigrations --check, comparison with ca52d8e | clean, equal |
| `first_run_01_cost.log` | pytest cost, first run | **2 failed**, 202 passed |
| `first_run_03_matrix_pay.log` | pytest matrix and deputies, first run | **4 failed**, 90 passed |
| `first_run_phase10_drill.log` | phase10 drill, first run | **1 failed**, 31 passed: the operation column goes with 1014 |
| `01_cost.log` | pytest group time, labels, outdated, services, rules, races, bases, reviewer | 204 passed |
| `02_api.log` | pytest contract, API, access, pay API, security | 47 passed |
| `03_matrix_pay.log` | pytest matrix, pay roles, deputies, cancellation, inactive; 1004 to 1014 down and up | 94 passed |
| `04_labour_jobs_schema.log` | pytest labour, disclosure, jobs, schema, metrics, HR | 262 passed |
| `05_migr_03_05.log` | pytest migration round trips of phases 03 and 05 | 10 passed |
| `06_pins.log` | pytest pins, schema, privacy, events, matrix 06, DEC-011, DEC-055 | 443 passed |
| `07_phase04_groups.log` | pytest style time groups of PHASE_04 (0064 down and up), contracts of phases 03 to 06 | 892 passed |
| `08_migr_04_06.log` | pytest migration round trips of phases 04 and 06 | 18 passed |
| `frontend.log` | frontend lint, typecheck, unit (only merged files changed) | 418 passed |
| `roles_check.log` | ops/db/roles_check.sh, DATABASE_URL unset | 412 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh, DATABASE_URL unset | 32 passed, 0 failed |
