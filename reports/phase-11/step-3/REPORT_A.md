# PHASE_11 / 11.3 Domain Engine, part A: rules, dynamic fields, form layouts

Preparatory work. PHASE_11 is not formally started: no step status, PASS or Gate is claimed. Nothing is committed.
Part B (monitoring, retry, dead letters, AI gateway) follows; the final `REPORT.md` comes after it.

## 1. Built

- **Rule engine** (`backend/platform_core/rules/`): expression checker and interpreter, revision life, effective
  lookup, golden cases, registry services, read-only catalogue of 5 module rules, simulation.
- **Fields and layouts** (`backend/platform_core/params/`): `form_fields.py`, `fields.py`, `layouts.py`,
  `field_values.py`.
- **23 event types** in `engine/events.py` and the event golden file. No existing type changed.
- **41 refusal reasons** with a golden file. No new top-level error code.
- Notes: `docs/engine/PHASE_11_ENGINE.md`.

There is no HTTP view, OpenAPI change, UI, role grant or real rule content.

## 2. Gates: everything is closed as delivered

| Blocked | By |
|---|---|
| every operation | the planned permissions do not exist (N11-1) |
| create a rule; two scopes fit one record | N11-2 |
| approve, reject, publish a rule | DEC-111: answered, registry line to be added after the review |
| roll back a rule | DEC-111 and N11-3 |
| publish a rule or use its result | the decision the rule names |
| publish / retire a field, decide / publish / roll back a layout, write values | N11-4 |
| write values of a serial | N11-4 and N11-1 |

**Proposal for undecided N11 items.** `RULE_NOT_APPROVED` without `decision_id`, and
`errors[] = {"field": "pending_proposal", "code": "N11-4"}`. `rules/gates.py` maps the item to its DEC number once the
log has one. To be confirmed by the reviewer.

## 3. Changes to existing files

- **Migration 1102, in place.** A restored revision whose start lies before its publication starts at the publication.
  Before, a rollback that waits for a second person (N11-3 (b)) could never be published. Round trip repeated.
- `params/service.py`: `update_dynamic_field` refuses a field that is not a DRAFT (409). Since 11.2 it would have been
  a server error.
- `docs/db/PHASE_11_ERD.md`: one line about the 1102 change.

## 4. Evidence (`logs/`)

| Check | Result | Log |
|---|---|---|
| rules, expression (hypothesis), fields | 115 passed | `pytest-partA-rules.txt` |
| races (12 new, 10 of 11.2) | 22 passed | `pytest-partA-races.txt` |
| existing PHASE_11 schema and contract | 157 passed | `pytest-existing-phase11.txt` |
| existing PHASE_11 migrations | 9 passed | `pytest-existing-phase11-migrations.txt` |
| existing events, engine rules / errors, params / jobs, schema | 101 passed | `pytest-existing-related.txt` |
| migration round trip | schema diff empty | `db_roundtrip.txt` |
| ruff, format, mypy, makemigrations, secret scan | clean | one log each |
| 5 deliberate faults in a copy | each made a test fail | `mutation-check.txt` |

- The two existing groups `pytest-existing-phase11` and `-related` ran before the last edit of `params/layouts.py`
  (mandatory read-only fields). They do not use that file. Everything that uses it ran after the edit.
- The full CI was not run (DEC-083).
- The permissions, grants and open gates in the tests are test-only (`tests/phase11_world.py`).

## 5. Choices to review

1. Publishing is refused when the start time has passed; the content is frozen, so a new draft is needed.
2. An older approved revision cannot be published after a later one was released, also after a rollback.
3. The catalogue shows that a module rule exists and which revision applies, never its content.
4. Limits: 500 nodes, 32 inputs, 500 golden cases, ROUND half up, results with 6 digits. Technical defaults.
5. An S2 field needs a grant whose cap names S2. A grant without a cap opens S0 and S1 only.
6. For a layout the second person is the approver; an author may publish it after the approval. DEC-111 covers rules.
7. A mandatory read-only field is accepted only if the system fills it.

## 6. Gaps

- **Contract.** No operation for: changing a golden case, creating a layout, giving an ENUM list or reference form,
  preview. The services exist; 11.4 must add or drop them.
- **Contract.** It still lists N11-3 for approve, reject and publish; DEC-111 has answered that part.
- **Simulation runner.** Nothing calls `run_simulation` yet, and a run that dies stays RUNNING (part B).
- **Simulation inputs.** Only the order and commitment values named in the notes. Capacity and stock are not offered.
- **Module fields.** A layout that makes an optional module field mandatory is not enforced by that module.
- **Hidden conditions.** A refusal `FIELD_REQUIRED` can depend on a field the person cannot see.
- `docs/integration/EVENT_CATALOGUE.md` needs the 23 types at integration.

## 7. Questions

1. N11-1: who drafts, approves and publishes rules, fields and layouts?
2. N11-2: is the catalogue with the order style, product, line, unit, factory accepted?
3. N11-3 rest: is one person enough for a rollback? Built: yes. The other variant is one line and is tested.
4. N11-4: are the five forms and the rules of section 6 of the notes accepted?
