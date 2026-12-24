# PHASE_11 step 11.7 — Security & Ops (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.7 Security & Ops
COMMIT SHA: e4d0865 (worktree on f5f7255)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: PARTIAL = the checks of the brief are done; what needs an open decision, a real provider or the server of the factory is not. No step status, PASS or Gate is claimed, nothing is signed.
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm, Python 3.12.3, PostgreSQL 16.16; no private sources
```

## 1. Summary

- Every threat (R-01 to R-23) and every Gate criterion has a named test, or is named as open: `docs/security/PHASE_11_SECURITY_CHECKLIST.md`.
  R-18, R-19 and R-22 cannot be tested; the employer must judge them. R-10 and R-17 keep a rest risk.
- One defect found and fixed: the effective layout of a form asked for the person's rights once per field.
- The least-privilege database role can run a question, a simulation, a rule and a layout from draft to rollback. No grant was missing.
- **Two matters should be settled before real data:** the PostgreSQL log can hold values in readable form, and old backups keep
  the texts of the assistant longer than 90 days.
- No migration, no permission key, no grant, no provider, no outbound call from the product. The assistant stays OFF.
- Everything was tried with a scripted test provider and synthetic data. It says nothing about a real provider.

## 2. Changes

| Part | Files |
|---|---|
| Fix | `backend/platform_core/params/layouts.py` (`class_rights`), `params/field_values.py`: a right is asked once per class and answer; it is not kept for the next answer |
| New tests | `tests/test_phase11_step7_privacy.py` (7), `tests/test_phase11_step7_permissions.py` (6), `tests/test_perf_phase11.py` (4, marker `perf`) |
| Operations | new `ops/backup/drill_phase11.py`, `drill_verify_phase11.py`; changed `drill.sh`, `drill_seed.py`, `rollback_rehearsal.sh` (scenario M), `ops/db/roles_check.sh`, `tools/ci_local.sh` |
| Documents | new checklist; `BACKUP_RESTORE.md` 12, `ROLLBACK.md` 3g, `DB_ROLES.md`, `JOB_MONITORING.md` (11.7 additions), `CI.md` |

## 3. Results (`logs/`)

| Check | Result | Log |
|---|---|---|
| All tests of PHASE_11 with the new ones, planned contract, log redaction, fresh database | 1509 passed | `pytest_related.log` |
| Deliberate faults in a copy | 15 faults: 13 caught, 2 held by the second layer (6, 11) | `deliberate_faults.log` |
| Roles of the database | 332 passed, 0 failed | `roles_check.log` |
| Backup and restore | PASS; dump 334 ms, restore 2206 ms, small synthetic data | `drill.log`, `drill_report.json`, `phase11_before.json`, `phase11_after.json` |
| Rollback, scenarios A to M | 105 checks passed, 0 failed | `rollback_rehearsal.log`, `rehearsal_report.json` |
| Load | 4 passed; measured, no target | `perf_phase11.log`, `perf_phase11.json` |
| Secrets | 0 findings in 4342 files and 468 commits; repeated on the files at the end | `dependency_and_secret_scan.log`, `secret_scan_final.log` |
| Known vulnerabilities, shipped packages (Python lock, npm production) | none reported | `dependency_and_secret_scan.log` |
| Known vulnerabilities, build and test tools (npm) | **11: 2 critical, 1 high, 8 moderate** | the same |
| Licences | 32 packages: 30 pass, 2 reviewed exceptions, 0 fail | the same |
| ruff, format, mypy, missing migrations, tests of the tools | clean | logs of the same name |

- Both advisory services were reached: each was also asked about a version that is known to be vulnerable, and reported it.
- Faults 6 and 11: with the check of the tool removed, the read behind it still refused; with the check in the program removed, the
  database still refused an author who publishes his own rule. Fault 7 removes both layers and is caught.
- In a first round, fault 8 was also held by a second layer. It was changed to hit both layers, and is caught.
- The first drill failed because my test data had no number counter for orders. The data was corrected; the runs above came after that.
- The rehearsal ran by hand outside the logging script, so its log has no line with the command:
  `bash ops/backup/rollback_rehearsal.sh <work dir>`.
- `makemigrations --check` had no development database to compare the history with.
- Not run: the full CI (DEC-083), Playwright and frontend tests (no frontend file changed), tests with private sources.

## 4. Load

Volume: 300 rules, 50 000 field values, 25 000 questions, about 52 000 events. Median of 15 calls; one machine, no parallel users.
**The project has no target for PHASE_11**, so nothing here is "passed" or "too slow".

| What | Median | Statements |
|---|---|---|
| Most of the 38 reads | 29 to 42 ms | about 35, of which nearly all belong to login and rights |
| Effective layout, 60 fields | 80 ms (before the fix 660 ms) | 74 (before 886) |
| Field values of one record | 60 ms (before 92 ms) | 53 (before 116) |
| List of rules, 50 rows | 199 ms | 178, three more per row |
| Lists of revisions, questions, dead letters | 87 to 132 ms | one more per row |
| Health of the subsystems | 378 ms | 209 |
| Queues | 237 ms | 118 |
| One rule evaluated | 4.2 ms | 4 |
| Simulation over 3001 orders | 0.29 s | 51 |
| One question with two tool calls, without the time of a provider | about 460 ms | 399 |
| Retention: 25 201 questions | 2.2 s for the first 500, 44 s for the rest | 2121 per 500 |

The "before" figures come from my run during the step, before the fix; their log was not kept.

Indexes: the lists use them. Health, queues and the retention read the tables of events and questions as a whole. At this size that is
bearable. If the table of questions grows, a partial index on the questions with text helps; it is not indispensable, so there is no migration.

## 5. Found and not fixed

| # | Finding | Who |
|---|---|---|
| 1 | The log of PostgreSQL with default settings holds the value of a refused statement; with slow-statement logging also accepted ones. Settings that stop it were tried (`pg_server_log.log`) and are in `JOB_MONITORING.md` | IT, before real data |
| 2 | Texts deleted after 90 days survive in older backups, and open with the key. Options A to D in `BACKUP_RESTORE.md` 12 | employer |
| 3 | Dynamic field values and customer data are readable in the database and its dumps; encryption of disk and backup files is not set up (carried) | IT |
| 4 | After a restore, tool permissions taken back since the backup, an assistant switched ON and an older cost counter come back. The steps are written down; the program does not enforce them | IT |
| 5 | 11 npm findings in build and test tools. `cross-spawn` concerns Windows, so also the machine at work; `vite` concerns a development server open to the network, and ours listens on 127.0.0.1. Two of the fixes go outside the stated version range | coordinator |
| 6 | One to three statements per row in four lists; health and queues repeat the same readings; the tool list needs 121 statements | later step |
| 7 | Log lines about a failed question or simulation carry no id, because the shared list of log keys does not allow one | coordinator |
| 8 | Nobody is told when the assistant stops because of its cost; no timer runs the monitoring commands (carried from 11.6) | employer, IT |
| 9 | Limits in older service units can end a running job by force (carried, DEC-024) | employer |
| 10 | A refusal repeats the *name* of an unknown property to the person who sent it, as everywhere in the API; no value | none needed |

## 6. Open decisions

DEC-134, 138, 139, 140, 141, 142, 144, 024 and the Gate of PHASE_06 are open and stay closed in the program. DEC-135 is PROVISIONAL.
No decision was opened. The signature rows of the checklist are empty.

## 7. Rollback

Revert the commit. No migration and no data. The fix changes only how often a right is asked, not the answer.

## 8. Follow-up: REV-1201, 1202, 1203 (review of 11.6, round 2) and REV-1211 to 1214 (review of 11.7)

COMMIT SHA: PENDING_COMMIT_SHA (worktree on 600e3e3). Preparatory; no step status, PASS or Gate is claimed.

| Issue | What changed |
|---|---|
| REV-1201 (P2) | A field that a condition (`required_if`) of a layout in force now or later reads cannot be retired. Program: 409 `FIELD_CONDITION_IN_USE`, with form, revision and field in `errors[].field`; the mandatory case names its place now too. Database: guard in 1102. The request stays open. A layout whose condition reads a retired field cannot be submitted, published or put back; a waiting request stops no publication, and its approval is refused afterwards. Both orders of the race are tested, in the program and in the database. Page 42 has the text |
| REV-1202 | Deferred check in 1104: an approved request without its retired field is refused at commit |
| REV-1203 | Page 42 says that the list of requests (and the list of authors) could not be read; "not received yet" is only shown while it is on its way |
| REV-1211 (P2) | Test: a value stored before its field was hidden is in no read and in no answer of a change |
| REV-1212 (P2) | Drill and test search hex, base64 and base64url, padded and not, each with a positive control. The drill searches for every planted spelling before it reads the dump |
| REV-1213 | `ops/backup/phase11_guards.txt` holds 373 guards by name (110 triggers, 257 constraints, 6 unique indexes); one that is missing or switched off is named and fails the drill. New checks: two people for a retirement and for a tool permission, a retired field and its approved request. The seed retires a field |
| REV-1214 | The checklist names `test_protected_jobs_are_never_cancelled`; rows R-13 and 4.4 name the new tests |

Contract of the phase: `0.10.0-unmerged` (one more reason code). No new migration number, table, permission or grant.

| Check | Result | Log (`logs/`) |
|---|---|---|
| Fields, layouts, rules, schema, races, events | 255 passed | `followup-pytest_fields_layouts_races.log` |
| 11.7 tests, new tests of the drill scripts, API and contract | 146 passed | `followup-pytest_step7_contract.log` |
| Migrations 1101 to 1104 up and down | 9 passed | `followup-pytest_migrations.log` |
| Deliberate faults in a copy | 7 of 7 caught | `followup-deliberate_faults.log` |
| Backup and restore | PASS | `followup-drill.log`, `followup-drill_report.json`, `followup-phase11_before.json`, `followup-phase11_after.json` |
| Rollback, scenarios A to M | 105 checks passed, 0 failed | `followup-rollback_rehearsal.log`, `followup-rehearsal_report.json` |
| Roles of the database | 332 passed, 0 failed | `followup-roles_check.log` |
| Frontend unit tests of the phase, types, lint | 44 passed, clean, clean | `followup-frontend_*.log` |
| Playwright, page 42 | 5 passed (4, and 1 with the server down) | `followup-playwright_page42.log` |
| ruff, format, mypy, missing migrations, secrets | clean | logs of the same name |

- With the check in the program removed, the database still refuses, but the answer no longer names the layout; the test sees that.
- In a first run one new test of the drill checks failed because of its own set-up, and the roles check had four failures because
  I gave it a database name its script does not accept. Both were run again; the logs are of the second run.
- The guard list compares names and whether a guard is switched on, not the text of a function.
- A condition is only looked for in layouts in force now or later. For a record made under an older layout, a duty from a condition
  that reads a field retired since is no longer stated. The same already held for a field that was itself mandatory there.
- Not run: the full CI (DEC-083), migration tests of phases 03 to 06 (the rehearsal takes 1101 to 1104 down and up in every scenario).
- Rollback: revert the commit. Migrations 1102 and 1104 are unmerged; a database that has them already must be built again.
