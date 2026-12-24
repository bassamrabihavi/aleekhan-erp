# PHASE_10 / 10.3c — review follow-ups, name in pay requests, set-up and the last cost components
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on b6c3fa0**, not committed. Ahead of the formal start; no lock, no status
   change. Cloud machine, no private sources; synthetic data only.
2. SCOPE: REV-1245 to REV-1250 (`step-3b/REVIEW.md`), REV-1262 (`step-5b/REVIEW.md`), set-up once per order, tooling / packaging / waiting /
   fixed order cost in the overhead rate. No frontend change.
3. CHANGES
   - `hr/disclosure.py` check 2: the change of pay from run to run is recognised as one number and these are multiplied exactly modulo the
     prime (REV-1246); a recognised number is at most 0.02 % away, no chains (REV-1247); no generator over pay in `hr/disclosure.py`,
     `hr/labour.py` and `costing/pure.group_rate` (REV-1248). Limits stated in module, packet and `step-3b/REPORT.md` (REV-1245, REV-1249).
   - `hr/views.py`, `hr/pay.py`: `member_name` in the list and the view of a pay request, not in the answers of writes, which are stored.
   - `costing/policy.py`, `costing/pure.py`, `costing/views.py`: rule `p10-standard-cost-4`; `Estimate.in_overhead_rate`.
   - Contract 10.6.0-draft, API_RUNTIME, tables, events, matrix, packet ("Built in 10.3c"), discovery.
4. MIGRATIONS: none. What the overhead rate includes follows from the stored `rule_version`.
5. TEST EVIDENCE (`logs/`): table below. Not run: full suite, migration tests, tests of other phases, frontend and e2e.
6. DEMO: none; the pages are not changed yet.
7. DECISIONS: set-up once per order PROVISIONAL (2026-12-24 00:16 UTC); the other components asked, DEC-068 default from 02:17 UTC; overhead per
   labour minute (answered). Our own choices: packet, "Built in 10.3c".
8. KNOWN LIMITS
   - REV-1245 is not solved, only stated: fixed amounts that differ per person. The employer has to decide.
   - The system cannot check that the overhead rate really contains tooling, packaging, waiting and fixed cost, nor that packaging of
     the BOM is not in it twice.
   - Work minutes measured on a waiting operation, alternatives, optional operations and several classes of one operation still make an
     estimate incomplete.
   - The hiding rule still takes seconds under the audit chain lock after years of monthly runs (`performance.log`): slowest question 0.24 s
     (3 years) and 1.9 s (5 years) for separate groups of 30, 3.0 s for groups of 60 that share people (3 years).
9. ROLLBACK: revert the changes. Estimates calculated with rule 4 stay as they are, but old code does not show `in_overhead_rate`.
10. REVIEW REQUEST: `_recognised` and `_changes`; the golden values of rule 4; the hidden rate that is only in a set-up line.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | clean |
| `pytest_1_engine_labour_disclosure.log` | costing engine, pure, races, known-and-empty, labour, disclosure | 206 passed |
| `pytest_2a_matrix_api_hr_one_failure.log` | matrix, API access, pay, contracts, HR services | **1 failed**, 123 passed: a test checked the list against the schema of the write answer |
| `pytest_2b_hr.log` | HR services after correcting that test, HR pure, HR races | 55 passed |
| `pytest_3_schema_jobs_events.log` | PHASE_10 schema, jobs, integration events | 91 passed |
| `performance.log` | hiding rule, 300 synthetic people | measured values |

Committed as `592d964`; the orchestrator re-ran engine, disclosure, labour, HR and contract tests (`logs/orch_*.log`).
