# PHASE_09 step 09.3 — Engine, part A (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_09 (NOT formally started)
STEP: 09.3, part A only
COMMIT SHA: f1c1a4c (engine acef1fb, four more tests f1c1a4c) (base 61450f5)
BRANCH/PR: claude/project-thread-3syo2e
STATUS: PARTIAL by design - only what needs no stock, QC release or departure
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent, cut off by the usage limit before its report; checked and finished by the orchestrator)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and limits
Use cases on the tables of 09.2 part A: finished-goods locations, Rahkaran sales issues, shipment plans up to "document matched", and reads.
Touched: FG-01 (3 and 7 of 10 with one document), FG-02 (a document exists once and posts no stock), INV-09-05, -06, -08, -09 as far as plans go.
- **Work-ahead.** A PASS is no phase start. Status file, lock and shared registers were not touched.
- **Not built (part B):** receipt, stock, count, pick, departure, proof, return, closeout. No stub pretends to do them.
- **No permission is seeded and no route exists**, so every call answers 403 in the product. No migration.

## 2. Actual changes
- `backend/platform_core/dispatch/`: `commands.py` (one way to run a command), `inputs.py`, `refusals.py`, `services/{locations,documents,shipments,reads}.py`: nine commands, seven reads.
- `engine/events.py` + `event_catalogue.golden.json`: 11 event types, ids and states only.
- Tests: `phase09_world.py`, `test_phase09_engine_{pure,services,races}.py`. Notes: `PHASE_09_INTEGRATION_NOTES.md` §10 – §14.

## 3. How it is safe
One transaction per command: permission → audit chain lock → idempotency claim over all arguments → row locks in one order → `If-Match` → rules →
write, audit, outbox, stored answer. A refusal writes nothing and keeps its key free. Every UPDATE names its person (REV-0948). The database guards of
09.2 stay behind the engine, and their rule names become contract reasons. Who entered a document cannot match it. What part A
cannot know is named in `not_available` / `not_checked`; `eligible` is always false.

## 4. Verification (`reports/phase-09/step-3/logs/`, PostgreSQL 16 local, related tests only, DEC-083)
| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | `ruff check .`, `ruff format --check .`, `mypy .` | PASS, 526 files | `01_static.log` |
| 2 | `makemigrations --check --dry-run`, `check` | PASS, no changes | `02_makemigrations_check.log` |
| 3 | `tools/secret_scan.py` | PASS, 0 findings | `03_secret_scan.log` |
| 4 | pytest: engine pure + services | PASS, 132 passed | `04_pytest_engine_services.log` |
| 5 | pytest: engine races + database races | PASS, 37 passed | `05_pytest_engine_races.log` |
| 6 | pytest: events, schema, planned contracts, pure rules, PHASE_09 schema | PASS, 116 passed | `06_pytest_related.log` |
| 7 | mutation: 52 changes of the engine | first run 48 detected, **4 survived**; after four added checks the 4 are detected | `08_mutation.log` |

The 48 were not run again after the tests were extended (tests were only added; engine code is the same).
Not run: full suite, frontend, Playwright (no UI or route in this step), golden tests from factory files (sources not on this machine).

## 5. Gaps found by the mutation run (test gaps, no engine error)
Similar numbers on a page with several customers or numbers; a cancelled shipment does not hold its document; what another shipment drew is not left
(the database refused it, the test did not prove that the engine does so first).

## 6. Strict readings and open points
`PHASE_09_INTEGRATION_NOTES.md` §14. The main ones: other content under a known number is refused and no command writes CONFLICT; an identical
repeat writes no audit row; a plan is allowed while the order is on hold; quantities of a changed DRAFT are not kept in the audit row.
Our default, told to the employer and not confirmed: the number of a cancelled document may be entered again, with a warning.

## 7. After the review (R1 PASS, advisory; fixes not re-reviewed)
| Issue | Fix | Test |
|---|---|---|
| REV-0950 | audit rows of a shipment keep its lines (ids, quantity) before and after; events unchanged | `test_the_audit_keeps_what_was_matched` |
| REV-0951 | length of a location code checked after capital letters | `test_location_refusals` |
| REV-0952 | notes §12 and two docstrings corrected | - |
| REV-0953 | reason in the audit row of a cancelled document; HTTP key stays free | two new tests |
| REV-0954 | control characters and invisible text refused | `test_a_reason_can_be_seen` and others |

Reruns: engine 141 passed (`09_`), engine races 26 passed (`10_`), static checks and secret scan (`11_`), pure file after a style fix (`12_after_review_*.log`).

## 8. Rollback
Revert the commits of this step. No data or schema change.
