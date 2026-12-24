# PHASE_10 / 10.3b — labour rate runs, labour rates from them, overhead per labour minute, approvers of pay
1. IDENTITY: branch `claude/project-thread-nqm510`, **working tree on 9bd4b54** (on top of it the packet commit `e249e89` and
   the unverified WIP commit `b16a253` of the coordinator; the rest is not committed). Ahead of the formal start; no lock, no status change. Machine: cloud, no private sources; synthetic data only.
2. SCOPE: `createLabourRateRun`, `listLabourRateRuns` (new), labour rate proposals from a run, hiding by comparison (P10-D8 way (i),
   REV-1081), overhead per running labour minute (employer card 2026-12-23 07:37 UTC). Pay value = one whole Jalali year (card 08:14
   UTC). Approvers of a pay change (DEC-022, card 10:32 UTC): production manager, HR manager, owner. Not in scope, still closed: set-up, waiting, tooling, packaging, fixed cost. No frontend change (list in the hand-back).
3. CHANGES: new `hr/labour_runs.py` (what a run reads, refusals), `hr/disclosure.py` (hiding rule); changed `hr/labour.py`,
   `costing/{pure,policy,rates,estimates,access,views}.py`, `api/phase10/`, `engine/events.py` (`hr.labour_rate_run.created`);
   `RULE_VERSION` = `p10-standard-cost-3`. Contract 10.5.0-draft (45 operations, 44 routed). Documents: packet, API_RUNTIME,
   PHASE_10_TABLES, PHASE_10_EVENTS, matrix v10.1, some rows of PHASE_10_DISCOVERY. `hr/pay.py`: a decider without `hr.payroll.read` opens
   the amount of a request only while it waits at his stage. `authz/policy.py`: two more business approvals of the owner (33).
4. MIGRATIONS: `1005_phase10_labour_overhead`: column `reveals_pay` (immutable), one overhead card per driver, source rule of overhead
   lines, `hr.labour_rate.run` for `hr_officer`, the pay stages of `production_manager` and `owner_admin`, and the list of owner approvals
   in three existing guard functions. Reverse works and is refused while a run or a charged overhead line exists.
5. TEST EVIDENCE (`logs/`): see the table at the end. The full suite was not run.
6. DEMO: none; the pages are not changed yet.
7. DECISIONS: DEC-021 (c) + overhead per labour minute, P10-D9 (a) + one Jalali year, P10-D8 way (i); threshold 3 PROVISIONAL. Our own
   choices are listed in the packet, section "Built in 10.3b".
8. KNOWN LIMITS
   - Every day of the Jalali year needs an approved calendar. A calendar revision that starts in the middle of a year supersedes
     the old one as a whole, so runs of that year are refused until a revision covers the year from its first day.
   - The hiding rule covers what section 11 lists; what it does not cover is in the packet and in `hr/disclosure.py`.
   - After a hidden run, later runs of the group stay hidden until at least 3 persons differ from the visible one.
   - A Finance reader who is a member of a group knows his own pay; averages of similar people can be guessed; `COMPARISON` says that few
     persons differ (never who or how much). A threshold above 3 hides every rate until it is built.
   - Time under the audit chain lock (`logs/r1_performance.log`, 300 people, 10 groups, monthly runs, comparison only, slowest run): 0.13 s
     after 3 years and 1.3 s after 5; groups of 60 that share people 4.5 s and 3.8 s. Decrypting 2000 records adds 0.01 s. All other
     writes wait that long. (`performance.log` is the version before the rework.)
   - In that simulation with 6 single rises a month and 1 to 3 changed members a run, up to about half of the monthly rates are hidden.
   - A pay request about the production manager or the owner waits until a second person holds the same role. The rule needs the link
     between user and roster entry; without it the system does not know that the request is about the decider.
   - Existing holders of `production_manager` and `owner_admin` get the new rights when 1005 runs.
   - The HR officer cannot list runs or skill groups yet (no read permission for either).
9. ROLLBACK: migrate back to 1004, then revert the changes.
10. REVIEW REQUEST: `hr/disclosure.py` (is the model complete?), the refusal texts, 1005 down, the overhead line with a hidden labour rate,
    the two new owner approvals, what the production manager can see.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff check, ruff format --check, mypy, makemigrations --check | all clean |
| `pytest_1_labour_matrix_races_events.log` | labour, disclosure, engine and HR pure, matrix, races, integration events | 138 passed |
| `pytest_2_services_contract.log` | engine, HR and metric services, known-and-empty, contract, API contract | 158 passed |
| `pytest_3_schema_api.log` | PHASE_10 schema, API access, API pay | 70 passed |
| `pytest_4a_migrations_03_05.log`, `pytest_4b_migrations_04_06.log` | migrations of PHASE_03 to 06 | 10 + 15 passed |
| `pytest_5_roles_schema_privacy.log` | roles, schema and privacy tests of PHASE_01 to 06, API contract | **1 failed**, 429 passed |
| `pytest_5b_step5_backend_again.log` | the file with that failure after the fix | 11 passed |
| `pytest_6_pay_path_and_1005.log` | pay path, refusals, 1005 down and up (verbose, part of log 1) | 12 passed |
| `performance.log` | hiding rule and whole run | measured values |

Failures on the way, all fixed: tests of earlier phases and of PHASE_10 that pin the head, the matrix versions, the owner's approvals or the
number of lists and events. One guard was narrowed on purpose: "no HR event name contains `rate`" now allows
`hr.labour_rate_run.created` and checks that it has two ids only. The test "no function of 0057 changes" now allows exactly the three
owner guards.

Committed as `b950e0d` after the orchestrator re-ran part of the checks (`logs/*orch*`).

## 11. REWORK R1 (REV-1241 to REV-1244), working tree on d90f183
- **REV-1241, REV-1242:** the rule now uses the real pay, not start days. (1) All visible runs together, members only. (2) The same with the
  real change of each person's pay. (3) The new run against each visible one: a common percentage, or a percentage and a fixed
  amount, explains the common members except 1 or 2, counted with joiners and leavers: hidden. No clear rule: every candidate is tried
  and one unsafe answer hides. The reviewer's shared-factor view is not added: check 2 uses the real factors, which include it.
- **Tolerance:** 0.02 % and 1 rial, because twelve months rounded to 10,000 rial are 0.01 % of a yearly pay of 1.2 billion; repeated
  with 0.1 % and 1 % (1 % for a percentage only) for coarser rounding. A wider step can only hide more.
- **Not covered:** a rise with fixed amounts that differ per person (REV-1245): whoever knows them and the percentage can work out the
  pay of a person who got nothing; fixed amounts, or rounding coarser than 0.02 %, when three or more runs must be combined; a person
  who differs by less than 0.02 %; a reader who knows some pay already; estimates from averages.
- **Hidden without need** (REV-1249): 20 % and allowances that differ per person hide 95 % of the groups of 5 and 27 % of 10; one
  percentage for all hides nothing. Table in `REVIEW.md`. REV-1246 to REV-1248 are fixed in 10.3c (`reports/phase-10/step-3c/`).
- **REV-1243:** a request about the decider himself is not in his list and is 404 when he opens or decides it. The owner may read all
  pay, so he sees it and gets `OWN_RECORD`. Two tests that expected 403 were changed for this.
- **REV-1244:** `step` is "10.3", the only form that `REPORT_SCHEMA.json` allows (R2 withdrew the request for "10.3b").
- No migration, no permission change, no frontend change.

| Log | Command | Result |
|---|---|---|
| `r1_static.log` | ruff check, ruff format --check, mypy, makemigrations --check | all clean |
| `r1_pytest_1_labour_matrix_races_events.log` | labour, disclosure, engine and HR pure, matrix, races, integration events | 171 passed |
| `r1_pytest_2a_services_contract_one_failure.log` | engine and HR services, known-and-empty, contract | **1 failed**, 160 passed: the old 403 of REV-1243 |
| `r1_pytest_2b_services_contract.log` | the same after changing that test | 161 passed |
| `r1_pytest_3_schema_api.log` | PHASE_10 schema, API access, API pay | 70 passed |
| `r1_performance.log` | hiding rule and decrypting, synthetic | measured values |

Not run again: migration tests, tests of other phases, the full suite, the frontend.

Committed as `7b594a1`. Orchestrator, own runs on that code: labour, disclosure, matrix, races (107 passed) (`logs/orch_r1_a.log`); engine and HR services, contract (96 passed) (`logs/orch_r1_b.log`).
