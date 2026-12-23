# PHASE_09 step 09.4 — API, part A (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_09 (NOT formally started)
STEP: 09.4, part A only
COMMIT SHA: b705da7 (base a554a4e)
BRANCH/PR: claude/project-thread-3syo2e
STATUS: PARTIAL by design - the 16 operations of the 09.3 part A engine
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent); verification rerun by the orchestrator
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE)
```

## 1. Purpose and limits
HTTP access to locations, sales documents, shipment plans, open commitments and the eligibility check: 9 commands and 7 reads on 12 paths.
- **Work-ahead.** Status file, lock, `openapi-draft.yaml` and shared registers were not touched. No migration, no engine rule change.
- **No permission is seeded:** in the product all 16 answer 403.
- The other 33 operations of the contract (part B) are not routed: 404.

## 2. Actual changes
- New `backend/platform_core/api/phase09/`, included in `api/urls.py`.
- `docs/api/planned/phase-09.yaml`: 12 paths `routed`; what part A cannot know is optional and named in `not_available` / `not_checked`; five more reasons.
- Tests: `phase09_api.py`, `test_api_phase09_contract.py` (30), `test_api_phase09_flows.py` (16); `openapi_contract.py`, `test_api_contract.py` and the
  PHASE_09 tests adapted to the fragment. Notes: `PHASE_09_INTEGRATION_NOTES.md` §15 – §18.

## 3. Verification (`reports/phase-09/step-4/logs/`, related tests only, DEC-083)
| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | ruff, format, mypy (534 files), secret scan | PASS | `01_static.log` |
| 2 | `makemigrations --check --dry-run`, `check` | PASS, no changes | `02_makemigrations_check.log` |
| 3 | pytest: PHASE_09 API contract and flows, shared and planned contract tests | PASS, 86 passed | `03_pytest_api_phase09.log` |
| 4 | pytest: PHASE_09 engine pure, services, rules | PASS, 177 passed | `04_pytest_engine.log` |
| 5 | pytest: route parity of authorisation | PASS, 4633 passed | `05_pytest_route_parity.log` |
| 6 | pytest: PHASE_06 API contract (shared helper changed) | PASS, 116 passed | `06_pytest_api_phase06.log` |

The implementer reports also PHASE_01 – 05 API contract tests passed and 11 of 11 deliberate faults detected; the orchestrator has no log of these.
Not run: full suite, race / schema / migration tests (no change there), frontend and Playwright (no UI).

## 4. Strict readings and open points
Notes §18. Main ones: a missing `Idempotency-Key` is 428 as in the whole API; a refusal is the stored answer of its key (REV-0012), so the
client sends a new key after it; an identical repeat of a sales document leaves one audit row over HTTP; no 304 for any answer.
- Existing defect outside this step: a lone surrogate in a text gives 500 in other modules (seen once with `createWarehouseLocation`). For the PHASE_06 thread.
- Waiting for the employer: what happens to the first document when its number is entered with other content. Today: 409, nothing written.

## 5. After the review (R1 PASS, advisory; fixes not re-reviewed)
| Issue | Result | Test |
|---|---|---|
| REV-0955 | totals have no upper limit in the contract | `test_what_adds_up_from_an_order_has_no_upper_limit` |
| REV-0956 | shared code, older than this phase: handed to the PHASE_06 thread | - |
| REV-0957 | audit row keeps planned date and location name before and after | `test_create_and_change_a_draft`, `test_location_life` |
| REV-0958 | open for part B (notes §19) | - |
| REV-0959 | letters without ink refused | `test_document_refusals` |

Reruns: engine and contract 155 passed, 1 failed (one limit left in the contract, `07_`), contract file after the fix 14 passed (`11_`);
API 46 passed (`08_`); races 26 passed (`09_`); static checks (`10_after_review_*.log`).

## 6. Rollback
Revert the commits. No data or schema change.
