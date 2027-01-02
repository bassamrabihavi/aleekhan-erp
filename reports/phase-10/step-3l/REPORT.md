# PHASE_10 / 10.3l — deputies for a pay change about the production manager or the owner; label of estimated times
1. IDENTITY: worktree at 440d804, **not committed**; the first part is in the WIP commit 2a0f5b1, the rest is staged. Backend, ops and documents. Synthetic data only.
2. SCOPE: P10-D18 (b) (employer, 2026-12-30), DEC-011 item 7 (REV-1476), REV-1511. Not built: P10-D19. PHASE_06 0064 is not merged.
3. DEPUTIES (migration 1010, matrix v10.3)
   - Two roles, `pay_deputy_production` and `pay_deputy_owner`, each with one new narrow right. A role and not a table: an assignment is already audited, revocable, can end by
     itself, waits for a second person and has its page; the database can guard it. Nobody is assigned, no name is stored.
   - He sees and decides only a request about somebody who holds that stage himself, only at that stage; 404 for all others. Fresh MFA, purpose, one log row per view.
   - Never the requester, writer, person concerned or an earlier decider. Engine and database.
   - Naming him needs a second person; DEC-055 (the owner alone, for a first holder) does not apply to these two roles.
   - `waiting_for` in list and view: `STAGE_HOLDER`, `DEPUTY`, `DEPUTY_MISSING`, `STAGE_HOLDER_MISSING`, or null.
   - Two production managers: the other one or the deputy decides, whoever is first. Subject with both roles: one deputy per stage, one person decides only one. Deputy gone: it waits, the next
     one finds it. Subject loses the role: an ordinary request. HR stage: no deputy, not asked.
4. ESTIMATED TIMES (migration 1011): `estimated_time` on the estimate and its lines, written by the database from the basis of the time standard at calculation, never changed later. In estimate,
   lines, list and offers, for all their readers, also when amounts are hidden; it says nothing about an amount. The price is not refused. **Old estimates: null = not recorded.**
5. REV-1511: the hook of `run_idempotent` is called inside the block that releases the claim. The new test fails on the code before.
6. KNOWN LIMITS
   - The owner can still make a second account of his own the approver (P10-D19, way 2), or reset the password of the deputy.
   - Without the link from the roster entry to the user the system cannot see that a request is about the holder himself.
   - The reverse of 1011 drops the labels; after going up again these estimates say "not recorded". The reverse of 1010 is refused once a deputy was named, also if his assignment has ended.
   - Not run: full suite, frontend, e2e, performance, general drill.
7. ROLLBACK: migrate to 1009 and revert the code.
8. NOTE ON THE LOGS: the runs are on a copy of exactly the staged tree. `first_run_*` and `second_run_*` are earlier runs on the unfinished code. One more run of the role check failed (2 checks) because its
   database had a name that the seed refuses; it was repeated with a right name.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy (606 files), makemigrations --check | clean |
| `second_run_07_pins.log` | pytest pins of phases 01 to 06, earlier run | **1 failed**, 428 passed: version of the two new roles in a pin; fixed |
| `01_deputy_pay.log` | pytest deputies, HR services and races, inactive person, idempotency engine | 115 passed |
| `02_api.log` | pytest estimated time, contract, access, pay API, security | 55 passed |
| `03_matrix.log` | pytest matrix and pay role with 1004 to 1011 down and up | 33 passed |
| `04_engine.log` | pytest costing engine, outdated, races, bases, reviewer, labour rates | 217 passed |
| `05_jobs_schema.log` | pytest jobs, schema, metrics | 104 passed |
| `06_migr_03_05.log` | pytest migration round trips of phases 03 and 05 | 10 passed |
| `07_pins.log` | pytest pins, schema, privacy, events of phases 01 to 06 | 421 passed |
| `08_matrix06_dec011.log` | pytest matrix of phase 06, DEC-011 | 33 passed |
| `09_migr_04_06.log` | pytest migration round trips of phases 04 and 06 | 18 passed |
| `roles_check.log` | ops/db/roles_check.sh, DATABASE_URL unset | 397 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh, DATABASE_URL unset | 32 passed, 0 failed |
