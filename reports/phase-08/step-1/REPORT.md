# PHASE_08 step 08.1 — Discovery & Contract (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.1
COMMIT SHA: 25fd8dd (reviewed); rework 1: PENDING (the orchestrator verifies and commits)
BRANCH/PR: claude/project-thread-30sdj2
STATUS: COMPLETE as work-ahead documents and planned contract
TIME OF REPORT (UTC): 2026-12-22 (rework 1 after REVIEW R1, plus answer to DEC-019 Q2)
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
- The interfaces with PHASE_07 (1e48a7d) and PHASE_09 (4c0d715) are marked AGREED only where the pushed text says so; the rest is marked "agreed in
  messages, not yet in their text" (DISCOVERY §4.4). All stay subject to each phase's own review. P08-C-40 is closed in messages.

## 2. Actual changes (new files only; no existing file modified)
- `docs/discovery/PHASE_08_DISCOVERY.md` — scope, 42 conflicts (P08-C-01 … 42), tables, 27 invariants, state machines, events, UI binding,
  permissions, independence table (§11), 17 risks, Gate trace, fold-in list (§14).
- `docs/discovery/PHASE_08_DECISION_INPUTS.md` — DEC-019 in 7 questions, N8-1 … N8-9.
- `docs/discovery/PHASE_08_DECISION_PACKET_DRAFT.md` — Persian questions in asking order.
- `docs/api/planned/phase-08.yaml` — 97 planned operations on 78 paths, 41 permissions (16 MFA), 131 new schemas.
- `backend/platform_core/tests/test_api_contract_planned_phase08.py` — 29 static tests.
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
| OpenAPI validation, collision check, in-memory trial merge | PASS; no collision; merged document valid with 667 operations; no collision with the drafts of PHASE_07 (1e48a7d), PHASE_09 (4c0d715) and PHASE_11 (b2d13ab) | `openapi-validate.txt`, script `validate_openapi_phase08.py` |
| new test file | 29 passed | `pytest-contract-planned-phase08.txt` |
| static contract tests, `-m "not django_db"` | 115 passed, 1111 deselected | `pytest-contract-static-all.txt` |
| mutation check (12 weakened copies) | all 12 make the new tests fail; file restored | `mutation-check.txt`, script `mutation_check_phase08.sh` |
| `REPORT.json` against the handoff schema | PASS | `report-json-schema.txt` |
| `python3 tools/secret_scan.py` | PASS | `secret_scan.txt` |

All rows were run again after the last edit of rework 1. Not run: database tests, migration
round trip, frontend, Playwright (nothing of that kind changed; no PostgreSQL used).

## 6. Demo
Nothing to try. No operation is routed.

## 7. Issues and decisions
- **DEC-019 Q1 decided by the employer** (card, 2026-12-22 16:46 UTC): same grade or higher ships freely, lower only with a deviation permit;
  products only. It replaces our stricter recommendation.
- **DEC-019 Q2 decided for products** (card, 2026-12-22 17:30 UTC): A+ > A > B > C; materials get a separate list, content still open. The approval by
  a second person in the system stays.
- **DEC-019 Q3** asked about 17:31 UTC, unanswered; recommendation: per product family, plus per customer with his own standard. Nothing was applied.
- Open P0: DEC-019 Q2 (material list), Q3–Q7, N8-1, N8-2, N8-3, N8-5. P1: N8-4, N8-6, N8-7, N8-8, N8-9.
- Instruments: ownership is asked by PHASE_07 (N7-13); N8-7 keeps only the effect of a missing calibration.
- Findings passed on to PHASE_06, not changed here: lot grade is limited to 32 characters in the API but 64 in the table and the order (P08-C-05); the ERD names a
  hold state SCRAPPED that the code calls LOT_REJECTED (P08-C-31).
- Pages 24, 25 and 50 are not signed off; the case detail of page 50 has no mock. For pages 24 / 25 only a small contact image exists, so some labels
  were read from an enlarged image.

## 7a. Rework 1 (review R1, `REVIEW.md`)
| Issue | Change |
|---|---|
| REV-1201 (P1) | One permit match rule for release, pick and dispatch: DISCOVERY §4.2a, P08-INV-12 / -20, `permit_match_rule`. Grades compulsory for GRADE_DIFFERENCE and forbidden otherwise, a revision compulsory for every permit (schema and CHECKs in §5). 2 new tests; 6 mutations of this rule are caught; rule-table cases in §13 |
| REV-1202 (P2) | Superseding action, cancellation of an APPROVED action by a second person (`cancelApprovedCapaAction`), way back to INVESTIGATED, P08-INV-26. Part of N8-6. 1 new test |
| REV-1203 | 9 inspection operations marked WAITS_PHASE_06: 62 independent; without open rule gate 51, now 52 because of Q2 |
| REV-1204 | `getSamplePlanRevision`, `updateSamplePlanRevision` |
| REV-1205 | orchestrator (decision log), not touched |
| REV-1206 | Pushed texts re-read; AGREED only with a place in their text; the return request is marked as agreed in messages only |
| REV-1207 | Scripts kept in `logs/`; drafts are read from git at fixed commits |

After the review: DEC-019 Q2 answer, `open_returned_goods_rework` (closes P08-C-40, `decideBlockedGoods` accepts REWORK), net received quantity, shared
lock order (P08-INV-27), SPOILED_AFTER_RELEASE. 2 more tests.

Also recorded: four details confirmed by PHASE_07 (DISCOVERY §4.1). Checked against its §15 at 1e48a7d: packing blocks a reversal, and submission 1
without parent, are there as rules; `returned_qty`, the `disposition_id` link and the mistaken return batch are there as "to confirm".

## 8. Rollback
Delete the new files. No data, no migration.

## 9. Review request
PASS requested for the documents and the planned contract as work-ahead. Please check: decided / proposed / open labels, the independence table,
blocked and pending sets, and that no factory value was invented.

## 10. Next step (proposal)
08.2 core tables (`phase08_quality_core`: standards, sampling, defects, NCR, CAPA, permits). Tables for product inspection wait for PHASE_07.
