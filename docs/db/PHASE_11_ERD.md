# PHASE_11 ERD: rules, form layout, monitoring, AI gateway (step 11.2, preparatory)

Status: PHASE_11 is **not formally started**. The migration numbers 1101-1103 are temporary; they depend on
`0057_phase06_count_entry_mark` and are renumbered at integration. This file is separate from `ERD.md` until then.
Model source: `docs/discovery/PHASE_11_DISCOVERY.md` §5-§6. Contract to serve: `docs/api/planned/phase-11.yaml`.

20 new tables, 2 extended tables, installed **empty** except one row: the AI gateway, state `OFF`. No permission, role
grant, rule, golden case, layout, field, provider, budget, tariff, retention period or limit is seeded.
Every FK is PROTECT and leads an index. Money exists only as the tariff and cost of the AI provider.

## 1. Tables
```
platform_rule_definition (rule_key UNIQUE, immutable; decision_id NOT NULL)
    1-N platform_rule_revision (UNIQUE (rule, revision_no); one PUBLISHED per rule and scope;
        scope FACTORY | UNIT | LINE | PRODUCT | STYLE with one typed FK; inputs, expression = JSON tree)
        1-N platform_rule_golden_case (UNIQUE (revision, case_no); frozen after submission)
        1-N platform_rule_simulation (QUEUED > RUNNING > SUCCEEDED | FAILED; pins the row_version it ran on)
        N-1 restored_from -> a released revision of the same rule
platform_form_layout (UNIQUE entity_scope)
    1-N platform_form_layout_revision (same life as a rule revision; one PUBLISHED per layout; fields = JSON array)
platform_dynamic_field_definition (PHASE_01, extended: DRAFT > PUBLISHED > RETIRED, enum values, reference scope)
    1-N platform_dynamic_field_value (UNIQUE (value_set, field); canonical text) N-1
platform_dynamic_field_value_set (UNIQUE (entity_scope, entity_id); its row_version = the version of the form)

platform_health_sample (append-only: subsystem, state, codes)      platform_runner_heartbeat (one row per process)
platform_job_run (PHASE_01, extended: retry_of, UNIQUE)

platform_ai_gateway (one row: OFF > ON > SUSPENDED > ON)          platform_ai_budget (append-only versions)
platform_ai_conversation (owner) 1-N platform_ai_request N-1 platform_ai_usage (day, provider, currency) N-1 budget
    platform_ai_request 1-N platform_ai_tool_call 1-N platform_ai_source_reference (both append-only)
    platform_ai_request 1-N platform_ai_pseudonym -> customer | brand (deleted with the text)
    platform_ai_request 1-N platform_ai_action_proposal (a text and a page number, no target record)
platform_ai_tool_permission (PROPOSED > ACTIVE | REJECTED, ACTIVE > REVOKED) -> role
```

Revision life (rules and layouts): `DRAFT > IN_REVIEW > APPROVED | REJECTED`, `APPROVED > PUBLISHED > SUPERSEDED`.
A rollback is a **new** revision that names `restored_from` and has the same content.
It may start as `PUBLISHED` (N11-3 (a)) or as `IN_REVIEW` (N11-3 (b)); that part of N11-3 is still open.

**Which revision applies at time t:** of the revisions of one scope with status PUBLISHED or SUPERSEDED and `effective_from
<= t`, the one published last. The old revision therefore stays in effect until the new one starts.
Which scope wins over another is N11-2 (open) and is not in the database.

## 2. Migrations
| Migration | Content | Reverse |
|---|---|---|
| `1101_phase11_schema` | tables, CHECK, UNIQUE and indexes inside the CreateModel options (linear reverse, as in 0051); the new columns of the two PHASE_01 tables; `ck_dynamic_field_draft_only` replaced by the lifecycle CHECKs | tables and columns dropped, old CHECK back |
| `1102_phase11_db_guards` | 29 `phase11_*` functions, their triggers, the generic triggers of 0005 / 0031 / 0047, names of keys and indexes | triggers and functions dropped, names restored |
| `1103_phase11_seed_rollback_guard` | the gateway row, `OFF` | **refused** (`PHASE11_ROLLBACK_REFUSED`) while a PHASE_11 table has a row, the gateway was changed, a dynamic field is more than a PHASE_01 draft, or a job run is a retry |

Rollback: `python manage.py migrate platform_core 0057_phase06_count_entry_mark`.

## 3. Guards
| Requirement | How the database enforces it |
|---|---|
| Published revisions immutable | content frozen after DRAFT; facts written once; SUPERSEDED and REJECTED are final; no DELETE |
| Approver differs from author | `author_ids`, kept by trigger, collects creator, every editor and the submitter; none of them can decide. Dynamic field: creator and editors cannot publish. Tool permission: decider is not the proposer |
| A rule is approved **and published** by another person (employer, 2026-12-22) | golden-case authors count as authors too; no author can be `decided_by` or `published_by`. The check compares persons, not roles, so the owner is refused for a rule he wrote. On a rollback the original authors stay authors, so none of them can put his own rule back alone; the person who only restores it does not become an author. Layouts are not covered by this answer: there the database checks only the approver |
| Expression is a typed tree | `phase11_expr_problem`: closed set of node types, exact keys, number of arguments, at most 32 levels. No column holds program text. Every variable must be a declared input |
| No cycle | an input named like a rule key is a dependency. Checked at submission and again at publication, under one lock, against all revisions in effect now or later |
| Golden cases | at least one before submission; frozen afterwards. That they **pass** is an engine check |
| Field key immutable | `platform_immutable_columns` of 0008; everything else frozen at publication |
| History stays valid | a mandatory field is a layout entry; no guard of a business table reads layouts or values, and `effective_from` is not before publication. Values of a retired field stay readable and cannot change |
| Values | only for a published field of the same form and an existing record; canonical text checked against type, enum list or referenced record |
| Gateway | ON only with provider, provider decision number, retention decision number, retention days, person, time and a budget. Configuration changes only while it is not ON. No question is accepted or started and no cost is reserved while it is not ON |
| Cost ceiling | a reservation adds up the period and is refused above the ceiling; real spending is always recorded, also above it |
| Trace | tool calls and sources are append-only and hold tool, permission, counts, field **names**, ids and revisions; values and sentences do not match the patterns |
| Placeholders | random code per question, linked to the customer or brand row, never a name; removed with the text |
| Answer | ANSWERED needs a source returned by a tool of the same request |
| AI writes no business data | no business table refers to an AI table; AI triggers write only `platform_ai_*`; a suggestion has no target record or command |
| Job retry | only a FAILED or CANCELLED run of the same, not protected type, once. There is no force-stop column or state (DEC-024 open) |

Locks, always in this order: gateway row (`FOR SHARE`), then the budget lock. A stop therefore waits only for running short
transactions, and no reservation made next to it slips through. Publication of rules takes one advisory lock. A value
takes its field `FOR SHARE`, then its value set. A golden case takes its revision `FOR SHARE`.

## 4. Privileges
`ops/db/grants.sql`, block "PHASE_11 / 11.2" (additive): no INSERT / DELETE on the gateway; no DELETE on 14 tables; no UPDATE /
DELETE on 4 append-only tables; no UPDATE on placeholders; EXECUTE on 9 helper functions. Probed by `ops/db/roles_check.sh`.

## 5. What the database cannot check (engine, 11.3)
- that a decision number on the gateway or on a rule is really APPROVED (the register is a file);
- that the encrypted text really holds placeholders only (the filter runs before encryption);
- that `fields_sent` lies inside the approved allow-list, and that each tool call ran in a `READ ONLY` transaction;
- types and units inside an expression, and the results of the golden cases;
- that a layout field without a dynamic definition is a real built-in field of the form;
- which roles may write, approve or publish (the approver of rules is decided, the grants follow with a later matrix), publication of S3 fields (N11-4), housekeeping-only retry (N11-8);
- audit and outbox rows of each change; the deletion job for texts and health samples.

## 6. Differences from the discovery document
1. New `platform_runner_heartbeat` (D5 had no table) and `platform_dynamic_field_value_set` (the contract has one version per
   form, not per value).
2. The gateway key is the number 1, not a UUID. It also stores the two decision numbers and the retention days.
3. Rule scope is a typed FK per level, not a loose id.
4. A simulation has a state (the contract has one) and becomes final at its end, instead of insert-only.
5. Conversation titles, typed codes and suggestions are encrypted and deleted like questions, because users type them.
6. The request stores its own reservation, cost and tokens, so a crash can be settled.
7. A tool permission can become ACTIVE only for the six tools of N11-5. A yes to N11-10 needs a small migration.
8. D2 (queues), D3 (dead letters) and D17a (lookups) need no table: existing tables and unique keys serve them.

## 7. Contract gaps found (`phase-11.yaml` not changed)
- `AiBudgetUpdateRequest` has no calendar for `MONTH`; the table asks for Gregorian or Jalali.
- Creating a dynamic field has no enum list or reference scope; without them such a field cannot be published.
- A literal in an expression has no type; the engine must infer it from the other argument.
