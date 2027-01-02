# PHASE_10 / 10.3p — a deputy for pay holds none of the three approval stages (REV-1566); backup before a way back (REV-1567)
1. IDENTITY: unstaged on top of the index of 10.3o, **not committed**. Synthetic data only.
2. RULE: the second of two assignments that make one person deputy and holder of a stage is refused, in both orders, for every pair of the three deputy rights and the three stages (also a deputy of another stage than his own).
   It asks for the rights and not for the names of roles, so the owner role and a role of our own making count. An assignment counts while it is active or waits for approval and has not ended, for the whole factory.
   A role for one unit does not count: it gives no stage and makes no deputy in PHASE_10. Being deputy for several stays allowed, and so does holding several stages.
3. WHERE: one definition in the database (`phase10_pay_deputy_clash`), asked by the engine (409 `STATE_TRANSITION_NOT_ALLOWED`, `PAY_DEPUTY_HOLDS_STAGE` on `role_code`, nothing stored) and by the trigger `trg_role_assignment_pay_deputy`
   for every other way in, two sessions at once included. The app role can neither switch it off nor replace it.
4. MIGRATION `1015_phase10_deputy_apart` (1014 went to 10.3o): forward refused (`PHASE10_DEPUTY_HOLDS_STAGE`, names roles and no person) while somebody is both. Reverse loses nothing; as the newest migration it asks first whether
   another role holds a deputy right, so again nothing is undone before that answer (REV-1526). No permission, no role; matrix v10.4 stays.
5. TOO STRICT IN REAL CASES, not weakened: (a) with two HR managers one could be the owner's deputy while the other decides the HR stage; (b) a deputy who takes over a post for some weeks gives up his task as deputy first, and naming him again
   needs a second person; (c) a small staff needs up to three people outside the three posts, or one person for all three.
6. NOT COVERED, REPORTED: an HR officer who enters requests can still be made deputy; for a request he entered himself `DEPUTY_MISSING` is shown and another person is needed. The checklist says so. A later migration that gives a stage or
   deputy right to a role people already hold has to look for such persons itself.
7. REV-1567: the jobs document asks for a backup before every way back and says what is lost for good. The cause (1010 is asked last) stays until the temporary numbers are replaced, as the review proposes.
8. CHANGED TESTS: the case "his own deputy by mistake" cannot be set up any more and went. Two helpers that give one person every right leave out the deputy rights.
9. FIRST RUNS: pins: 1 failed, 315 passed (such a helper). My new test: 1 failed, 18 passed (wrong scope name in the test). One start of four parts ended at collection because of a colon in my contract text; those logs were overwritten by the repeat.
   Not run: full suite, frontend, e2e, performance, general drill and rollback rehearsal.
10. ROLLBACK: migrate to 1014 and revert.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy, makemigrations --check, comparison with ca52d8e | clean, equal |
| `first_run_apart.log` | pytest new test, first run | **1 failed**, 18 passed |
| `first_run_06_pins.log` | pytest pins, first run | **1 failed**, 315 passed |
| `01_deputies.log` | pytest deputy apart, deputies, pay roles, group time; 1009 to 1015 down and up | 65 passed |
| `02_matrix_pay.log` | pytest matrix, cancellation, inactive, HR services and races | 116 passed |
| `03_api.log` | pytest contract, API, access, pay API, security, reviewer | 63 passed |
| `04_roles.log` | pytest DEC-055, roles and role flows of PHASE_01, jobs, schema, labour | 162 passed |
| `05_migr_03_05.log` | pytest migration round trips of phases 03 and 05 | 10 passed |
| `06_pins.log` | pytest pins, schema, privacy 01, events, matrix 06, DEC-011, style time groups | 316 passed |
| `07_migr_04_06.log` | pytest migration round trips of phases 04 and 06 | 18 passed |
| `08_all_rights.log` | pytest users of the changed helper: contracts 01 to 06, BOLA, step 5 | 1209 passed |
| `roles_check.log` | ops/db/roles_check.sh, DATABASE_URL unset | 415 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh, DATABASE_URL unset | 32 passed, 0 failed |
