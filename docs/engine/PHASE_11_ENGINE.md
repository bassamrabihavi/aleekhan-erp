# PHASE_11 engine notes (11.3, integration 11.6)

Preparatory work: PHASE_11 is not formally started. No step status, PASS or Gate is claimed here.
Part A: rules, dynamic fields, form layouts (sections 4 to 6). Part B: monitoring, jobs, assistant (sections 8 to 10).

## 1. Modules

| Module | Content |
|---|---|
| `rules/expression.py` | checker and interpreter of the expression tree; pure, no database |
| `rules/lifecycle.py` | life of a revision, shared by rules and layouts |
| `rules/effective.py` | which rule applies at a time and place, its result, dependency checks |
| `rules/golden.py` | golden cases |
| `rules/registry.py` | the service operations of the registry |
| `rules/catalogue.py` | read-only list of the rules other modules own |
| `rules/simulation.py`, `rules/adapters.py` | impact on orders and plan |
| `rules/gates.py`, `rules/refusals.py` | gates and refusal codes, also used by fields and layouts |
| `params/form_fields.py` | the five forms and the fields their modules own |
| `params/fields.py` | options, publication, retirement of a dynamic field |
| `params/layouts.py` | layout revisions, effective layout, preview, mandatory fields |
| `params/field_values.py` | values of one record |
| `ops/health.py`, `ops/heartbeat.py` | queues, subsystems, stored samples; sign of life of the runners. Each figure is read once per answer; one queue reads only its own |
| `ops/liveness.py` | is the process of a run still alive (11.6) |
| `ops/assistant_health.py` | state of the assistant for the monitoring (11.6) |
| `ops/dead_letters.py` | list, replay, discard for a signed-in person, next to the console command |
| `jobs/retry.py`, `jobs/service.py` | retry of a housekeeping run; refused force stop |
| `jobs/recovery.py` | housekeeping runs whose process died (11.6) |
| `ai/policy.py` | closed list of tools, fields and technical limits |
| `ai/provider.py` | interface of a provider; the list of providers is empty |
| `ai/outbound.py`, `ai/vocabulary.py`, `ai/placeholders.py` | filter, ordinary words, placeholders |
| `ai/tools.py` | the only door to company data |
| `ai/budget.py`, `ai/gateway.py`, `ai/runner.py` | ceiling, switch, run of a question |
| `ai/conversations.py`, `ai/tool_policy.py`, `ai/proposals.py` | questions, tool permissions, notes |
| `ai/texts.py`, `ai/retention.py` | encryption and deletion of texts |
| `*/reads.py` in commercial, product_identity, planning, material | small read functions for the tools |

The HTTP views are in `api/phase11/` (`docs/api/PHASE_11_RUNTIME.md`). A view wraps a write in `run_idempotent`, like in
every other module.

## 2. Order of the checks in a write

1. Permission (403), fresh MFA if the permission is flagged (401).
2. Gate (409 `RULE_NOT_APPROVED`).
3. One unit of work: row locks (owner, then revision), version (412), state, authors, content, write, audit, event.

The unit of work takes the audit chain lock first, so two writes never run side by side. The loser of a race
decides on the committed result of the winner.

## 3. Gates

| Operation | Needs |
|---|---|
| create a rule | DEC-133: approved (a), gate open |
| approve, reject, publish a rule | DEC-111: approved, gate open |
| publish a rule, use its result | also the decision the rule names (`decision_id`) |
| roll a rule back | DEC-111 and DEC-135 (N11-3, the rest): approved, gate open, section 12 |
| two scopes of one rule fit one record | DEC-144 (N11-12): approved (a), the more specific scope wins, gate open, section 13 |
| publish or retire a field; approve, reject, publish, roll back a layout; write values | DEC-136 (N11-4): approved (a), gate open |
| roll back a layout; ask for, approve or reject the retirement of a field | also DEC-135, as above |
| write values of a serial | also DEC-134 (N11-1) |
| repeat a job; replay or discard a dead letter | DEC-139 (N11-8): **APPROVED** (a), gate open, section 14 |
| store health samples | DEC-142 (N11-11), a retention period |
| start a conversation, ask, confirm | DEC-137 (N11-6, open since 11.4) and DEC-140 (N11-9) |
| turn the assistant on | DEC-140 (N11-9) and DEC-137 (N11-6), then provider, retention days, ceiling, data key |
| set the ceiling and tariff | DEC-140 (N11-9) |
| approve a tool for a role | DEC-110: approved, gate open |
| use the stock tool | also `PHASE_06_GATE` |
| capacity, downtime, GAP, production tools | DEC-141 (N11-10): cannot be proposed or used |
| keep a suggestion as a note | DEC-138 (N11-7): approved (a), gate open, section 15 |

Without a gate: stop of the assistant, cancel, archive, dismiss, reject a question, revoke, take back a request to retire a field. They only take something away.
Stopping an assistant that is not on changes nothing; the attempt is audited without an event (11.4).

**Who moves the switch.** `gateway.enable` and `gateway.disable` need their permission **and** the role `owner_admin` (employer,
2026-12-23 08:14 UTC; `require_switch`). IT cannot stop it. A refusal for a missing permission or role is an audit row with outcome
`DENIED`, written in its own unit of work; inside another one no row could survive, so the API asks first.
A refused revocation is audited in the same way (`ai/owner_only.py`). `tool_policy.revoke` needs its permission **and** the role `owner_admin` as well (employer, 2026-12-23 11:04 UTC): revoking every
tool would have the effect of a stop.

Force stop has no gate either: the employer ruled it out (DEC-024, section 15), and there is no code behind it.

**Naming.** A closed gate answers `RULE_NOT_APPROVED` with the reason `GOVERNANCE_NOT_OPEN` and the number in `decision_id`.
`PROPOSAL_DECISION` in `rules/gates.py` maps each N11 item to its number; a test compares it with the decision log. A
condition without a number (`PHASE_06_GATE`) has no `decision_id`: the reason is `PROPOSAL_NOT_DECIDED`, and `errors[]`
names it: `{"field": "pending_proposal", "code": "PHASE_06_GATE"}`. No number is invented.

**Opening a gate** takes one reviewed line in `engine/rules.APPROVED_RULE_DECISIONS`. DEC-110, DEC-111, DEC-133,
DEC-136, DEC-137 (11.4), DEC-135 (11.6), DEC-144, DEC-139 and DEC-138 (11.8) are there, all with the label `APPROVED`. Every other gate is closed. The planned permissions do not exist either,
so every call ends with `ACCESS_DENIED`. (Exception: health, queues and the options of a field use permissions of PHASE_01.)

## 4. Rules

- **Expression.** JSON data, matched against a closed list of 19 operators. At most 32 levels, 500 nodes, 32 inputs.
- **Numbers.** `Decimal` with 60 digits in a private context, |x| < 10^18, no float. ROUND is half up, 0 to 6
  digits. A DECIMAL result is stored with 6 digits.
- **Units.** Labels that must be equal. Nothing is converted.
- **Run time.** A checked rule can fail only with `RULE_DIVISION_BY_ZERO` or `RULE_RESULT_OUT_OF_RANGE`.
- **Authors (DEC-111).** Creator, every editor, submitter and every writer of a golden case. None of them approves
  or publishes, the owner included.
- **Time.** A revision starts at `effective_from`, never before its publication. The revision before it stays in
  effect until then. A result names the revisions it used; the consumer stores them. Nothing is recomputed.
- **No rule in force** is a refusal, never a default.
- **Order of releases.** An older approved revision cannot be published after a later one of the same scope was
  released (`REVISION_OUTDATED`). That also holds after a rollback.
- **Rollback.** A new revision with the old content, IN_REVIEW. The version sent is the one of the rule, so a publication
  in between is noticed. Two people (section 12): the restored revision waits, the one in force stays, and it starts when it
  is published. There is no "take back"; the second person can reject it. If a newer revision is published while it waits,
  it can still be published afterwards, like every draft with a higher number.
- **Rule in a rule.** An input with the key of a registry rule is the result of that rule at the same time and place.
  Circles, types and units are checked at submission and again at publication.

## 5. Simulation

`request_simulation` stores the request; `run_simulation(id)` computes it. `manage.py run_rule_simulations`
calls the second and closes a run whose runner died (`RUN_STALE`: 30 minutes old **and** no living process, section 11). A closed run is not computed again.
The run is a read-only REPEATABLE READ transaction. For each record it takes the version that applies today over all scopes, and the one that
would apply if this revision were in force in its own scope, all else unchanged. Both come from the lookup of the modules
(`effective.choose`, section 13). It counts the orders or serials whose outcome differs, also those that lose their result (a needed value is missing)
and those that get a first one. Two scopes fit while DEC-144 is not applied: no result. The versions of a rule are read once, not per style.

Limits: one figure only, because the guard of migration 1102 allows no further field in `impacts`; an order names no line or unit, so versions for those
are left out; rules that use this rule are not judged. The figure is for the moment of the run, whatever the start time of the draft: published versions that
have not started yet are left out, so it can be too high or too low when one of them starts before the draft (REV-1261).

| Domain | Answer |
|---|---|
| ORDERS | open lines of unfinished orders: `order_type`, `order_date`, `order_line_due_date`, `order_line_quantity` |
| PLANNING | current commitments: the four above and `committed_date`, `commitment_firmness`, `commitment_status` |
| WAREHOUSE, PRODUCTION, QUALITY, COSTING | `NOT_AVAILABLE` with `NEEDS_PHASE_06`, `07`, `08`, `10` |

Other codes of `NOT_AVAILABLE`: `INPUT_NOT_PROVIDED`, `UNIT_NOT_COMPARABLE`, `SCOPE_NOT_PROVIDED`,
`USED_RULE_NOT_RESOLVED`. A domain the requester may not read is `DENIED`. A changed draft makes the run fail.

## 6. Fields and layouts

- **Narrow only.** A layout can hide a field or make it read-only. Rights come from the module and from the
  security class.
- **Security class.** S0 and S1 follow the value permission. S2 needs a grant whose cap names S2 or higher. S3 is
  not published. Audit rows hold values of S0 and S1 only.
- **Same answer.** Unknown, hidden and read-only fields all give `FIELD_NOT_EDITABLE`.
- **Old records.** A field is demanded only if every layout in force since the record was made demands it (`demanded`). A duty that
  was dropped and comes back later starts again.
- **Who approves (DEC-136).** The approver of a layout and the publisher of a field are no author: creator, editors and submitter count.
  The owner is no exception. A rollback also needs a second person, although its content was approved before (section 12). An S3 field is not
  published (design limit).
- **Retirement** is a request and a decision (section 12). The field stays in use until the approval. The approval is refused with
  `FIELD_MANDATORY_IN_USE` while a layout in force now or later demands the field, and with `FIELD_CONDITION_IN_USE` while a condition
  (`required_if`) of such a layout reads it: the condition would become undecidable and its duty would end without a word. The answer
  names form, revision and field. The request then stays open; the way out is a layout without that use, once it is in force. The
  database refuses the same (1102). A layout that names a retired field cannot be submitted, published or put back. A waiting request
  stops no publication; its approval is refused afterwards.
- **Effective layout.** Each field has label, type, options, required flag and order. The label of a module field is in
  `form_fields.py`; its choices stay with the form of the module.
- **`required_if`.** A BOOLEAN expression over other fields of the layout. Unknown means not demanded. A condition
  that names a field the person cannot see is not shown, but the server still checks it.
- **Mandatory module fields** must be in the layout and editable. The engine enforces dynamic fields only; a layout
  that makes an optional module field mandatory is shown, not enforced, until the module asks for it.
- **Orders** take values only while they are a DRAFT.

**Options of a module field** (`params/form_fields.py`, `Own.options`): the closed list of a status with its Persian words, for the preview and the effective layout. A test compares the codes with the
model, `frontend/src/formOptions.test.ts` the words with those of the pages. The four later states of a serial (`IN_PRODUCTION`, `PARTIALLY_DELIVERED`, `DELIVERED`, `CLOSED`) have no word on a page yet;
three use the words of an order and «در حال تولید» is ours. Whoever builds their page decides the words.

## 7. Database

1102 was changed in place: a restored revision whose start lies before its publication starts at the publication.
Without it variant (b) of N11-3 could never be published.

`platform_runner_heartbeat` no longer blocks the rollback of 1103: every runner pass writes a row, and it is operating
state, not evidence.

1101 was changed in place after review R1: `ck_ai_request_confirmed_first` (no question is queued, sent or answered without
`confirmed_at`), and `ck_ai_gateway_suspended_by` (a stop may have no person: the system stopped it).

## 8. Monitoring and jobs

- **Health.** A state, reason codes and the last success. What nothing measures is `UNKNOWN`. No percentage is shown.
- **Heartbeat.** One row per process. An open row that is silent for 30 minutes is `RUNNER_LOST` if its process is gone and
  `RUNNER_SLOW` if it is alive (section 11). A heartbeat that cannot be written never stops the runner.
- **Retry.** Only the housekeeping jobs, once per run, as a new run with `retry_of`. `run_housekeeping --queued`
  executes it. A person asks for it (owner or IT, DEC-139, section 14); the system does it only for a run whose process died (section 11). DXF, solver and BOM jobs are repeated in their modules (DEC-073).
- **Dead letters.** Permission and role are both needed: replay by owner or IT, discard by the owner.
- **Force stop (SEC-02).** `force_kill` always refuses. Every attempt leaves an audit row `DENIED` with the refusal,
  the state and whether the job is protected. Characters of the reason that cannot be stored become a
  question mark. It must not be wrapped in `run_idempotent`: that would roll the audit row
  back with the refusal. The function refuses to run inside a unit of work.

## 9. Assistant: one question

1. `ask` filters the text and stores two versions, encrypted: what was typed (names as placeholders) and exactly what
   would leave.
2. **The person confirms the exact text, for every question**, also when the filter changed nothing. The database refuses
   an unconfirmed question (`ck_ai_request_confirmed_first`). Nothing can be edited afterwards.
3. `run_ai_requests` reserves the most the question can cost and starts it, in one transaction.
4. The model asks for a tool or answers. Before each call, before an answer is read and before it is stored: gateway on,
   not cancelled, and the person still has the right to everything the tools returned.
5. End, sources and cost are stored in one transaction. A failed question is never sent again.

**What leaves:** fixed instructions, this question, the tools this person may use, results of this question. No title and
no earlier question.

**Filter.** Refused: contact data (text not kept), payroll, price, money and passwords, orders to the assistant, a
request for a change. One spelling is made of all letter forms, digits and invisible characters first.

| Typed | Person sees customers | Person does not |
|---|---|---|
| full customer or brand name, customer number | placeholder | marker |
| part of a name (also with an ending), name of several customers | marker | marker |
| ordinary word that is also part of a name | stays, flagged | stays, flagged |
| other ordinary word | stays | stays, flagged |
| unknown word | stays, flagged | marker |
| order or serial that is found | stays | stays |
| material code that is found | id of the material | id of the material |
| any code that is not found or not permitted | marker, `NOT_FOUND` | marker, `NOT_FOUND` |

**Numbers.** Digits are read together over any separator, over one short word («۰۹۱ و ۲۳۴») and when they are
spelled. Resolved codes, real dates and years are left out first. A date needs a four-digit year from 1390 to 1449 or
2010 to 2069.

Ordinary lists are recognised before digits are joined. Every figure in them counts for itself:

| Form | Example |
|---|---|
| clock times after "time", or two of them | «ساعت 14:30 تا 16:45» |
| weeks, lines, days of one or two digits after their word | «هفته 12 و 13 و 14 و 15» |
| quantities with a unit behind the last one; a range of two equally long ones | «2500 و 3600 متر», «80% و 95%» |
| serials, materials, products after their word, each judged alone | «سریال 7731 و 7732» |

The whole list must fit. A leading zero, a bare space, a slash or a dash between figures puts it back under the strict rule,
and so do neighbours that make a mobile number («912 و 345 و 6789»). A mobile number spread over a sentence is still found.

| The digits together | Result |
|---|---|
| phone, card or national number; 8 or more; 7 in several groups | refused, text not kept |
| groups of three with a comma, without a unit behind them | refused as an amount |
| one group after "serial", "material" or "product", or 14 digits | marker if it is not found |
| 4 or more in one group, without a unit | read as a code: marker if it is not found |
| 3 or more, other; a quantity with its unit (up to 5 digits) | stay, flagged |
| 1 or 2 | stay |
| 3 without a unit, for a person who may not see customers | marker: it can be the name of a customer |

**Answers.** A figure that a tool of this question returned passes. It is compared by value: 480 is the returned `480.000000`,
also rounded or with a thousands sign. It must stand for itself: one that is glued to other digits, or next to an unknown
group with a leading zero, is judged like any other digits.

Titles, notes and answers use the same number rule. A list such as "10, 20, 30, 40" looks like a phone number and is
refused.

**Flags** (`flagged_items`: `WORD` or `NUMBER`, and the text). The page asks "can this be a name or a number that must
not leave?". It never says that a customer exists. For a person who may not see customers the flags do not depend on the
customer list: every word that is more than grammar is flagged. Grammar words are never flagged.

**Tools.** Allowed only if all hold: own permission and record scope, an active tool permission of a role, tool
released. The call runs READ ONLY with a time limit. The result is built from the field list; a value that is not a
code, number or time, or that holds a part of a customer name, is withheld. A figure of a
person is dropped. The model may name only codes from the question or
from an earlier result.

| The model does | Result |
|---|---|
| asks for an unknown or not permitted tool | question ends: `REFUSED / TOOL_DENIED`, recorded |
| sends a wrong argument; the tool is slow or fails | gets an error word, may go on (6 calls at most) |
| answers without a source it really got | `REFUSED / NO_SOURCE` |
| answers with contact data, payroll, price, a link or a known name | `REFUSED / OUTPUT_BLOCKED`, text not stored |

**Rights at display.** The answer is sealed together with the permissions of its data. If the reader has lost one of them,
answer and sources are not shown (`answer_withheld`).

**Cost.** Upper bound = calls x (largest message in bytes + longest answer) x tariff. A call without a believable report
costs its upper bound. A report above the reservation cannot be true: the reservation is booked, the question fails with
`COST_REPORT_ABOVE_BOUND`, the use list counts it (`excess_count`), and the system stops the gateway
(`stopped_by = COST_REPORT`). A negative number of tokens, or 10^12 and more, does the same; its
figures are not booked and the audit says `IMPOSSIBLE`. Only the owner turns it on again (employer, 10:41 UTC: the
automatic stop stays and the owner is told). **Nothing tells him by itself yet.** There is the audit row, the event
`platform.ai_gateway.suspended` in the outbox and `stopped_by` on the status page. Since 11.6 the subsystem `ai_assistant` is `DOWN`
with `AI_GATEWAY_COST_STOP`, and `job_status` and `outbox_status` warn with the same code (exit 1 with `--fail-on warn`). No consumer
turns the event into a message, and the program has no notification channel.

**Ids and placeholders of the system.** Letters in a record id that the system knows in this question (resolved codes, tool results,
sources), or in a placeholder, are no money word (REV-1162). The text is judged twice: once without these ids, and once with a
space in their place, so a name, an amount or a phone number that is glued to an id or split by it is found (REV-1165). An id with a
Latin letter, a digit or «_» beside it is not left out in the first pass. In the title of a conversation, a glued name is taken off the id and
replaced like every name; the rest is refused. Any other id is judged as before.

**Stop.** Waiting questions are refused at once, each with its own audit row and event (11.6), a running one before its next step. A late answer is thrown away.

**Limits a user can read** (`ai/my_limits.py`, page 45): the values of `ai/policy.py`, the entered period of the texts and his own counts. `conversations.used` counts for the display and for the refusal,
so the two cannot differ. Changing a limit in `policy.py` changes the page; nothing is written twice. The state of the ceiling needs `ai.gateway.read`.
The 50 rows count **per list**: a tracking answer can have 50 versions and 50 events. Every list of every tool is cut by it, also the lines of the plan and the balances of a material, and the
assistant gets `more_rows_exist` when a list was cut (REV-1291). The machine bottlenecks are those among the 20 busiest resources of the plan, persons included; what falls outside these 20 is not marked.

## 10. Assistant: opening it later

- **Provider.** One reviewed entry in `provider.PROVIDERS`. The adapter must keep the time limit it gets, follow no
  redirect and call one configured address. The test that forbids network clients in the package must then name this one
  file.
- **Retention.** DEC-137: 90 days, read only by the user. The owner enters the days when he turns the assistant on
  (`gateway.enable(retention_days=...)`); only the approved value of `policy.RETENTION_DAYS` is taken. `run_ai_retention` (hourly timer, section 11) deletes older texts; state,
  tools, counts and cost stay. The key directory must exist before he turns it on.
- **Fake provider.** It is in `devtools`, and both its creation and every use check `ALEEKHAN_ENV = test`.
- **Known limits.** A misspelt name is not recognised: the person sees and confirms the text. For a person who may not see
  customers, a name made only of ordinary words is replaced, so its replacement shows that such a name exists.

## 11. Integration (11.6)

Timers, reason codes and what to do: `docs/ops/JOB_MONITORING.md`, "11.6 additions".

**Dead or slow.** A runner holds a PostgreSQL session lock from before a run is RUNNING until it has ended (`ops/liveness.owning`). The
lock disappears with the connection, so also after `kill -9`. A sweep only reads the locks. A run is dead if its time is over **and** its
lock is free; the state is checked again under the row lock. A run whose lock is held is never touched, however long it takes. It is
shown as `RUN_SLOW`. **Exception:** a process can lose its database session and live on; its locks are gone then. It takes them again at its next
checkpoint (`liveness.keep`: housekeeping batch, step of a question, sign of a runner). If the lease passes before that, the run is closed
and the runner shown as `RUNNER_LOST` although the process lives. There is no double effect: the process finds its run closed and stops. Nothing in the program ends it (DEC-024: safe stop only). This needs direct connections: a pooler that shares sessions would
break it (none is used).

| Run | A dead one ends as | Again? |
|---|---|---|
| housekeeping | `FAILED / RUN_STALE`, or `CANCELLED` if a stop was asked for | by the system: 3 repeats at most, so 4 runs, 5, 10 and 20 minutes after the end of the one before, each within 24 hours of it, not if a later run exists. Then it stays FAILED on page 36. A repeat by a person counts too |
| simulation | `FAILED / RUN_STALE` | no, the person asks again |
| question to the assistant | `FAILED / RUN_STALE`, the most it could cost is booked | never: it may have been sent |

- **No double effect.** A housekeeping job commits in batches and starts from what is left. `retry_of` is unique. A process that comes back
  after its run was closed cannot end it a second time.
- **One bad run does not stop the queue.** A dead run that cannot be closed is logged and counted in `failed` (exit code 1); the
  others are closed, and the retention still deletes the other texts (`liveness.each`). A repeat that is QUEUED for 15 minutes without a runner is taken by the next pass.
- **Assistant OFF.** `run_ai_requests` sends nothing and needs no provider, key or setting. It only closes what is dead.

**Retention (DEC-137).** Every batch is one transaction, so a pass goes on where a crash stopped it. It is watched by its result: a text
that is more than 3 hours over its time is `AI_TEXTS_OVERDUE`, whether or not a pass ran. It also works while the assistant is off.
A title lives as long as the newest question of its conversation.

**A key per month (11.7; DEC-137, employer 2026-12-24).** The texts of the assistant have keys of their own, not the data keys of the server
(those stay for MFA and files). `identity/key_store.py` keeps one file per key in `ALEEKHAN_AI_KEY_DIR`; `ai/text_keys.py` says which month
(UTC, `ai-YYYY-MM`) and when a new key may be made; `ai/texts.py` seals and opens; `ai/retention.destroy_keys` destroys.

- **Making.** A finished, synced temporary file gets its name by a hard link. So nobody sees half a key, an existing one is never
  replaced, and all processes that start together get the same one. A name that rows know but whose file is missing gets no new key.
  No new key at all while another month that the database knows (a row names it, or its destruction or loss is recorded) has no file in the directory,
  neither key nor `.destroyed` (`text_keys.absent`): an unmounted volume. The way on for a key that is lost for good is `run_ai_retention --key-lost`,
  final, by a named person (`owner_admin` or `it_ops`) and in the audit. The marker decides, not the record: a record without the marker was made on another directory.
- **Each month alone.** A damaged file, or a lost key of the present month, is counted (`key_store_failed`) and does not stop the other months. A key
  is read only when a living title needs it. Without an entered period (a database from before the first use) the approved 90 days count.
- **One key per row**, chosen when the row is made. An answer of the next month stays under it. A note has the key of its question (REV-1287); 409 when that key is gone for good (REV-1292).
- **Writer against destruction.** Every unit of work takes the audit chain lock first. A writer looks inside it whether its key is still
  there (`texts.hold`); the destruction asks the rows inside it. One of them sees the other.
- **Order at a destruction:** `.destroyed` file, key file, record, commit. A crash leaves a key that is gone without a record, never a
  record of a key that is still there. The next pass adds the record (`late: true`).
- **No key, no text:** a directory that is not there or not safe is `DEPENDENCY_UNAVAILABLE` (503); nothing is stored and the switch stays off.
  A question that waits while the directory fails keeps waiting (15 minutes, then `QUEUE_TIMEOUT`; the age is checked at the start of a pass and again when the question starts, REV-1290). A question whose key was destroyed ends as
  `FAILED / AI_TEXT_KEY_MISSING`, without a call and without cost. If the key goes while the provider works, the answer is thrown
  away and the cost booked.
- **A living title moves to the key of today** (`_reseal_titles`) before the key of its month is destroyed: batches of 500, rows locked, one
  audit row per batch with counts and key names, no event (nothing that anybody reads changes). Guard `phase11_ai_title_guard` (1102) allows for
  `platform_ai_conversation` only: title and `key_ref` together, both months, the new one later, title living before and after, no other
  column (except `updated_at`, `row_version`). A title that does not open is skipped and counted (`titles_closed`) and keeps its key. A note
  needs none of this: it is deleted with its question.

What IT must do, and what «destroyed» does not mean: `docs/ops/BACKUP_RESTORE.md`, section 12.

**Events.** Every type of the phase in `engine/events.py` is version 1 and in the golden file. `test_phase11_events.py` produces all of
them through the engine and checks: one event per change, next to its audit row, last event = state of the record, no free text. Two
effects had no event before 11.6: questions refused by a stop, and questions or conversations closed by the retention.
**The phase has no consumer**, so a repeated or late delivery changes nothing. The test fails when a consumer is added.

**Layouts in the forms of the modules: not built.** Today only the values of dynamic fields follow a layout
(`params/field_values.py`). It changes the modules, so it is described here only:

| Form | Page | Write in the module | Special |
|---|---|---|---|
| customer | `CustomersPage.tsx`, create | `master.create_customer`, `update_customer` | names are masked for some readers |
| product | `ProductsPage.tsx`, create | `master.create_product` | which fields apply depends on the product type |
| style | `ProductsPage.tsx`, style | `master.create_style` | category and name only |
| order | `OrdersPage.tsx`, wizard and edit | `commercial/orders.py`: `create_order`, `update_order` | only while DRAFT; the wizard has steps, so zones must be mapped to them |
| serial | `SerialCenterPage.tsx` | none, the page is read-only | values wait for DEC-134; needs a form first |

For each form: (1) the user may read the effective layout (a permission, DEC-134); (2) the page takes order, label and required flag
from it, and keeps its own controls; (3) the write of the module calls `layouts.demanded`, also for optional fields of the module;
(4) values of dynamic fields are stored in the transaction of the record, not in a second request; (5) the contract of the module
gets these values and the refusal; (6) the sentence `NOT_IN_FORMS` of page 42 goes away for this form.

## 12. Two people for going back and retiring (DEC-135), and the way back to one

**APPROVED (employer, 2026-12-24 08:23 UTC).** Applied as a default (DEC-068) on 2026-12-24, because the card got no answer in time, and confirmed by him the same day.

| Step | First person | Second person |
|---|---|---|
| put back a rule or a layout | `rollbackRule`, `rollbackFormLayout`: a new revision, IN_REVIEW | approves, then publishes, or rejects |
| retire a field | `retireDynamicField`: a request, PENDING; can take it back | `approveDynamicFieldRetirement` or `rejectDynamicFieldRetirement` |

The second person is never the one who asked, nor an author of the restored version, of the version it repeats, or of the field. The
owner is no exception. Persons are compared, not roles. The database holds the same rule (1104), whatever the program does,
and checks at commit that an approved request has retired its field.
All steps use the permissions that existed before (`...publish`, `...approve`); no key was added.

**Technical note: if the employer ever wants one person:**

1. `rules/gates.py`: `ROLLBACK_NEEDS_REVIEW = False` and `RETIREMENT_NEEDS_REVIEW = False`. A rollback is then published at once; the person
   who asks to retire a field may approve his own request.
2. A new small migration that drops the three triggers in `TWO_PEOPLE` of migration 1104 (its reverse creates them again). Table and requests stay.
3. The label in `engine/rules.py`, the markers in the contract, and the texts `TWO_PEOPLE`, `RESTORED_OWN` and `RestoreNote` in `phase11Shared.tsx`.

`test_the_way_back_to_one_person` runs steps 1 and 2 inside a transaction. Even then an author of a restored **rule** cannot publish it (DEC-111).
**To close the operations:** remove the DEC-135 line in `engine/rules.py`; the operations answer `RULE_NOT_APPROVED` again.

## 13. Which scope of a rule wins (DEC-144), and the way back

**APPROVED (employer, 2026-12-27 05:09 UTC).** Applied as a default (DEC-068) from 2026-12-24 14:44 UTC, because the card of 12:44 UTC got no answer in time, and confirmed by him.
His card named style and factory only; product, line and unit between them are our reading of the same principle (`PHASE_11_DECISION_INPUTS.md` N11-12).

A rule can have revisions for the factory, a unit, a line, a product and a style. If more than one fits a record, the most specific applies:
**style > product > line > unit > factory**. Only revisions in force at that time count, so a specific one takes over at its own start and never before. A unit fits only
itself, not the units below it. The order is in the program (`rules/effective.py`, `MOST_SPECIFIC_FIRST`), not in the database; every result names the revision it used.

Page 47 states the order in the list, in the file of a version and where a scope is chosen (`SCOPE_ORDER` in `phase11Shared.tsx`). No page shows the value of
`getEffectiveRule` itself, and no module uses a registry rule yet.

**A specific version stays.** Once a version for one style (product, line, unit) has started, the wider one no longer applies there. No operation ends a scope: there are only new
versions of it, or an earlier one put back inside it. To follow the factory value again, its content must be repeated for the style, at every change.

**A style alone, a line alone.** A caller that names only the style or the line gets the product or unit from the master data (`scopes_of`); an unknown one is refused.
`getEffectiveRule` takes one entity: for a style it cannot see a version of a line or unit.

**Technical note: if the employer ever wants something else**

| Later answer | What to do |
|---|---|
| stop and ask | remove the DEC-144 line in `engine/rules.py`: two fitting scopes answer `RULE_NOT_APPROVED` with `decision_id` DEC-144 again (`test_two_fitting_scopes_stop_without_the_decision`). Then the marker in the contract becomes `x-aleekhan-blocked-in-part-by`, and the notes of the page go |
| the more general one | turn `MOST_SPECIFIC_FIRST` round, with its tests, contract text and notes |

No data has to be changed for either of them. Results that were already stored keep the revision they name.


## 14. Failed jobs and events on page 36 (DEC-139, APPROVED), and the way back

**APPROVED (a)** by the employer on 2026-12-30 13:17 UTC: «شما و واحد IT», card text «هر دو می‌بینید و دوباره اجرا می‌کنید؛ کنار گذاشتن همیشگی فقط با شماست.»
It was a default (DEC-068) from 2026-12-28 on; the behaviour is the same. **Our reading, not on the card:** only housekeeping jobs are repeated here, the jobs of a module in
their own pages (DEC-073).

| Action | Who | What it does |
|---|---|---|
| `retryJob` | owner or IT | a new QUEUED run of a failed or cancelled **housekeeping** job, once per run. The runner `run_housekeeping --queued` executes it; without that timer it stays in the queue |
| `replayDeadLetter` | owner or IT | the event goes back to the queue of the dispatcher |
| `discardDeadLetter` | owner only | final: the event is never delivered |

All three need the permission **and** the role, a fresh MFA (role and MFA are checked in the code, also if the flag `mfa_step_up` of the permission is missing; the setting
`mfa_step_up_inside_network` counts as everywhere), a reason, the version of the record and an idempotency key; each success is in the audit. Refused: a protected job
(`JOB_PROTECTED`), a job that waits or runs, a run that was already repeated (`JOB_NOT_RETRYABLE`), a job of a module (`JOB_OWNED_BY_MODULE`, DEC-073).

**No permission was granted.** Until the matrix of DEC-134 gives them, the owner and IT get 403 too. In that matrix the three must not be marked «business approval»:
the policy never lets a technical role such as `it_ops` hold such a right (Discovery section 9 marks them MFA only).

**Extension of DEC-139: the system repeats by itself** (employer, 2027-01-02 07:25 UTC). Question: «اگر یک کار نگهداری سیستم نیمه‌کاره قطع شد، خودش دوباره اجرا شود؟». Chosen: «بله، حداکثر ۳ بار». Card text: «سیستم خودش تکرار می‌کند و اگر باز نشد، در صفحه ۳۶ ناموفق نشان داده می‌شود.»
It concerns a housekeeping run whose process died (section 11, `jobs/recovery.py`). Until then the limit was three runs, so two repeats; now it is three repeats after the first run.
**Our reading, not on the card:** the waiting times (5, 10, 20 minutes), the 24 hours, that a later run of the same job makes the repeat needless, that a run that ended with an error is not repeated by
the system, and that a repeat by a person counts towards the three: if somebody repeats once, the system repeats at most twice (REV-1295). The third repeat always fits: with a lease of 30 minutes the four runs and three pauses take about 2 hours 35 minutes, and the 24 hours count from the end of each run.
To go back: `MAX_REPEATS` in `jobs/recovery.py` (0 = never).

**The way back**

| Later answer | What to do |
|---|---|
| (b) server console only | remove the DEC-139 line in `engine/rules.py`: the three answer `RULE_NOT_APPROVED` with `decision_id` DEC-139 (`test_dec139_closed_again`); marker `x-aleekhan-blocked-by`; the notes of the page become `WaitingNote`. **A repeat that is already queued still runs** at the next pass of `run_housekeeping --queued`; to stop it, cancel the queued run (page 36, «پایان امن») before that pass |
| other people | `ALLOWED_ROLES` in `jobs/retry.py` and `ops/dead_letters.py`, with the matrix |

Runs that were repeated and events that were sent again or discarded stay as they are; the audit names who did it.

## 15. Suggestions as notes (DEC-138) and no force stop (DEC-024), both APPROVED 2026-12-30

**DEC-138 (a)**, 16:14 UTC: «یادداشت با لینک صفحه», card text «پیشنهاد فقط نوشته است؛ خود شخص با دسترسی خودش در صفحه اقدام می‌کند.»

- A note is a text of a person about his own answered question, with the number of a page if he wants. It executes nothing, creates no task, fills in no form and holds no address (`ai/proposals.py`).
- Pages come from the closed list `ai/pages.py`. Name and address are added at display, only for a page the reader may open then; otherwise he sees the number without a link. The web page follows
  only the address of its own menu. `frontend/src/notePages.test.ts` holds both lists equal.
- The text has the rules of every text of the assistant: the key of its question (not of the month in which the note is written, REV-1287), deleted with its question after 90 days, read by its user only, at most 4000 characters, audit without the text.
- **The filter of the questions does not touch a note** (since r11): a note never leaves the company, so it is kept as written. Proof: a message to the provider is made in one place,
  `ai/runner.py::_send`, from the instructions, the confirmed question, the offered tools and the results of this question's tools. No earlier question, title, answer or note is in it. Only `ai/proposals.py`
  opens notes, and only the three operations of the person call it. `test_phase11_notes.py` holds this (`test_only_the_notes_themselves_read_the_table_of_the_notes`, `test_a_note_is_in_nothing_that_is_sent`).
  If a person copies a note into a question, it is a question and passes the filter.
- **Consequence:** a note may hold a customer's name, an amount or a phone number that the person typed. It stays readable for him until the 90 days are over, also if he loses a right in the meantime.
- No migration: `target_page` was in the table already. The gateway stays OFF.

**Our reading, not on the card:** which pages are in the list (every numbered page of the menu except page 45 itself and «ثبت سفارش جدید», which opens a form); the link is optional; the person keeps
the note himself, the assistant writes none on its own; a page closed to the reader shows its number; the text of a note is kept unfiltered, so it may hold a name or an amount that the person typed.

**DEC-024 (a)**, 16:15 UTC: «نه، فقط توقف امن», card text «کار در نزدیک‌ترین نقطه امن می‌ایستد و داده نیمه‌کاره نمی‌ماند؛ شاید کمی طول بکشد.»

- `requestJobForceCancel` stays, refuses every job for good and audits each attempt (SEC-02). «پایان امن» is the only stop. There is no line in the registry, because there is nothing to open.
- **Consequence, not on the card:** a job that never reaches a checkpoint is ended by IT on the server, or not at all.
- **Still open:** the time and memory limits of the two older units `capacity-solves` and `outbox-dispatcher` (`docs/ops/JOB_MONITORING.md`) end a process without a safe point. They were not on the card.

**The way back**

| Later answer | What to do |
|---|---|
| no suggestions, or another form | remove the DEC-138 line in `engine/rules.py`: new notes answer `RULE_NOT_APPROVED` with DEC-138 again, existing ones stay readable until their 90 days are over. A prefilled task would be new work with its own right |
| force stop for some jobs | new work: control of processes, a state «needs recovery» and a second person. Nothing of it exists |
