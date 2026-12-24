# PHASE_10 / 10.3f — basis of an estimate by name (P10-D15), mark of outdated estimates in the list (REV-1374)
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on 14ff604**, not committed. No lock, no status change. Synthetic data only.
2. SCOPE: P10-D15 (PROVISIONAL, DEC-068 default, 2026-12-24 17:12 UTC; REV-1371, backend part) and REV-1374. No frontend.
3. CHANGES
   - **`GET /costing/estimate-bases`** (`listEstimateBases`, `costing.estimate.manage`, cost officer only): active style revisions with an
     approved BOM and OPC revision; names, numbers, three ids. `q`, `style_of_revision_id`, pages. No material, operation, time or quantity.
   - **`getEstimate.basis`**: the same names of the stored basis, only for a holder of `costing.estimate.manage`.
   - **`listEstimates` items: `known_outdated`** (REV-1374): stored revisions compared with what is in force, a few queries per page.
   - Contract 10.9.0-draft, API_RUNTIME, matrix document, packet.
4. MIGRATIONS: none. No permission added.
5. TEST EVIDENCE: table below. Not run: full suite, other phases, frontend, e2e.
6. DEMO: none.
7. DECISIONS: P10-D15 is provisional. Our own choices are in the packet (P10-D15, "Built in 10.3f").
8. KNOWN LIMITS
   - `createEstimate` accepts more than the list shows: replaced (SUPERSEDED) BOM/OPC revisions and styles that are not active, for whoever has
     the ids. Such an estimate is outdated at once. `createEstimate` was not changed; the list is exactly the combinations it accepts
     **without** the new estimate being outdated in style, BOM or OPC (tested by trying every combination).
   - `known_outdated: false` is no proof of being current. Not found: a changed unit conversion; a standard, rate or price that appeared
     where none was. `getEstimate` finds them.
   - The mark was measured with 100 estimates of one basis, the list of bases with 60 styles; a page of 100 different bases was not measured.
   - The finance manager and the commercial roles still see ids only.
9. ROLLBACK: revert the changes; no stored data depends on them.
10. REVIEW REQUEST: exposure of the new read; `known_outdated` never true where `outdated_kinds` is empty.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | clean |
| `pytest_first_run_two_failures_summary.log` | bases, outdated: first run | **2 failed**, 41 passed: both mistakes in the tests (a status missing for a CHECK; a route that does not exist) |
| `pytest_a_bases_outdated_contract_api.log` | bases, outdated, contract, access, HTTP contract, known and empty | 104 passed |
| `pytest_b_matrix_engine_labour_security.log` | matrix, engine services, pure and races, labour, step 7 security | 154 passed |
| `perf.json` | page of 100 estimates | mark 12 ms; full comparison of the same rows 2111 ms |

## Orchestrator's own checks (2026-12-24, before the commit)
ruff, format, mypy, makemigrations clean (`logs/orch_static.log`); 43, 35 and 84 tests passed (`logs/orch_1.log`, `orch_2.log`, `orch_3.log`).
