# PHASE_11 step 11.4 — Backend/API (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.4 Backend/API for what 11.3 built
COMMIT SHA: PENDING_COMMIT_SHA (base 0d3e11c)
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
