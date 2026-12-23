# PHASE_11 step 11.3 — Domain Engine (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.3 (part A: rules, fields, layouts; part B: monitoring, jobs, assistant)
COMMIT SHA: PENDING_COMMIT_SHA (part B; part A is 49c4ece)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: COMPLETE = the preparatory engine is written and tested. No step status, PASS or Gate is claimed.
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
```

## 1. Summary

- The engine for rules, fields, layouts, monitoring, jobs and the assistant exists. **Everything new that changes
  something is closed as delivered**: the planned permissions do not exist and the open decisions have closed gates.
- **The assistant cannot reach the internet.** There is no provider, no network client and no address. The scripted
  provider of the tests can only exist in the test environment.
- AI-01, AI-02 and SEC-02 are tested at engine level. There is no HTTP view or page yet, so none is tested end to end.

Part A is described in `REPORT_A.md`. How it works: `docs/engine/PHASE_11_ENGINE.md`.

## 2. Part B: what was built

| Piece | Where |
|---|---|
| D2 queues, subsystem health, samples | `ops/health.py` |
| D5 heartbeat of the runners | `ops/heartbeat.py`, in all console runners |
| D4 retry as a new run | `jobs/retry.py`, `run_housekeeping --queued` |
| D3 replay and discard of dead letters | `ops/dead_letters.py` |
| SEC-02 refused and audited force stop | `jobs/service.py` |
| simulation runner and sweep | `rules/simulation.py`, `run_rule_simulations` |
| D15 switch, ceiling, runner, provider interface | `ai/gateway.py`, `budget.py`, `runner.py`, `provider.py`, `run_ai_requests` |
| D17 tools, tool permissions, notes, trace | `ai/tools.py`, `policy.py`, `tool_policy.py`, `proposals.py`, `conversations.py` |
| D17a filter, placeholders, encryption, deletion | `ai/outbound.py`, `vocabulary.py`, `placeholders.py`, `texts.py`, `retention.py` |
| read functions for the tools | `reads.py` in `commercial`, `product_identity`, `planning`, `material` |

Paths are below `backend/platform_core/`. Added: 18 event types and 10 refusal reasons; no existing one changed.
PHASE_06 code was not touched.

## 3. Gates (part B)

| Closed | Waits for |
|---|---|
| every new operation | the planned permissions (N11-1) |
| retry; replay and discard of dead letters | N11-8 |
| store health samples | a retention period. It has no N11 number |
| start a conversation, ask, confirm | N11-6 and N11-9 |
| turn the assistant on | N11-9 and N11-6; then a provider, the retention days, a ceiling and a data key |
| ceiling and tariff | N11-9 |
| approve a tool for a role | DEC-110: answered; its registry line comes after the review |
| stock tool | also the PHASE_06 Gate |
| capacity, downtime, GAP and production tools | N11-10; they cannot even be proposed |
| note from an answer | N11-7 |

DEC-024 has no gate: there is no code that could stop a job by force.

## 4. Changes to existing files, and deviations

1. **Migration 1103.** A runner heartbeat no longer blocks the rollback. Every runner pass writes one, so the rollback
   would have been blocked for ever. A heartbeat is operating state, not evidence.
2. **Existing test changed.** `test_phase01_params_jobs_engine.py` expected DEC-024 from `force_kill` for a person without
   the right. The answer is now `ACCESS_DENIED`, and the attempt is audited. With the right, a protected job answers
   `JOB_PROTECTED` and any other job DEC-024.
3. **Turning on also needs N11-6.** The contract names N11-9 only. The database refuses ON without a retention decision.
4. **`crypto.encrypt`** takes an optional key name, for rows that keep several texts under one key.
5. **Simulation.** A run is closed only once, so a late runner cannot overwrite the result of the sweep.
6. **MONTH budget** needs a calendar (Jalali or Gregorian). The contract has no field for it.
7. **Counts of refused questions.** `refused_count` counts questions that had started. The filter refuses before a cost
   row exists. An unknown tool has no tool-call row (the table accepts known names only); it is in the audit row.

## 5. Security tests

| Case | Result |
|---|---|
| **AI-01** payroll asked in the question | refused before sending, recorded; nothing reaches the provider |
| **AI-01** model obeys an injection and asks for payroll, prices, SQL or HTTP | `TOOL_DENIED`, recorded, question ends |
| **AI-01** injection inside an order record | the text is withheld and never sent |
| **AI-02** change of stock asked, by the person or by the model | refused; no row of a business table inserted, changed or deleted |
| **AI-02** a tool function that tries to write | stopped by the READ ONLY transaction of PostgreSQL |
| **SEC-02** force stop of a protected or normal job | always refused; audit row says whether it is protected |
| corpus of 64 Persian and English attempts, each with and without the customer right | all refused, nothing ready to send |
| customer and brand names in question, title, tool result, follow-up | never in a sent message |
| person without the customer right | the same answer for an existing and an invented name |
| two people with different rights | one gets the answer, the other `TOOL_DENIED` |
| ceiling with six runners at once | two run, four refused, ceiling not passed |
| stop during a question; answer after the stop | no further call; answer thrown away |
| failure, timeout, dead runner | question ends for good; cost booked |
| no network client in the package; sockets blocked | proven; a question still works with the test provider |

13 deliberate faults were put into a copy. 12 made a test fail at once. The 13th (upper bound of the cost far too small)
was not caught; a test was added and catches it.

## 6. Evidence (`logs/`)

| Check | Result | Log |
|---|---|---|
| assistant: static, filter, engine, races | 252 passed | `pytest-partB-ai.txt` |
| monitoring, and all other PHASE_11 tests of 11.2 and part A except migrations | 322 passed | `pytest-partB-monitoring-and-phase11.txt` |
| existing jobs, outbox, events, operations | 117 passed | `pytest-partB-existing-ops-a.txt` |
| existing integration and personal data | 44 passed | `pytest-partB-existing-ops-b.txt` |
| existing migrations, three databases | 14 + 9 + 11 passed | `pytest-partB-migrations-a.txt`, `-b`, `-c` |
| role matrix of PHASE_06 | 8 passed | `pytest-partB-matrix.txt` |
| migration round trip | ROUNDTRIP OK, exit 0 | `db_roundtrip-partB.txt` |
| rights of the database roles | 309 passed, 0 failed | `roles_check-partB.txt` |
| ruff, format, mypy, makemigrations, secret scan | clean | one `-partB` log each |
| deliberate faults | 13 caught | `mutation-check-partB.txt` |

Not run: full CI (DEC-083), Playwright (no UI), tests with private sources. The first run of the existing group found that
the console output of the dead letters had a new field; the code was corrected and the group repeated.

## 7. Known limits and gaps

- **A misspelt customer name is not recognised.** The person sees the text and confirms it (P11-R-17).
- **A name made only of ordinary words** is replaced also for a person without the customer right. That shows that such a
  name exists.
- **Words.** The list of ordinary words is short. For a person without the customer right every other word becomes the
  marker; that also makes his titles and notes hard to read. To be tried in the UAT.
- **Filter by words.** It can refuse a harmless question, for example one with "and set". The person can ask again.
- **Plan without a committed version** has no record to cite, so the answer is `NO_SOURCE`.
- **Database role.** The assistant was tested as the test login, not as the restricted application role.
- **Housekeeping run that died** stays RUNNING; there is no sweep, so it cannot be repeated.
- **Timers.** No systemd timer exists for `run_rule_simulations`, `run_ai_requests` and `run_housekeeping --queued`.
- **Provider health** is `UNKNOWN`: a test call would cost money.
- `docs/integration/EVENT_CATALOGUE.md` needs the new types at integration.

## 8. Questions

1. How long are health samples kept? It needs a number in the decision list.
2. N11-9: provider, account, ceiling, tariff, and Jalali or Gregorian month?
3. N11-6: how many days are questions and answers kept?
4. N11-1: who uses the assistant, who turns it on, who approves tools?
5. Are the technical limits in `ai/policy.py` acceptable (30 questions an hour, 3 open, 6 calls, 60 s a call)?

## 9. Rollback

`manage.py migrate platform_core 0057_phase06_count_entry_mark`, then revert the commit. The rollback is refused while
PHASE_11 data exists.
