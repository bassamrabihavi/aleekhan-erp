# DEC-011 signed time-study method sheet: implementation (PHASE_04 follow-up)

- Source: control/decisions/DECISION_LOG.md, entry 2026-12-24 11:33 UTC (roles only, no names).
- Rules 1–5, 7, 8 enforced and tested; rule 6 (reuse of a time across styles in engineering-approved groups) NOT built: it needs a style-group table, a group approval flow and operation matching across OPCs (follow-up).
- Migrations: 0062_dec011_matrix_v63 (engineering.time_standard.publish moves from production_manager to planning_manager; planning_manager reads time studies/standards), 0063_dec011_time_method (operator_no 1..99 local to a study, never identity (DEC-080); basis MEASURED/ESTIMATE; allowance_class + fraction; revalidation_cause). Both reversible. Head 0063. Contract 0.22.0-draft.
- PHASE_05: an ESTIMATE or re-study-flagged standard never yields a FIRM commitment (TIME_STANDARD_IS_ESTIMATE / TIME_STANDARD_RESTUDY_REQUIRED).

## Evidence (logs/)
| Check | Result | Log |
|---|---|---|
| ruff check / format | pass, 830 files | ruff_check.log, ruff_format.log |
| mypy | 509 files, no issues | mypy.log |
| backend related (implementer) | 1220 passed, 4 failed → fixed, re-run 27/27 | pytest_related.log, pytest_related_rerun_failed.log |
| backend (orchestrator re-run: dec011, phase05 migrations, api contract, phase04 contract) | 237 passed | orchestrator_verify.log |
| roles_check | 294 passed, 0 failed | roles_check.log |
| drill / rollback rehearsal | PASS / 0 failures | drill.log, rollback_rehearsal.log |
| vitest / tsc / eslint | 245 passed / exit 0 / exit 0 | vitest.log, tsc.log, eslint.log |
| E2E phase04 + phase05 (orchestrator) | 16 passed + backend-down 1 passed | orchestrator_e2e_phase04_05.log |

Full suite was run once before the last pin fixes (8030 passed, 42 failed, all version/head/grant pins: pytest_full_run1_before_pin_fixes.log); the full CI runs again before the next Gate (DEC-083).

## Interpretations taken (reversible; listed for the employer)
1. "3 different operators" = 3 distinct operator numbers inside one study (no identity kept, DEC-080).
2. Allowance applies to person time (person per unit, setup person); machine and wait time keep the plain median.
3. owner_admin keeps standard approval (DEC-074 exception); production_manager keeps time-policy approval.
4. A new style/OPC revision is a new scope (stricter than the sheet for a material-only change) until rule 6 exists.

## REV-1112 fix
New E2E frontend/e2e/phase04-dec011.spec.ts (policy, 2-operator refusal, 3-operator sample, approve, publish by planning, production_manager 403, re-study causes without MATERIAL): real backend 8 passed (7 phase04 + 1 new), backend-down 1 passed (logs/rev1112_e2e.log); tsc and eslint exit 0. Screenshots 7 states x 1440/1180/768/390, no horizontal overflow: screenshots/phase04-dec011-*.
