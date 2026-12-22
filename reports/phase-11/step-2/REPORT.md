# PHASE_11 step 11.2 — Database (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.2
COMMIT SHA: PENDING_COMMIT_SHA (WIP state in 92a8e77, merged with PHASE_06 in 01bee7b)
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
- The employer's answer of 17:29 UTC (who approves and publishes a rule) is recorded in the decision inputs, the packet
  draft and Discovery §9, and enforced in 1102.

### Why existing files changed
| File | Reason |
|---|---|
| `ops/db/grants.sql` (additive block) | the blanket GRANT at its top gives the app role UPDATE and DELETE on every new table. The block takes them back on the append-only and no-delete tables, and allows the 9 helper functions the triggers call. Without the last part every write by the app role would fail |
| `ops/db/roles_check.sh` (additive block) | proves the new grants with the real app role |
| `backend/scripts/db_roundtrip.sh` (additive) | the script counts leftovers per function family; `phase11_*` was unknown to it. A partial rollback to 0057 was added |
| `ruff.toml` | rule DJ001 forbids nullable text columns. The four model files use NULL for "not given", as the files of earlier phases do, with the same exemption |
| `engine/events.py`, `tests/golden/event_catalogue.golden.json` | they pin the newest migration name |
| `devtools/engine_fixtures.py` | tests that empty all tables need the gateway row back |
| `params/models.py`, `jobs/models.py`, `models.py` | the two extended tables; registration of the new models |
| tests of phases 01, 03, 04, 05, 06, `test_schema.py` | newest migration name, table list, and the replaced CHECK `ck_dynamic_field_draft_only` |

No existing migration, no PHASE_06 application code, no shared register, `control/` or `handoff/` file was changed by this step.

## 3. Data integrity
Main guards, each with a test that tries to break it:
- a released rule or layout revision never changes; a rollback is a new revision with the same content;
- **a rule is approved and published by a second person or the owner, never by an author.** Authors are the creator, every editor,
  the submitter and the authors of its golden cases. The check compares persons, so the owner is refused for his own rule and
  accepted for another person's rule. An author cannot put his own rule back alone either;
- an expression is a tree of known nodes, never program text; a dependency cycle is refused, also when two rules are published at the
  same moment;
- a field key never changes; a new mandatory field leaves old records valid; values of a retired field stay;
- the gateway cannot be ON without provider, decision numbers, retention days and budget; next to a stop nothing slips through;
- AI tool calls and sources are append-only and hold codes, counts and ids only; no AI table can reach business data.

Rollback is refused while PHASE_11 data exists (`PHASE11_ROLLBACK_REFUSED`), otherwise it restores the exact earlier schema.

## 4. Security evidence
Least privilege was checked with the real app role (`logs/roles_check.txt`). No address or key of a provider has a column. AI texts are stored
encrypted; placeholders are random codes and disappear with the text. Synthetic data only. Secret scan: no finding.

## 5. Test evidence
All runs are from after the merge of 0057 and after the last change of the migrations.
| Command | Result | Log |
|---|---|---|
| `ruff check .`, `ruff format --check .` | PASS | `logs/ruff.txt` |
| `mypy .` (backend) | PASS, 508 files | `logs/mypy.txt` |
| `makemigrations --check` | no changes | `logs/makemigrations-check.txt` |
| new tests: schema and guards, races (two connections), migrations up / down with and without data, planned contract | 144 passed | `logs/pytest-phase11.txt` |
| existing tests 1: params, jobs, ops, events, API flows, BOLA | 148 passed | `logs/pytest-existing-1-params-jobs-ops.txt` |
| existing tests 2: schema, privacy, PII of phases 01-06 | 260 passed | `logs/pytest-existing-2-schema-privacy.txt` |
| existing tests 3: migrations of phases 02-06, matrix v6.0 | 34 passed (54 minutes) | `logs/pytest-existing-3-migrations.txt` |
| `ops/db/roles_check.sh` | 309 passed, 0 failed | `logs/roles_check.txt` |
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
  then.
- If the currency of the AI budget changes inside a period, the new ceiling counts only spending in the new currency.
- The existing migration tests now take 54 minutes in one process. Each of them also steps through 1101-1103, which took about 19 s up and
  33 s down when measured alone. The time before this step was not measured.
- At integration: renumber 1101-1103, move the ERD into `ERD.md`, log the decisions.

## 8. Rollback
`python manage.py migrate platform_core 0057_phase06_count_entry_mark`, then revert the commit.

## 9. Review request
Advisory review. Check first: `1102_phase11_db_guards.py` (author rule, gateway, cost ceiling), `grants.sql`, ERD §5 and §6.

## 10. Next step
Proposal only: 11.3 after a formal start by the employer.
