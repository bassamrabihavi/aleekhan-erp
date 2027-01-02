# PHASE_11: open items (draft of 11.8)

PHASE_11 is not started. State of the decisions: `control/decisions/DECISION_LOG.csv` and `DECISIONS_ADDENDUM.csv`.
Full texts: `docs/discovery/PHASE_11_DECISION_INPUTS.md`.

## a. Decisions of the employer

«Default» = may the recommendation be used after 2 hours without an answer (DEC-068), always reversible and marked PROVISIONAL.

| Decision | Question | Options | Recommendation | Default |
|---|---|---|---|---|
| **DEC-134** (rest) | Who publishes a new field, besides `config_approver` also the owner? Which roles carry the rights? **PROVISIONAL (DEC-068 default, 2027-01-02 12:15 UTC):** who approves a layout, or the owner, also publishes it, never an author; the card «فرم جدید را چه کسی بعد از تأیید، برای همه فعال کند؟» is open since 10:05 UTC that day. The code works so already; with the other answer («فقط شما») only the owner would publish. **Answered:** rules (DEC-111) and, 2026-12-24 11:33 UTC, layouts: «نفر دوم یا شما», so `config_approver` or the owner, never an author; and, 2026-12-30 13:17 UTC with DEC-139, the owner and IT see page 36; and, 2027-01-02 07:20 UTC, the viewing managers keep the summary at its top, without the list of jobs and the buttons | (a) the table in Discovery section 9: new roles «rule editor» and «AI user». (b) as (a), and the owner may also publish fields, never his own. (c) existing roles only | (a) | yes; no user gets a role by it |
| **DEC-140** (P1 in the register; the discovery papers proposed P0) | Provider, account of the company, written terms, place of the data, cost ceiling, acceptance that it does not work without internet | needed from the employer, not a choice between options | none for the provider | **no** |
| **DEC-141** | May available capacity, machine downtime, GAP and later production status also be sent? | (a) not now, decide after the pilot of the assistant. (b) yes for those he names | (a) | **no** (data would leave the company) |
| **DEC-142** | After how many days is a health sample deleted? | a number of days | none | **no** |
| **First real rule** | Which rule, which values, which golden cases, from which source? | needed from the employer | none | **no** |

What each one opens:

| Decision | Closed until then |
|---|---|
| DEC-134 | nearly every page and operation (30 permissions nobody holds, also `retryJob`, `replayDeadLetter`, `discardDeadLetter`); values of a serial |
| DEC-140 | `createAiConversation`, `askAiQuestion`, `confirmAiQuestion`, `enableAiGateway`, `setAiBudget` |
| DEC-141 | the tools for these four kinds of data |
| DEC-142 | storing health samples; the live view works |

**Answered since the last draft:** DEC-138 (a), 2026-12-30 16:14 UTC: a suggestion is a note with a link to a page; nothing executes it. Our reading: which pages are in the list,
the link is optional, the person keeps the note himself, and a page closed to the reader shows its number without a link. Also our reading: the text of a note is kept unfiltered, because it is never sent, so it may hold a name or an amount the person typed. It works only when DEC-134 and DEC-140 are answered.
DEC-024 (a), 2026-12-30 16:15 UTC: safe stop only, so `requestJobForceCancel` refuses for good. Not on his card: a job that never reaches a safe point is ended by IT on the server.
DEC-139 (a), 2026-12-30 13:17 UTC: the owner and IT see page 36 and repeat, only the owner discards for good (a default since 2026-12-28).
«Housekeeping jobs only» was not on his card and is our reading. DEC-144 (a), 2026-12-27 05:09 UTC: the more specific rule applies (a default since 2026-12-24 14:44 UTC). His card named style and factory; product, line
and unit between them are our reading. To tell him before the first real rule: once a style has its own value, a new factory value never reaches it again, and no operation
ends the value of a style.

Smaller questions without a number, to be asked together with the decision named:

1. How is the owner told that the system stopped the assistant because of cost? (DEC-134; no message channel exists)
2. How does the owner name the users of the assistant: by role or by person? (DEC-134)
3. Does the month of the cost ceiling follow the Jalali or the Gregorian calendar? (DEC-140; both work)
4. **Answered 2027-01-02 07:25 UTC** (extension of DEC-139): «بله، حداکثر ۳ بار». The system repeats a housekeeping run that was cut off three times after the first run (two before); then it is shown as failed on page 36. Our reading: the waiting times of 5, 10 and 20 minutes, the 24 hours, and that a repeat by a person counts as one of the three.
5. DEC-135 speaks of the two people. Two conditions were built with it and not named by him: a version that is put back starts at its publication, and the golden cases of the
   original count for it.
6. A name made only of ordinary words («تولید جدید») is replaced also for a person who may not see customers. That shows that such a customer exists. Acceptable? (in the UAT)
7. Can a customer be recognised without his name? The employer looks at the synthetic examples in `step-7/logs/r18_outgoing_message_samples.txt`. (R-18)
8. **Answered 2027-01-02 07:20 UTC** (part of DEC-134): `management_viewer` keeps the summary of page 36, «بله، فقط خلاصه بالای صفحه». Held by tests. Our stricter reading, to tell him: «دکمه‌ها را نه» covers «اجرای خودآزمایی» too, and «فهرست کارها را نه» the periodic jobs: he sees how many need attention, not one line per job (the server does not send the lines, REV-1294).
9. Two older services have limits that end them without a safe point: the capacity calculation (45 minutes, 4 GB memory, slowed above two processors) and the sending of events
   (10 minutes). He chose «safe stop only» for jobs; these limits were not on that card. Keep them? They stay as they are until he answers. (beside DEC-024)
10. The Gate acceptance of PHASE_06, PHASE_07 and later PHASE_11 is never a default.

## b. Integration at the formal start, in this order

1. [ ] The employer accepts PHASE_06 and PHASE_07 and starts PHASE_11. Read `PHASE_11.md` and the Discovery again: PHASE_07 may have changed tables, roles and error codes.
2. [ ] Decisions: the rest of DEC-134; write the answers into `DECISION_LOG` and the registry `engine/rules.py`, one reviewed line each.
3. [ ] Migrations: renumber 1101 to 1104 after the last one of that day. Then change the dependency of the first one, the names in 1102, `engine/events.py`,
       `ops/backup/drill.sh`, `ops/backup/rollback_rehearsal.sh`, `ops/db/roles_check.sh`, `ops/db/grants.sql`, the migration tests of phases 03 to 06 and 11, `test_schema.py`,
       `test_phase06_matrix.py`, `docs/ops/ROLLBACK.md` 3g and `docs/ops/BACKUP_RESTORE.md` 12. Write `phase11_guards.txt` again. No database may keep the old numbers.
4. [ ] Permissions: a new version of the matrix by migration (30 keys, MFA flags, roles, grants as decided; the keys of page 36 without the flag «business approval», else IT can never use them), `docs/security/PERMISSION_MATRIX_DRAFT.md`.
       The test that nobody holds the permissions is then replaced by one for the decided table.
5. [ ] API: merge `docs/api/planned/phase-11.yaml` into `openapi-draft.yaml`, raise `CONTRACT_VERSION`, remove the word PROPOSED, simplify the route parity test, build the client types.
       Text only: `HealthDetail.jobs.housekeeping` in `openapi-draft.yaml` should say that the list is absent for a reader without `platform.ops.job.read` (REV-1294). It is optional there already, so the answer is valid as it is. The same sentence belongs in `docs/api/API_RUNTIME.md` section 12 (REV-1297).
6. [ ] Events: rows of PHASE_11 in `docs/integration/EVENT_CATALOGUE.md`; the golden event file with the new migration name.
7. [ ] ERD: move `docs/db/PHASE_11_ERD.md` into `docs/db/ERD.md`.
8. [ ] Registers: `CONFLICTS.md` (P11-C-01 to 17), `RISKS.md` (P11-R-01 to 23), `DECISION_LOG`, `docs/ui/MOCKUP_SIGNOFF.md` (pages 36, 42, 45, 47), `CHANGELOG.md`.
   These shared files still treat DEC-024 as open (checked on 7c93ecd9; none treats DEC-138 as open any more). They are changed at the integration, not before:

   | File | What is old |
   |---|---|
   | `docs/discovery/CONFLICTS.md` | C-25 and C-31 wait for DEC-024; C-34 names PHASE_11 for it |
   | `docs/discovery/STATE_TRANSITIONS.md` | lines 18, 55, 175 and 176: force kill «BLOCKED (DEC-024)», and the protected list waits for it |
   | `docs/api/openapi-draft.yaml` | text of the safe cancel (line 4145), list of protected types (31166), `out_of_scope_phase_01` (51068) |
   | `docs/discovery/DATA_TABLE.md` | rows Job and JobDefinition: the protected list waits for DEC-024 |
   | `docs/discovery/RISKS.md` | R-33 names DEC-024 as its open decision |
   | `docs/discovery/MOCK_UI_BINDING.md` | «توقف اجباری»: rejected in PHASE_01, DEC-024 in PHASE_11; now ruled out |
   | `docs/engine/ERROR_CODES.md` | `JOB_PROTECTED`: the list of DEC-024 comes in PHASE_11 |
   | `docs/engine/PHASE01_ENGINE.md` | force kill answers `RULE_NOT_APPROVED` (DEC-024), not approved |
   | `docs/security/PHASE_01_SECURITY_CHECKLIST.md` | 4.11: the same old answer |
   | `docs/db/ERD.md` | line 338 only cites DEC-024; probably nothing to change |
   | `handoff/11_PROJECT_MANAGEMENT/DECISION_REGISTER.csv` | DEC-024 PROPOSED; never edited, the decision log counts |

   DEC-024 as answered gives no list of protected jobs: no job is stopped by force, so the list only says which jobs have no safe stop either.
9. [ ] npm tools: part e.
10. [ ] Commit, then on the clean tree: full CI on one commit, fidelity of **all** pages, roles check, drill, rollback rehearsal, secret scan with history.
11. [ ] Golden tests with private sources on the machine that has them, for the first real rule.
12. [ ] Formal reviews of 11.1 to 11.8 as the loop demands. The reviews so far are advisory.
13. [ ] The final report from this draft; signed security checklist; `status.py test-add` for the UAT; Gate packet.

## c. For IT

| Before | What | Where |
|---|---|---|
| any real data | settings of the PostgreSQL server log; by default it can write values of refused statements | `docs/ops/JOB_MONITORING.md` |
| any real data | encryption of the disk and of the backup files. Field values and customer data are readable in a dump | `docs/ops/BACKUP_RESTORE.md` 3, 12 |
| the assistant is on | the key directory: own encrypted volume, no snapshot, mount check, one copy on a machine without dumps, made every hour by `ops/backup/copy_ai_keys.py`, and an alarm when that unit fails | `BACKUP_RESTORE.md` 12 |
| the assistant is on | one permitted outbound connection of the server, to one address; storage of the provider key | DEC-140 |
| use | install and enable the timers of `ops/systemd/` (templates only); an alarm receiver. Templates now run `job_status` and `outbox_status` every 5 minutes and end with an error, but they tell nobody | `JOB_MONITORING.md` |
| use | direct database connections (no pooler that shares sessions); a shared cache if there is more than one web server | `PHASE_11_ENGINE.md` 11, `PHASE_11_RUNTIME.md` |
| use | confirm the technical defaults: 30 questions an hour, 3 open, 6 calls, 60 s per call (`ai/policy.py`); 120, 10 and 30 requests a minute; leases, repeats, schedules | the same |
| after every restore | assistant off, retention run, tool permissions compared, cost compared with the provider, newer rules published again | `BACKUP_RESTORE.md` 12 |
| disposal of a disk | destroy the LUKS header or the disk: removing a key file does not overwrite its blocks | the same |

Windows was not tried for the key directory.

## d. Known technical limits

**Forms and rules**
- No form of a module reads a layout. A published layout changes no form today (`PHASE_11_ENGINE.md` 11).
- Forms of warehouse and production (06, 07), rules owned by them, and quality and cost rules (08, 10) are not built.
- A simulation counts orders and plan only. Reservations and production answer «not calculated». It compares, per record, the version that applies
  today with the one that would apply (REV-1252). It gives one figure: records that lose their result or get a first one are in it, but not shown apart. That needs another
  guard in migration 1102 (`phase11_simulation_guard`), two contract fields and the page. Versions of a line or unit, and rules that use the rule, are not judged.
  Published versions that have not started yet are left out too, so the figure can be too high or too low when one of them starts before the draft (REV-1261).
- A version for a style, product, line or unit, once started, hides the wider one there for good. No operation ends a scope (`PHASE_11_ENGINE.md` 13).
- `getEffectiveRule` takes one entity, so for a style it does not see a version of a line or unit.
- `scope_entity_id` tells a reader of rules whether a unit, line or product id exists.
- For a record made under an older layout, a duty is no longer stated if its condition reads a field retired since.

**Pages**
- Names of authors, approvers and publishers are shown only to a reader who may see users; everybody else sees short ids. The list of rules and the operations page show no names. «حفاظت‌شده» shows the newest 25 of each kind, at most 100.
- Page 42 at 768 px shows each parameter as a card: readable, but the page is long (32 parameters).
- Preview and effective layout offer the list of a status only. Customer, brand, class and order type have no options there; their list stays with the form and the permission of the module.
- Four later states of a serial (in production, delivered in part, delivered, closed) have no word on a page yet. In the preview three of them use the words of an order; «در حال تولید» is our wording.
- A user of the assistant sees how often he may send in a minute, but not how much of it he has used. The state of the cost ceiling is shown only with `ai.gateway.read`.
- A new conversation is titled with its date.
- Page 47 shows only the newest simulation of a version; the API lists all.
- Setting an event aside by the owner is covered by unit and API tests only; the browser test shows that IT is refused.
- Rules for die codes, waste and time policy have no web page in their own modules.

**Assistant**
- Never tried with a real provider. A real model behaves differently from the scripted one.
- A note is kept as written, also with names or amounts. Its writer can read it until the 90 days are over, even if he loses a right in the meantime.
- Misspelt customer names are not recognised; the person sees the text before it leaves and must confirm it.
- The filter is strict: lists of numbers, some harmless words and figures on both sides of an id are refused; many unknown words are flagged.
- Results of tools are not shown to the person before they are sent; they hold only fields of the approved list.
- Nobody can prove that a sentence repeats its source rightly. The page shows source and age.
- A plan without a committed version gives no answer (`NO_SOURCE`).
- Between two checks of a right, one message can still be on its way.
- The machine bottlenecks of the plan come from its 20 busiest resources, persons included and then left out. With many busy persons a busy machine can be missing, and the assistant is not told.
- To confirm a question whose key was destroyed (only after a restore) still answers 503 «try again», although it cannot work. A note answers 409 since REV-1292.
- A question asked while the key file of its month is damaged waits, and its page says why. If the file is not back within the queue timeout, it is closed as `QUEUE_TIMEOUT`.

**Operation**
- Nobody is told about a cost stop. A run that hangs but is alive is shown, and nothing in the program ends it (DEC-024: safe stop only).
- Dead runs of drawing, solver and BOM jobs are judged by their start time only (other modules).
- Migration, backup and restore leave no job run (P11-C-06), so page 36 does not show them.
- A row that cannot be deleted stops its own batch of the retention.
- In an old backup a text can be opened up to 31 days longer than its 90 days. `--key-lost` cannot tell a lost key from a volume that is not mounted;
  since REV-1233 a wrong declaration does no harm and can be repeated.
- The copy script was tested with directories and by the reviewer on local mounts, never on a server or a mount of another machine. The first run (`--first-run`) is done by hand, and again on a new server. The script refuses the copy on another machine (REV-1253); a clone that kept its machine id is not recognised.

**Speed** (measured, no target exists; `step-8/logs/r9-perf.json`; before: `step-7/logs/perf_phase11.json`)
- No page costs a further statement per row any more. The list of rules needs 40 for 50 rows (178 before) and took 46 ms (median; 199 before; another day, same kind of machine).
- The health view still needs 168 statements (209 before), because each housekeeping job is read with four. The list of forms reads one per form, at most five.
- One version of a rule or layout costs a few more statements for a reader of the names (rule: 36 before, 44 now).

## e. npm tool findings

`step-7/logs/dependency_and_secret_scan.log`. They concern build and test tools; **nothing of them is shipped to users** (shipped packages: 0 findings).

| Package | Severity | What | Fix |
|---|---|---|---|
| `vite` 8.3.0 to 8.3.6 (ours 8.3.4) | critical | code execution through a development server that is open to the network. Ours listens on 127.0.0.1 | 8.4.5, outside the stated range |
| `cross-spawn` 7.0.0 to 7.1.0 | critical | command injection **on Windows**; the work machine is Windows | `npm audit fix` |
| `parse5` 7.0.0 to 8.1.0 | high | denial of service by a prepared text | `npm audit fix` |
| `minimatch`, with 6 packages of `typescript-eslint` (ours 8.72.0) | moderate | denial of service | `typescript-eslint` 8.77.0, outside the stated range |
| `semver` | moderate | denial of service | `npm audit fix` |

Together 11: 2 critical, 1 high, 8 moderate. These files are shared by all phases, so the coordinator decides when. Until then: never start the development server with `--host`.

## f. In scope and buildable now: no result of 06 or 07 needed, no open decision

S = up to about 5 files, M = several modules with contract and tests, L = changes other modules.

**Done on 2026-12-24** (numbers of the first list): 1 Jalali time in the comparisons, 2 list of simulations, 6 missing tests, 9 ids in the log lines, 10 timer templates, 15 page 42 at 768 px, 5 older versions of rules and layouts and more of «حفاظت‌شده».
**Done on 2026-12-30:** 3 names on pages 42 and 47, only for readers who may see users; 4 fewer statements, same answers (`step-8/logs/r9-before-after.log`).
**Done on 2027-01-02:** 7 labels and options in the preview and the effective layout; 8 «حدهای استفاده شما» on page 45 (`GET /ai/limits`).
Evidence: `PHASE_REPORT_DRAFT.md` section 5. The rest keeps its number and is not started.

| # | Item | Size | Note |
|---|---|---|---|
| 11 | Migration, backup and restore commands recorded as job runs (P11-C-06) | M | there is no production backup job yet; shared operations code |
| 12 | Customer, product, style and order: the write path honours the layout and stores dynamic values in one transaction | L (each M) | changes PHASE_02 modules and their contract. **The code only:** who may read a layout waits for DEC-134 |
| 13 | npm tools (part e) | S to M | shared by all phases |
| 14 | Partial index for the hourly deletion of texts | S | only useful with many texts; changes migration 1101 |

No small item without a shared file or a migration is left. Number 12 is the only one that changes what a published layout does; it should wait until PHASE_06 no longer moves these files.

Buildable as code but **not** counted, because it waits for a decision or a Gate before use: tools for capacity and downtime (DEC-141), GAP (DEC-141 and PHASE_06),
health samples (DEC-142).
