# PHASE_03 step 03.4 — Backend/API

Machine: work-windows. Commits `c90958d..a93ae95` after `666aad2` (IN_PROGRESS). Implementer: `aleekhan-implementer`; verification re-run by the orchestrator.

## Inputs
`handoff/03_PHASE_PLAN/PHASE_03.md` (03.4: permission scoped + rate limit + ETag/version + pagination + request-id + OpenAPI + real tests), 03.3 engine and REVIEW (REV-0334, 0339, 0340), PERMISSION_MATRIX §9 v3.0 (+ DEC-062 amendment 2026-12-08), DEC-008 amendment 2026-12-08 (REV-0335), DEC-063, DEC-067. Acceptance ENG-01..ENG-05.

## Scope delivered
- `227804d` package `backend/platform_core/api/phase03/` (common, bodies, serializers, eng_views, flow_views, urls): **107 operations on 93 paths** for pages 7–14 and 17 — DXF files/approval, extraction runs and candidates, tracker entries/links, dies + revisions + compatibilities, die codes reserve/confirm/cancel/validate/**reissue**, die-code rules (read-only), cliches + revisions + conflicts, jigs, skiving plans, change requests, technical packages, fabrication/supply/toolroom, tool-location projection. Contract 0.10.0-draft (`docs/api/openapi-draft.yaml`).
  - Every write: matrix v3.0 permission → MFA step-up (11 flagged permissions) → engine SoD; If-Match/ETag; Idempotency-Key (HTTP key = engine key); audit + outbox in the idempotent transaction; problem+json with stable reason in `errors[0].code` (contract list pinned equal to the engine's REASON_CODE).
  - Lists: cursor pagination, deterministic order, page filters. Read models show stored data only; later-phase data is an explicit `unavailable` list; at-risk = `RULE_NOT_APPROVED` / DEC-067; package release → 409 `PACKAGE_RELEASE_BLOCKED` «در دست ساخت — فاز ۴» (DEC-063).
  - Contract changes vs 0.9.1: `updateDie`/`updateCliche` removed (a change is a new revision); issue/link/reconcile replaced by reserve/confirm/cancel + tracker links; condition PATCH → `inspectToolInstance`.
- `c90958d` REV-0339: non-blocking `NEAR_DUPLICATE_DIE_NAME` warning in the reserve response; REV-0340: casefold kept, documented, pinned by test.
- REV-0334: no API path accepts golden rows or activates a die-code rule (pinned by test); activation comes with the server-side tracker reader in 03.6.
- `a93ae95` REV-0335 (employer, DEC-008 amendment 2026-12-08): `POST /engineering/die-codes/{id}/reissue` — engineering_approver only, MFA, mandatory reason, audited + outbox; new RESERVED row linked by `reissue_of`, same code by the live formula, one re-issue per cancelled row. Migration **0035_dec008_die_code_reissue** (reversible; partial unique over non-cancelled codes; guard extended).
- `5658556` docs: API_RUNTIME §17, ERROR_CODES, STATE_TRANSITIONS, EVENT_CATALOGUE, CHANGELOG.

## Evidence — orchestrator re-run (`reports/phase-03/step-4/logs/orchestrator/`)
| Check | Result | Log |
|---|---|---|
| ruff check + format, mypy strict (301 files), makemigrations --check | PASS | `lint_mypy.log` |
| full backend pytest (private dir unset), junit per test | 4601 passed, 5 skipped (clamd 1, PHASE_02 golden 1, PHASE_03 golden 3), 0 failed | `pytest_full.log`, `pytest_full.xml` |
| PHASE_03 golden harness with private files | 3 passed (DEC-008 replay 1049/1049) | `pytest_golden_phase03.log` |
| migration round trip (up, zero, up, schema diff) incl. 0035 | ROUNDTRIP OK, schema diff empty | `roundtrip.log` |

## Not in this step
Die-code rule activation and extraction job runner (03.6); tracker/cliche import (03.6); toolroom location CRUD; UI (03.5).

## Risks / open
1. SimilarDiesView scans in Python (cap 20) and DieCountsView loads tracker descriptions — may need SQL/indexes after the 03.6 import.
2. REV-0339 compares only codes with a stored name_key (legacy rows without one are not compared).
3. Rate limit tested on one PHASE_03 list endpoint (generic per-principal throttle).
4. Re-issue refuses with `REISSUE_CODE_CHANGED` if a future rule revision would give a different code — engineering decides.
5. No dedicated parallel re-issue race test (serialised by the product advisory lock + DB constraints).

## Rollback
`manage.py migrate platform_core 0034` (refused by PostgreSQL once a re-issue row exists — intended), then revert `a93ae95..c90958d`.
