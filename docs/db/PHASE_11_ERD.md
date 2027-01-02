# PHASE_11 ERD: rules, form layout, monitoring, AI gateway (step 11.2, preparatory)

Status: PHASE_11 is **not formally started**. The migration numbers 1101-1104 are temporary; they depend on
`0064_dec011_style_time_groups` and are renumbered at integration. This file is separate from `ERD.md` until then.
Model source: `docs/discovery/PHASE_11_DISCOVERY.md` §5-§6. Contract to serve: `docs/api/planned/phase-11.yaml`.

21 new tables, 2 extended tables, installed **empty** except one row: the AI gateway, state `OFF`. No permission, role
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
    1-N platform_dynamic_field_retirement (1104: PENDING > APPROVED | REJECTED | WITHDRAWN; one PENDING per field)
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

A question is queued, sent or answered only with `confirmed_at` (`ck_ai_request_confirmed_first`, every question). A stopped
gateway without `suspended_by` was stopped by the system because of an impossible cost report.

Revision life (rules and layouts): `DRAFT > IN_REVIEW > APPROVED | REJECTED`, `APPROVED > PUBLISHED > SUPERSEDED`.
A rollback is a **new** revision that names `restored_from` and has the same content.
It starts as `IN_REVIEW` (DEC-135, APPROVED; trigger of 1104). Its start moves to the publication (1102, added in 11.3).

**Which revision applies at time t:** of the revisions of one scope with status PUBLISHED or SUPERSEDED and `effective_from
<= t`, the one published last. The old revision therefore stays in effect until the new one starts.
Which scope wins over another is DEC-144 (the more specific one) and is not in the database (`PHASE_11_ENGINE.md` 13).

## 2. Migrations
| Migration | Content | Reverse |
|---|---|---|
| `1101_phase11_schema` | tables, CHECK, UNIQUE and indexes inside the CreateModel options (linear reverse, as in 0051); the new columns of the two PHASE_01 tables; `ck_dynamic_field_draft_only` replaced by the lifecycle CHECKs | tables and columns dropped, old CHECK back |
| `1102_phase11_db_guards` | 33 `phase11_*` functions, their triggers, the generic triggers of 0005 / 0031 / 0047, names of keys and indexes | triggers and functions dropped, names restored |
| `1103_phase11_seed_rollback_guard` | the gateway row, `OFF` | **refused** (`PHASE11_ROLLBACK_REFUSED`) while a PHASE_11 table has a row (runner heartbeats do not count, 11.3), the gateway was changed, a dynamic field is more than a PHASE_01 draft, a draft has an editor between its creator and its last editor (PHASE_01 would forget him), or a job run is a retry. **One health sample is enough to refuse**, and samples cannot be deleted (§5) |
| `1104_phase11_two_people` | `platform_dynamic_field_retirement` with its guards; a field is retired only by its approved request, and an approved request without its retired field is refused at commit; two people for a restored revision and a retirement (DEC-135, APPROVED) | **refused** while a request exists, and whenever 1103 would refuse, so the guards never go first; else table, triggers and functions dropped |

Rollback: `python manage.py migrate platform_core 0064_dec011_style_time_groups`.

## 3. Guards
| Requirement | How the database enforces it |
|---|---|
| Published revisions immutable | content frozen after DRAFT; facts written once; SUPERSEDED and REJECTED are final; no DELETE |
| Approver differs from author | `author_ids`, kept by trigger, collects creator, every named editor (also one named when the row is created) and the submitter; none of them can decide. On a rollback (rules and layouts) the authors of the restored revision, the person who restores and the submitter are included. Dynamic field: creator and editors cannot publish. Retirement (1104): neither who asked nor an author of the field approves or rejects; only who asked withdraws. Tool permission: decider is not the proposer |
| A rule is approved **and published** by another person (DEC-111 = N11-3, employer 2026-12-22) | every author and editor of its golden cases counts as an author too (own list on each case); no author can be `decided_by` or `published_by`. The check compares persons, not roles, so the owner is refused for a rule he wrote. A restored revision never starts as PUBLISHED, and neither its authors nor the person who put it back publish it; for layouts too (1104). For a layout that is not restored the database checks the approver, not the publisher |
| Expression is a typed tree | `phase11_expr_problem`: closed set of node types, exact keys, number of arguments, at most 32 levels. No column holds program text. Every variable must be a declared input |
| No cycle | an input named like a rule key is a dependency. Checked at submission and again at publication, under one lock, against all revisions in effect now or later |
| Golden cases | at least one before submission; frozen afterwards. That they **pass** is an engine check |
| Field key immutable | `platform_immutable_columns` of 0008; everything else frozen at publication |
| History stays valid | a mandatory field is a layout entry; no guard of a business table reads layouts or values, and `effective_from` is not before publication. Values of a retired field stay readable and cannot change. A field that is mandatory in a layout in use cannot be retired, nor one that a condition of such a layout reads; publication and retirement at the same moment wait for each other |
| Values | only for a published field of the same form and an existing record; canonical text checked against type, enum list or referenced record |
| Gateway | ON only with provider, provider decision number, retention decision number, retention days, person, time and a budget. Configuration changes only while it is not ON. No question is accepted or started and no cost is reserved while it is not ON |
| Cost ceiling | a reservation is made for today (Tehran) under the newest budget; spent and reserved amounts of the **whole** period count, later days too, and it is refused above the ceiling. The start of the period follows from day and budget (Jalali month computed in SQL); a different value is refused. A question starts only with an amount above 0, on the usage row of the gateway's provider, the newest budget with its currency and today, inside what is reserved there and not used by another running question, and not when the ceiling is passed. A running question keeps its reservation. Real spending is always recorded, also above the ceiling |
| Trace | tool calls and sources are append-only. `fields_sent` takes only the names approved for that tool (DEC-110 = N11-5, frozen list compared with the contract by a test), so a tool that is not approved cannot be stored as RETURNED. A source is a `uuid`, a table name of six modules and a version number of at most 9 digits. The other short text columns: §5 |
| Placeholders | random code per question, linked to the customer or brand row, never a name; removed with the text |
| Answer | ANSWERED needs a source returned by a tool of the same request |
| AI writes no business data | no business table refers to an AI table; AI triggers write only `platform_ai_*`; a suggestion has no target record or command |
| Job retry | only a FAILED or CANCELLED run of the same, not protected type, once. There is no force-stop column or state (DEC-024: safe stop only) |

Cost locks, always in this order: usage row, gateway row (`FOR SHARE`), then the budget lock. A stop therefore waits only for running short
transactions, and no reservation made next to it slips through. Publication of rules takes one advisory lock. A value
takes its field `FOR SHARE`, then its value set. A layout takes its dynamic fields `FOR SHARE`. A golden case takes its revision `FOR SHARE`.

## 4. Privileges
`ops/db/grants.sql`, block "PHASE_11 / 11.2" (additive): no INSERT / DELETE on the gateway; no DELETE on 15 tables; no UPDATE /
DELETE on 4 append-only tables; no UPDATE on placeholders; EXECUTE on 13 helper functions. Probed by `ops/db/roles_check.sh`.

## 5. What the database cannot check (engine, 11.3)
- that a decision number on the gateway or on a rule is really APPROVED (the register is a file);
- that the encrypted text really holds placeholders only (the filter runs before encryption);
- that each tool call ran in a `READ ONLY` transaction, that only the fields named in `fields_sent` were really sent, and that the role
  of the user had an active tool permission;
- that `model_ref`, `provider_key`, `policy_version`, `permission_checked` and the table name of a source are the configured constants.
  Their patterns stop sentences, e-mail addresses, URLs and `host:port`. A single Latin word, a bare host name (`api.example.com`) or a
  key without `/` or `@` still fits. A phone number of up to 9 digits without a leading 0 fits `revision`. The
  engine must never copy provider or user text into them;
- that a change names its **real** editor. A missing editor is refused; a wrong or repeated one is not recognised;
- that the cost of a finished question is booked and its reservation given back in the same transaction. Until then its amount
  still stands on the usage row and could carry another question;
- that a ceiling in a new currency also covers what was spent in the old one. (A question cannot start on a cost row in the old
  currency.)
- that a mandatory layout field with `READ_ONLY` has a value from elsewhere (allowed, because a built-in field may be filled
  by the system);
- types and units inside an expression, and the results of the golden cases;
- that a layout field without a dynamic definition is a real built-in field of the form;
- which roles may write, approve or publish (the approver of rules is decided, the grants follow with a later matrix), publication of S3 fields (design limit), housekeeping-only retry (N11-8 = DEC-139, APPROVED 2026-12-30; «housekeeping only» is our reading);
- audit and outbox rows of each change; the deletion job for AI texts.

**Health samples** are append-only, the retention period is undecided, and no job may delete them today. So the table only grows, and after
the first sample the PHASE_11 migrations cannot be rolled back. 11.3 should start sampling only after the period is decided and a
deletion rule exists.

## 6. Differences from the discovery document
1. New `platform_runner_heartbeat` (D5 had no table) and `platform_dynamic_field_value_set` (the contract has one version per
   form, not per value).
2. The gateway key is the number 1, not a UUID. It also stores the two decision numbers and the retention days.
3. Rule scope is a typed FK per level, not a loose id.
4. A simulation has a state (the contract has one) and becomes final at its end, instead of insert-only.
5. Conversation titles, typed codes and suggestions are encrypted and deleted like questions, because users type them.
6. The request stores its own reservation, cost and tokens, so a crash can be settled.
7. A tool permission can become ACTIVE only for the six tools of DEC-110 (= N11-5). A yes to N11-10 needs a small migration.
8. D2 (queues), D3 (dead letters) and D17a (lookups) need no table: existing tables and unique keys serve them.

9. `entity_id` of a source is a `uuid` and `revision` a number; the contract allows any text of 64 characters.
10. A zero reservation cannot start a question, so with a tariff of 0 the engine reserves the smallest amount (0.000001).

## 7. Contract gaps found (`phase-11.yaml` not changed)
- `AiBudgetUpdateRequest` has no calendar for `MONTH`; the table asks for Gregorian or Jalali.
- Creating a dynamic field has no enum list or reference scope; without them such a field cannot be published.
- A literal in an expression has no type; the engine must infer it from the other argument.
