# PHASE_10 / 10.3d — no offer on an outdated estimate or for an inactive customer
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on b20be78**, not committed. Ahead of the formal start; no lock, no status
   change. Cloud machine, no private sources; synthetic data only.
2. SCOPE: REV-1301 (`step-3c/REVIEW.md`, text), P10-D13, customer deactivated since. No frontend change.
3. CHANGES
   - NEW `costing/outdated.py`: the one place that decides; `require_current` (refusal) and `outdated_kinds` (warning).
   - NEW `costing/estimate_inputs.py`: moved unchanged out of `costing/estimates.py`. `costing/pure.py`: `cost_lines` taken out of `calculate`.
   - `costing/quotes.py` (`_usable` at draft, review and issue), `costing/estimates.py` (review), `costing/read.py` (`getEstimate`).
   - Refusals `ESTIMATE_OUTDATED`, `MASTER_NOT_ACTIVE` (409). Contract 10.7.0-draft, API_RUNTIME, tables, discovery, packet.
   - `hr/disclosure.py`: module text only (REV-1301).
4. MIGRATIONS: none.
5. TEST EVIDENCE (`logs/`): table below. Not run: full suite, tests of other phases, migration tests, frontend and e2e.
6. DEMO: none.
7. DECISIONS: P10-D13 asked 2026-12-24 02:59 UTC, answered by the employer 04:37 UTC (decided). Our own choices: packet, "Built in 10.3d".
8. KNOWN LIMITS
   - Every replaced rate or price makes all estimates that use it outdated, also with the same amount. With monthly labour rates every
     open offer needs a new estimate each month.
   - A price that ends during the validity of the new offer is not checked.
   - If nothing changes, a valid offer can still be renewed without end (REV-1084, open).
   - Lists have no warning: it needs a calculation per estimate.
   - The refusal of an inactive customer at draft was 400 `INVALID` and is now 409 `MASTER_NOT_ACTIVE`.
9. ROLLBACK: revert the changes; no stored data depends on them.
10. REVIEW REQUEST: `outdated.py` (is a difference missed or invented?), the order of the refusals, the race test.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | clean |
| `pytest_1_outdated_engine.log` | new tests, engine races, services, pure, known-and-empty | 141 passed |
| `pytest_2a_api_contract_matrix_labour_two_failures.log` | API access, contracts, matrix, labour, disclosure | **2 failed**, 169 passed: both tests approved a newer price and then offered on the old estimate |
| `pytest_2b_contract_matrix_jobs.log` | the two files with that price in the future, and jobs | 59 passed |

Committed as `301ad81`.

Orchestrator, own runs on the combined code `e1a8bbe`: costing and contract 140 passed, security / jobs / HR / matrix / labour 119 passed, frontend lint, types, 268 unit tests and build ok; restore drill and role check see `step-7/logs/orch_*_combined.log`.
