VERDICT: REWORK

PHASE/STEP: PHASE_07 / 07.4 HTTP API without the warehouse part (work ahead, not a Gate), review round 1. COMMIT: 4407f21

One P1 is open (REV-1026). Permissions, record scope and personal figures held in every probe. All probes ran on a private copy of the commit with own databases; nothing in the tree was changed except this file.

## CHECKS

- R01 OK: `git diff 168d950 HEAD` holds PHASE_07 files plus small additive changes in `serials.py`, `events.py`, `rules.py`, `api/urls.py` and five test files. The merged PHASE_06 step 06.6 is not judged here. `openapi-draft.yaml` and `CONTRACT_VERSION` are not changed by PHASE_07.
- R02 OK: `standard_state` NOT_DECIDED and earned minutes null (`serializers.py`, `NO_EARNED`); no reason, station or SWU seeded; DEC-018, 121, 123, 124 stay closed; DEC-119 (a) and DEC-120 (c) are applied as decided.
- R03 OK: ALLOCATED to IN_PRODUCTION by SQL refused before work exists; back to ALLOCATED, CANCELLED and DELIVERED refused after the start. A reversed output left the person's count correct (2, not 3).
- R04 OK: refused calls of the write grid (62 operations, 33 callers) wrote no audit, outbox, ledger or posting row. A repeated key never counted twice (one OUTPUT entry, one batch).
- R05 NOT OK: a repetition answers 500 over HTTP, REV-1026. Missing and malformed key and version: 428, 400, 412 (`test_every_write_needs_a_key_and_a_version`, rerun).
- R06 OK: own grid with real records and valid bodies: all 62 write operations against 33 callers (every ACTIVE role, supervisor and operator of another line, a colleague of the same line) and without a session. Without the permission 403, without a session 401, other line 404, colleague's work 404. The only 403 for holders are the maker-only rules (withdraw split, withdraw shift, decide handover). The six MFA operations and the personal figures answer 401 MFA_REQUIRED without fresh MFA.
- R07 n/a: no screen in this step.
- R08 OK with REV-1027: 19 reads with real records against 14 callers; lists and single records agree, also for a batch on two lines. Figures of a person: himself, line supervisor, production manager, management_viewer; all others 403 or 404.
- R09 OK: other modules are written only through their own service (`mark_in_production`). The checks for other phases are not weaker: `validate_response` is the same without `doc`; `/production/` and `/maintenance/` paths marked work-ahead must be absent from the main contract and present in the planned one; the privacy test skips only those.
- R10 OK, rerun: HTTP and planned contract 81 passed; people, stops, boards, walk, matrix, migrations 51; privacy, route parity, PHASE_06 contract, rule state 180; permission parity, BOLA, PHASE_06 matrix 5406; contracts of PHASE_02 to 05 and schema 976. ruff, format, mypy (583 files) clean.
- R11 OK: round trip up, to zero, up again: schema difference empty (46 844 lines).
- R12 NOT OK outside this step: `ops/db/roles_check.sh` passed 339, failed 2, REV-1032 (tables of 06.6).
- R13 OK with REV-1027: presence event holds line and shift only; the audit names the member, not the answer; no event payload holds the member id. No personal or factory data found in the diff; secret scan of the report not repeated.
- R14 left to the employer at Gate time.

Also seen: rate limit works (429, Retry-After 60, per person) and all 88 routes use the default throttles. Query counts are equal for 1 and 10 batches (27 to 37). Bad cursors, page sizes, ids, dates, numbers and bodies answer 400.

## ISSUES

- REV-1026 [P1] `backend/platform_core/api/phase07/common.py:131` with `production/p7common.py:313,319`, `production/shifts.py:213,285`, `production/lists.py:242` — every "nothing to do" path of the services answers 500 over HTTP. The service rolls back its inner unit of work, and the outer one of `idempotent_response` then raises `EngineContractError: a write must append at least one audit event`. — Repro, all with a valid new request: (a) `recordShiftPresence` with the same list again: 500; (b) `reviseShiftTarget` with the same target and reason: 500; (c) `updateProductionStation` with an unchanged title or `{}`: 500; (d) `recordOperationOutput`, `startOperation`, `createWorkBatch` with the same key after the 24 h key record is gone: 500 instead of the first result. The permanent key (`p7common.once`) is built for exactly that case, and all keyed commands share the path. No double count occurs. — Expected fix: answer the existing result with the contract's success status, for example with `audit_noop` as PHASE_03 and 04 do. — Regression test required: over HTTP, one test per no-change path, and every keyed operation repeated after its `IdempotencyRecord` is deleted.
- REV-1027 [P2] `api/phase07/serializers.py:415`, `floor_views.py:154` — the ledger shows `recorded_by` with quantity, time and activity of every entry to `qa_inspector` and, for a batch on two lines, to the supervisor of the other line. Output per person can be added up from it, though DEC-120 (c) names only the person, his line supervisor, the production manager and management. The value is a user id without a name, and QA holds no workforce permission. The report does not mention it. — Repro: QA, `GET /production/batches/{id}/ledger-entries`: OUTPUT 1, `recorded_by` = the operator. — Expected fix: give `recorded_by` only to callers who may see that person's figures, or have the employer confirm it. — Regression test required.
- REV-1028 [P3] `api/phase01/common.py:348` (shared, older than this step) — a NUL character or a lone surrogate in a text field gives 500, seen on hold reason, stop note, handover note and `defect_code` (NUL only). — Expected fix: 400 in the shared validator. — Regression test required.
- REV-1029 [P3] `reports/phase-07/step-4/REPORT.md` section 2, `api/phase07/shift_views.py:1-4` — the report says 13 operations answer 409 `RULE_NOT_APPROVED`. For real roles only `lookUpBundleLabel` does; the other 12 need a withheld permission, so every role gets 403. The module text still says presence and figures wait for DEC-120. — Expected fix: correct both texts. — No test.
- REV-1030 [P3] `production/boards.py:62,139` — the line board and own-work list compute figures for all open batches before cutting to the limit. Measured once with 201 small batches of one order, on a shared machine: own work 813 ms, line board 690 ms, order progress 773 ms. — Expected fix: measure with a realistic load before the pilot. — Load test required then.
- REV-1031 [P3] `production/downtimes.py:61` — a stop may start at any past time; `0001-01-01T00:00:00Z` answered 201. — Expected fix: a lower bound, chosen with the employer or tied to a record such as the shift. — Regression test required.
- REV-1032 [P2, belongs to PHASE_06 step 06.6] `ops/db/roles_check.sh`, `ops/db/grants.sql` — `warehouse_input_signal` and `warehouse_input_need` (migration 0058) are missing from both files, so the application role keeps the DELETE or UPDATE privilege there; the script fails 2 checks. The tables do have guard triggers. PHASE_07 did not cause it; the report of 07.4 does not list this script. — Expected fix: in the PHASE_06 thread, add both tables to the grants and the probed lists. — Regression: the script itself.

NOT CHECKED: full CI (DEC-083), migrations of PHASE_02 to 06 and the PHASE_01 contract (not rerun), the race, guard, engine and equivalence groups (second reviewer, 07.3), screens, golden figures, realistic load. In the write grid some holders reached a business refusal, not a success (close order, assign line, merge, route decision, ask replacement, cancel replacement, open shift); their success is covered by the rerun HTTP tests.

## EMPLOYER ATTENTION

- کنترل کیفیت در دفتر تعداد می‌بیند هر ثبت را کدام کاربر زده است (فقط شناسه، بدون نام). طبق DEC-120 آمار هر نفر را فقط خودش، سرپرست خط، مدیر تولید و مدیریت می‌بینند. پیشنهاد: این شناسه برای کنترل کیفیت پنهان شود.
- مدت نگهداری آمار افراد و حضور هنوز تعیین نشده است.
