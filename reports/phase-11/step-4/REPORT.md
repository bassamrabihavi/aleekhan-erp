# PHASE_11 step 11.4 — Backend/API (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.4 Backend/API for what 11.3 built
COMMIT SHA: 2a64445 (base 0d3e11c)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: COMPLETE = the views are written and tested. No step status, PASS or Gate is claimed.
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
```

## 1. Summary

- All 77 operations on 64 paths of `docs/api/planned/phase-11.yaml` are routed. None is left without an engine.
- **As delivered almost everything answers 403.** The new permissions do not exist before DEC-134. No key and no grant was
  added. Only health, queues and field options work, for holders of permissions that already exist.
- The contract file now says what the engine does. It stays separate; `openapi-draft.yaml` and `CONTRACT_VERSION` are unchanged.
- AI-01, AI-02 and SEC-02 are tested over HTTP, with the scripted provider. There is no page yet.

How it works: `docs/api/PHASE_11_RUNTIME.md`.

## 2. Gates after the merge of PHASE_06

- DEC-137 (90 days, read by the user only): registry line added, gate open. It opens nothing alone; DEC-140 still blocks
  every question.
- N11-12 is DEC-144 (OPEN); a refusal now names it.
- "Only people the owner names" (06:31 UTC, not in the log yet) settles only who uses the assistant. DEC-134 stays closed.
- DEC-023 is still OPEN in the decision log. The earlier contract file named it as decided; it no longer does.

## 3. Routes

Routed: 14 paths for rules, 9 for monitoring and jobs, 17 for fields, layouts and values, 12 for the user of the assistant,
12 for its administration. **Not routed: none.** `requestJobForceCancel` has no success answer.

Why no permission key is needed: a view names its permission as a string, and the policy denies an action that is not in the
catalogue. PHASE_06 did the same before its matrix was seeded: the ids were proposals until the matrix migration.

New in the contract: `changeRuleGoldenCases`, `createFormLayout`, `previewFormLayout`, `getDynamicFieldOptions`,
`setDynamicFieldOptions`. The existing PHASE_01 endpoints did not need a change.

## 4. Deviations from the earlier contract

1. **Five writes answer ids, status and version only** (`createAiConversation`, `archiveAiConversation`, `createAiActionProposal`,
   `dismissAiActionProposal`, `updateDynamicFieldValues`). The stored idempotency answer would keep a text longer than its table does.
   For the writes that carry such a text the stored request hash is keyed too.
2. **`requestJobForceCancel` is not idempotent.** A repeated key is a new attempt with a new audit row, because the row must
   survive the refusal. A missing or broken header answers 428 or 400 and leaves no row.
3. `getEffectiveRule` can answer 409 (module rule, or DEC-144).
4. `rollbackRule` looks up the rule before the gate, so an unknown rule is 404, not 409.
5. **Engine change:** stopping an assistant that is not on wrote nothing, and over HTTP that became a 500. The attempt is now
   audited, without an event. The contract test found it.

## 5. Tests

| Group | Result | Log |
|---|---|---|
| PHASE_11 HTTP: contract and flows | 64 passed | `pytest-api-phase11.txt` |
| route parity, main contract, planned contracts, permissions of every route, settings | 5229 passed | `pytest-contract-and-permissions.txt` |
| PHASE_06 contract, registry state, platform API | 173 passed | `pytest-phase06-contract.txt` |
| assistant engine and its review tests | 841 passed | `pytest-phase11-assistant.txt` |
| rules, fields, monitoring, races, jobs | 203 passed | `pytest-phase11-engine.txt` |
| BOLA of PHASE_01, login, idempotency | 44 passed | `pytest-existing-bola-and-auth.txt` |
| four deliberate faults | all caught | `mutation-check.txt` |
| ruff, mypy, Django check, missing migrations, secret scan, OpenAPI validation | clean | the logs of the same name |

- Per permission two different people: one holds only it, the other holds all the others.
- After the owner-only revocation the orchestrator ran: PHASE_11 HTTP 76 of 78 passed (`final-pytest-api-phase11.txt`), the two failures were
  in the tests themselves (expected list, setup) and passed after the fix (`final-pytest-api-phase11-rerun.txt`); assistant 941 passed
  (`final-pytest-assistant.txt`); contracts 52 passed (`final-pytest-contract.txt`).
- Skipped: full CI (DEC-083), Playwright (no UI), tests with private sources, migrations up/down (no migration changed).
- `makemigrations --check` could not compare with a database (the development one does not exist here); it reports no change.
- After the group with 5229 tests, only two test files of the first group were edited, and that group was repeated.

## 6. Gaps and risks

- **Golden cases cannot be read back.** Only their number is shown, so an editor of page 47 cannot show them.
- **The effective layout has keys only**: no label, type or options. Page 42 and the forms of 11.5 need them.
- **A user of the assistant sees no list of the limits**; the page learns them from a 429.
- `scope_entity_id` tells a reader of rules whether a unit, line or product id exists.
- The list of revisions computes the golden cases of each row; the list of dead letters reads one more row per item (100 at most).
- The limits (120, 10 and 30 a minute) are technical defaults. Their counters are per cache; several servers need a shared one.
- No timer runs `run_rule_simulations`, `run_ai_requests` or `run_housekeeping --queued`, so a simulation stays QUEUED.
- The audit row of a form value keeps the old and the new value (as in 11.3).
- A person whose session was never confirmed by MFA is refused before a force stop is recorded.
- The registers, CHANGELOG and event catalogue are unchanged, as ordered.

## 7. Questions

1. DEC-134: who gets the new permissions, and how does the owner name the users of the assistant?
2. Should DEC-023 be logged as answered in part?
3. May 11.5 extend the contract with the golden cases and the field labels of a layout?

## 8. Rollback

Revert the commit. There is no migration and no data.

## 9. Follow-up after the review (preparatory)

Commit: `4a2b58d` (base f961d87). Sections 1 to 8 describe 2a64445. No migration, no permission key, no grant; the
assistant stays OFF and nothing calls a real provider.

| Item | Change |
|---|---|
| REV-1161 | A force-stop attempt with a body above the size limit counts as an attempt without a reason: one `DENIED` row, also without the right. The runtime notes name the refusals before the engine (401, CSRF 403, 429, missing headers) |
| REV-1162 | Before the money check the text loses the record ids known in this question and its placeholders, in the question, the answer and a note. Other ids, words, amounts and phone numbers next to an id are judged as before. Policy version 11.3-4. The stock test that failed at random now uses four fixed ids, three with «fee» |
| REV-1163 | Shared: a body that cannot be hashed is 400; a path that cannot be stored is 404; length check of `page_size`; NUL in a cursor; names of unknown fields that cannot be encoded. PHASE_11 only: a body nested too deep |
| REV-1164 | The stored hash is checked for form values, notes and titles; a note of another person cannot be dismissed (404) |
| Switch of the assistant | On and off need the permission **and** the owner role (employer, 2026-12-23 08:14 UTC). A refusal is audited, over HTTP and in the service. The automatic stop stays; only the owner turns it on again (10:41 UTC) |
| `ai.tool_policy.revoke` | Needs the role `owner_admin` too (employer, 2026-12-23 11:04 UTC; added by the orchestrator after the follow-up round) |
| Documents | discovery section 9, decision inputs, packet draft, engine, runtime, `phase-11.yaml`. DEC-134 stays OPEN |

**Telling the owner about an automatic stop: not possible yet.** There is the audit row, the event `platform.ai_gateway.suspended`, the
status page (`COST_REPORT`) and the health of `ai_assistant` (`UNKNOWN`, `AI_GATEWAY_SUSPENDED`). Missing: a notification channel, a
consumer of the event, and a look at the gateway in the monitoring commands. Nothing was invented.

| Group | Result | Log |
|---|---|---|
| PHASE_11 HTTP: contract, flows, hardening | 77 passed | `followup-pytest-api-phase11.txt` |
| assistant engine, filter, reviews, system ids | 934 passed | `followup-pytest-assistant.txt` |
| contracts, route parity, permissions of routes, settings | 5229 passed | `followup-pytest-contract-and-permissions.txt` |
| idempotency, platform API, errors, BOLA, login | 169 passed | `followup-pytest-shared-api.txt` |
| rules, fields, monitoring, races, jobs | 203 passed | `followup-pytest-engine.txt` |
| PHASE_01 flows, PHASE_06 contract and flows | 137 passed | `followup-pytest-existing-api.txt` |
| 12 deliberate faults, among them the three of REV-1164 | all caught | `followup-deliberate-faults.txt` |
| 20,000 random ids | 366 hits on the raw text, 0 with the change | `followup-random-ids.txt` |
| ruff, mypy, Django check, missing migrations, secret scan, OpenAPI validation, report schema | clean | `followup-*.txt` of the same name |

- The first run of the shared group had one failure: an existing test pins `ValueError` for the hash function. The function was put
  back and the 400 moved to the place that runs the request. The shared group and the PHASE_11 HTTP group were run again after that; the
  assistant and the contract group were not (they ran just before it).
- Skipped: full CI (DEC-083), Playwright (no UI), tests with private sources, migrations up/down (none changed). `makemigrations --check`
  has no database to compare with.

Open:
- (closed on 2026-12-23 by the shared parser of 06.8, REV-0956) A body with 20,000 nested lists is still 500 on the older endpoints (seen on `POST /admin/dynamic-fields`). The place would be the
  JSON parser of all endpoints, so it was not changed here.
- Someone who loses the owner role between the check of the API and the write is refused, but without an audit row.
- The answers of 08:14, 10:41 and 11:04 UTC were sent to the PHASE_06 thread and are not in the decision log yet.
- Question: how is the owner told about an automatic stop?

## 10. Second follow-up (preparatory)

Commit: dc909ca (base ea65dde). No migration, no permission key, no grant; the assistant stays OFF and nothing
calls a real provider. Contract `0.7.0-unmerged`, policy version 11.3-5.

| Item | Change |
|---|---|
| REV-1165 | Answers and notes are judged twice: with the known ids as a break, and with a space in their place. `_` is no edge of an id. In a note a name glued to an id is taken off it and replaced like every name; an amount or phone number glued to it refuses the note |
| REV-1166 | A list after a code word is read as numbers only if every item is one, so the question of the review is refused and stored, not 500 |
| Refused tool revocation | Audited like the switch (`platform.ai_tool_permission.revoke`, `DENIED`), also for an unknown id. Shared code in `ai/owner_only.py` |
| DEC-136 (employer, 2026-12-23 11:30 UTC, option (a)) | Open: publish a field; approve, reject and publish a layout; change form values (retirement and rollback: DEC-135, see below). Values of a serial still wait for DEC-134 |
| Its four rules | Five forms only; the approver of a layout and the publisher of a field never worked on it, without an exception for the owner; a duty counts only for records made after its start. New: a duty that was dropped and came back starts again. No S3 field: our design limit, not his words |
| Effective layout | Each field also has `label_fa`, `datatype`, `allowed_values`, `reference_scope`; `required` and `order` were there. New schema `EffectiveLayoutField` |

| Group | Result | Log |
|---|---|---|
| PHASE_11 HTTP: contract, flows, hardening | 81 passed | `followup2-pytest-api-phase11.txt` |
| assistant engine, filter, reviews, system ids | 991 passed | `followup2-pytest-assistant.txt` |
| contracts, route parity, rule state | 5338 passed, **1 failed** | `followup2-pytest-contracts.txt` |
| fields, rules, monitoring, races, schema, jobs | 311 passed, **1 failed** | `followup2-pytest-engine.txt` |
| 9 deliberate faults | 7 caught; the 2 author checks are not, because the database refuses the author too, with the same reason | `followup2-deliberate-faults.txt` |
| ruff, mypy, Django check, missing migrations, secret scan, OpenAPI validation, report schema | clean | `followup2-*.txt` of the same name |

**The two failures wait for the decision log**, where DEC-136 is still open. In a temporary copy with a made-up APPROVED row for
DEC-136 both files pass (60 tests, `none_log_row` in the log of the faults):

- `test_api_contract_planned_phase11.py::test_blocked_operations_are_refused_and_decided_ones_are_logged`
- `test_phase11_rules.py::test_the_numbers_of_the_proposals_are_those_of_the_decision_log`

After these runs only a comment in `engine/rules.py` was wrapped. Skipped: full CI (DEC-083), Playwright, tests with private
sources, migrations up/down (none changed). `makemigrations --check` has no database to compare with.

Open:
- The filter is stricter now: figures on both sides of an id with only spaces between them are refused in an answer, **also when a
  tool returned them** («<id> 480 <id> 1200»). With a word, a unit or a sign between them the answer passes. Corrected after
  REV-1176; the filter keeps this rule, because judging such figures apart would weaken the check of split numbers (REV-1165).
- Rollback of a layout and retirement of a field are closed again and wait for DEC-135 (REV-1175, fixed with 11.5 part B). The
  answer to DEC-136 does not speak about either. A layout can then go to a second person by one line (`ROLLBACK_NEEDS_REVIEW`);
  a second person for a retirement needs a new step.
- Module fields have no options in the effective layout; their lists stay with the module. The preview still has no labels.
- The open points of section 9 stay, except the audit of a refused revocation.
