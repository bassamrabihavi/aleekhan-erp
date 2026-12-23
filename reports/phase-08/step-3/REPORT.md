# PHASE_08 step 08.3 — Domain engine, independent part (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.3, partial scope
COMMIT SHA: bf895c9
BRANCH/PR: claude/project-thread-30sdj2 (base b5bf1a5)
STATUS: PARTIAL by design - what needs nothing from PHASE_07 / PHASE_09
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Purpose and limits
Use cases on the 08.2 tables: grade codes, customer standards, sampling plans, defect codes, defect reports, NCR, CAPA, deviation permits, and the
pure rules for grades, permits and lots. No migration of its own. The 08.2 review (REV-1220 – REV-1226) was fixed in
the same working tree; the database side is in `reports/phase-08/step-2/REPORT.md` §11, the engine side in §5a here.
- **Not usable in the product:** no quality permission is seeded (N8-1), so every command and read answers 403. Tests seed their own.
- **Not built:** inspections, submissions, dispositions, release records, product holds, returns, API, UI, permission seed.

## 2. Actual changes
| File (`backend/platform_core/`) | Content |
|---|---|
| `quality/commands.py` | the one way to run a command: permission, gate, unit of work, idempotency, locks, version, audit + event |
| `quality/gates.py`, `refusals.py` | six closed gates, one per decision; refusal reasons |
| `quality/pure.py`, `machines.py`, `inputs.py` | rules without a database; state machines (= 08.2 life cycles); input checks |
| `quality/services/` | `grades`, `standards`, `sampling`, `defects`, `ncr`, `capa`, `permits`, `holds`, `reads`: 41 commands |
| `engine/events.py` + golden | 49 event types added, none changed |
| `tests/` | `phase08_world.py`, `test_phase08_engine_pure.py`, `_services.py`, `_races.py`, `golden/phase08_refusals.golden.json` |
| `docs/discovery/PHASE_08_INTEGRATION_NOTES.md` | §8 – §12: gates, texts for ERROR_CODES, EVENT_CATALOGUE, CHANGELOG, notes for later steps |

## 3. How a command runs
Permission (403 / 404, 401 without fresh MFA) → gate (409) → audit chain lock → idempotency over **all** arguments (other arguments with the same key:
422) → row locks → `If-Match` (428 / 412) → rules → audit row and event. A refused command writes nothing and does not use up its key.
- Lock order here: standard before revision, case before action before report, permit last; a step backwards raises an error. Work batch and QC release record
  come before the permit when they exist.
- The decider is never the author, the submitter or **anybody who edited the draft** (`content_editors`, recorded by the database, which refuses it too).
- Events carry ids and states only.

## 4. Gates (all closed; opened in tests only)
| Gate | Closes | Reason |
|---|---|---|
| DEC-019 Q2, material list | approval of a material grade | `GRADE_POLICY_NOT_DECIDED` |
| DEC-019 Q6 | approval of a permit | `DEVIATION_POLICY_NOT_DECIDED` |
| N8-2 | approval of a defect code | `DEFECT_MASTER_NOT_DECIDED` |
| N8-3 | approval of a sampling plan | `SAMPLING_NOT_DECIDED` |
| N8-6 | plan approval, verification, closing, cancelling an approved action, effectiveness check | `NCR_POLICY_NOT_DECIDED` |
| N8-8 | approval of a permit that is not about a grade (needs Q6 as well) | `DEVIATION_KIND_NOT_DECIDED` |

The code behind a gate follows the recommended option of the decision inputs. **None of these options is approved by the employer** (`gates.IMPLEMENTED`).
The N8 proposals have no DEC id, so `decision_id` stays empty and the proposal is named in `detail` (as in PHASE_07).
Open because decided: DEC-019 Q1, Q2 for products (only A+ / A / B / C with their rank), Q3 (no approved standard of this customer: `NO_APPROVED_SPEC`).

## 5. Verification (`logs/`, PostgreSQL 16.16, related tests only, DEC-083)
| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | `ruff check .`, `ruff format --check .` from the repository root | PASS, 826 files | `../../step-2/logs/01_ruff.log` |
| 2 | `mypy .` | PASS, 525 files | `../../step-2/logs/02_mypy.log` |
| 3 | `makemigrations --check --dry-run`, `check` | PASS, no changes | `../../step-2/logs/03_makemigrations_check.log` |
| 4 | pytest: pure, service and race tests of the engine | PASS, 91 passed | `05_pytest_engine.log` |
| 5 | pytest: 08.2 schema, race, migration and contract tests | PASS, 89 passed | `../../step-2/logs/05_pytest_phase08.log` |
| 6 | pytest: events, outbox, audit, redaction, privacy, PHASE_06 pure rules | PASS, 386 passed, 3 skipped (need private files) | `07_pytest_events_privacy.log` |
| 7 | pytest: static contract tests | PASS, 119 passed | `08_pytest_contract.log` |
| 8 | mutation of 18 engine rules in a copy of the repository | PASS, 18 of 18 detected | `09_mutation.log` |
| 9 | `tools/secret_scan.py` | PASS, 0 findings | `../../step-2/logs/04_secret_scan.log` |

- Rows 1, 2, 3, 5 and 9 cover both steps; one log each, stored with step 2.
- Every successful command in the service tests (`World.do`) is repeated with the same key and with each argument changed.
- An earlier mutation run found that no test needed the row lock on the standard, because the audit chain lock already orders all engine commands;
  `test_commands_wait_for_the_row_lock_alone` was added for the standard, the case and the permit.

Not run: full suite, the engine as the restricted database role (`roles_check.sh` runs the tables, not the engine), frontend, Playwright.

## 5a. Changes after the 08.2 review
| Topic | Engine |
|---|---|
| REV-1220 | the editor check reads `content_editors`. In an update the header row is written before child rows are removed, as the database requires. Rejecting, retiring and revoking exclude the editors too |
| REV-1221 | no change needed: `verifyNcr` adds its files in the same command. A file already used for an earlier verification of the case is refused, a new one is needed |
| REV-1222 | a permit names an APPROVED, not ended product standard of the customer of the serial's order, checked at drafting, submission and approval (`NO_APPROVED_SPEC`, `SUBJECT_REFERENCE_MISMATCH`) |
| REV-1225 | a defect code of the other subject is refused (`SUBJECT_REFERENCE_MISMATCH`) |
| No gap | approving with a later start only sets the end of the revision in force, which stays APPROVED until then. A start now ends it at once. An earlier start replaces a scheduled revision. Retiring a scheduled revision gives the one before it its old end back. The effective read uses the period, so the change happens at its time without a job. New event `quality.spec_revision.window_changed` |
| Contract | the 17 reasons are in `refusal_reasons` of `docs/api/planned/phase-08.yaml`, `effective_to` in the revision; the test now requires every engine reason to be listed |

## 6. Deviations and choices to review
1. **A permit needs quality and commercial approval, for material and process also engineering, and the customer's consent file for a lower grade.** Proposal
   behind Q6. One person in two capacities is refused.
2. The role behind the capacity QA is `quality_manager`, which does not exist yet (N8-1).
3. A standard without grade criteria is refused at submission too, also for a material standard.
4. A revision whose period is over keeps the state APPROVED until the next approval or retirement writes the end state. Reads and the database use the period.
5. Commands use `ProposalNotApproved` for N8 gates.
6. No event `deviation_permit.used` (named in discovery §7): what is left is derived.
7. `eligible(...)` equals the PHASE_06 rule over all tested combinations and is not wired.
8. The hold read of a lot reads the PHASE_06 model with the permission `warehouse.stock.read`, because PHASE_06 has no service read for one lot.
9. The planned list operations use a cursor; `reads.py` pages with `limit` / `offset` (checked, 400).

## 7. Known gaps
- Goods inspected under a standard revision that has ended since cannot get a new permit that names it (follows from REV-1222).
- A retired grade code can never be entered again (UNIQUE), also a decided one such as A. Retiring is open to the approver role.
- A critical defect does not force a hold (N8-2); no longest window for a permit; the permit quantity is not compared with the order.
- Case and permit numbers are interim, unique text (`NCR-<year>-<random>`), the format is part of N8-6.
- `expire_due` is not scheduled. Validity is always checked against the clock, so nothing depends on it.
- `release_refusal` and `remaining_quantity` have no caller until the release record exists.

## 8. Open questions
- Employer: DEC-019 Q4 – Q7 and the material list, N8-1 … N8-9; may one person approve a permit in two capacities; do material standards need a customer (card open until
  04:13 UTC; left as they are).
- PHASE_07 / 09: place of the permit row relative to the stock balance in the lock order; which permission operators use for the hold read.
- PHASE_06: a small service read for the quality status of one lot.

## 9. Rollback
Revert the commit; the 08.2 migrations go back as described in the step-2 report. No data. Events and audit rows cannot exist, because no permission is seeded.

## 10. Rework after REVIEW.md (REV-1240 – REV-1245) and DEC-019 Q6, made with 08.4 (uncommitted, base 8c1ff2a)
Where this section and §4, §6, §7, §8 differ, this section is valid. Results and mutation runs: `reports/phase-08/step-4/REPORT.md` §5.
| Item | Change | Tests |
|---|---|---|
| REV-1240 | A permit names a standard of the product type of its serial (or of all types), in force at some time within its window. Checked on creation, change, submission and approval, and by the database. Reasons `SUBJECT_REFERENCE_MISMATCH`, `NO_APPROVED_SPEC` | `test_rev1240_*` (engine, database) |
| REV-1241 | `retire_grade` refuses A+, A, B, C (`GRADE_IS_DECIDED`) and a grade that an approved standard uses, also a scheduled one (`GRADE_IN_USE`). The same in the database | `test_rev1241_*` (engine, database, race) |
| REV-1242 | Text that is not valid Unicode is refused before the payload hash; times outside 2000-01-01 … 2199-12-31 are refused. 400 in the API. The bounds are technical, no factory rule | `test_rev1242_*`, `test_text_and_times_that_no_database_takes_are_400` |
| REV-1243 | The three missing tests: submitter of a standard, submitter of a permit, older sampling revision | `test_rev1243_*` |
| REV-1244 | Both points are named under N8-6 in `PHASE_08_DECISION_INPUTS.md`. No code change | — |
| REV-1245 | A retirement may name a later end (`effective_to`): the old standard stays in force until then, and the new ones start at that time. No gap; order of steps in DISCOVERY §6.1. A retirement without an end still works at once | `test_rev1245_*`, `test_the_level_of_a_standard_changes_without_a_gap` |
| DEC-019 Q6 | Decided (employer card, 2026-12-23 04:34 UTC). The gate is open for a lower grade: quality manager and commercial manager, two people, consent attached. Other kinds stay behind N8-8 | `test_permit_needs_quality_and_commercial_by_two_people`, `test_q6_*` |

- §4: five of the six gates are closed. §7: a decided grade can no longer be retired. §8: materials are decided (one factory standard), one person in two
  capacities is decided (no), the lock order is agreed (work batch, QC release, deviation permit, stock balance).
- **Still open:** the longest window of a permit; no limit is enforced.
