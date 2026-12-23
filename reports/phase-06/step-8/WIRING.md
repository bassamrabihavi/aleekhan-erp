# PHASE_06 / 06.8 follow-up — wiring the employer's approved decisions

Machine: cloud-vm, `ALEEKHAN_PRIVATE_DIR` not set (no private source read; every test value is synthetic).
Branch `claude/project-thread-gezt1z`, working tree, **not committed** by the implementer. `control/` and `handoff/`
not touched by the implementer.

Decisions wired (source: `control/decisions/DECISION_LOG.md` / `.csv`, employer cards of 2026-12-23):
- DEC-015 APPROVED (a), card 10:32 UTC. It was PROVISIONAL (DEC-068 default) before.
- DEC-016 APPROVED (c), card 11:30 UTC.
- DEC-097 APPROVED (a), card 11:46 UTC. This was added mid-task by the orchestrator.

## 1. Registry and gates
- `backend/platform_core/engine/rules.py`: `_APPROVED_RULE_DECISIONS` holds:
  - DEC-015 "APPROVED option (a)", replacing the stale PROVISIONAL label;
  - new lines DEC-016 "APPROVED option (c)" and DEC-097 "APPROVED option (a)";
  - DEC-095 (c), unchanged.
- `backend/platform_core/warehouse/gates.py`:
  - `DECISION_STATE` marks DEC-015, DEC-016 and DEC-097 as APPROVED; no PROVISIONAL value is left.
  - `PROVISIONAL` holds the texts of the approved options; the DEC-016 text is new.
  - The docstring was updated.
- Opened by the reviewed registry, i.e. every operation gated only by DEC-015 / DEC-016 / DEC-095 / DEC-097:
  - return, opening, reversal, count adjustment, QA release (rule gate), issue and availability;
  - snapshot accounting;
  - reconciliation create (sign-off has no rule gate).
- Still 409 RULE_NOT_APPROVED, naming the still-open decision:

  | Operation | Open decision(s) |
  |---|---|
  | receipt | DEC-017 |
  | reservation | DEC-017, then DEC-096 |
  | requirement run | DEC-017, DEC-106 |
  | lot grade | DEC-096 |
  | GAP close / cancel | DEC-098 |
  | raw cells | DEC-101 |

  The new test `test_production_registry_opens_the_approved_decisions_and_keeps_the_others_closed` pins this
  against the real registry (no monkeypatch).
- DEC-016 (c) behaviour, which was built in 06.3 R1, is checked:
  - Warehouse-manager acceptance only after the totals check. Accounter != uploader (`APPROVER_IS_MAKER`). A file
    whose totals are wrong is refused with `SNAPSHOT_CONTROL_TOTALS_FAILED`; see `test_phase06_integration.py`,
    which now asserts this business refusal instead of RULE_NOT_APPROVED.
  - The `SAME_AS_OF` flag. The 0055 DB rule and `test_snapshot_accounting_is_gated_dated_four_eyes_and_never_older`
    now run on the production registry.
  - Missing items are only counted, never retired.
  - The labelled 24 h `TECHNICAL_DEFAULT` age. The banner keeps `blocked_by_decisions: ["DEC-016"]`, because the
    number is still owed by the employer (see section 6).
- DEC-097 (a): the 06.3 implementation matches the approval, so no engine change was needed. It covers:
  - chosen lots, with the suggestion order nearest expiry and then oldest;
  - SHORTAGE for the rest;
  - the warehouse-confirmed order;
  - a release that needs a reason.

  Reservation stays closed (DEC-017, DEC-096).
- `integration/imports.py` (comment): see section 6, point 1.

## 2. Contract — `docs/api/openapi-draft.yaml` 0.18.0-draft → **0.19.0-draft**
- The markers moved to `x-aleekhan-decided-by` (order: `DEC-094` first, then sorted).
  - DEC-015: from `x-aleekhan-provisional-by` on 9 operations, and from `x-aleekhan-blocked-by` on the planned
    `startRequirementRun`.
  - DEC-016: from `x-aleekhan-blocked-by` on `accountSourceSnapshot` and `createReconciliation`.
  - DEC-097: from `x-aleekhan-blocked-by` on `reserveSeparation`, which keeps `blocked-by` DEC-017 and DEC-096.
- Conventions (`implemented_phase06`):
  - `provisional_operations: {}`;
  - new `decided_operations`;
  - `blocked_by_decisions` trimmed;
  - permissions text = matrix v6.1.
- The descriptions and the snapshot texts were updated, and a 0.19.0 changelog paragraph was added.
- `api/views.CONTRACT_VERSION` = 0.19.0-draft.
- Tests: the version pins of PHASE_03/04/05 were updated. `test_api_phase06_contract.py` was updated:
  - `BLOCKED`;
  - `PROVISIONAL = {}`;
  - `DECIDED` for DEC-015 / DEC-016 / DEC-095 / DEC-097;
  - `decided_operations`;
  - `GRANTS` v6.1;
  - opened-registry asserts.
- `test_api_contract_planned_phase06.py` no longer exists (removed in 06.4; only stale `.pyc` files remain), so
  there was nothing to update.

## 3. Matrix v6.1 — migration `0060_dec015_matrix_v61` (reversible; depends on 0059)
- New grants, using the 0054 MATRIX holders:
  - `warehouse.issue.post` → warehouse_officer, warehouse_manager;
  - `warehouse.opening.post` → owner_admin, warehouse_manager.
- Owner business-approval exception, in the 3 guard functions: 31 → 32 pairs (+`warehouse.opening.post`). It is
  rebuilt from the frozen 0054 SQL, and `authz.policy.OWNER_BA_ACTIONS` gained the same action.
- `owner_admin`, `warehouse_officer` and `warehouse_manager` move to `matrix_version` 6.1. The 37 catalogue rows
  stay 6.0 / DEC-094.
- `STILL_WITHHELD` (recorded in the migration):
  - `warehouse.receipt.post` and `supply.requirement.run`: DEC-017 is open.
  - `qa.material_hold.release`: per DEC-143 the quality manager decides releases, and the PHASE_08 thread grants
    it to its new `quality_manager` role.
- Reverse:
  - It removes exactly the 4 grants, puts the roles back on 6.0 and restores the 0054 guard bodies
    byte-identically.
  - It is **not refused** while a user holds a role, which is a choice: no role or catalogue row is removed. It also
    keeps the 06.7 rollback-rehearsal stop points K / L unchanged (see section 6).
- Test support: `devtools/phase06_factories._ensure_matrix_v61` re-creates v6.1 after a transactional flush. Without
  it, the test order would leave v6.0 grants (this was found by a failing round trip).
- Tests:
  - `test_phase06_matrix.py`: withheld test rewritten (v6.0 history + v6.1 set + DEC-143 reason), effective grants,
    versions, owner 32, new `test_0060_reverse_restores_matrix_v60_and_forward_restores_v61`;
  - `test_phase06_step7_privacy.py`: WITHHELD = the 3 permissions;
  - head pins in phase03/04/05/06 migrations;
  - role-version and owner-business-approval pins in phase01_schema, phase01_step5, phase01_step7_dec056_v13,
    phase01_authz_engine, phase03_schema, phase05_schema, api_phase02_integration_access, phase03/04 migrations.
- Docs and ops:
  - `docs/security/PERMISSION_MATRIX_DRAFT.md` §15 (new), `PHASE_06_SECURITY_CHECKLIST.md` (WITHHELD and owner
    rows), `docs/api/API_RUNTIME.md`;
  - `ops/backup/drill_verify_phase06.py` invariant `matrix_v60_withheld_granted_to_nobody`: 3 withheld = nobody;
    issue / opening = exactly the v6.1 holders when 0060 is applied, nobody before it;
  - `ops/db/roles_check.sh`: comment only. It counts permissions and assignments, not grants; `bash -n` OK.
- Generic tests that used DEC-016 as an "unapproved" example now use the still-open DEC-017:
  - phase01 params ×3, integration_imports, `devtools/factories.integration_source` default;
  - `test_engine_rules_state` parametrisation.

## 4. Small fixes (06.8 report §7)
- `step-2/REPORT.json`: `review_request` = "PASS" (schema enum).
- `CHANGELOG.md`: entries for 06.5, 06.6 and 06.8 wiring.
- `docs/db/ERD.md` §11: heading + rows for 0055–0060.
- `step-5/fidelity/BASELINE.md`: heading "PHASE_02/03/04/05/06 pages (30 pages)", plus a note that the
  generator still writes the old heading and that the baseline was measured on 6810efe + uncommitted rework.
- Step-report headers 2/3/4/5/7 now say verified and reviewed PASS, each citing its `REVIEW.md`.
- REV-0672: `tests/test_phase06_outer_transaction_guard.py` has 3 tests:
  - the TestCase atomics carry `_from_testcase` → not outer;
  - a real `atomic()` → outer;
  - the marker is in Django's `Atomic.__enter__`.

## 5. Verification (DEC-083: related tests only)
Env: PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres ALEEKHAN_ENV=test, `--create-db`, DB names `test_068w_*`.

| Check | Result | Log |
|---|---|---|
| ruff check / ruff format --check (backend/) | pass / 507 files formatted | `logs/wiring_ruff_check.log`, `logs/wiring_ruff_format.log` |
| mypy platform_core | no issues, 499 files | `logs/wiring_mypy.log` |
| makemigrations --check | No changes detected | `logs/wiring_makemigrations_check.log` |
| A: rules_state, engine_pure, matrix (incl. 0060 + 0054 round trips), phase03/04/05/06 migrations, outer-tx guard | 142 passed, 2 failed (role-version / grant pins in phase03/04 migration tests) | `logs/wiring_pytest_a_rules_matrix_migrations.log` |
| A2: the 2 failed tests after the fix | 2 passed | `logs/wiring_pytest_a2_rerun_failed_migrations.log` |
| B: api_phase06_contract, api_phase06_flows, step7_privacy, api_contract, api_phase03/04/05_contract | 907 passed | `logs/wiring_pytest_b_contract_flows_privacy.log` |
| C: engine_services, phase06_integration, integration_imports, phase02_planning_import, step7_ops, api_integration | 147 passed (rerun after 1 fix) | `logs/wiring_pytest_c_engine_integration.log` |
| D: phase01 params/dec056/schema/step5/step7/authz, api_phase02_integration_access, phase02–06 schema, test_schema | 305 passed (rerun after 3 pin fixes) | `logs/wiring_pytest_d_phase01_schema.log` |
| drill invariant SQL on a freshly migrated DB | True at head; False with one v6.1 grant removed (rolled back) | `logs/wiring_drill_invariant_probe.log` |

Not run:
- the whole suite;
- the frontend (vitest / Playwright);
- `ops/db/roles_check.sh`, `drill.sh` and `rollback_rehearsal.sh` end to end. Those scripts are part of the CI that
  is running in /tmp/wt068. 0060 sits outside their `^005[1-9]_` migration counts.

A and B ran before some comment-only edits and the two test-pin fixes that were rerun in A2.

Infra note: the PostgreSQL cluster on 127.0.0.1:5432 was found down (stale postmaster.pid) after the pause. It was
restarted with the given `pg_ctl` command, and the first test round, which hit "connection refused", was discarded
and rerun. The CI in /tmp/wt068 may have been affected by the same outage.

## 6. Gaps and open points
1. Generic import paths for `rahkaran_excel`. Its `policy_decision_id` is DEC-016, which is now approved. Generic
   `apply_batch` / `supersede_batch` / `compensate_batch` therefore pass the rule gate and end in the
   "no implementation" `EngineContractError` (500 class) instead of 409. No API route calls them; the stock export is
   applied only by `account_snapshot`. `test_phase02_planning_import` pins this. If a 409 is preferred, a small
   change in `integration/imports.py` is needed (proposal).
2. The snapshot banner keeps `blocked_by_decisions: ["DEC-016"]` while the allowed age is not configured. This is
   deliberate, because the number is still owed under DEC-016 (c). The alternative is an empty list plus the
   TECHNICAL_DEFAULT label only.
3. Out of scope / proposed: the frontend still shows the old gating labels, and the UI would show snapshot
   accounting, reconciliation, issue / return and opening as blocked or WITHHELD although the backend now allows
   them. Places:
   - `frontend/src/api/phase06.ts`: WITHHELD map, BLOCKED map with DEC-016 / DEC-097;
   - `lib/labels06.ts`: "موقت" for DEC-015;
   - `StockPage.tsx`, `SeparationPage.tsx`, `MaterialQaPage.tsx`, `ImportsPage.tsx`.

   This needs a UI step with vitest and Playwright.
4. `frontend/e2e/fidelity/score.ts` (+ `score.vitest.ts`) still generates the "PHASE_02/03/04 pages" heading.
5. The 0060 reverse is not refused while users hold v6.0 roles (reason in section 3). The reviewer should confirm
   this choice.
6. The owner is now a business approver of the opening balance through the DEC-056 exception (section-14 OA cell, as
   briefed). It is listed for the employer's attention under DEC-003.
