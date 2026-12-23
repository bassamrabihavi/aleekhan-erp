# PHASE_11 step 11.3 — Domain Engine (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.3 (part A: rules, fields, layouts; part B: monitoring, jobs, assistant)
COMMIT SHA: PENDING_COMMIT_SHA (follow-ups of review R2; rework R1 is 33bb2e7 and 4be3b1a; part A is 49c4ece, part B is 2b3d4f8)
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

**Review R1 (715ae6d) returned REWORK with nine findings. All nine are changed: section 1a.**

Part A is described in `REPORT_A.md`. How it works: `docs/engine/PHASE_11_ENGINE.md`.

## 1a. Rework after review R1

The outbound filter has a new default instead of more patterns: **the person confirms the exact text of every question**,
and digits are judged together, whatever stands between them.

| Finding | Change |
|---|---|
| REV-1141 (P1) split numbers | Digits are read over any separator, one short word, invisible characters and spelled digits. Phone, card, account or national number and amount: refused. Other numbers from three digits: shown as a flagged item. A date must be a real date. Titles, notes and answers use the same rule. The confirmation is also a database constraint |
| REV-1142 part of a name with an ending | Becomes the marker if the word is not in the word list as typed. An ordinary word of a name is flagged |
| REV-1143 reason of a force stop | Unreadable characters become a question mark, a reason that is no text is empty, 500 characters are kept. The audit row is written in every case, also for a wrong job id |
| REV-1144 name of digits | A bare number of three digits becomes the marker for a person without the customer right, whether or not the customer exists. A quantity with its unit stays |
| REV-1145 name inside a value | A value that somebody typed (order type, product code) is withheld if it holds a part of a name |
| REV-1146 lost right | The rights of all results used are asked again before each message, before an answer is read, before it is stored, and at every display (`answer_withheld`) |
| REV-1147 unusual texts | Length first, patterns with a fixed reach, no repeated scans. The slowest measured text of 4,000 characters takes about 0.1 s; the test allows 1 s. Broken characters and an empty text are refused |
| REV-1148 words for money | Added, with some neighbours (debt, payment, currency signs) |
| REV-1149 impossible cost report | Booked up to the reservation, counted (`excess_count`), and the system stops the gateway until the owner turns it on |

**Proof.** `test_phase11_ai_review_r1.py` holds 173 cases. With the code before the fix 141 fail, at least one for every
finding (`rework-regression-before-fix.txt`); the others are harmless variants. With the new code all pass.

**Registry.** The DEC-111 line is added, so approve, reject and publish of a rule pass that gate. The planned permissions
still do not exist, and a rule still needs its own decision.

**Changed in place:** migration 1101 (two constraints of the assistant tables). A database of the earlier version must be
recreated.

**A flag cannot leak.** "Ordinary word of a customer name" would tell a person without the customer right that the customer
exists, whatever the wording. For him every ordinary word that is more than grammar is flagged, with or without such a
customer. This makes many flags; to be tried in the UAT.

**Contract wording needed in 11.4** (`phase-11.yaml` is unchanged):

- `askAiQuestion`: "Every accepted question waits in NEEDS_CONFIRMATION. Nothing is sent before `confirmAiQuestion`." Today:
  only if the filter changed the text or is unsure. The same sentence is in `ai_local_resolution.not_found`.
- `confirmAiQuestion`: "Required for every question. It confirms exactly `outbound_question`."
- `AiRequest`: new `flagged_items` (`kind` WORD or NUMBER, `text`) and `answer_withheld` (boolean; then `answer_text` is null
  and `sources` is empty although the state is ANSWERED).
- Gateway status: new `stopped_by` (PERSON, COST_REPORT or null). Usage rows: new `excess_count`.
- New `error_code` value `COST_REPORT_ABOVE_BOUND`.

## 1b. Decision numbers (2026-12-23, after the merge of PHASE_06)

- The gates now know the numbers of the log: N11-1 = DEC-134, N11-2 = DEC-133, N11-3 rest = DEC-135, N11-4 = DEC-136,
  N11-6 = DEC-137, N11-7 = DEC-138, N11-8 = DEC-139, N11-9 = DEC-140, N11-10 = DEC-141, N11-11 = DEC-142. A test compares them
  with `control/decisions`.
- **A refusal names the DEC number** in `decision_id`, with the reason `GOVERNANCE_NOT_OPEN`. `PROPOSAL_NOT_DECIDED` is left for
  an item without a number.
- **DEC-133 is in the registry.** It opens the creation of a rule and nothing else.
- **Which scope wins is N11-12**, a new open proposal with its own gate and without a number. DEC-133 does not open it; a test
  proves it.
- The merge changed no file below `backend/` and no contract. Only the decision files, which the new test reads, matter here.

## 1c. Follow-ups of review R2 (PASS)

| Finding | Change |
|---|---|
| REV-1151 filter too strict | Clock times, quantities with a unit, weeks or lines, and serials in a list are recognised before digits are joined. In an answer, figures that the tools of this question returned are compared by value and pass. Every spelling of REV-1141, and 15 more, is still refused, also inside each of these forms. Allowed in such a form: a quantity up to six digits with its unit, and one group after "serial" (it becomes the marker) |
| REV-1152 rights recheck | Two tests. Each fails when its half of the check is removed (`mutation-check-r2.txt`) |
| REV-1153 impossible report | A negative number of tokens, or 10^12 and more, stops the gateway like a report above the bound. The reservation is booked, not the false figures |

**DEC-110 is in the registry.** It opens the approval of a tool for a role. Sending is still closed (DEC-137, DEC-140, no
provider, no ceiling, no permissions).

**DEC-137 answered (employer, 2026-12-23 06:07 UTC):** text is kept 90 days, then deleted, and only the user reads it. The gate is still closed:
the decision log on this branch shows OPEN.

**Changed: the days are entered.** Before, the period was only a constant in the code. `gateway.enable` now takes the days from
the owner and accepts only the approved 90. Deletion uses the entered value. The contract has no field for it (11.4:
`text_retention_days` in `AiEnableRequest`).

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
| every new operation | the planned permissions (DEC-134, N11-1) |
| retry; replay and discard of dead letters | DEC-139 (N11-8) |
| store health samples | DEC-142 (N11-11), a retention period |
| start a conversation, ask, confirm | DEC-137 (N11-6; answered, not yet APPROVED in the log) and DEC-140 (N11-9) |
| turn the assistant on | DEC-140 (N11-9) and DEC-137 (N11-6); then a provider, the retention days, a ceiling and a data key |
| ceiling and tariff | DEC-140 (N11-9) |
| approve a tool for a role | nothing more: DEC-110 is open |
| stock tool | also the PHASE_06 Gate |
| capacity, downtime, GAP and production tools | DEC-141 (N11-10); they cannot even be proposed |
| note from an answer | DEC-138 (N11-7) |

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
| person without the customer right | the same answer for an existing and an invented name, also a name of digits. Exception: a name made only of ordinary words (section 7) |
| two people with different rights | one gets the answer, the other `TOOL_DENIED` |
| ceiling with six runners at once | two run, four refused, ceiling not passed |
| stop during a question; answer after the stop | no further call; answer thrown away |
| failure, timeout, dead runner | question ends for good; cost booked |
| no network client in the package; sockets blocked | proven; a question still works with the test provider |

13 deliberate faults were put into a copy. 12 made a test fail at once. The 13th (upper bound of the cost far too small)
was not caught; a test was added and catches it.

## 6. Evidence (`logs/`)

Run again after the follow-ups of R2 (`-r2` logs); the others are from rework R1, because no migration changed since:

| Check | Result | Log |
|---|---|---|
| regression tests of R1 and R2, assistant races | 603 passed | `pytest-r2-ai-review.txt` |
| assistant: engine, filter, static | 245 passed | `pytest-r2-ai.txt` |
| rules, fields, expression, races, planned contract | 192 passed | `pytest-r2-phase11-a.txt` |
| schema, monitoring; existing jobs, registry and PHASE_06 rule tests | 358 passed | `pytest-r2-phase11-b.txt` |
| existing migrations and those of PHASE_11, three databases | 14 + 9 + 11 passed | `pytest-rework-migrations-a.txt`, `-b`, `-c` |
| migration round trip | ROUNDTRIP OK, exit 0 | `db_roundtrip-rework.txt` |
| rights of the database roles | 309 passed, 0 failed | `roles_check-rework.txt` |
| ruff, format, mypy (562 files), makemigrations, secret scan | clean | one `-r2` log each |
| three deliberate faults in the rights recheck and the cost report | all caught | `mutation-check-r2.txt` |
| new tests with the old code | 141 of 173 fail, as expected | `rework-regression-before-fix.txt` |

From part B, not repeated because the code they cover did not change: existing outbox, events and operations (117),
integration and personal data (44), role matrix of PHASE_06 (8) (`-partB` logs). The 13 deliberate faults were tried on
the code of part B, not on the new filter.

Not run: full CI (DEC-083), Playwright (no UI), tests with private sources. The first run of the existing group found that
the console output of the dead letters had a new field; the code was corrected and the group repeated.

## 7. Known limits and gaps

- **A misspelt customer name is not recognised.** The person sees the text and confirms it (P11-R-17).
- **A name made only of ordinary words** is replaced also for a person without the customer right. That shows that such a
  name exists.
- **Words.** The list of ordinary words is short. For a person without the customer right every other word becomes the
  marker, also an ordinary word with an unusual ending; that also makes his titles and notes hard to read. To be tried in the UAT.
- **Lists of numbers.** "10, 20, 30, 40" without a unit or a word like "week" has eight digits and is refused like a phone
  number. So is a list of quantities whose digits make a mobile number without its zero («900 و 1200 و 300 متر»).
- **Figures the model works out itself** pass only in an ordinary form, for example with a unit.
- **Numbers far apart.** A mobile number that starts with 0 or 98 is found across a whole sentence. Any other long number
  that is spread over several words is only flagged, if its pieces have three digits. Tens and hundreds in words are only
  unknown words.
- **Tool results** are not shown before they are sent. They hold only the fields of the allow-list.
- **Lost right.** Between two checks one message can still be on its way.
- **Filter by words.** It can refuse a harmless question, for example one with "and set". The person can ask again.
- **Plan without a committed version** has no record to cite, so the answer is `NO_SOURCE`.
- **Database role.** The assistant was tested as the test login, not as the restricted application role.
- **Housekeeping run that died** stays RUNNING; there is no sweep, so it cannot be repeated.
- **Timers.** No systemd timer exists for `run_rule_simulations`, `run_ai_requests` and `run_housekeeping --queued`.
- **Provider health** is `UNKNOWN`: a test call would cost money.
- `docs/integration/EVENT_CATALOGUE.md` needs the new types at integration.
- **Contract.** `phase-11.yaml` still names the N11 items as pending. In 11.4 they get their numbers, and `createRule` loses
  its marker (DEC-133 is approved).

## 8. Questions

1. When two scopes of one rule fit, does the more specific one win (N11-12)?
2. How long are health samples kept? (DEC-142)
3. DEC-140 (N11-9): provider, account, ceiling, tariff, and Jalali or Gregorian month?
4. DEC-134 (N11-1): who uses the assistant, who turns it on, who approves tools?
5. Are the technical limits in `ai/policy.py` acceptable (30 questions an hour, 3 open, 6 calls, 60 s a call)?

## 9. Rollback

`manage.py migrate platform_core 0057_phase06_count_entry_mark`, then revert the commit. The rollback is refused while
PHASE_11 data exists.
