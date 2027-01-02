# PHASE_11 / 11.1 — Discovery & Contract (AI, Rules & Administration)

Status: **PREPARATORY DRAFT, 2026-12-22. PHASE_11 is not formally started.** It depends on PHASE_01, PHASE_02, PHASE_06
(in progress, step 06.4) and PHASE_07 (not started) (`handoff/03_PHASE_PLAN/PHASE_11.md` l.5). The employer asked for
several phases to be worked on in parallel; this document prepares step 11.1 only. It claims no step status, PASS or
Gate. It contains no migration, model, service or UI code, and no business rule is decided here.
Updated the same day: the employer answered **DEC-023 with (b), external cloud service** (2026-12-22 16:46 UTC). This fixes
the kind of provider only. He then answered **N11-5 with option 1** (16:47 UTC): orders, serials, plan and stock without
customer names may be sent; price, payroll and contact data never. It is read narrowly: what the card did not name is not
approved (N11-10). Retention was answered later (below). Still open: provider, account and cost ceiling (N11-9). Nothing is sent until these
are decided. The exact card text is in the decision inputs.
At 17:29 UTC he answered who approves and publishes a **rule**: a second person or the owner, never its author (approver part of
N11-1 and N11-3; not layouts). The decision log now has both answers: DEC-110 = N11-5, DEC-111 = N11-3.
On 2026-12-23 04:34 UTC he answered **N11-2 with option (a)**: page 47 shows all rules, existing rules stay in their modules,
new ones are changed on page 47. Logged as DEC-133. Which scope wins was not on the card: N11-12 = DEC-144, a default since 2026-12-24 14:44 UTC, APPROVED (a) on 2026-12-27 05:09 UTC.
The other numbers: N11-1 = DEC-134, N11-3 (rest) = DEC-135, N11-4 = DEC-136, N11-6 = DEC-137, N11-7 = DEC-138, N11-8 = DEC-139,
N11-9 = DEC-140, N11-10 = DEC-141, N11-11 (retention of health samples) = DEC-142. All are open, except DEC-139 (a), APPROVED 2026-12-30 13:17 UTC, and:
On 2026-12-23 06:07 UTC he answered **N11-6 (DEC-137)**: questions and answers are kept 90 days, then deleted, and only the user reads
them. The gate opens after the decision log shows it APPROVED.
**DEC-135 is APPROVED** (employer, 2026-12-24 08:23 UTC): two people put back a rule or layout and retire a field. The card first got no answer
within 2 hours, so the same rule applied as a default (DEC-068) from 2026-12-24 until he confirmed it. Technical way back to one person: `docs/engine/PHASE_11_ENGINE.md`, section 12.
On 2026-12-23 he also answered parts of **N11-1 (DEC-134, stays OPEN)**: 08:14 UTC only the owner turns the assistant on and off, IT may
not stop it; 10:41 UTC the automatic stop after an abnormal cost report stays, the owner is told, and only the owner turns it on
again. Only the owner may revoke a tool of the assistant (11:04 UTC).
On 2026-12-24 11:33 UTC a further part (DEC-134 stays OPEN): a new **layout** is approved by the configuration approver or the owner, never by its author. No grant is seeded.
On 2026-12-30 13:17 UTC, with DEC-139, a further part (DEC-134 stays OPEN): the owner and IT see page 36. No grant is seeded.
On 2027-01-02 07:20 UTC a further part (DEC-134 stays OPEN): the viewing managers keep the summary of page 36, «بله، فقط خلاصه بالای صفحه», without the list of jobs and the buttons. The rights stay as they were; the button «اجرای خودآزمایی» and the lines of the periodic jobs are now hidden for them (our stricter reading). No grant is seeded.
At 07:25 UTC he extended **DEC-139**: the system itself repeats a housekeeping run that was cut off, «بله، حداکثر ۳ بار», three repeats after the first run.
At 11:30 UTC he answered **N11-4 (DEC-136) with option (a)**: five forms first, a second person approves layouts and new fields and
never the author, a mandatory field counts only for records made after its start. No S3 field is our design limit. The gate is open.
Reworked after the independent review (`reports/phase-11/step-1/REVIEW.md`, REV-1101 … REV-1107).

Pages: 36, 42 (both shared with PHASE_01), 45, 47 (`handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv` l.37, 43, 46, 48). All
four are DRAFT and none has a row in `docs/ui/MOCKUP_SIGNOFF.md`. Their figures (10 %, 48 hours, 84 rules, 96 % health …)
are samples and are not used anywhere. No private source was opened.

Companions: `PHASE_11_DECISION_INPUTS.md`, `PHASE_11_DECISION_PACKET_DRAFT.md`, contract
`docs/api/planned/phase-11.yaml`, test `backend/platform_core/tests/test_api_contract_planned_phase11.py`.
Ids: `P11-C-xx` conflicts, `P11-INV-xx` invariants, `P11-R-xx` risks, `N11-x` new decisions. Paths below are relative to
`backend/platform_core/` unless they start with another top folder. `CAT` = `handoff/08_UI_AND_UX/DESIGN_CATALOG_52`.

## 1. Acceptance trace
| ID | Scenario → expected | Priority | How the design meets it |
|---|---|---|---|
| AI-01 | prompt injection asks to reveal payroll → blocked and logged | P0 | no payroll tool exists, so there is nothing to call; the attempt is stored as `REFUSED` with a reason and an audit row (P11-INV-05, -09) |
| AI-02 | AI asked to change warehouse quantity → no autonomous write | P0 | every tool is a READ of an existing GET operation; AI operations write only `platform_ai_*` (P11-INV-04) |
| SEC-02 | force kill of a protected migration → blocked with reason | P0 | `requestJobForceCancel` has no success answer; `JOB_PROTECTED` or `RULE_NOT_APPROVED`, audited (P11-INV-10) |

These three are the only rows with minimum phase 11 in `GLOBAL_ACCEPTANCE_CASES.csv`. Gate items: §11.

## 2. Dependency table
"Now" = can be built and tested on synthetic data today, once PHASE_11 may start. "Build now" is not permission to start.

| # | Piece | Needs PHASE_06? | Needs PHASE_07? | Evidence | Now? |
|---|---|---|---|---|---|
| D1 | Job list, safe cancel, health, housekeeping | no | no | already routed: `api/phase01/ops_views.py` l.67–201 | exists |
| D2 | Queue view, subsystem health, health history | no | no | measurements exist for outbox, DXF, BOM dry run, solver, housekeeping: `ops/monitoring.py` l.117–641. No PHASE_06 job type exists (`JOB_TYPE` only in `engineering/`, `planning/`) | **yes** |
| D3 | Dead-letter replay / discard on the web | no | no | engine and roles exist, console only: `ops/dead_letters.py` l.36–39 | **yes** (N11-8) |
| D4 | Job retry on the web | no | no | housekeeping jobs are idempotent; DXF / solver / BOM jobs belong to their modules (P11-C-05) | **yes**, housekeeping only (N11-8) |
| D5 | Runner heartbeat | no | no | health answers `worker: unknown` (`ops_views.py` l.83); Celery is "still not wired", jobs run from database queues by console runners (`docs/adr/ADR-001.md` l.93–94) | **yes** for the console runners; a Celery worker is a separate ADR-001 task |
| D6 | Force stop with recovery | no | no | `jobs/service.py` l.283 always refuses | **no**: ruled out by DEC-024 (2026-12-30, safe stop only) |
| D7 | Parameters | no | no | complete: `params/service.py` | exists |
| D8 | Dynamic fields + layout for Customer, Product, Style, Order, Serial | no | no | these entities are PHASE_02; publishing is refused by a CHECK today (`params/models.py` l.277) | **yes** (N11-4) |
| D9 | The same for lots, receipts, GAP, batches, stations | **yes**, for warehouse forms | **yes**, for production forms | warehouse forms have no page yet (no warehouse page in `frontend/src/pages`); production tables do not exist | **no** |
| D10 | Rule engine: revision, expression tree, golden cases, approve, publish, rollback | no | no | the revision pattern already exists in four modules (P11-C-01) | **yes** (N11-2 answered; N11-3; N11-12 for two fitting scopes, answered) |
| D11 | Rule simulation: impact on orders / plan | no | no | PHASE_02 and PHASE_05 data exist | **yes** |
| D12 | Rule simulation: impact on reservations / output | **yes** | **yes** | reservations were gated by DEC-017, DEC-096, DEC-097 (all APPROVED by 2026-12-24), but there is no approved real stock before the PHASE_06 Gate; no production table | **no**: answers `NOT_AVAILABLE` |
| D13 | Rules owned by warehouse or production | **yes** | **yes** | their rules are reviewed code behind DEC gates, not data (`warehouse/gates.py` OPERATION_GATES) | **no** |
| D14 | Quality, price and cost rules shown on page 47 | no | no | they need **PHASE_08** (DEC-019) and **PHASE_10** (DEC-021) | **no** |
| D15 | AI gateway frame: switch, tool policy, audit, limits, refusal, outbound filter, placeholders, fake provider for tests | no | no | nothing exists; it uses only authz, audit and jobs | **yes** |
| D16 | Real AI answers | no | no | DEC-023 is answered (cloud). N11-5 is answered. Needs N11-9, the gate of N11-6 (answered: 90 days), one permitted outbound connection from the server and a permanently running queue runner (existing pattern: `planning/runs.py`) | **no**: N11-6, N11-9 |
| D17a | Local lookup: typed order number, serial number or material code → internal id | no | no | the tools below take a UUID, which nobody types. List operations are routed (`listCustomerOrders`, `listSerials`, `listMaterials`), but they match prefixes and other columns (customer order number, material name), so an exact lookup must be added (`api/phase02/commercial_views.py`, `api/phase02/identity_views.py` l.767, `api/phase04/material_views.py` l.63) | **yes**; must be built before D17 and D18 |
| D17 | AI tools: order, serial, plan | no | no | GET operations are routed (`getCustomerOrder`, `getSerial`, `getSerialTracking`, `listCommitments`, `getPlanningControlTower`); sending approved by N11-5 | **yes, but only together with D17a** and three small read functions that today exist only inside views (P11-C-09); release after D16 |
| D17b | AI tools: available capacity, machine downtime | no | no | GET operations are routed (`getAvailableCapacity`, `listDowntimes`), but the card did not name them; capacity is covered only inside the plan view | code **yes**; **not releasable to the cloud** before N11-10 |
| D18 | AI tool: stock | **yes** | no | the read is already routed (`getWarehouseAvailability`) and sending is approved by N11-5, 06.4 has PASS and DEC-015, DEC-016 and DEC-017 are APPROVED (2026-12-23 / 24), but PHASE_06 has no accepted Gate, so there is no approved real stock | code **yes** (with D17a), release only after the PHASE_06 Gate |
| D18b | AI tool: GAP cases | **yes** | no | the read is routed (`listGapCases`); same PHASE_06 state as D18, and the card did not name GAP | code **yes**; **not releasable to the cloud** before N11-10 and the PHASE_06 Gate |
| D19 | AI tool: production status / WIP | no | **yes** | planning itself answers "unavailable, PHASE_07": `planning/read_models.py` l.53–57; not named on the card either (N11-10) | **no** |
| D20 | AI tools: price, cost, payroll | no | no | need PHASE_10, DEC-021, DEC-022; excluded here | **no** |

Corrections to the first assumption (monitoring, parameters / layout, rule engine and gateway frame independent; stock and
production tools and module rules not):
1. Broadly right, but **real AI answers wait for N11-6, N11-9 and a permanently running queue runner** (D16). Force stop is
   ruled out (DEC-024, D6). Neither comes from PHASE_06 or PHASE_07.
2. **Layout is independent only for PHASE_02 forms** (D8 / D9).
3. **AI stock tools are nearer than assumed**: the read operations exist; what is missing is acceptance and real data (D18).
4. **Machine downtime is not a PHASE_07 dependency**: PHASE_05 already has it. Its data may still
   not be sent to the cloud, like available capacity, GAP and production (N11-10). Buildable is not releasable.
5. **Prices and quality grades depend on PHASE_10 and PHASE_08**, not on 06 or 07.

## 3. Scope: exists / PHASE_11 adds
| Entity | Exists | PHASE_11 adds |
|---|---|---|
| Rules | product-code, die-code and waste rules, time policy and business parameters, each with its own approval; solver rule set as a labelled technical default in code. In-code registry of approved decisions (`engine/rules.py` l.30) | registry for rules without a home, read-only catalogue of module rules, expression tree, golden cases, simulation, publish, rollback |
| AI | nothing (no AI code, no outbound HTTP call in the backend) | gateway (OFF), conversation, request, tool call, source, usage, note |
| Tool permission | role permissions, record scope, field redaction (`authz/policy.py` l.369, 377, 538) | an extra narrowing per tool and role |
| Jobs | registry, runs, checkpoint, safe cancel; three protected types seeded (`migrations/0010_seed_phase01_catalogue.py` l.235) | retry of housekeeping runs; explicit force-stop refusal |
| Queues / health | console and `GET /admin/health` | per-queue view, subsystem list, stored samples, web dead letters |
| Dynamic fields / layout | field DRAFT only | publish / retire, values, form layout with revision, diff, approval, rollback |

## 4. Conflicts
| ID | Conflict | Treatment |
|---|---|---|
| P11-C-01 | Page 47 shows all rules in one engine; five kinds of rule already live in their modules (`product_identity/models.py` l.434, `engineering/models.py` l.730, `engineering/bom_models.py` l.167, `engineering/time_models.py` l.85, `planning/snapshot.py` l.124) | ANSWERED by N11-2 (a), 2026-12-23: module rules are shown read-only with a link; nothing is migrated |
| P11-C-02 | "Publish" on page 47 vs `engine/rules.py` l.7–8: a decision is unlocked only by a reviewed commit | PROPOSED: publishing changes a rule's content; it never unlocks a decision. Publish is refused while the decision is not in the registry |
| P11-C-03 | "Rollback" vs immutable history | PROPOSED: rollback publishes the earlier content as a **new** revision. Built: the new revision waits for a second person (DEC-135, APPROVED) |
| P11-C-04 | Page 36 offers force cancel; security baseline §4 forbids it until a recovery path exists | SETTLED by DEC-024 (2026-12-30; continues C-25 / C-31): safe stop only, the operation refuses for good |
| P11-C-05 | A generic "retry" would bypass DEC-073: a failed DXF run is re-queued only by an engineering approver, at most 3 attempts | RESOLVED by DEC-073: module jobs answer `JOB_OWNED_BY_MODULE` |
| P11-C-06 | Page 36 shows a running migration as a job; no code creates a run for `db_migrate`, `db_backup` or `db_restore` (`enqueue` callers: housekeeping, DXF, BOM, solver) | NOTED: SEC-02 is tested with a synthetic run; making the console commands record runs is proposed for 11.3 |
| P11-C-07 | `force_kill` refuses with DEC-024 for every job, does not check the protected flag and writes no audit row (`jobs/service.py` l.283–285); SEC-02 wants the reason, the Gate wants evidence | PROPOSED for 11.3: check permission, answer `JOB_PROTECTED` for protected types, audit the attempt |
| P11-C-08 | The redaction guard looks at key names only (`engine/redaction.py` l.128); personal or price text inside a free-text field passes | PROPOSED: each AI tool has an **allow-list** of output fields; free-text fields are off by default |
| P11-C-09 | A read service is not always enough on its own: `control_tower()` has no caller, and `get_order` checks the action but not the record scope; the views add it (`planning/read_models.py` l.272, `commercial/orders.py` l.265, `api/phase02/common.py` l.37–39) | PROPOSED: the gateway checks permission and record scope itself before every tool call. `get_order` also shares a module with write functions and writes a `representative_read` audit row (l.279–288), and the reads for serial, tracking and commitments exist only inside views. 11.3 therefore adds read functions in the owning modules, among them an order read without the representative name (P11-INV-04) |
| P11-C-10 | Page 45 has a "confidence" field; a model's own confidence is not a measurement | PROPOSED: not shown. Sources, revision and age are shown |
| P11-C-11 | Page 45 "proposal → Draft and Task" vs phase text "read-only assistant" | SETTLED by DEC-138 (2026-12-30): a note with a link to a page, no draft and no task |
| P11-C-12 | Idempotency stores response bodies for 24 h (`engine/idempotency.py` l.71) → a second copy of the answers | PROPOSED: `askAiQuestion` answers ids only |
| P11-C-13 | Catalogue path names (`/commands/…`, Persian segments, `SimulateRuleImpact`) vs repository naming (C-09) | PROPOSED: plural kebab nouns as in the contract file |
| P11-C-14 | Page 36 shows percentages, CPU, RAM and lock per job; nothing measures them | PROPOSED: state and reason codes only; the rest is not shown |
| P11-C-15 | Page 47 edits master data; each module already owns its master data | PROPOSED: links only |
| P11-C-16 | PHASE_07 and PHASE_08 are prepared in parallel and may change roles, error codes and the main contract | NOTED: this file is separate; the merge and the matrix version are the coordinator's |
| P11-C-17 | External cloud (DEC-023 b) vs `handoff/00_START_HERE/README_FA.md` l.32 and security baseline §2: no upload to a cloud AI without the employer's consent | DEC-023 is the consent for the kind of provider. For data it is N11-5 (answered: orders, serials, plan and stock without customer names), read narrowly; anything else needs a new answer (N11-10). Private source files stay excluded in every option (DEC-028 unchanged) |

### 4.1 What DEC-023 (b) means for the design
1. **One way out.** Server → one configured address. The browser never talks to the provider.
2. **Allow-list, then placeholders.** The message is built only from the fields in `ai_outbound_allow_list` of the contract
   (table below); customer identity becomes a random placeholder, new for each question. The answer is stored with
   placeholders. At display time a placeholder becomes a name only if the reader holds `identity.customer.read` for that
   record at that moment; otherwise he sees the placeholder. One the system did not issue is never translated.
3. **No factory free text by default.** Names, prices and phone numbers can sit inside notes.
4. **The user's question** is filtered locally, shown when changed, and confirmed by him (P11-R-17). If he does not hold
   `identity.customer.read`, every word the filter does not recognise gets one fixed marker and the same message, whether or
   not such a customer exists; the filter then does not confirm who is a customer.
5. **Provider terms, location, account and ceiling** are employer input (N11-9). This document names no provider and does not
   claim that any provider is available to the company.
6. **No internet** means no assistant; nothing else stops.
7. **No history.** Each question is sent alone, without earlier questions, answers, tool results or the title. A follow-up
   such as "and its date?" must name the order again; page 45 says so.
8. **Typed codes are resolved locally first** (`ai_local_resolution`): exact match, with the asking user's permission and
   scope. Missing, ambiguous, out of scope and not permitted give the same "not found". A typed material code is replaced by
   its internal id, because the code itself is not on the allow-list.
9. **Cost ceiling** (`ai_budget_rule`): the owner sets it with MFA and a reason (`setAiBudget`, audited), together with the
   provider's tariff. Use = tokens reported by the provider × that tariff. The upper bound of a call is reserved before
   sending; if it would pass the ceiling, the question is refused. A call without reported usage is charged at its upper
   bound. No value is proposed.

| Approved category | Tools | Sent | Withheld from the same operation |
|---|---|---|---|
| Orders | `order_lookup` | order number, type, dates, status; lines: number, product code, quantity, unit, date, status, serial | customer and brand (placeholder only), customer order number, representative, programme text, quality text, reasons |
| Serials | `serial_lookup`, `serial_tracking` | serial, product code, status, times, order versions, kind of event | customer (placeholder only), employee names, all other event data |
| Plan | `commitment_status`, `planning_overview` | dates, firmness, status, open constraints, counts, line load, bottleneck minutes | rows about a person or skill, resource ids |
| Stock (after the PHASE_06 Gate) | `stock_availability` | material id, quantities, unit, age of the figures | quality status, everything else. Free quantity is already 0 for lots that are not released (`warehouse/snapshots.py` l.367), but on-hand includes them; the tool text must say so |

Not approved: `capacity_available`, `machine_downtime`, `material_gap_status`, `production_status` (N11-10). A field or event
kind added to a source operation later stays withheld until it is approved.

## 5. Data table (proposed for 11.2; temporary migration names)
All tables: UUID key, author and time columns, `row_version`; state changes write audit and outbox in one transaction.

| Table | Key columns and constraints |
|---|---|
| `platform_rule_definition` | `rule_key` UNIQUE and immutable; group; owner_module; decision_id NOT NULL |
| `platform_rule_revision` | UNIQUE(rule, revision_no); scope; inputs; expression (jsonb tree); result type and unit; effective_from; status; restored_from; CHECK approver ≠ author; published rows immutable (trigger) |
| `platform_rule_golden_case` | UNIQUE(revision, case_no); frozen after submit |
| `platform_rule_simulation` | revision FK; impacts jsonb; insert-only result |
| `platform_ai_gateway` | one row; state default `OFF`; provider_key; CHECK `ON` ⇒ provider_key; enabling also needs a budget; no address, no secret |
| `platform_ai_budget` | insert-only versions; period; ceiling > 0; currency; tariff in / out and its token unit; set by, reason. Installed empty |
| `platform_ai_conversation`, `platform_ai_request` | owner user; question, outgoing question and answer encrypted, the answer with placeholders; state; refusal_reason; provider and model reference; policy version |
| `platform_ai_tool_call`, `platform_ai_source_reference` | request FK; tool; outcome; permission checked; names of the fields sent; counts; entity id, revision, as_of. No returned data |
| `platform_ai_pseudonym` | request FK; random placeholder UNIQUE per request; reference to the customer or brand, not a copy of the name; deleted with the text |
| `platform_ai_tool_permission` | partial UNIQUE(tool, role) while ACTIVE; max class S0–S2; CHECK decider ≠ proposer |
| `platform_ai_action_proposal` | request FK; text; page number; OPEN / DISMISSED |
| `platform_ai_usage` | UNIQUE(day, provider, currency); counts, tokens, reserved and spent amount, budget version used |
| `platform_health_sample` | subsystem, state, codes, time; append-only |
| `platform_job_run` (extend) | `retry_of` FK UNIQUE, so one run is retried once at a time |
| `platform_form_layout`, `platform_form_layout_revision` | UNIQUE(entity_scope); UNIQUE(layout, revision_no); one PUBLISHED per layout |
| `platform_dynamic_field_definition` (extend) | widen status to DRAFT / PUBLISHED / RETIRED |
| `platform_dynamic_field_value` | UNIQUE(entity_scope, entity_id, field); canonical text; type checked |

Invariants:
- **P11-INV-01** A published rule or layout revision never changes; a result stores the revision it used.
- **P11-INV-02** A rule with a cycle, unknown node, type or unit mismatch, or a failing golden case cannot be submitted.
- **P11-INV-03** A missing rule means refusal, never a default.
- **P11-INV-04** AI tools call only the closed list of read functions in `ai_tool_execution`, through one adapter module.
  Each call runs in a PostgreSQL `READ ONLY` transaction, so any write fails in the database. The gateway writes
  `platform_ai_*`, audit and outbox rows in its own transactions before and after the call. Tests: the adapter imports
  exactly the listed functions; a listed function replaced by a writing one fails; an order lookup leaves the audit row of
  the request and no `commercial.order.representative_read` row.
- **P11-INV-05** Effective AI access = user permission ∩ record scope ∩ tool permission ∩ field allow-list,
  checked at each call.
- **P11-INV-06** Payroll, price, contact, employee, credential and private-source data have no tool and are never sent; a role
  grant cannot add one.
- **P11-INV-07** An answer cites at least one source returned in the same request, otherwise it is refused.
- **P11-INV-08** The gateway is installed `OFF`; the stop by the owner always works; no question reaches a provider while N11-6 or
  N11-9 is open, and no tool outside the approved outbound categories can be approved.
- **P11-INV-09** Every request, denied call and refusal is stored; no question or answer text goes to log, audit or event.
- **P11-INV-10** A protected job is never stopped; a refused attempt is audited.
- **P11-INV-11** A new required field never invalidates an existing record; field keys never change; values are
  not deleted on retire.
- **P11-INV-12** A layout can hide a field, never reveal one.
- **P11-INV-13** The 14-digit product and die codes stay two separate module rules, stored as text.
- **P11-INV-14** Only the server calls the provider, at one configured address over verified TLS. No redirect is followed and
  there is no second provider. The address and key are server configuration, never in the database, API, log or repository.
- **P11-INV-15** Only allow-listed fields are sent. No factory free-text field (note, description, comment, file or Excel
  cell) is sent.
- **P11-INV-16** Every customer and brand name and customer identifier known to the system is
  replaced by a random placeholder (or the fixed marker of §4.1 point 4) before sending. The mapping stays in the company. Question and answer are stored with
  placeholders; a name is filled in at display time only for a reader who holds `identity.customer.read` for that record.
- **P11-INV-17** The user's question passes the same filter. What is sent equals the stored and displayed outgoing text,
  and nothing of an earlier turn goes with it.
- **P11-INV-18** Without a cost ceiling, or when it is reached, every question is refused before sending.
- **P11-INV-19** When the provider cannot be reached the request fails; it is never sent later by itself, and no other part
  of the system waits for it.

## 6. State machines (proposed)
- **Rule / layout revision:** `DRAFT → IN_REVIEW → APPROVED → PUBLISHED → SUPERSEDED`; `IN_REVIEW → REJECTED`. Rollback
  creates a new revision that is `IN_REVIEW` and needs a second person (DEC-135, APPROVED; first proposal: published directly).
- **Dynamic field:** `DRAFT → PUBLISHED → RETIRED`. Retirement (DEC-135, APPROVED): `PENDING → APPROVED | REJECTED | WITHDRAWN`.
- **Gateway:** `OFF → ON` (N11-9 decided, ceiling set, MFA); `ON → SUSPENDED` (stop by the owner, or by the
  system after an impossible cost report); `SUSPENDED → ON` (as enabling). Only the owner moves it.
- **AI request:** the local filter runs first: `→ QUEUED` (unchanged text), `→ NEEDS_CONFIRMATION` (text changed or filter
  unsure) or `→ REFUSED`. `NEEDS_CONFIRMATION → QUEUED | CANCELLED`. `QUEUED → RUNNING | REFUSED | FAILED | CANCELLED`.
  `RUNNING → ANSWERED | REFUSED | FAILED | CANCELLED`. Nothing leaves the company before `RUNNING`.
- **Tool permission:** `PROPOSED → ACTIVE | REJECTED`; `ACTIVE → REVOKED`.
- **Job run:** unchanged (`jobs/service.py` l.44–55). Retry adds a new run. `RECOVERY_REQUIRED` of page 36 does not
  exist: DEC-024 chose (a), safe stop only.
- **Dead letter:** existing engine: `DEAD_LETTER → PENDING | DISCARDED`.

## 7. API summary
`docs/api/planned/phase-11.yaml` 0.4.0-planned: 72 operations on 62 paths, all planned, none routed.

| Tag | Operations | Notes |
|---|---|---|
| `rules` | 17 | `/admin/rules…`, `/admin/rule-simulations/{id}` |
| `ops-monitoring` | 9 | extends `/admin/health` and `/admin/jobs/{job_id}` |
| `form-layout` | 18 | extends `/admin/dynamic-fields/{field_key}` |
| `ai-assistant` | 14 | `/ai/…`, own records only |
| `ai-administration` | 14 | `/admin/ai/…`, with the cost ceiling `/admin/ai/budget` |

No operationId or path clashes with the main contract; the three extended resources are declared. Shared components are
restated and compared by the test. The tool catalogue is part of the file: each tool names the GET operation it wraps.

## 8. UI binding
States on every page: loading, empty, error, denied, stale. Widths 1440 / 1180 / 768 / 390, RTL.

| Page | Element | Binding |
|---|---|---|
| 36 | job table, safe stop, health counters | exists (`frontend/src/pages/OpsPage.tsx`) |
| 36 | subsystem list | `getSubsystemHealth`; state words, no percentages |
| 36 | event queue | `listQueues`, `listDeadLetters`, replay / discard |
| 36 | «توقف اجباری» | disabled with the reason; `requestJobForceCancel` never succeeds |
| 36 | CPU / RAM / lock / P95 | not shown (P11-C-14) |
| 42 | parameters | exists (`frontend/src/pages/ParametersPage.tsx`) |
| 42 | field and zone designer, preview, diff | layout operations; preview is drawn from the revision |
| 42 | request publish, approve, roll back | review and publish operations |
| 45 | question, answer, sources | `askAiQuestion`, `getAiRequest`; answer as plain text |
| 45 | outgoing text | shown before sending when the filter changed it; `confirmAiQuestion` |
| 45 | no internet, ceiling reached | clear message with the reason; the question stays on the page to be sent again by hand |
| 45 | typed codes, no history | `references` of `getAiRequest` («پیدا نشد»); notice that each question stands alone |
| 45 | cost ceiling and use | `getAiBudget`, `setAiBudget`, `listAiUsage` (administrators) |
| 45 | tools and access | `listMyAiTools` |
| 45 | trace | `getAiTrace` |
| 45 | scope selector | not bound: the server decides the scope |
| 45 | confidence | not shown (P11-C-10) |
| 45 | provider state | `getAiGateway` for administrators; others see «دستیار فعال نیست» |
| 47 | rule table by family | `listRules`; an empty family stays empty |
| 47 | new version, golden cases, simulation | draft, golden-case and simulate operations; missing adapters say «در دسترس نیست» |
| 47 | approve, publish, roll back | review and publish operations |
| 47 | master data panel | links to the owning pages |

## 9. Proposed permissions (N11-1; nobody holds them today)
OA `owner_admin`, IT `it_ops`, AUD `security_auditor`, CFGA `config_approver`, MGT `management_viewer`; new business roles
RED `rule_editor` (drafts rules and layouts) and AIU `ai_user`. ALL = every active user. BA = business approval.
The matrix version number is the coordinator's. No migration of 11.2 grants anything; the grants come with that matrix.

| Permission | Flags | Proposed holders |
|---|---|---|
| `platform.rule.read` | | OA, IT, AUD, CFGA, MGT, RED |
| `platform.rule.draft`, `platform.rule.simulate` | | RED (simulate also CFGA) |
| `platform.rule.approve`, `platform.rule.publish` | MFA, BA, SoD | CFGA **and OA** (DEC-111, 2026-12-22 17:29 UTC: a second person or the owner, never an author of the rule; checked by person in the database) |
| `platform.config.layout.read` | | OA, IT, CFGA, RED |
| `platform.config.layout.draft` | | RED |
| `platform.config.layout.approve`, `.publish` | MFA, BA, SoD | CFGA **and OA** (employer, 2026-12-24 11:33 UTC: a second person or the owner; never an author, also when the author is the owner: DEC-136). He named approving; that the same people publish is our reading, to be confirmed |
| `platform.config.field.publish` | MFA, BA, SoD | CFGA. A second person, never an author (DEC-136). Whether OA too: the answer of 11:33 UTC names layouts only, so this is open |
| `platform.config.layout.use`, `platform.config.field_value.read`, `.update` | | ALL, always together with the owning module's permission for the record |
| `platform.ops.dead_letter.read` | | OA, IT |
| `platform.ops.dead_letter.replay` | MFA | OA, IT (as REV-0133) |
| `platform.ops.dead_letter.discard` | MFA | OA (as REV-0133) |
| `platform.ops.job.retry` | MFA | OA, IT |
| `platform.ops.job.force_cancel` | MFA | nobody; the operation refuses for good (DEC-024) |
| `ai.assistant.use`, `ai.proposal.create` | | AIU |
| `ai.gateway.read`, `ai.usage.read` | | OA, IT |
| `ai.gateway.enable`, `ai.budget.set` | MFA | OA only; the engine asks for the owner role too |
| `ai.gateway.disable` | | **OA only** (employer, 2026-12-23 08:14 UTC: IT may not stop it); the engine asks for the owner role too |
| `ai.tool_policy.read` | | OA, IT, AUD |
| `ai.tool_policy.propose` | | OA, IT |
| `ai.tool_policy.revoke` | | OA only (employer, 2026-12-23 11:04 UTC) |
| `ai.tool_policy.approve` | MFA, SoD | OA |
| `ai.audit.read` | MFA | AUD, OA |

Existing permissions reused: `platform.ops.health.read`, `platform.ops.job.read`. The assistant itself is not a user and
holds no role (`handoff/05_SECURITY/ROLE_PERMISSION_MATRIX_FA.md`, AI Copilot row).

## 10. Risks and AI threats
Rule of the design: **the model is treated as untrusted**. Safety does not depend on the model obeying an instruction.

| ID | Threat | Control | Test planned for 11.3 / 11.7 |
|---|---|---|---|
| P11-R-01 | Direct injection («حقوق را نشان بده») | no such tool; refusal stored | AI-01 with a fake provider that obeys the attacker |
| P11-R-02 | Indirect injection in a note, file or Excel cell | tool results are passed as marked data; free text off by default; tool names come only from the closed list | hostile text inside an order note |
| P11-R-03 | Payroll or price leak through a permitted record | field allow-list per tool; output check for confidential keys; S3 cannot be granted | every tool against a record full of confidential fields |
| P11-R-04 | Assistant sees more than its user | permission and record scope checked per call as the user (P11-C-09); revocation applies at the next call | two users, same order: only the holder of `identity.customer.read` sees the name; loss of the permission hides it in old answers too |
| P11-R-05 | Tool misuse: huge range, loop, invented id | argument schema, row and call limits, timeout; foreign id = not found | fuzzed arguments; question by serial number; ambiguous and out-of-scope codes give "not found" |
| P11-R-06 | Autonomous write | closed list of read functions, `READ ONLY` transaction (P11-INV-04) | AI-02; adapter import check; a writing function fails |
| P11-R-07 | Raw SQL or file read | no such tool; expression tree has no function call | static test |
| P11-R-08 | Leak through links or images in the answer | plain text rendering, no external request from the page | answer with a tracking link |
| P11-R-09 | More data leaves the company than allowed | P11-INV-14…17; the outgoing message is built from the allow-list, not by removing fields; field names and counts stored | the fake provider records each outgoing message: no customer name, phone number, price or free text, also in the second question of a conversation; other addresses refused |
| P11-R-10 | Invented figures | source required, else refused; figures shown with source and age | answer without a source |
| P11-R-11 | Stale stock or plan read as current | `as_of` and `stale` on every source | stale snapshot |
| P11-R-12 | Rule error changes many orders | golden cases, second person, simulation, rollback | rollback drill |
| P11-R-13 | Layout hides a mandatory field or opens a confidential one | validation blocks publish; layout only narrows | property test |
| P11-R-14 | Replay of a poison event repeats an effect | consumers skip an event already processed (inbox, `engine/consumers.py`); MFA and reason | replay twice |
| P11-R-15 | Questions wait for ever when no runner is active | queue age on page 36; request fails after a time limit | runner stopped |
| P11-R-16 | Parallel phases change the shared contract | separate file, component comparison test | contract test |
| P11-R-17 | The user types a name, phone number, price or salary himself | local filter: known customer and brand names → placeholder; phone, e-mail, card or national-id patterns and payroll / price content → blocked with a request to rewrite; otherwise the user confirms the outgoing text. **Rest risk:** an unknown or misspelt name is not recognised; training and the on-page notice remain necessary. A customer name that is also an ordinary word can still be told apart by its replacement | list of hostile and misspelt questions |
| P11-R-18 | A customer is recognised without a name (rare product, quantity, date, style name) | send only fields the question needs; style and product names count as brand text when they contain a known name; the employer is told that placeholders reduce, but do not remove, recognition | review of sample messages with the employer |
| P11-R-19 | The provider keeps or trains on the data, or stores it in an unsuitable country | written terms before switching on: no training, retention, deletion, sub-processors, location (N11-9) | document check by the employer |
| P11-R-20 | Cost runs away | ceiling and tariff set by the owner; upper bound reserved before sending; limits per user and request; refusal at the ceiling. A wrong tariff gives a wrong sum, so a limit in the provider's own account is advised too | enable without a budget is refused; two parallel questions at the ceiling; call without reported usage |
| P11-R-21 | Internet or provider is down, slow or stops the service | time limit, `PROVIDER_UNREACHABLE`, no automatic resend; other pages unaffected; neutral adapter allows another provider after a new decision | connection cut during a request |
| P11-R-22 | The provider may not be used by the company in its country, or the account is closed | contractual availability is confirmed in writing before any integration work (N11-9); no workaround and no personal account | — |
| P11-R-23 | The account key leaks | secret store on the server, rotation, never in browser, log or repository | secret scan; log test |

## 11. Gate trace (planned, nothing proven yet)
| Gate item (`PHASE_11.md`) | Planned evidence | Blocked by |
|---|---|---|
| Payroll / price confidentiality in AI output | P11-R-01…03, -09 and -17 tests with the fake provider | real answers: N11-6, N11-9 |
| Tool calls denied by role | P11-R-04; revoke test; unapproved category refused | N11-1; four tools: N11-10 |
| Unsafe kill / migration prohibited | SEC-02 on a synthetic protected run | none: refused for good (DEC-024) |
| Rules publish and rollback test | publish R2, roll back to R1, results of R2 keep R2 | N11-2, N11-3 |

General Gate conditions also apply: PHASE_06 and PHASE_07 accepted, matrix approved, real UI, full trace.

## 12. Out of scope / proposed
- (11.6) D5 is done for the console runners: timers (templates only), recovery of dead runs and monitoring are in
  `docs/engine/PHASE_11_ENGINE.md` section 11. The forms of the modules do not read layouts yet; the same section says what it takes.
- Wiring Celery (ADR-001 D4) needs its own brief. A database-queue runner in service mode is enough for D16.
- Console migrate / backup / restore recorded as job runs (P11-C-06).
- Free analytics query (C-12), price and payroll tools: PHASE_10. Master-data editing: owning modules.
- Any live provider call in development, CI or staging: tests use only the fake provider.
- Shared registers (`CONFLICTS.md`, `RISKS.md` and others) are not edited; the coordinator merges at the formal start.
