# PHASE_11 step 11.2 — Database (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.2
COMMIT SHA: PENDING_COMMIT_SHA (follow-ups REV-1131 / REV-1132 on top of 812c701)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: COMPLETE = the preparatory schema is written and tested. No step status, PASS or Gate is claimed.
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE), on top of migration 0057 (PHASE_06)
```

PHASE_11 depends on PHASE_06 (in progress) and PHASE_07 (not started). The employer asked for several phases to be worked
on in parallel, so this step was prepared early. It must be re-checked at the formal start.

## 1. Purpose and acceptance IDs
Tables and database guards for the pieces marked buildable now in Discovery §2: D2, D3, D4, D5, D8, D10, D11, D15, D17, D17a.
Acceptance served later: AI-01, AI-02, SEC-02. No service, API or UI exists, so none of them is tested end to end.

## 2. Actual changes
- Migrations with temporary numbers: `1101_phase11_schema`, `1102_phase11_db_guards`, `1103_phase11_seed_rollback_guard`, on top of
  `0057_phase06_count_entry_mark`. 20 new tables; `platform_dynamic_field_definition` and `platform_job_run` extended.
- Models: `rules/`, `ai/`, `params/layout_models.py`, `ops/models.py`; test builders `devtools/phase11_factories.py`.
- Tables, guards, locks, privileges, differences from the discovery document: `docs/db/PHASE_11_ERD.md`.
- Seeded: one row, the AI gateway, state `OFF`. No permission, grant, rule, field, provider, budget, tariff, period or limit.
- The employer's answer of 17:29 UTC (who approves and publishes a rule, DEC-111 = N11-3) is recorded in the decision inputs, the packet
  draft and Discovery §9, and enforced in 1102.

### Why existing files changed
| File | Reason |
|---|---|
| `ops/db/grants.sql` (additive block) | the blanket GRANT at its top gives the app role UPDATE and DELETE on every new table. The block takes them back on the append-only and no-delete tables, and allows the 13 helper functions the triggers call. Without the last part every write by the app role would fail |
| `ops/db/roles_check.sh` (additive block) | proves the new grants with the real app role |
| `backend/scripts/db_roundtrip.sh` (additive) | the script counts leftovers per function family; `phase11_*` was unknown to it. A partial rollback to 0057 was added |
| `ruff.toml` | rule DJ001 forbids nullable text columns. The four model files use NULL for "not given", as the files of earlier phases do, with the same exemption |
| `engine/events.py`, `tests/golden/event_catalogue.golden.json` | they pin the newest migration name |
| `devtools/engine_fixtures.py` | tests that empty all tables need the gateway row back |
| `params/models.py`, `jobs/models.py`, `models.py` | the two extended tables; registration of the new models |
| `test_phase01_params_jobs.py` | also: a change of a draft field now names its editor (REV-1128) |
| tests of phases 01, 03, 04, 05, 06, `test_schema.py` | newest migration name, table list, and the replaced CHECK `ck_dynamic_field_draft_only` |

No existing migration, no PHASE_06 application code, no shared register, `control/` or `handoff/` file was changed by this step.

## 3. Data integrity
Main guards. Details and exact limits: ERD §3 and §5.
- a released rule or layout revision never changes; a rollback is a new revision with the same content;
- **a rule is approved and published by a second person or the owner, never by an author** (DEC-111). Authors are the creator, every
  named editor, the submitter and everyone who wrote on a golden case; after a rollback also the authors of the restored rule. The
  check compares persons. It knows an editor only by the name the change carries: a missing name is refused, a wrong name is not
  recognised;
- for layouts nobody approves content he wrote. Who publishes a layout is not checked (not decided);
- an expression is a tree of known nodes, never program text; a dependency cycle is refused, also when two rules are published at the
  same moment;
- a field key never changes; a new mandatory field leaves old records valid; values of a retired field stay;
- the gateway cannot be ON without provider, decision numbers, retention days and budget; next to a stop nothing slips through;
- a cost reservation is refused above the ceiling of the whole period, and a question starts only inside a real reservation.
  Real spending can still pass the ceiling: it is recorded, never refused.

Rollback is refused while PHASE_11 data exists (`PHASE11_ROLLBACK_REFUSED`), otherwise it restores the exact earlier schema.
One health sample is enough for a refusal.

## 4. Security evidence
Least privilege was checked with the real app role (`logs/roles_check.txt`). AI tool calls and sources are append-only. Sent field names must
be on the approved list of the tool, a source is a `uuid` with a version number. The remaining short text columns of the trace
(model name, provider key, policy version, permission) refuse sentences, URLs and `host:port`, but a pattern cannot tell a single
word, a bare host name or a bare key from a model name; the engine must write constants there. No column is meant for the address or key of the
provider. AI texts are stored encrypted; whether they hold only placeholders is an engine check. Synthetic data only.
Secret scan: no finding.

## 5. Test evidence
Runs marked * are from 812c701, before the follow-ups REV-1131 / REV-1132 (reason: §7). All others are from the final code.
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS | `logs/ruff.txt` |
| `mypy .` (backend) | PASS, 509 files | `logs/mypy.txt` |
| `makemigrations --check` | no changes | `logs/makemigrations-check.txt` |
| regression tests on the reviewed schema, **before** the fix | 23 of 23 fail, as intended | `logs/regression-before-fix.txt` |
| tests of REV-1131 / REV-1132 on 812c701, **before** the fix | 7 fail; the 2 draft-field cases pass | `logs/regression-before-fix-r2.txt` |
| all PHASE_11 tests: guards, review regressions, races, migrations, planned contract | 157 + 19 = 176 passed (two databases) | `logs/pytest-phase11-a.txt`, `logs/pytest-phase11-b.txt` |
| * existing tests 1: params, jobs, ops, events, API flows, BOLA | 148 passed | `logs/pytest-existing-1-params-jobs-ops.txt` |
| * existing tests 2: schema, privacy, PII of phases 01-06 | 260 passed | `logs/pytest-existing-2-schema-privacy.txt` |
| * existing migrations a: PHASE_02 (0029), PHASE_03 | 6 passed | `logs/pytest-existing-3a-migrations.txt` |
| * existing migrations b: PHASE_04, matrix v6.0 | 17 passed | `logs/pytest-existing-3b-migrations.txt` |
| * existing migrations c: PHASE_05, PHASE_06 | 11 passed | `logs/pytest-existing-3c-migrations.txt` |
| * `ops/db/roles_check.sh` | 309 passed, 0 failed | `logs/roles_check.txt` |
| `backend/scripts/db_roundtrip.sh` | PASS; schema before and after identical, nothing left after rollback | `logs/db_roundtrip.txt` |
| `tools/secret_scan.py` | PASS | `logs/secret_scan.txt` |
| `REPORT.json` against the schema | PASS | `logs/report-json-schema.txt` |

Test databases were copies of one freshly migrated database (`--reuse-db`); the round trip starts from an empty one.
Not run: full CI (DEC-083), Playwright (no UI), golden tests with private sources.

## 6. Demo
None: nothing is served.

## 7. Issues and decisions
- Open: rest of N11-1 (drafting, layouts, assistant, operations), rest of N11-3 (one or two persons for a rollback, conditions), N11-2,
  N11-4, N11-6 … N11-10, DEC-024. The schema fits every answer except two that would need a small migration: a yes to N11-10 (four more tools), and
  an extra form for dynamic fields.
- For layouts the database checks the approver, not the publisher: the new answer covers rules only.
- Contract gaps, `phase-11.yaml` not changed: no calendar for a monthly budget; no enum list or reference scope for a
  dynamic field; no type of a literal. The contract still marks approve and publish as blocked by N11-3; the coordinator narrows that at
  integration.
- The database cannot check these; they belong to 11.3: whether a decision number is really approved, whether encrypted
  text holds placeholders only, types and units in expressions, the result of golden cases, audit and outbox.
- Health samples are append-only and have no deletion rule, because no retention period is decided. The table grows until
  then, and after the first sample the migrations cannot be rolled back. Sampling should start only after that decision.
- If the currency of the AI budget changes inside a period, the new ceiling counts only spending in the new currency.
- The existing migration tests took 54 minutes in one process. In three processes the longest one takes 29 minutes.
- At integration: renumber 1101-1103, move the ERD into `ERD.md`.

### Rework after the independent review (REV-1121 … REV-1128)
Tests without a file name are in `test_phase11_review_r1.py`.
| Id | Fix | Test |
|---|---|---|
| REV-1121 | each golden case keeps its own list of authors; every change adds its editor and a change without an editor is refused; the submission copies the lists to the rule | `test_every_editor_of_a_golden_case_is_an_author_of_the_rule`, `test_a_change_of_a_golden_case_names_its_editor` |
| REV-1122 | on a rollback the submitter is an author too; for layouts the original authors are carried over as for rules | `test_nobody_decides_a_restored_revision_he_wrote_restored_or_submitted` (rule, layout) |
| REV-1123 | a question starts only with an amount above 0, on the usage row of the provider, newest budget and today, inside the free part of its reservation, and not above the ceiling; a running question keeps its reservation | `test_a_question_starts_only_inside_a_real_reservation`, `test_no_question_starts_when_the_ceiling_is_reached`, `test_a_question_uses_the_row_…`; race: `test_two_questions_cannot_start_on_one_reservation` |
| REV-1124 | the whole period is added up; its start is computed in SQL from day and budget, also for Jalali months, and any other value is refused, so it can be neither chosen nor moved; reservations only for today (Tehran) | four tests `test_every_day_of_the_period_…`, `test_the_period_sum_…`, `test_a_jalali_period_…`, `test_a_reservation_is_made_for_today_only`; the SQL calendar equals the application calendar for every day of 2020-2090 |
| REV-1125 | rollback refused while a draft field has an editor between creator and last editor; the round-trip test now proves that creator and last editor stay excluded | `test_phase11_migrations.py`: new case `_draft_with_an_earlier_editor`, and the round-trip test |
| REV-1126 | `entity_id` is a `uuid`, `revision` a number, source type limited to six modules, `fields_sent` limited to the DEC-110 list of the tool, `model_ref` without `/` and `@`; report and ERD corrected | `test_the_trace_takes_only_…`, `test_the_field_list_in_the_database_is_the_allow_list_of_the_contract` |
| REV-1127 | the publication reads the field definitions `FOR SHARE`; a field that is mandatory in a layout in use cannot be retired | race in both orders: `test_a_mandatory_field_and_its_layout_do_not_pass_each_other`; `test_a_mandatory_field_of_a_layout_in_use_cannot_be_retired` |
| REV-1128 | fixed: tool not approved, editor of a draft field, `key_ref`, free text in a simulation. Documented in ERD §5: active tool permission, health samples and rollback, mandatory + READ_ONLY | four tests of the REV-1128 block |

The rule "publish a layout without the field before you retire it" is new behaviour. Without it the race fix would still end in a
form that nobody can fill. It should be shown to the employer together with N11-4.

### Follow-ups of the second review (VERDICT PASS; REV-1131, REV-1132)
| Id | Fix | Test (`test_phase11_review_r1.py`) |
|---|---|---|
| REV-1131 | a person named in `updated_by` when a rule draft, layout draft, golden case or a restored revision for review is **created** is an author. Draft fields were already right: the first later change adds him | four cases `test_an_editor_named_when_…`; two more for draft fields, which passed before too |
| REV-1132 | a question does not start on a cost row in another currency; `as_of` must be a real time; `model_ref` refuses `host:port`; comment and ERD §5 now say what the patterns still let through | `test_a_question_does_not_start_on_a_row_in_another_currency`, `test_a_simulation_time_is_a_real_time`, `test_a_model_name_is_not_a_host_with_a_port` |

Not rerun for these edits: the three groups of existing tests, the existing migration tests and `roles_check.sh`. The edits change only
trigger bodies of PHASE_11 and one CHECK pattern on an empty new table; no table, function signature, grant or migration order changed.
Their logs are from 812c701.

## 8. Rollback
`python manage.py migrate platform_core 0057_phase06_count_entry_mark`, then revert the commit.

## 9. Review request
Advisory review. Check first: `1102_phase11_db_guards.py` (author rule, gateway, cost ceiling), `grants.sql`, ERD §5 and §6.

## 10. Next step
Proposal only: 11.3 after a formal start by the employer.
