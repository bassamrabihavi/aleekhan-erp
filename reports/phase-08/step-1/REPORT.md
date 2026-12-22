# PHASE_08 step 08.1 — Discovery & Contract (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.1
COMMIT SHA: PENDING (the orchestrator verifies and commits; base 0277598)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: COMPLETE as work-ahead documents and planned contract
TIME OF REPORT (UTC): 2026-12-22 (revision 4: agreements with PHASE_07 and PHASE_09 recorded)
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and honest limits
Discovery and contract for incoming and product inspection, grades, holds, NCR / CAPA and deviation permits (pages 24, 25, 50; QC-01, QC-02, QC-03).
- **Work-ahead.** PHASE_06 and PHASE_07 are not accepted and PHASE_08 has no formal start. `control/PROJECT_STATUS.json` was not touched.
  A PASS of this step is a review of documents, not a phase start.
- **No private source** exists on this machine; none was read and nothing is derived from one.
- No grade criterion, defect code, sample size, AQL figure, tolerance or severity threshold was written. They are questions for the factory.
- The interfaces with PHASE_07 and PHASE_09 are **agreed by both threads** (reported by the orchestrator) and still subject to each phase's own
  review. The new PHASE_07 services are not in its pushed text yet (3afadde). One gap remains: rework of goods from the FG store (P08-C-40).

## 2. Actual changes (new files only; no existing file modified)
- `docs/discovery/PHASE_08_DISCOVERY.md` — scope, 40 conflicts (P08-C-01 … 40), tables, 25 invariants, state machines, events, UI binding,
  permissions, independence table (§11), 17 risks, Gate trace, fold-in list (§14).
- `docs/discovery/PHASE_08_DECISION_INPUTS.md` — DEC-019 in 7 questions, N8-1 … N8-9.
- `docs/discovery/PHASE_08_DECISION_PACKET_DRAFT.md` — Persian questions in asking order.
- `docs/api/planned/phase-08.yaml` — 94 planned operations on 76 paths, 41 permissions (16 MFA), 130 new schemas.
- `backend/platform_core/tests/test_api_contract_planned_phase08.py` — 23 static tests.
- `reports/phase-08/step-1/`.

No migration, model, engine, view, UI, fixture or status change.

## 3. Data integrity (design only)
Immutable dispositions that name undecided or held units and never exceed them; one re-inspection per customer return, parts = counted quantity; immutable release records with one grade and an integer quantity, changed
only by withdrawal plus a new record; hold and dispatch take the same row lock; a disposition is taken back only as a whole and before receipt; held goods leave the store only on a
Quality disposition; append-only measurements; closure impossible without evidence and verification;
permit use never above its quantity; warehouse status only through the PHASE_06 service. See DISCOVERY §5.

## 4. Security evidence
Every operation needs the session and a proposed permission (nobody holds one before N8-1); approvals and releases need MFA; no money, salary or
contact field; secret scan log below.

## 5. Test evidence (`logs/`; Python 3.13 virtualenv outside the repository)
| Command | Result | Log |
|---|---|---|
| `ruff check .` and `ruff format --check .` (backend) | PASS, 493 files | `ruff.txt` |
| `mypy .` (backend) | PASS, 493 source files | `mypy.txt` |
| OpenAPI validation, collision check, in-memory trial merge | PASS; no collision; merged document valid with 664 operations; no collision with the drafts of PHASE_07 (3afadde), PHASE_09 (6f34746) and PHASE_11 (b2d13ab) | `openapi-validate.txt` |
| new test file | 23 passed | `pytest-contract-planned-phase08.txt` |
| static contract tests, `-m "not django_db"` | 109 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| mutation check (4 weakened copies) | all 4 make the new tests fail; file restored | `mutation-check.txt` |
| `REPORT.json` against the handoff schema | PASS | `report-json-schema.txt` |
| `python3 tools/secret_scan.py` | PASS | `secret_scan.txt` |

All rows were run again after the last edit of revision 4. Not run: database tests, migration
round trip, frontend, Playwright (nothing of that kind changed; no PostgreSQL used).

## 6. Demo
Nothing to try. No operation is routed.

## 7. Issues and decisions
- **DEC-019 Q1 decided by the employer** (card, 2026-12-22 16:46 UTC): same grade or higher ships freely, lower only with a deviation permit;
  products only. It replaces our stricter recommendation.
- **DEC-019 Q2** asked about 16:54 UTC, unanswered; recommendation A+ > A > B > C for products, separate material list. Nothing was applied. A
  default would be reversible for records but not for goods already shipped.
- Open P0: DEC-019 Q2–Q7, N8-1, N8-2, N8-3, N8-5. P1: N8-4, N8-6, N8-7, N8-8, N8-9.
- Instruments: ownership is asked by PHASE_07 (N7-13); N8-7 keeps only the effect of a missing calibration.
- Findings passed on to PHASE_06, not changed here: lot grade is limited to 32 characters in the API but 64 in the table and the order (P08-C-05); the ERD names a
  hold state SCRAPPED that the code calls LOT_REJECTED (P08-C-31).
- Pages 24, 25 and 50 are not signed off; the case detail of page 50 has no mock. For pages 24 / 25 only a small contact image exists, so some labels
  were read from an enlarged image.

## 8. Rollback
Delete the new files. No data, no migration.

## 9. Review request
PASS requested for the documents and the planned contract as work-ahead. Please check: decided / proposed / open labels, the independence table,
blocked and pending sets, and that no factory value was invented.

## 10. Next step (proposal)
08.2 core tables (`phase08_quality_core`: standards, sampling, defects, NCR, CAPA, permits). Tables for product inspection wait for PHASE_07.
