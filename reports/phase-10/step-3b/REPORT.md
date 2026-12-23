# PHASE_10 / 10.3b — labour rate runs, labour rates from them, overhead per labour minute
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on 9bd4b54** (the packet commit `e249e89` is on top of it), not
   committed. Ahead of the formal start; no lock, no status change. Machine: cloud, no private sources; synthetic data only.
2. SCOPE: `createLabourRateRun`, `listLabourRateRuns` (new), labour rate proposals from a run, hiding by comparison (P10-D8 way (i),
   REV-1081), overhead per running labour minute (employer card 2026-12-23 07:37 UTC). Pay value = one whole Jalali year (card 08:14
   UTC). Not in scope, still closed: set-up, waiting, tooling, packaging, fixed cost. No frontend change (list in the hand-back).
3. CHANGES: new `hr/labour_runs.py` (what a run reads, refusals), `hr/disclosure.py` (hiding rule); changed `hr/labour.py`,
   `costing/{pure,policy,rates,estimates,access,views}.py`, `api/phase10/`, `engine/events.py` (`hr.labour_rate_run.created`);
   `RULE_VERSION` = `p10-standard-cost-3`. Contract 10.5.0-draft (45 operations, 44 routed). Documents: packet, API_RUNTIME,
   PHASE_10_TABLES, PHASE_10_EVENTS, matrix v10.1, two rows of PHASE_10_DISCOVERY.
4. MIGRATIONS: `1005_phase10_labour_overhead`: column `reveals_pay` (immutable), one overhead card per driver, source rule of overhead
   lines, `hr.labour_rate.run` for `hr_officer`. Reverse works and is refused while a run or a charged overhead line exists.
5. TEST EVIDENCE (`logs/`): see the table at the end. The full suite was not run.
6. DEMO: none; the pages are not changed yet.
7. DECISIONS: DEC-021 (c) + overhead per labour minute, P10-D9 (a) + one Jalali year, P10-D8 way (i); threshold 3 PROVISIONAL. Our own
   choices are listed in the packet, section "Built in 10.3b".
8. KNOWN LIMITS
   - Every day of the Jalali year needs an approved calendar. A calendar revision that starts in the middle of a year supersedes
     the old one as a whole, so runs of that year are refused until a revision covers the year from its first day.
   - After a hidden run, later runs of the group stay hidden until at least 3 persons differ from the visible one.
   - A Finance reader who is a member of a group knows his own pay; averages of similar people can be guessed; `COMPARISON` says that few
     persons differ (never who or how much). A threshold above 3 hides every rate until it is built.
   - Time under the audit chain lock (`logs/performance.log`, comparison only): 0.2 s after 3 years of monthly runs, 2.8 s after 5 years, 5.9 s
     in the case with much change; all other writes wait that long. One run a year per group stays far below.
   - The HR officer cannot list runs or skill groups yet (no read permission for either).
9. ROLLBACK: migrate back to 1004, then revert the changes.
10. REVIEW REQUEST: `hr/disclosure.py` (is the model complete?), the refusal texts, 1005 down, the overhead line with a hidden labour rate.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | @STATIC |
| `pytest_1_labour_matrix_races_events.log` | labour, disclosure, engine and HR pure, matrix, races, integration events | 133 passed |
| `pytest_2_services_contract.log` | engine, HR and metric services, known-and-empty, contract, API contract | 158 passed |
| `pytest_3_schema_api.log` | PHASE_10 schema, API access, API pay | 70 passed |
| `pytest_4_migrations.log` | migrations of PHASE_03 to 06, PHASE_06 matrix, schema, PHASE_01 schema | @MIG |
| `pytest_5_other_phases.log` | API contract, privacy PHASE_02 / 03, schema PHASE_02 / 03 / 05 | 193 passed |

First runs failed and were fixed: six tests counted lists, events or columns without the new ones, the document test of the
matrix, and four tests that expected 1005 to stay when the reverse of 1004 is refused. One test guard was narrowed on purpose:
"no HR event name contains `rate`" now allows `hr.labour_rate_run.created` and checks that it has two ids only.
