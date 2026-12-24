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

## 7. UI wiring (follow-up, frontend + section 6 points 1, 3, 4)
Implementer, cloud-vm, working tree on top of 90c3aa3, **not committed**. `control/` and `handoff/` not touched.

### One gating table (`frontend/src/api/phase06.ts`)
- `DECISIONS6` mirrors `warehouse/gates.py` DECISION_STATE and the reviewed registry:
  - APPROVED: DEC-015 (a), DEC-016 (c), DEC-095 (c), DEC-097 (a);
  - OPEN: DEC-017, DEC-096, DEC-098, DEC-101, DEC-106.
- `OPERATION_GATES6` is a copy of `OPERATION_GATES`.
- `GATED6` (still closed) and `DECIDED6` (approved) are **derived** from those two tables. `gateOpen(op)` is new.
- `WITHHELD6` follows the matrix v6.1 0060 STILL_WITHHELD:
  - receipt.post and requirement.run: DEC-017;
  - qa.material_hold.release: DEC-143, PHASE_08 quality manager.

  Each entry has a Persian reason. `withheldReason()` builds the disabled-action text (now "ماتریس v6.1").
- `labels06.DECISION_FA`: DEC-015 no longer says "موقت"; DEC-143 was added.
- `phase06Shared`:
  - `WithheldAction` reads `WITHHELD6`.
  - The snapshot banner has a new behaviour. When the server still lists an APPROVED decision, which is DEC-016 because the
    allowed age is owed, it shows "DEC-016 مصوب است؛ عدد سن مجاز … پیش‌فرض فنی" instead of "در انتظار تصمیم". Open
    decisions keep "در انتظار تصمیم".

### Pages
- **49 Stock**:
  - **Return**: a real `POST /warehouse/returns` dialog for holders of `warehouse.issue.post`. Other roles see it disabled
    with the role reason (`return-disabled`), not WITHHELD.
  - **Opening balance**: a new dialog (`POST /warehouse/opening-balances`, MFA) with PHYSICAL_COUNT or SNAPSHOT_UNLOTTED,
    for holders of `warehouse.opening.post` only.
  - The count approval was already a real call. The DEC-015 texts were updated.
- **18 Separation**:
  - **Issue**: a real `POST …/issue` dialog (If-Match) against the separation's active reservations.
  - When the issue is not possible, it is disabled with the reason (`sep-issue-disabled`). The reason is either the role,
    or that no active reservation exists because reserving is closed by DEC-017 / DEC-096.
  - The reserve gate note no longer names DEC-097.
- **24 QA**: release / reject stay WITHHELD. The reason and texts now name DEC-143 and the PHASE_08 quality manager, not
  DEC-015.
- **43 Imports**: the snapshot accounting note is gone (derived from the table) and the help text was updated. Raw cells
  keep DEC-101.
- **44 Reconciliation**: the create dialog has no gate note, and the empty-state hint is derived from the table. Sign-off
  was already a real call.
- **19 / 20**: unchanged. They use `GATED6`, whose values for them are identical.

### Backend point 1 and fidelity point 4
- `backend/platform_core/integration/imports.py`: a new reviewed-code registry `_OWNED_ELSEWHERE`
  (`rahkaran_excel` → accountSourceSnapshot).
  - Generic `apply_batch` / `supersede_batch` / `compensate_batch` of such a batch now raise `StateTransitionNotAllowed`
    (409, nothing written) after the rule gate. Before, they ended in `EngineContractError`.
  - Other sources are unchanged.
  - `test_phase02_planning_import.test_other_sources_stay_rule_not_approved` now asserts the 409 for apply, supersede and
    compensate. Compensate uses a synthetic batch forced to APPLIED in the test only.
- `frontend/e2e/fidelity/score.ts`: `baselineHeading()` writes "PHASE_02/03/04/05/06 pages (N pages)". It uses a new
  constant, `MEASURED_PHASES`. `score.vitest.ts` was updated.

### Tests added or changed
- `src/phase06.gating.test.ts` (9 tests, node environment), new:
  - It reads `docs/api/openapi-draft.yaml` and pins `GATED6` / `DECIDED6` against every operation's
    `x-aleekhan-blocked-by` / `x-aleekhan-decided-by` and the `implemented_phase06` blocked / decided / provisional
    maps.
  - It pins `WITHHELD6` against the v6.1 permissions text.
  - It scans the PHASE_06 page sources so that no APPROVED decision is called "موقت / تصویب‌نشده / بسته است".
  - Mutation check, run by hand: flipping DEC-016 to OPEN failed 5 tests, and a planted "DEC-097، تصویب‌نشده" failed the
    scan.
  - The one documented exception is startRequirementRun. The contract marker lists DEC-017 only, while gates.py adds
    DEC-106. The UI follows the backend.
- `src/phase06.wiring.test.tsx` (6 tests), new:
  - return and opening bodies, Idempotency-Key, and the role-disabled reasons;
  - the issue body with If-Match, and its disabled reasons.
- `src/phase06.test.tsx`: +2 tests (banner with an approved decision; opened gates render no note).
- `src/test/node-fs.d.ts`: a minimal `readFileSync` declaration. The browser program does not load @types/node.
- `e2e/phase06.spec.ts`: the MFA step-up retry (`answerStepUp`) is kept.
  - STOCK-01:
    - The return is a real call by the manager. The server refuses it as a business rule (RETURN_EXCEEDS_ISSUE), with no
      RULE_NOT_APPROVED.
    - The unlotted opening is a real call by the second manager after MFA. The server refuses it as a business rule,
      because the only matched material already holds stock. The assertion accepts COUNT_EMPTY /
      STATE_TRANSITION_NOT_ALLOWED / OPENING_BALANCE_EXISTS and no rule-blocked.
  - SEP-01: issue disabled with the no-reservation reason (DEC-017), reserve 409 DEC-017 / DEC-096.
  - QA-01: DEC-143, "v6.1 … WITHHELD".
  - REC-01: a new reconciliation is **created** (real call, navigates, findings shown), then the seeded one is signed off.
  - New SNAP-01: a STAGED export is accounted by a manager who is not its uploader (MFA) and becomes current. It is staged
    by the new `stageSnapshot6` helper.
  - Viewer: return, opening and issue states.
- `e2e/phase06-seed.ts`: `_seed_only_gates` was removed, because the seed now runs on the real registry. The header
  comments in the seed, helpers and fidelity.spec were updated.

### Verification (cloud-vm; PostgreSQL 127.0.0.1:5432; Node 24.22.3; PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb)
| Check | Result | Log |
|---|---|---|
| `npm run lint` (eslint, max-warnings 0) | exit 0 | `logs/uiwiring_lint.log` |
| `npm run typecheck` (app + node configs) | exit 0 | `logs/uiwiring_typecheck.log` |
| `npx vitest run` | 18 files, 211 tests passed | `logs/uiwiring_vitest.log` |
| E2E `E2E_SPECS=e2e/phase06.spec.ts bash scripts/e2e.sh` | 12 passed (real backend) + 1 passed (backend-down) | `logs/uiwiring_e2e_phase06.log` |
| Fidelity `FIDELITY_ENFORCE=1 FIDELITY_PAGES=18,19,20,24,43,44,49` (weights / threshold unchanged) | 2 passed; every page ≥ 95% at 1440/1180/768/390 (min: 49 95.4, 18 95.1, 19 95.3, 20 95.2, 24 95.1, 43 95.4, 44 96.7) | `logs/uiwiring_fidelity_p06.log`, `logs/uiwiring_fidelity_baseline.log` (BASELINE.md copy; output dir was /tmp) |
| pytest `test_phase02_planning_import.py` + `test_integration_imports.py` (`--create-db`, DB `test_uiw_b`) | 70 passed | `logs/uiwiring_pytest_imports.log` |
| ruff check / format --check / mypy (changed backend files) | pass | `logs/uiwiring_ruff_backend.log` |

Fidelity covered only the 7 PHASE_06 pages. The shared code touched by this work (phase06Shared, labels06, api/phase06)
is used only by those pages. ActionError is shared, but it only imports `DECISION_FA`, whose text changed for DEC-015
and gained DEC-143. That text is shown only on a 409 refusal.

### Open points
1. Reversal (`reverseEntry`) has an open gate, but no API route, so the UI has nothing to wire.
2. Issue cannot be exercised end to end, because no reservation can exist while DEC-017 / DEC-096 are open. It is covered
   by the vitest stub test only.
3. Opening and return in E2E end in a business refusal, not a success: the seed has no issued serial and no material
   without stock. A successful opening would need a seed change, for example a material without receipts in the
   snapshot. That seed change is a proposal.
4. Contract `startRequirementRun` `x-aleekhan-blocked-by` lists only DEC-017, while gates.py also needs DEC-106. This is a
   proposed contract fix.
5. The snapshot accounting button does not pre-check uploader = accounter on the client. The server refuses
   APPROVER_IS_MAKER, which is shown inline.
6. REASON6 `COUNT_EMPTY` reads "شمارش ردیف ندارد", which is misleading for the opening refusal ("no material can open").
   Proposal: a separate reason code or text.

## Hardening (REV-0956)
The PHASE_09 review (REV-0956) found three inputs that made the shared API answer 500. They are now fixed once, in
shared code, so every phase gets the fix:

| Input | Before | Now | Where |
|---|---|---|---|
| lone surrogate (`"\ud800"`) or NUL (`"\u0000"`) anywhere in a JSON body (values or keys) | 500 `INTERNAL_ERROR` | 400 `VALIDATION_FAILED`, `errors[] = {field: <top-level key or "body">, code: "INVALID"}` | `backend/platform_core/api/parsers.py` (`AleekhanJSONParser`, now `DEFAULT_PARSER_CLASSES`) |
| JSON nested deeper than `MAX_JSON_DEPTH` = 64 (TECH default, not a business rule; 100,000 levels used to raise `RecursionError`) | 500 | 400 `VALIDATION_FAILED`, `{field: "body", code: "INVALID"}` | same parser (iterative depth walk + `RecursionError` caught) |
| list cursor whose decoded position contains NUL | 500 | 400 `VALIDATION_FAILED`, `{field: "cursor", code: "INVALID_CURSOR"}` | `backend/platform_core/api/pagination.py` (`decode_cursor`) |

No new error code was added. The parser keeps DRF's behaviour otherwise (STRICT_JSON, `ParseError` for broken JSON).
The multipart upload view keeps its own `MultiPartParser`.

Tests: `backend/platform_core/tests/test_api_hardening_rev0956.py` (30 tests). It has unit tests for the parser and the
cursor decoder, and HTTP tests on PHASE_06 `createWarehouseLocation` (POST `/warehouse/locations`) and on the cursor of
`listWarehouseLocations`. The HTTP tests check the problem+json envelope, the OpenAPI response, and that nothing is
written to audit or outbox.

| Check | Result | Log |
|---|---|---|
| new tests, fix in place (`--create-db`, DB `test_068h_d`) | 30 passed | `logs/hardening_new_tests.log` |
| same HTTP tests with the settings/pagination change stashed (shows the bug) | 8 failed (5 answered 500) | `logs/hardening_before_fix.log` |
| error-envelope + contract tests: test_api_platform, test_api_utilities, test_engine_errors, test_api_contract(_planned), test_api_phase01..06_contract, phase06 locations flow (DB `test_068h_c`) | 1314 passed | `logs/hardening_envelope_contract.log` |
| `ruff check .`, `ruff format --check .`, `mypy platform_core` (backend/) | pass | `logs/hardening_ruff.log`, `logs/hardening_ruff_format.log`, `logs/hardening_mypy.log` |

Not covered: NUL or lone surrogates in query parameters other than `cursor` (for example free-text filters), and the
phase01 key cursor (`_decode_key_cursor`). The key cursor already refuses NUL through its UUID parse.

## Final wiring (DEC-017 (b), DEC-096 (a), DEC-098 (a), DEC-101 (a), DEC-106 (a))

The employer approved these five on 2026-12-24 (about 04:35 UTC, `control/decisions/DECISION_LOG.md`). This section
follows the same pattern as 90c3aa3 / 1cc482f.

### Registry, gates and contract

- `engine/rules.py` `_APPROVED_RULE_DECISIONS` now has 9 entries: DEC-015, 016, 095, 097 and the five above.
  `warehouse/gates.py` `DECISION_STATE` marks them APPROVED. The conditional gates `unit_conversion_used` (DEC-017)
  and `grade_not_exact` (DEC-096) are open.
- No rule gate of an implemented PHASE_06 operation is closed any more. In the contract,
  `x-aleekhan-blocked-by` was moved to `decided-by` on listRawCells, postMaterialReceipt, setLotGrade,
  reserveSeparation, closeGapCase and cancelGapCase. `blocked_by_decisions: {}`.
- Contract version is 0.20.0-draft. The pins in the phase03/04/05/06 contract tests were updated.
- No implemented operation is gated by an open P1 (DEC-099..105, DEC-033), so none answers 409 for them. Those P1s
  are only `x-aleekhan-recommended-option`. The unapproved example in the PHASE_01 engine tests moved from DEC-017 to
  DEC-099.
- Still PLANNED (no route, unchanged):
  - startRequirementRun / listRequirementRuns. Rule gates DEC-015/017/106 are all APPROVED, but the input assembly
    is not built.
  - The 13 supply operations under DEC-104: listSuppliers, createSupplier, listPurchaseRequisitions,
    createPurchaseRequisition, getPurchaseRequisition, approvePurchaseRequisition, cancelPurchaseRequisition,
    listSupplyOrders, createSupplyOrder, getSupplyOrder, recordSupplierEta, announceSupplyDelivery and
    cancelSupplyOrder.
  - validateImportBatch, requestErpAdjustment and updateWarehouseLocation.
  - reverseEntry still has no route.

### Matrix v6.2 (migration `0061_dec017_matrix_v62`, reversible, after 0060)

- Granted: `warehouse.receipt.post` → warehouse_officer, warehouse_manager. Their `matrix_version` becomes 6.2.
- Still WITHHELD:
  - `supply.requirement.run`: its operation is still PLANNED, so the grant to supply_officer / procurement_officer
    (0054 MATRIX) follows the step that implements the run.
  - `qa.material_hold.release`: the PHASE_08 quality_manager decides it (DEC-143).
- `qa.material_grade.set` keeps its current holder (qa_inspector) on this branch. Per DEC-143 the quality manager
  decides; PHASE_08 matrix 8.0 moves it to quality_manager.
- DEC-098 (a) says the warehouse manager may cancel a GAP. The single permission `warehouse.gap.close` (close or
  cancel) is held by WHO and WHM, so the officer can still cancel. This was NOT changed. Proposal: a separate
  `warehouse.gap.cancel` permission for WHM in a later matrix (noted in PERMISSION_MATRIX_DRAFT §16).
- The following were updated for 0061:
  - schema head and pins: `engine/events.py` SCHEMA_MIGRATION_HEAD + golden; the HEAD pins in the phase04/05/06
    migration tests and the matrix test; the role version pins in phase01/03/05 schema and phase03 migrations;
    phase03 step7 privacy `expected_matrix_versions`;
  - ops checks: `drill_verify_phase06.py` (withheld = 2, receipt holders check) and `roles_check.sh` probe;
  - docs: PERMISSION_MATRIX_DRAFT §16 and the PHASE_06 security checklist.

### UI

- `frontend/src/api/phase06.ts`: DECISIONS6 shows all 9 APPROVED, GATED6 is empty, and WITHHELD6 = holdRelease and
  requirementRun.
- StockPage has a real receipt dialog (`POST /warehouse/receipts`). The warehouse roles do not read the material
  master (0042), so the dialog offers the materials of the existing lots, labelled by a short id.
- Real calls, with no gate notes left:
  - reserve (page 18);
  - GAP cancel (page 19); close stays disabled while `qty_open > 0` (DEC-098 (a): only a receipt reduces it);
  - lot grade (page 24);
  - raw-cells table with paging (page 43).

### Checks (all logs under `reports/phase-06/step-8/logs/`, redacted by `tools/run_logged.sh`)

| Check | Result | Log |
|---|---|---|
| pytest A: rules_state, engine_pure, phase06_matrix (incl. 0061 down to v6.1 / up to v6.2), phase03/04/05/06 migrations, outer_transaction_guard | 145 passed | `final_wiring_pytest_a_rules_matrix_migrations.log` |
| pytest B: api_phase06_flows, api_phase06_contract, phase06_step7_privacy, api_contract, api_contract_planned, api_phase03/04/05_contract | 916 passed | `final_wiring_pytest_b_contract_flows_privacy.log` |
| pytest C: engine_services, phase06_integration, integration_imports, phase02_planning_import, step7_ops, integration_events, api_integration | 164 passed | `final_wiring_pytest_c_engine_integration.log` |
| pytest D: phase01 params / engine / dec056 / schema / step5 / step7, authz_engine, phase02 integration access, phase02-06 schema, test_schema, phase03_step7_privacy | 333 passed | `final_wiring_pytest_d_phase01_schema.log` |
| ruff check / ruff format --check / mypy platform_core | pass / 510 formatted / no issues in 502 files | `final_wiring_ruff_check.log`, `final_wiring_ruff_format.log`, `final_wiring_mypy.log` |
| makemigrations --check --dry-run | No changes detected | `final_wiring_makemigrations_check.log` |
| frontend lint / typecheck | pass | `final_wiring_lint.log`, `final_wiring_typecheck.log` |
| vitest (18 files) | 219 passed | `final_wiring_vitest.log` |
| phase06 E2E (`E2E_SPECS=e2e/phase06.spec.ts`, DB e2e_068z) | 12 passed (+1 backend-down) | `final_wiring_e2e_phase06.log` |
| fidelity `FIDELITY_ENFORCE=1 FIDELITY_PAGES=18,19,20,24,43,44,49` (weights / threshold unchanged) | 2 passed | `final_wiring_fidelity_p06.log`, `final_wiring_fidelity_baseline.log` (output dir /tmp) |

Fidelity minimum per page: 49 95.3, 18 95.1, 19 95.4, 20 95.4, 24 95.0 (at 1180, exactly the threshold), 43 95.4,
44 96.8.

The E2E log shows these real calls:
- receipt 201;
- reserve 200 (the seed has no grade-matched lot, so nothing was reserved and the issue branch did not run);
- GAP cancel 200;
- grade 200;
- raw cells listed.

### Gaps / proposals (not built in this step)

1. DEC-017 (b): exact physical factors are not pre-filled as proposals. Approved per-material conversions
   (PHASE_04, two people) are the only path.
2. DEC-096 (a): colour/finish is matched only through the material identity. There is no separate colour field.
3. DEC-098 (a): cancel is not limited to the warehouse manager (see above).
4. Receipt dialog: the warehouse roles cannot read the material master, so a first receipt of a material that has no
   lot yet cannot be picked. Proposal: a narrow material lookup for `warehouse.receipt.post` holders.
5. The snapshot banner still lists DEC-016, because the allowed age is still owed.
6. 0061 is outside the drill/rollback `^005[1-9]_` counts.

## Gap fixes (DEC-098 (a) cancel permission, DEC-017 (b) exact factor proposals)

Implementer, cloud-vm, working tree on top of c3a92cc, **not committed**. `control/` and `handoff/` not touched.
Closes gaps 1 and 3 of "Final wiring / Gaps / proposals" above.

### 1. DEC-098 (a): `warehouse.gap.cancel` (warehouse manager only)

- Migration `0061_dec017_matrix_v62` (edited in place; not consumed by any deployment):
  - new catalogue row `warehouse.gap.cancel` (`NEW_PERMISSIONS`): label «لغو پرونده GAP», module `warehouse`,
    no MFA / BA / SoD flag, `matrix_version` 6.2, `decision_id` DEC-098;
  - granted to `warehouse_manager` only (`NEW_GRANTS`), with the same owner-only trigger bypass as the receipt
    grant;
  - `RELABEL`: `warehouse.gap.close` «بستن یا لغو پرونده GAP» -> «بستن پرونده GAP» (flags untouched);
  - reverse: deletes the grant and the row (raw DELETE limited to action + DEC-098 + 6.2) and restores the v6.0
    label. Module asserts pin the shape (new row not in 0054, no flag, holders within ROLES, old label = 0054).
  - Docstring updated (no longer "no new permission").
- Labels: the PHASE_06 catalogue labels are the `description_fa` of the 0054 `PERMISSIONS` dict; 0061 adds and
  relabels through its own dicts (0054 stays frozen). `frontend/src/lib/labels06.ts` `DECISION_FA["DEC-098"]` is the
  *decision topic* («بستن یا لغو پرونده GAP»), not a permission label, so it was left unchanged.
- Engine and API: `warehouse/gaps.py` `cancel_gap` authorizes `warehouse.gap.cancel` (`CANCEL`); the reason stays
  mandatory (`reason6`: 3..500 characters after trimming). `api/phase06/reservation_views.CancelGapView.required_action`
  = `warehouse.gap.cancel`; its body is `ReasonRequest` (`reason` required, minLength 3), so a missing / empty / short
  reason is 400 `VALIDATION_FAILED` before the engine runs.
- Manual close outside a receipt (verified, no code change needed):
  - `close_gap` refuses `GAP_UNCONFIRMED_RECEIPT` (409) while `qty_open > 0`;
  - `qty_open` falls only through `GapReceiptAllocation` rows (0052 trigger
    `ck_warehouse_gap_case_qty_open_by_receipt` refuses any other change), and `allocate_receipt` only accepts a
    warehouse RECEIPT ledger entry of the same material, not reversed;
  - finding: `allocate_receipt` has **no API route** (engine function + test factory only), and closing is a
    separate manual step after the receipts brought `qty_open` to 0 (no automatic close on the receipt). So through
    the API a GAP can today only be cancelled, never closed. Proposal (not built): an allocation route or an
    allocation field on `postMaterialReceipt`, and possibly auto-close at 0.
- Contract `docs/api/openapi-draft.yaml` (version kept 0.20.0-draft, which is not consumed either; the 0.20.0
  changelog paragraph and `implemented_phase06.permissions` text now name the split): `cancelGapCase`
  `x-aleekhan-permission: warehouse.gap.cancel`, summary/description "warehouse manager only, 400 without a reason";
  `closeGapCase` description points to the separate cancel.
- Tests:
  - `test_api_phase06_flows.py::test_reserve_is_gated_and_a_gap_can_be_raised_but_not_closed`: officer cancel 403,
    manager with `{}` / `""` / `"ab"` 400 (nothing written), manager with a reason 200 + `warehouse.gap_case.cancelled`;
  - `test_phase06_engine_services.py`: officer `ACCESS_DENIED`, manager blank / short reason `VALIDATION_FAILED`,
    manager cancels; the gated-operation packet now calls cancel as the manager;
  - `test_phase06_matrix.py`: planned permissions = v6.0 + the new row (MFA flags), relabelled v6.0 rows, new
    `test_v62_splits_the_gap_cancel_off_the_close_for_the_warehouse_manager_only` and
    `test_migrated_v62_gap_cancel_row_and_grant` (incl. `ck_role_permission_draft_only` for an officer grant), 0061
    round trip (row and grant gone, old label back; then back again);
  - `test_api_phase06_contract.py` GRANTS + seeded catalogue (37 DEC-094 rows + exactly one DEC-098 row);
  - `test_phase06_step7_privacy.py` ACTIONS / `_column` / manager column / flags include the new row;
  - `test_phase06_schema.py`: the PHASE_06 permissions are DEC-094 rows plus the one DEC-098 row.
  - route parity (`test_authz_route_parity.py`, `test_phase06_step7_privacy` route test,
    `test_every_phase06_operation_is_routed_with_its_contract_permission`) runs unchanged against the new value.
- Test support: `devtools/phase06_factories._ensure_matrix_v62` re-creates the new row, the relabel and the
  manager grant after a transactional flush (`_ensure_matrix_step(..., extra=NEW_GRANTS)`). Without it the 0060 /
  0054 round-trip tests saw a catalogue difference (found by a failing run).
- Ops: `ops/db/roles_check.sh`: new `expect_refused` (app role grants the cancel to warehouse_officer ->
  `ck_role_permission_draft_only`) and a check "warehouse.gap.cancel held by warehouse_manager only" (`bash -n` OK;
  the script itself was not run). `ops/backup/drill_verify_phase06.py` invariant
  `matrix_v60_withheld_granted_to_nobody`: the cancel row exists and is held by warehouse_manager only once 0061 is
  applied, neither before it.
- Docs: PERMISSION_MATRIX_DRAFT §14 row note and §16 (new table row, split paragraph), PHASE_06 security checklist
  3.4.
- UI: `api/phase06.ts` `PERM6.gapCancel`; `GapPage.tsx` shows «لغو» (and opens its dialog) only with
  `warehouse.gap.cancel`; «بستن» stays tied to `warehouse.gap.close`; gate note text "لغو فقط مدیر انبار با دلیل".
  vitest: the cancel test now signs in with the cancel permission; new tests "officer sees no «لغو»" and "cancel
  alone: «لغو» shows, «بستن» does not". E2E GAP-01: the officer sees the disabled close and no cancel; the manager
  cancels with a reason (log: one `POST .../cancel` 200).

### 2. DEC-017 (b): exact physical factors pre-filled as proposals

- Existing model / workflow (PHASE_04): `material.models.MaterialUomConversion` PROPOSED -> APPROVED / RETIRED;
  `material/units.py` `propose_conversion` (`material.uom_conversion.propose`) and `decide_conversion`
  (`material.uom_conversion.approve`, fresh MFA, `DECIDER_IS_PROPOSER`), DB CHECK
  `ck_material_uom_conversion_decided_by_other` (decided rows need a non-null proposer other than the decider). API:
  `UomConversionsView` / `ApproveUomConversionView`.
- Choice: a **management command**, not a data migration, because
  1. no unit is seeded: units come from the Rahkaran item list, with codes the operator declares in the import
     layout, so a migration has no unit rows to point to (and does not know the codes);
  2. an approvable row needs a human proposer (`created_by` NOT NULL by the CHECK above); there is no system user,
     and users are created only by the owner (DEC-003);
  3. the proposal should go through the engine (permission, audit + outbox), which a frozen migration must not
     import.
- New `backend/platform_core/material/exact_factors.py` + `manage.py propose_exact_unit_factors --proposer <own
  username> --unit ft=<CODE> --unit m=<CODE> --unit ft2=<CODE> --unit m2=<CODE> [--dry-run]`:
  - `EXACT_FACTORS`: only `ft -> m` 0.3048 (LENGTH) and `ft2 -> m2` 0.09290304 (AREA), with `0.3048^2 = 0.09290304`
    asserted. No leather / roll / weight / per-material factor.
  - Direction: only ft -> m and ft2 -> m2. The inverses (1/0.3048 = 3.2808398950...) are not finite decimals, and the
    unit engine never derives an inverse; an inverse row is entered by hand (open point below).
  - Each mapped pair: unit group checked (`UOM_GROUP_MISMATCH`), then `units.propose_conversion` (generic row,
    PROPOSED, proposer = the named ACTIVE user, basis note "DEC-017 (b) pre-filled exact factor ..."). Never approved.
  - Idempotent: a generic row with the same factor (PROPOSED / APPROVED / RETIRED) is reported and skipped (a
    rejection is never re-proposed); an open or approved row with a different factor is `conflict`, never overridden;
    an unmapped pair is `not_mapped`; `--dry-run` writes nothing. Output: counts + row ids only.
- Tests `backend/platform_core/tests/test_dec017_exact_factor_proposals.py` (6): only the exact factors exist; a
  run creates 2 PROPOSED rows (not approved, no conversion possible yet, no inverse row, audit + outbox written);
  dry run and rerun are idempotent; a second person (engineering_approver) approves and conversion works; the
  proposer (holding both roles) gets `DECIDER_IS_PROPOSER`, a steward without the approval `ACCESS_DENIED`; rejection
  and a different factor are never overridden; refusals (unmapped, wrong group, no propose permission, unknown or
  inactive proposer, bad `--unit`, unknown physical name).

### Checks (logs under `reports/phase-06/step-8/logs/`, written by `tools/run_logged.sh`, redacted)

| Check | Result | Log |
|---|---|---|
| A: exact-factor proposals, phase06_matrix (incl. 0061 down/up), rules_state, engine_pure, phase03/04/05/06 migrations, outer-tx guard, phase04_engine_services (DB `test_068y_a`) | 181 passed, 5 failed (round-trip tests of phase03/04/05/06 migrations: their expected catalogue did not know the new row) | `gapfix_pytest_a_matrix_migrations_units.log` |
| A2: after the fix - phase03/04/05/06 migrations + phase06_matrix (DB `test_068y_a2`) | 41 passed | `gapfix_pytest_a2_migrations_rerun.log` |
| B: api_phase06_flows, api_phase06_contract, phase06_step7_privacy, authz_route_parity, api_contract, api_contract_planned, api_phase03/04/05_contract, phase03_step7_privacy (DB `test_068y_b`) | 5456 passed, 1 failed (flows: my "nothing written" check also covered the 403, which is itself audited) | `gapfix_pytest_b_contract_flows_privacy.log` |
| B2: api_phase06_flows after the fix (DB `test_068y_b2`) | 10 passed | `gapfix_pytest_b2_flows_rerun.log` |
| C: phase06_engine_services, phase06_integration, phase06_schema (DB `test_068y_c`) | 86 passed, 1 failed (schema: PHASE_06 rows all DEC-094) | `gapfix_pytest_c_engine_integration.log` |
| C2: same files after the fix (DB `test_068y_c2`) | 87 passed | `gapfix_pytest_c2_engine_integration_rerun.log` |
| ruff check / ruff format --check (backend/) | pass / 513 formatted | `gapfix_ruff_check.log`, `gapfix_ruff_format.log` |
| mypy platform_core | no issues, 505 files | `gapfix_mypy.log` |
| makemigrations --check --dry-run | No changes detected | `gapfix_makemigrations_check.log` |
| frontend lint / typecheck | exit 0 / exit 0 | `gapfix_lint.log`, `gapfix_typecheck.log` |
| vitest | 18 files, 221 passed | `gapfix_vitest.log` |
| E2E `E2E_SPECS=e2e/phase06.spec.ts`, DB `e2e_068y` | 12 passed + 1 passed (backend-down); one `POST .../cancel` 200 (manager) | `gapfix_e2e_phase06.log` |
| fidelity `FIDELITY_ENFORCE=1 FIDELITY_PAGES=19`, DB `e2e_068y_fid` (weights / threshold unchanged) | 2 passed; page 19: 95.8 / 95.5 / 96.0 / 95.4 (1440 / 1180 / 768 / 390) | `gapfix_fidelity_p19.log`, `gapfix_fidelity_baseline.log` (output dir /tmp/w068y/fid) |
| drill invariant `matrix_v60_withheld_granted_to_nobody` on `e2e_068y` (freshly migrated) | true at head; false with the cancel grant deleted (rolled back) | `gapfix_drill_invariant_probe.log` |

A, B and C ran before the fixes. A2, B2 and C2 rerun only the files that were changed. The lint, mypy and ruff logs
were taken after the last edit.

Not run: the whole suite; `ops/db/roles_check.sh`, `drill.sh` and `rollback_rehearsal.sh` end to end; fidelity of
other pages (only page 19 changed).

### Open points / proposals

1. GAP allocation has no API route, so the API cannot close a GAP today (see section 1). Proposal: a receipt-to-GAP
   allocation route, or an allocation on the receipt, plus an optional auto-close at `qty_open = 0`.
2. DEC-017 (b) direction: only ft -> m and ft2 -> m2 are pre-filled, because the inverses are not exact decimals.
   If the factory needs m -> ft, the employer must choose: enter those rows by hand, or accept a rounded factor
   (which is not "exact").
3. The command records the operator named in `--proposer` as the proposer without a login, like the other console
   commands. It must be the operator's own account; this is stated in the help and docstring. A system proposer
   would need a change to the DB CHECK `ck_material_uom_conversion_decided_by_other`.
4. Contract version stays 0.20.0-draft (amended in place, like 0061). If 0.20.0 was already shared, a bump to
   0.20.1 is needed.
5. The officer no longer sees «لغو» at all (no disabled button with a reason), as briefed.

## GAP allocation (DEC-098 (a): "a GAP closes only by a warehouse receipt")

Implementer, cloud-vm, working tree on top of 6161e15, **not committed**. `control/` and `handoff/` not touched.
Closes open point 1 of "Gap fixes" above.

Committed as `38cac85`. That commit also carried a PHASE_05 change from the PHASE_07 thread, see «Rework 1», REV-1101.

### Choices

- **Separate route, not a field on `postMaterialReceipt`.** The receipt engine replays by comparing a canonical
  document of the receipt (`receipt_doc` / `stored_doc` built from the ledger entries); an allocation inside the
  receipt body would have to enter that document and its replay check. A separate action on the GAP reuses the
  existing engine function, the HTTP idempotency of every phase06 write and the GAP's If-Match, and also serves
  receipts posted earlier.
- **Permission: `warehouse.receipt.post`** (WHO, WHM), as briefed; no new permission. The engine
  `allocate_receipt` previously authorized `warehouse.gap.manage` (same holders); it now authorizes
  `warehouse.receipt.post`. The candidate list uses the same permission: only an allocator needs it, and with
  `warehouse.stock.read` (held by almost every role, QA included) a role without GAP access could have probed GAP
  ids (found by the first HTTP test run: QA got 200).
- **Auto-close** at `qty_open = 0` in the same transaction: state CLOSED, `closed_by` = allocator, `closed_at`,
  `close_reason` = «بسته شد با رسید انبار <receipt_no>».
- **Manual close (`closeGapCase`)**: kept routed and in the contract (no route / matrix change), documented as
  redundant: a GAP covered by receipts is already CLOSED -> 409 `GAP_ALREADY_CLOSED`; an open GAP has
  `qty_open > 0` -> 409 `GAP_UNCONFIRMED_RECEIPT`. **Removed from the page-19 UI** («بستن» and its disabled
  variant are gone; «تخصیص رسید» takes the slot).
- **Rule gate**: `OPERATION_GATES["allocateGapReceipt"] = ("DEC-098", "DEC-096")`. DEC-096 (a) because the
  receipt's lot must match the GAP's demand exactly: the new pure `lot_match_refusal` is the material / owner /
  grade part of `lot_refusal` (factored out, same order and result for the reservation path); quality status and
  expiry are not checked (a received lot is normally still in QUARANTINE). Grade = the separation's
  `required_grade_text` when the GAP has a separation line, none otherwise; owner = the serial's customer.

### Backend

- `warehouse/gaps.py`: `allocate_receipt(caller, gap_id, *, receipt_entry_id, qty_, uom=None,
  expected_version=None, request_id=None)`; refusals: not a RECEIPT entry `GAP_UNCONFIRMED_RECEIPT`, other
  material `LOT_MATERIAL_MISMATCH` (was `GAP_UNCONFIRMED_RECEIPT`), other unit `UOM_MISMATCH` (400; body `uom`
  or the entry's unit), reversed `ENTRY_ALREADY_REVERSED`, DEC-096 `LOT_GRADE_INELIGIBLE` /
  `LOT_OWNER_INELIGIBLE`, more than `qty_open` or the entry's unallocated rest `GAP_ALLOCATION_EXCEEDS`, the same
  entry twice on one GAP `STATE_NOT_ALLOWED`, closed / cancelled `GAP_ALREADY_CLOSED`, stale version 412. The 0052
  trigger still re-checks under the GAP and lot locks. Audit `warehouse.gap_case.allocate_receipt` (after:
  receipt_id, receipt_entry_id, qty, qty_open) + event `receipt_allocated`; on close a second audit
  `warehouse.gap_case.close` (after names the receipt, reason = the close reason) + event `closed`.
  New read helper `receipt_candidates(g)` (same material and unit, not reversed, rest > 0, not yet on this GAP,
  newest first, max 100, with the DEC-096 `refusal`). `close_gap` emits `receipt_id: null`.
- `engine/events.py` + golden `tests/golden/event_catalogue.golden.json` + `docs/integration/EVENT_CATALOGUE.md`:
  `warehouse.gap_case.receipt_allocated` v1 gains `receipt_id`, `receipt_entry_id` (required);
  `warehouse.gap_case.closed` v1 gains `receipt_id` (uuid or null). **Amended in v1 in place**, not v2: neither type
  had been emitted outside the test suite (no route allocated before; a close needed `qty_open = 0`, which no
  route could reach). If any consumer outside this repo already stores these events, this needs a v2 instead.
- API: `POST /warehouse/gaps/{id}/allocate-receipt` (`AllocateGapReceiptView`, body
  `GapReceiptAllocationRequest` {receipt_entry_id, qty, uom}, If-Match, Idempotency-Key, response = GapCase + ETag);
  `GET /warehouse/gaps/{id}/receipt-candidates` (`GapReceiptCandidatesView`, `{items: [...]}`, no-store).
- No migration (no schema change; `makemigrations --check`: No changes detected).

### Contract (0.20.0-draft, amended in place)

`allocateGapReceipt` (`x-aleekhan-permission: warehouse.receipt.post`, decided-by DEC-094 / DEC-096 / DEC-098,
400/401/403/404/409/412/422/428/429 with the refusal reasons named) and `listGapReceiptCandidates`
(`warehouse.receipt.post`, decided-by DEC-094); schemas `GapReceiptAllocationRequest`, `GapReceiptCandidate`,
`GapReceiptCandidateList`; `implemented_phase06.decided_operations.allocateGapReceipt = [DEC-096, DEC-098]`;
permissions text and the 0.20.0 changelog paragraph; `closeGapCase` description says it is redundant. No new error
code, no new permission. Tests: PHASE_06 operations 85 -> 87 (implemented 67 -> 69) in
`test_api_phase06_contract.py` and `test_phase06_step7_privacy.py`; `DECIDED`, `USABLE_WITH_DEC015`;
`test_phase06_engine_services` decided assertion. Route parity runs unchanged against the two new routes.

### UI (page 19)

- `api/phase06.ts`: `GapReceiptCandidate`, `g6.gapCandidates`, `OPERATION_GATES6.allocateGapReceipt`.
- `GapPage.tsx`: «تخصیص رسید» (`gap-allocate`) for `warehouse.receipt.post` holders on an open GAP; dialog
  `gap-allocate-dialog`: candidates table (radio per receipt entry; a DEC-096-refused one is disabled with its
  Persian reason), quantity pre-filled with min(open, rest) and limited to it, honest empty state; POST with
  If-Match + Idempotency-Key. After success a status line `gap-alloc-result` «تخصیص رسید ثبت شد · وضعیت: باز ←
  بسته · … · پرونده خودکار بسته شد (DEC-098)». Gate note, rules text and tasks text updated; «بستن» removed.
- vitest (`phase06.wiring.test.tsx`, page-19 block rewritten, 6 tests): manager sees allocate + cancel and no
  close; officer allocates, no cancel; no receipt permission -> no allocate; dialog lists candidates, refused one
  disabled, quantity capped, POST body / If-Match / key, CLOSED result text; partial keeps OPEN; empty state.
  `phase06.gating.test.ts`: decided + permissions of the two new operations; `phase06.test.tsx` op list.
- E2E GAP-01 extended: the officer opens the referred GAP (2 open), picks the receipt the manager posted in
  STOCK-01 (`SYN-RCV-<run>`, 2 units), allocates 2 -> POST 200 with state CLOSED, result line shows «خودکار بسته
  شد», no actions left; the manager still cancels the other GAP with a reason. Denied viewer: no `gap-allocate`.

### Tests added (HTTP, `test_api_phase06_flows.py`)

- `test_receipt_allocation_lowers_a_gap_and_closes_it_at_zero`: candidates (only the GAP's material, rests,
  QA 403, unknown 404); 403 for supply officer / planning officer / QA; wrong material 409
  `LOT_MATERIAL_MISMATCH`; over the open quantity and over the receipt 409 `GAP_ALLOCATION_EXCEEDS`; wrong unit /
  bad body / negative 400; stale If-Match 412; nothing written by those; partial 2 of 5 -> OPEN, qty_open 3, audit
  + outbox naming the receipt; replay with the same key -> same body, `Idempotent-Replayed`, one allocation, no new
  rows; other body same key 422; same entry twice 409 `STATE_NOT_ALLOWED`; second GAP sees the rest and is refused
  above it; manager allocates the rest -> CLOSED, closed_by, close_reason with the receipt no, `closed` event payload
  with receipt_id, close audit naming the receipt; closed GAP: no candidates, allocate 409 and manual close 409
  `GAP_ALREADY_CLOSED`.
- `test_receipt_allocation_follows_the_dec096_exact_match_of_the_gap_demand`: graded line, ungraded lot refused
  `LOT_GRADE_INELIGIBLE` (also shown as candidate refusal), graded lot closes the GAP.
- Engine test `test_gap_closes_only_by_receipts_and_is_never_reopened` adjusted: QA cannot allocate, the second
  allocation auto-closes (event names the receipt), manual close then `GAP_ALREADY_CLOSED`. Race test
  `test_two_gap_allocations_of_one_receipt` unchanged and passing.

### Checks (logs under `reports/phase-06/step-8/logs/`, `tools/run_logged.sh`, then `tools/redact_paths.py --in-place`)

| Check | Result | Log |
|---|---|---|
| A: api_phase06_flows, api_phase06_contract, phase06_step7_privacy, authz_route_parity, api_contract, api_contract_planned, api_phase03/04/05_contract, phase03_step7_privacy (DB `test_068x_a`) | 5483 passed | `gapalloc_pytest_a_flows_contract_privacy.log` |
| A2: api_phase06_flows on the final code (after ruff format / mypy fix of a test helper) (DB `test_068x_a2`) | 12 passed | `gapalloc_pytest_a2_flows_rerun.log` |
| B: phase06_engine_services, engine_races, engine_pure, integration_events (golden), phase06_integration, phase06_schema (DB `test_068x_b`) | 200 passed, 1 failed (`test_every_catalogued_phase06_event_is_asserted_in_this_file`: ruff format had split my `emitted("warehouse.gap_case.closed", ...)` call over lines; the test greps for it on one line) | `gapalloc_pytest_b_engine_events.log` |
| B2: phase06_engine_services after the fix (DB `test_068x_b2`) | 44 passed | `gapalloc_pytest_b2_engine_services_rerun.log` |
| ruff check / ruff format --check (backend/) | pass / 513 formatted | `gapalloc_ruff_check.log`, `gapalloc_ruff_format.log` |
| mypy platform_core | no issues, 505 files | `gapalloc_mypy.log` |
| makemigrations --check --dry-run | No changes detected | `gapalloc_makemigrations_check.log` |
| frontend lint / typecheck | exit 0 / exit 0 | `gapalloc_lint.log`, `gapalloc_typecheck.log` |
| vitest | 18 files, 223 passed | `gapalloc_vitest.log` |
| E2E `E2E_SPECS=e2e/phase06.spec.ts`, DB `e2e_068x` | 12 passed + 1 passed (backend-down); one `POST .../allocate-receipt` 200 | `gapalloc_e2e_phase06.log` |
| fidelity `FIDELITY_ENFORCE=1 FIDELITY_PAGES=19`, DB `e2e_068x_fid`, weights / threshold unchanged | 2 passed; page 19: 95.8 / 95.5 / 95.9 / 95.4 (1440 / 1180 / 768 / 390) | `gapalloc_fidelity_p19.log`, `gapalloc_fidelity_baseline.log` (output dir /tmp/w068x/fid) |

Test databases dropped at the end. Not run: the whole suite; phase06 matrix / migrations tests (no migration
touched); fidelity of other pages (only page 19 changed); `ops/` scripts.

### Open points / proposals

1. Event schema amended in v1 in place (see Backend). A v2 with an upcaster would be needed if these events were
   already consumed anywhere.
2. `closeGapCase` and `warehouse.gap.close` are now dead in practice. Proposal: mark `closeGapCase` deprecated (or
   PLANNED-remove it) and drop the permission in a later matrix version. That needs a contract and matrix
   decision, so it was not done here.
3. `warehouse.gap.manage` no longer guards the allocation (`warehouse.receipt.post` does). Today both have the same
   holders (WHO, WHM), so nothing changes for any seeded role.
4. Allocation is not offered from the receipt dialog on page 49. Receipts are allocated afterwards from page 19.
   An optional "allocate to GAP" step after posting could be added later.
5. A GAP cancelled after partial allocations keeps its allocations. The receipt entries stay non-reversible
   (`RECEIPT_ALLOCATED_TO_GAP`), as before.

## Fidelity fix (DEC-061: every page ≥ 95 % at 1440 / 1180 / 768 / 390)

Trigger: the enforced 30-page run on `07013c9` (`fidelity_final/BASELINE.md`) failed one cell, page 24 at 390 = 94.999.
Harness weights, threshold, specs and mockups are unchanged. Only app CSS / markup changed (uncommitted, on top of
`07013c9`).

**Cause.** On page 24 every part except structure (blurred SSIM against the 21_28 contact sheet) was already 100 %.
The wiring commit `809b72a` made the KPI note and the rule texts longer, so they wrapped more on the phone. That cost
the last tenths. No new button or dialog changed the page 24 layout: the lot dialog is a dialog and is not counted.
Page 18's new issue button (`actions6` in the QA gate) does sit where the render shows empty space. It was kept, because it
is a real action.

**Changes**
- `frontend/src/pages/MaterialQaPage.tsx` (page 24):
  - The standard panel gets a muted subtitle and four ruled-off fact rows. Every fact is an approved rule, never a value:
    material grade list «تعریف نشده», exact grade match (DEC-096), release / reject by the PHASE_08 quality manager,
    and incoming inspection «فاز ۸ (در دست ساخت)».
  - The Snapshot banner moves to the end of that panel.
  - The rules panel gets a «۳ قاعده» pill and three shorter rule lines with the same meaning (release / reject «تا نقش
    مدیر کیفیت فاز ۸ بسته است (DEC-143)»).
- `frontend/src/styles/phase06.css`:
  - Page 24 at every width:
    - KPI cards read from the start edge, with no icon tile, a 28 px value (22 px on the phone) and a toned foot rule.
    - The cycle steps sit on one rail in the middle of their panel, and the traceability note is spaced below them.
    - The rule rows are muted, ruled off, spread over their card and kept to the start side.
    - The lot filters form a compact bar: 11 px muted labels and 30 px inputs. The input font size is unchanged.
    - Four KPI cards share one row on the tablet.
  - Page 18:
    - The QA-gate note is an info-tint box.
    - From 901 px up, the gate and task heads and the gate checks are ruled off.
    - The stock diagram sits on a muted band.
- `frontend/src/styles/phase04.css`: on the page 16 tablet, the eight page chips share one row as on pages 18 / 19 / 20.
  Before, 6 of 8 were visible. The full title stays in the tooltip.
- Generated fit files (`phase04-fit.css`, `phase06-fit.css`) were not touched.

**Scores: before (`fidelity_final/baseline.json`, 07013c9) → after (full enforced run, `logs/fidfix_fidelity_all30_baseline.json`)**

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 24 | 95.66 → 96.43 | 95.05 → 96.03 | 95.57 → 95.84 | **95.00 → 95.94** |
| 18 | 96.01 → 96.45 | 95.06 → 95.54 | 95.60 → 95.64 | 95.27 → 95.30 |
| 16 | 95.64 → 95.64 | 95.78 → 95.79 | 95.04 → 95.20 | 96.09 → 96.09 |
| 05 | 96.52 → 96.52 | 96.56 → 96.56 | 95.96 → 95.98 | 95.12 → 95.17 |

All 30 pages pass (overall min 95.17 %, page 05 at 390). No other page's minimum went down
(`logs/fidfix_fidelity_all30_BASELINE.md`).

Targets that were not reached:
- Page 16 at 768 reached 95.20, not 95.3.
- Page 05 at 390 reached 95.17, not 95.3.
- Page 05's presence gap is honest: «شماره پیوست», «فصل سفارش», «وضعیت WBS02» and «متریال‌های نمونه» have no contract
  field. Its structure gap comes from the mockup's demo add / row-edit controls, which are excluded by design.
- A cheap page 16 option was measured and not taken: four filters in one tablet row gave about +0.05 but truncated the
  OPC select.

**Verification** (logs in `logs/`, redacted)

| Check | Result | Log |
|---|---|---|
| fidelity `FIDELITY_ENFORCE=1 FIDELITY_PAGES=24,18,16,05`, DB `e2e_068w_fid1`, out /tmp/w068w/final | 2 passed, exit 0 (24: 96.46 / 96.05 / 95.86 / 95.91) | `fidfix_fidelity_24_18_16_05.log`, `fidfix_fidelity_24_18_16_05_BASELINE.md` |
| fidelity `FIDELITY_ENFORCE=1`, all 30 pages, DB `e2e_068w_fid3`, out /tmp/w068w/full | 2 passed (16.8 min), exit 0 | `fidfix_fidelity_all30.log`, `fidfix_fidelity_all30_BASELINE.md` / `.json` |
| frontend lint / typecheck | exit 0 / exit 0 | `fidfix_lint.log`, `fidfix_typecheck.log` |
| vitest | 18 files, 225 passed | `fidfix_vitest.log` |
| E2E `E2E_SPECS="e2e/phase06.spec.ts e2e/phase04.spec.ts"`, DB `e2e_068w_fid2` | 19 passed + 1 passed (backend-down) | `fidfix_e2e_phase06_phase04.log` |

Method note: the per-region SSIM was studied with a temporary local dump of the harness's built screenshot, which was
reverted. `git diff` shows no change under `frontend/e2e/`. An offline re-scorer outside the repo used the harness's
canvas crop. Every score above comes from the unmodified harness.

## Rework 1 (REV-1100 P1, REV-1101 P3, REV-1102 P3)

Implementer, cloud-vm, working tree on top of `f09b305`, **not committed**. `control/` and `handoff/` not touched.
Decision states were read (read-only) from `control/decisions/DECISION_LOG.csv` and `control/PROJECT_STATUS.json`.

### REV-1100: approved decisions no longer marked PROVISIONAL
The employer approved every PROVISIONAL item on 2026-12-24 08:23 UTC (DEC-014, 034, 081, 082, 087, 088, 090, 091,
092, 093, 121, 123, 135, 149). Behaviour is unchanged: the approved option is the one that was applied.
- **Contract `docs/api/openapi-draft.yaml` 0.20.0-draft → 0.21.0-draft** (changelog entry added):
  - Six markers moved from `x-aleekhan-provisional-by` to `x-aleekhan-decided-by`: `approveCalendarRevision` (DEC-034,
    next to DEC-013), `approveProgramVersion` (DEC-090), `registerMachine` and `approveMachineSlots` (DEC-087),
    `approveResourceTransfer` (DEC-091), `approveFastTrackRequest` (DEC-014). No operation in the document carries
    `x-aleekhan-provisional-by` any more.
  - `implemented_phase05.provisional_operations` is `{}`. The moved markers are in `decided_2026_12_24_operations`.
  - `implemented_phase05.open_parts` lists the parts that are still open:
    - DEC-014: FastTrack limit and freeze period. `approveFastTrackRequest` keeps `x-aleekhan-closed-by` and always
      answers 409 `RULE_NOT_APPROVED` / FASTTRACK_RULE_NOT_APPROVED. Its description says why.
    - DEC-034: overtime is not counted until its rule is given.
    - DEC-088: parameter values. The TECHNICAL_DEFAULT rule set never becomes a firm commitment.
  - Operation and schema texts that called an APPROVED decision PROVISIONAL now say APPROVED:
    - 11 × «Rule applied PROVISIONAL (…)» on DEC-013 / 034 / 085 / 086 / 087 / 089 / 090 / 091;
    - 101 × «DEC-084 PROVISIONAL» (matrix v5.0, approved 2026-12-22) plus the `implemented_phase05.permissions` text;
    - DEC-069 / 071 / 073 (PHASE_03, approved 2026-12-17);
    - DEC-015 on the availability schema.
    Older changelog entries keep the wording of their own version. DEC-016's 24 h age stays a labelled
    TECHNICAL_DEFAULT.
  - No path, schema shape, permission or error code changed.
- **Pins:** `api/views.py` `CONTRACT_VERSION` = 0.21.0-draft; version asserts in `test_api_phase03/04/05/06_contract.py`;
  vitest `phase06.gating.test.ts` (version regex) and `phase06.wiring.test.tsx` (mock `/version`); `docs/api/API_RUNTIME.md`.
- **Tests:**
  - `test_api_phase05_contract.py`: `PROVISIONAL = {}`; new `DECIDED_2026_12_24` and `OPEN_PARTS`, checked against the
    conventions and the markers; `NOW_DECIDED` includes the six; none of the six descriptions says PROVISIONAL.
  - New in `test_api_contract.py`, cross-phase:
    - `test_no_provisional_marker_names_an_approved_decision`: walks the whole document (every phase, path item and
      operation level) and fails if any `x-aleekhan-provisional-by` names a decision that is not PROVISIONAL in the
      register. It also pins that none is left.
    - `test_no_operation_or_schema_text_calls_an_approved_decision_provisional`: regex over paths, components and
      conventions.
  - Status source: `control/decisions/DECISION_LOG.csv`, read-only. Every per-phase contract test already reads this
    file (`_decision_status`, last row wins), and no existing test reads `control/PROJECT_STATUS.json`.
    `status.py decide` appends a row to it for every decision it records, so the two agree. For the 14 decisions and
    DEC-144 the two files were compared and agree.
- **Frontend:** there is no single PHASE_05 decision table in the UI; `DECISIONS6` covers PHASE_06 only. The new vitest
  `src/decisions.approved.test.ts` therefore pins the 14 ids and checks:
  - each is APPROVED in the same `DECISION_LOG.csv`;
  - no page / lib / api / component source calls one of them «موقت», «تصویب نشده» or «بسته است», unless the clause
    names «بخش باز»;
  - the DEC-014 reason still shows the limit and freeze period;
  - the contract has no `x-aleekhan-provisional-by`.
- **Labels:**
  - `CalendarsPage.tsx:71` (not a measured page): «(DEC-013 / DEC-034 تأییدشده). اضافه‌کاری تا اعلام قاعده آن در ظرفیت
    حساب نمی‌شود.»
  - `SchedulePage.tsx` (page 31, measured): four texts now name the open part of DEC-014 instead of «تصویب نشده».
  - `api/phase05.ts` `CLOSED5.fasttrackApprove.reason`: says DEC-014 is approved but the limit, ageing and freeze period
    are not set, so the approval stays closed and FastTrack is only tried in WHAT_IF.
  - Comments: `api/phase05.ts` DEC-084, `api/phase03.ts` DEC-073.
- **Backend docstrings / comments only (no runtime string):** `planning/{fasttrack,programs,calendar_windows,runs,
  snapshot,scenarios,apply,capacity,p5common,models}.py`, `api/phase05/{common,resource_views,program_views,
  maintenance_views,capacity_views}.py`, `maintenance/{__init__,models}.py`, `resources/models.py`, `engine/events.py`
  (comment), `authz/policy.py`, `devtools/{engine_fixtures,phase05_factories}.py`, and test docstrings / comments that
  said «DEC-084 PROVISIONAL». Migrations are history and were not edited. `engine/rules.py` and `warehouse/gates.py`
  needed no change: they hold no PHASE_05 decision, and their PROVISIONAL set is the not-yet-asked DEC-099…105.

### REV-1101: commit `38cac85` carried a PHASE_05 change
`38cac85` (GAP allocation) also contains the PHASE_05 page-3 phone fix from the PHASE_07 thread:
- Source: commit `6c0582fa` (PHASE_07 07.5 rework 1; the change first appeared in `a179d62`).
- Three files: `frontend/src/pages/PlanningTowerPage.tsx` (LineLoad), `frontend/src/styles/phase05.css` and
  `frontend/src/phase05.test.tsx` (vitest «page 3 with many lines (REV-1058)», 2 tests).
- The three files at `38cac85` are identical to their state at `6c0582fa` (`git diff 6c0582f 38cac85 -- <file>` is
  empty).
- It was reviewed in the PHASE_07 thread (REV-1058).
- Fidelity of page 03:
  - final 30-page run (`logs/fidfix_fidelity_all30_BASELINE.md`): 97.1 / 97.1 / 96.7 / 96.3 (1440 / 1180 / 768 / 390);
  - re-measured in this rework (`logs/rw1_fidelity_p31_p03_BASELINE.md`): 97.1 / 97.1 / 96.7 / 96.2.
  Both are ≥ 95 at every width.

### REV-1102: CI evidence
The two-batch / three-commit CI wording was replaced by the placeholder `FINAL_CI_PENDING` in the same places:
- `step-8/REPORT.md`: header, §4, §5;
- `step-8/REPORT.json`: test_evidence, security_evidence, risks, evidence_paths;
- `PHASE_REPORT.md`: header, §1, §4, §5, §5a, §6, §8, §9;
- `PHASE_REPORT.json`;
- `GATE_PACKET_FA.md`: candidate, CI, §7, §10.
The orchestrator fills these in after one full CI on the final commit. «No PROVISIONAL decision left» was corrected:
all employer-facing provisional items were approved at 08:23 UTC, the open parts are listed, and DEC-144 (a) is a
PHASE_11 default that does not affect PHASE_06.

### Checks (DEC-083 related set; logs under `reports/phase-06/step-8/logs/`, `tools/run_logged.sh`, then `tools/redact_paths.py --in-place`)

| Check | Result | Log |
|---|---|---|
| pytest `test_api_contract.py`, `test_api_contract_planned.py`, `test_api_phase01…06_contract.py`, DB `test_068v_a` | 1207 passed (14:42) | `rw1_pytest_contract.log` |
| pytest `test_engine_rules_state.py`, `test_phase06_engine_pure.py`, `test_phase05_engine_pure.py`, `test_integration_events.py`, `test_phase05_schema.py`, `test_phase05_step7_privacy.py`, `test_api_phase05_flows.py`, DB `test_068v_b` | 219 passed | `rw1_pytest_engine_phase05.log` |
| pytest of the other edited test files (`test_phase01_authz_engine`, `test_phase01_schema`, `test_phase01_step5_backend`, `test_phase02_schema`, `test_phase03_schema`, `test_phase03_step7_privacy`, `test_phase04_schema`), DB `test_068v_d` | 208 passed | `rw1_pytest_edited_tests.log` |
| Mutation: `approveProgramVersion` marker put back as provisional-by DEC-090 (contract restored afterwards) | the new cross-phase test and the PHASE_05 test: 2 failed, as intended | `rw1_regression_mutation.log` |
| ruff check / ruff format --check (backend) | all checks passed / 513 files already formatted | `rw1_ruff_check.log`, `rw1_ruff_format.log` |
| mypy platform_core | no issues in 505 source files | `rw1_mypy.log` |
| makemigrations --check --dry-run (settings_test) | No changes detected | `rw1_makemigrations_check.log` |
| frontend lint / typecheck (Node 24) | exit 0 / exit 0 | `rw1_fe_lint.log`, `rw1_fe_typecheck.log` |
| vitest | 19 files, 229 passed | `rw1_fe_vitest.log` |
| Mutation: old «DEC-034 موقت» label put back (restored afterwards) | `decisions.approved.test.ts`: 1 failed, as intended | `rw1_vitest_mutation.log` |
| E2E `E2E_SPECS=e2e/phase05.spec.ts`, DB `e2e_068v_p05` | 9 passed + backend-down 1 passed | `rw1_e2e_phase05.log` |
| fidelity `FIDELITY_ENFORCE=1 FIDELITY_PAGES=31,03`, DB `e2e_068v_fid`, out /tmp (weights / threshold unchanged) | 2 passed, exit 0; 31: 97.1 / 97.7 / 98.3 / 98.7 (was 97.1 / 97.9 / 98.3 / 98.8); 03: 97.1 / 97.1 / 96.7 / 96.2 | `rw1_fidelity_p31_p03.log`, `rw1_fidelity_p31_p03_BASELINE.md` |
| `PHASE_REPORT.json`, `step-8/REPORT.json` against `REPORT_SCHEMA.json` | both VALID | `rw1_report_schema_check.log` |

Not run here: the full unit / authz / e2e / perf / security / ops / artifacts stages. They belong to the orchestrator's
final CI (REV-1102). Pages 30 / 32 / 33 / 51 were not re-measured because no text on them changed.

### Open points / proposals (not done here)
- Living docs outside `docs/api` still say PROVISIONAL for decisions that are now APPROVED:
  `docs/db/ERD.md:639`, `docs/ops/ROLLBACK.md:95` (DEC-082) and the PHASE_04 / PHASE_05 security checklists and
  discovery notes (historical).
- Page 3 (`PlanningTowerPage.tsx:495`) and page 31 still say commitments stay TENTATIVE «until the firm-commit rules
  are approved (DEC-013)». DEC-013 and DEC-085 are APPROVED, but the behaviour is still TENTATIVE-only, because the
  rule set is TECHNICAL_DEFAULT (DEC-088 values open). The wording could name DEC-088 instead. Page 3 is a measured
  page, so this was left alone.
- `engine/events.py:649` still carries «DEC-073 PROVISIONAL» in an event-catalogue description. That text is pinned
  by the event-catalogue golden file, so it was left unchanged.
