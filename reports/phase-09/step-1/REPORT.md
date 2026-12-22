# PHASE_09 step 09.1 — Discovery & Contract (work-ahead)

```
PROJECT: Aleekhan
PHASE: PHASE_09   STEP: 09.1
COMMIT SHA: 1805452
BRANCH: claude/project-thread-3syo2e (base: claude/project-thread-gezt1z at 0277598)
STATUS: PARTIAL — documents, planned contract and pure rules done; PHASE_07 / 08 have not confirmed the interface;
        the phase is not formally started, so no step state is recorded in PROJECT_STATUS.json
TIME (UTC): 2026-12-22
IMPLEMENTER: Claude Code (this thread's main session)
MACHINE: cloud, without ALEEKHAN_PRIVATE_DIR
```

## 1. Purpose & acceptance
FG-01, FG-02, QC-02 (blocking side), QC-01 (asked of PHASE_08); pages 26 and 27. Trace: PHASE_09_DISCOVERY §1, §11.
Authority to work ahead: employer, project chat 2026-12-22 16:31 and 16:33 UTC (phases in parallel threads, 09 and 10
included). PHASE_09.md forbids executing a dependent phase before its Gate; so nothing here is wired, migrated or routed.

## 2. Changes (all new files)
- `docs/discovery/PHASE_09_DISCOVERY.md` — scope, 13 conflicts C9-x, needs from other phases, tables, 9 invariants,
  quantity rules, state machines, UI binding, 8 risks, Gate trace.
- `docs/discovery/PHASE_09_DECISION_INPUTS.md` — DEC-020 and N9-1 … N9-11; `…_PACKET_DRAFT_FA.md` for the employer.
- `docs/api/planned/phase-09.yaml` — 51 planned operations on 44 paths, 62 schemas, step 09.4, not routed.
- `backend/platform_core/dispatch/rules.py` — pure rules prepared for 09.3; imported by tests only.
- Tests `test_api_contract_planned_phase09.py` (7), `test_phase09_rules_pure.py` (22).
Not touched: status file, lock, shared registers, `openapi-draft.yaml`, permission matrix, CHANGELOG.

## 3. Migrations
None.

## 4. Test evidence (`logs/`)
| Command | Result | Log |
|---|---|---|
| `ruff check .` + `ruff format --check .` (backend) | PASS | `ruff.txt` |
| `mypy` on the 4 new Python files | PASS | `mypy.txt` |
| `pytest test_api_contract_planned_phase09.py` (includes OpenAPI validation of the merged contract) | 7 passed | `pytest-contract-planned-phase09.txt` |
| `pytest test_phase09_rules_pure.py` | 22 passed | `pytest-rules-pure.txt` |
| `tools/secret_scan.py` | findings=0 | `secret_scan.txt` |

Not run: the rest of the backend suite, database tests, UI (no existing file was changed).

## 5. Security
Every planned operation needs a session and a permission no role holds. 8 permissions need fresh MFA. No price, invoice,
address or telephone field. Receiver name is optional, masked, never in events.

## 6. Open
DEC-020, N9-1, N9-2, N9-4 (with DEC-019), N9-7 are P0 and not asked yet. 09.2 waits for the committed PHASE_07 / 08
tables. Page texts were read from a low-resolution preview.

## 7. Rollback
Revert the commit; no data, no migration.

## 8. Review request
PASS on the content of 09.1 as an advisory verdict.
