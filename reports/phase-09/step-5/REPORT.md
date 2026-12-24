# PHASE_09 step 09.5 — UI, part A (WORK-AHEAD), and DEC-148

```
PROJECT: Aleekhan
PHASE: PHASE_09 (NOT formally started)
STEP: 09.5, part A only: page 27 «ارسال» up to "document matched", finished-goods locations panel
COMMIT SHA: e50c8bc (page d517876, DEC-148 e50c8bc) (base 088e468)
BRANCH/PR: claude/project-thread-3syo2e
STATUS: PARTIAL by design
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: page: aleekhan-implementer subagent; DEC-148: the orchestrator itself; verification by the orchestrator
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and limits
- Page 27 on the 16 operations of 09.4: plan, change, match, back to draft, cancel, sales documents, eligibility, locations.
- What needs stock, QC, a pick, a departure or a return is shown as «در دست ساخت» or "not available yet", never as 0 or OK. Page 26 is not built.
- **No permission is seeded:** in the product everybody sees the no-access state. The E2E seed is TEST-ONLY and refuses a database not named `test_…`.
- **DEC-148 (PROVISIONAL, option (a), 2-hour rule):** another content under a known document number is refused and stops the first document
  (CONFLICT). Before, only the second entry was refused. No migration: the database allowed these steps already.

## 2. Actual changes
- Frontend: `pages/DispatchPage.tsx`, `pages/dispatchDialogs.tsx`, `api/phase09.ts`, `lib/{labels09,queries09,p9pickers}.ts`, styles, navigation; tests; fidelity spec 27.
- DEC-148: `Outcome.refusal` (returned, not raised, so the state change stays), `services/documents.py`, `api/phase09/common.py`, event
  `dispatch.sales_document.conflicted`, UI texts and list refresh. Also: the eligibility check names a reason once per line.
- Notes: `PHASE_09_INTEGRATION_NOTES.md` §14.1, §21 – §24; `PHASE_09_DECISION_INPUTS.md` N9-13.

## 3. Verification (`reports/phase-09/step-5/logs/`, related tests only, DEC-083)
| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | frontend lint, typecheck, build | PASS | `01_static.log` |
| 2 | vitest, whole frontend | PASS, 214 passed | `02_vitest.log` |
| 3 | backend ruff, format, mypy; secret scan | PASS | `03_static_backend.log` |
| 4 | Playwright `phase09.spec.ts` on the real stack; backend-down pass | PASS, 11 + 1 passed | `04_e2e_phase09.log` |
| 5 | pytest engine pure, services, event catalogue | PASS, 166 passed | `05_pytest_engine.log` |
| 6 | pytest API contract, flows, planned contract | PASS, 60 passed | `06_pytest_api.log` |
| 7 | pytest engine races | PASS, 26 passed | `07_pytest_races.log` |
| 8 | fidelity page 27, enforced at 95% | PASS | `08_fidelity_27.log`; numbers in `fidelity/BASELINE.md` |

Fidelity of page 27: 1440 96.4%, 1180 95.7%, 768 96.1%, 390 95.3% (first run; the later change is only text in a dialog).
Limits: only the 1440 mockup exists, so the other widths are measured against assumed boxes, as for the hand pages of PHASE_06.
Not run: full suite, PHASE_06 E2E, the full 31-page fidelity gate, real phones, Edge.

## 4. Screenshots
`reports/phase-09/step-5/screenshots/`: 16 states at 1440 / 1180 / 768 / 390, taken again after DEC-148.

## 5. Open points
- The employer has not answered the card behind DEC-148. Known cost of (a): a typing error stops a right document until it is cancelled and entered again. Update 2026-12-24 04:38 UTC: answered, option (a) APPROVED.
- The planned role of the matcher (warehouse officer) cannot read customer names, so that person sees a short id. For the permission matrix.
- The mockup of page 27 is a DRAFT, not signed off by the employer.

## 6. Rollback
Revert the two commits. Documents already in CONFLICT stay blocked until they are cancelled.

## 7. After the review (R1 PASS, advisory): REV-0960 – 0966
All seven points are answered; details in the notes §25. One contract change: `ShipmentLine.document_state`. REV-0965 (b) is only eased: at 390 the
shipment list keeps the height of the mockup and scrolls inside; the heading gives the number of rows. DEC-148 is in the decision log of the PHASE_06 branch.
These fixes are checked by the orchestrator, not by a second independent review.

| # | Command | Outcome | Log |
|---|---|---|---|
| 11 | frontend lint, typecheck, build | PASS | `11_fix_static_frontend.log` |
| 12 | vitest, whole frontend | PASS, 216 passed | `12_fix_vitest.log` |
| 13 | backend ruff, format, mypy; secret scan | PASS | `13_fix_static_backend.log` |
| 14 | Playwright `phase09.spec.ts`; backend-down pass | PASS, 11 + 1 passed | `14_fix_e2e_phase09.log` |
| 15 | pytest engine pure, services | PASS, 152 passed | `15_fix_pytest_engine.log` |
| 16 | pytest API contract, flows, planned contract | PASS, 60 passed | `16_fix_pytest_api.log` |
| 17 | pytest engine races | PASS, 30 passed | `17_fix_pytest_races.log` |
| 18 | fidelity page 27, enforced at 95% | PASS: 96.4 / 95.8 / 96.1 / 95.3% | `18_fix_fidelity_27.log` |
