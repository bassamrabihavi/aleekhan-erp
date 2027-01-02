# PHASE REPORT (DRAFT) — PHASE_11 AI, Rules & Administration

> **PHASE_11 is not started.** This draft describes preparatory work. It claims no phase status, no step status, no PASS and no Gate.
> The word PASS below is the text of a log or of an advisory review file, nothing more.
>
> **Before any of this can count, in this order:**
> 1. PHASE_06 and PHASE_07 are accepted at their Gates by the employer (PHASE_07 has not started).
> 2. The employer starts PHASE_11 formally.
> 3. Migrations 1101 to 1104 get their final numbers after the last migration of that day; contract, permissions and registers are merged (`OPEN_ITEMS.md` part b).
> 4. One full CI on one commit (DEC-083). It has never run with this work as the Gate candidate.
> 5. Golden tests with the private sources, on a machine that has them. None ran here, and none is defined for this phase yet; the first real rule needs one.
> 6. UI fidelity of all pages measured on the clean commit of that day. So far only pages 42 and 47 were measured on a clean tree, by the reviewer on `baf98513`; the pages changed a little since.

```
PROJECT: Aleekhan
PHASE: PHASE_11 (دستیار AI، قوانین پویا و مانیتورینگ)
COMMIT SHA: 909a3713 (last round, on top of 07a57d2e, which has the PHASE_06 branch up to migration 0064)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: PREPARATORY, not started. PARTIAL in the sense of the report schema
TIME OF REPORT (UTC): 2027-01-02
IMPLEMENTER: Claude Code (aleekhan-implementer); machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set)
SOURCE BASELINE: handoff v1.0, 03_PHASE_PLAN/PHASE_11.md; DECISION_LOG of 07a57d2e (DEC-138 and DEC-024 APPROVED); no private source read
```

Companions: `TRACE_MAP.md` (requirement to code, test, evidence), `OPEN_ITEMS.md` (decisions, integration, IT, limits), `UAT_HOWTO_FA.md`.

## 1. Purpose and acceptance IDs

- **Rules (page 47):** a catalogue of all rules. New rules are a closed expression tree with golden cases, a second person, publication, rollback and simulation.
- **Forms (page 42):** dynamic fields and layouts for customer, product, style, order and serial, with revisions and two people.
- **Operations (page 36):** health of the parts, queues, dead letters, retry. No force stop.
- **Assistant (page 45):** a read-only gateway with permissions per tool, an outbound filter, sources, a cost ceiling and an audit trail. **It is OFF, and no provider or network client exists.**

Acceptance: AI-01, AI-02 and SEC-02 have tests and evidence (`TRACE_MAP.md` section 3). AI-01 and AI-02 are proven with a scripted provider only.

**As delivered, almost all of it answers 403.** The 30 new permissions are proposals (DEC-134) and nobody holds them.

## 2. Actual changes

### Steps, commits, reviews (all reviews are advisory)

| Step | Commits | Review files and their verdict lines |
|---|---|---|
| 11.1 Discovery & Contract | 075ce5d, c02459e | `step-1/REVIEW.md` PASS |
| 11.2 Database | e64ed83d, 812c701, 9824794 | `step-2/REVIEW.md` PASS (round 2; round 1 REWORK) |
| 11.3 Engine | 49c4ece, 2b3d4f8, 33bb2e7, 4be3b1a, 44201f4 | `step-3/REVIEW.md` PASS (round 2; round 1 REWORK) |
| 11.4 API | 2a64445, 4a2b58d, dc909ca, bb17f71b | `step-4/REVIEW.md` PASS, `REVIEW_R2.md` PASS, `REVIEW_R3.md` **REWORK** (REV-1175..1177; fixed later, looked at in the reviews of 11.5) |
| 11.5 UI | 05f47751, 32d3df29, dc909ca, 5f153b9, f0c1a8c | `step-5/REVIEW_A.md` REWORK, `REVIEW.md` REWORK, `REVIEW_R3.md` PASS |
| 11.6 Integration | 7ff3578, e55b490, d5aa293 | `step-6/REVIEW.md` PASS, `REVIEW_R2.md` PASS |
| 11.7 Security & Ops | e4d0865, 485670a | `step-7/REVIEW.md` PASS |
| 11.7 monthly keys | 8e947cb, e67ada9, acb446f, bd570737, 79acd09 | `step-7/REVIEW_KEYS.md` REWORK (REV-1221..1226), `REVIEW_KEYS_R2.md` PASS with five new issues (REV-1231..1235) |
| 11.8 Report; REV-1231..1235, six small open items | 2ea06ab, c6cb96e0, baf98513, b01585a2 | `step-8/REVIEW_DRAFT.md` PASS with five new issues (REV-1241..1245); 1241 is fixed in b01585a2 |
| REV-1242..1245, part of DEC-134, older versions | abce904d | `step-8/REVIEW_R2.md` PASS with REV-1251..1255 |
| DEC-144 (a) as a default | f170ef1c | the same |
| REV-1252..1255 | 6ebbb524 | `step-8/REVIEW_R3.md` PASS with REV-1261..1263 (P3) |
| REV-1261..1263 | 45951b3d | `step-8/REVIEW_R4.md` PASS with REV-1271 (P2), 1272 and 1273 (P3) |
| DEC-144 approved, DEC-139 (a) as a default | 6f6c5cd2 | the same |
| REV-1271..1273, DEC-139 approved | 4cb9f688 | `step-8/REVIEW_R5.md` PASS with REV-1281, 1283, 1284 (P3) and 1282 (P2) |
| Merge of the PHASE_06 branch with migration 0064 | 5eec71a2, 014bb14b | the same |
| REV-1281..1284, decision log with DEC-139 approved | the commit after ef35f139 was merged, ce4c1180 | `step-8/REVIEW_R6.md` PASS with REV-1285 and 1286 (P3) |
| Names of people, fewer statements (`OPEN_ITEMS.md` part f, 3 and 4) | c595281d | the same |
| DEC-138 (a) and DEC-024 (a) | 7dd18a10 | `step-8/REVIEW_R7.md` PASS with REV-1287..1289 (P3) |
| Notes without the filter, REV-1285, REV-1286 | e58ba500 | the same |
| REV-1287..1289 (a note has the key of its question) | 58e1044c | `step-8/REVIEW_R8.md` PASS with REV-1290 (P2) and 1291..1293 (P3) |
| Labels and options in the preview; limits of a user (`OPEN_ITEMS.md` part f, 7 and 8) | 09bee24b | the same |
| REV-1290..1293, the viewing managers on page 36, three repeats by the system | 2b39a323 | `step-8/REVIEW_R9.md` PASS with REV-1294 (P2) and 1295, 1296 (P3) |
| REV-1294..1296 | 909a3713 | `step-8/REVIEW_R10.md` PASS with REV-1297 (P3, on the integration list) |

`step-5/REPORT.json` was written afterwards from its `REPORT.md`; it has no new claim.

The last round (909a3713):

- **REV-1294 (P2):** a reader without `platform.ops.job.read` (today only the viewing managers) no longer gets one line per housekeeping job, only the number that needs attention. The server leaves the list out of
  `GET /admin/health`, and the page would not show it either. This is our stricter reading of «فهرست کارها و دکمه‌ها را نه»; the card also says «مثل امروز». The list is optional in the contract of PHASE_01, so nothing
  changes there except a sentence at the integration (`OPEN_ITEMS.md` part b, 5). The states of the parts of the system stay, also «کارهای نگهداری» as one part.
- **REV-1295:** a test holds that a repeat by a person counts as one of the three; the rule is now named as our reading.
- **REV-1296:** the papers say what changed for the viewing managers, and page 36 tells them «شما به این فهرست دسترسی ندارید.» instead of «waiting for the decision».
- No migration, no permission. `api/phase01/ops_views.py` belongs to PHASE_01; one PHASE_01 page test now signs in with the right to read jobs.

The round before (`2b39a323`):

- **REV-1290 (P2):** the age of a question is checked again when it starts, before anything is reserved. Before, a question that got too old while others of the same pass ran was still sent.
- **REV-1291:** the limit of 50 rows is described as it works, per list. Lines of the plan and balances of a material are marked when they were cut, as orders and commitments were.
- **REV-1292:** a note on a question whose key was destroyed or declared lost answers 409. An absent or damaged file and an unusable directory stay 503.
- **REV-1293:** preview and effective layout read the published fields once.
- **Part of DEC-134** (card, 2027-01-02 07:20 UTC): the viewing managers keep the summary of page 36, without the list of jobs and the buttons. That was so already, except for the button of the self-test, which is now hidden for them; two tests hold it. DEC-134 stays OPEN.
- **Extension of DEC-139** (card, 2027-01-02 07:25 UTC): «بله، حداکثر ۳ بار». The system repeats a housekeeping run whose process died three times after the first run; before, the limit was three runs, so two repeats. The third waits 20 minutes
  (5 and 10 before it). Our reading: the waiting times and the 24 hours. Page 36 names no number and is unchanged.
- Contract 0.20.0. No migration, no permission. The gateway stays OFF. `planning/read_models.py` (PHASE_05) got an optional argument; the answer of its own page is byte-identical (`logs/r14-phase05_page_before_after.log`).

Before that (`09bee24b`):

- **Page 42:** the preview describes its fields itself (label, type, options), as the effective layout does; before, the page took the labels from a second list. Both now give the closed list of a status
  with its Persian words. A field the person may not see is absent, with its label. Customer, brand, class and order type stay without options.
  Our wording: «در حال تولید» for a serial in production; no page has a word for it yet.
- **Page 45:** «حدهای استفاده شما», from the new `GET /ai/limits` (`ai.assistant.use`, a proposal as before). It gives the values the program enforces and what the person himself has used, and says plainly that the
  assistant is off. No provider, price or amount. Whether the cost ceiling has room is shown only with `ai.gateway.read`; everybody else reads that it is not shown to him.
- Contract 0.19.0. No migration, no permission. The gateway stays OFF. One line of a comment in `ai/texts.py` was too long for ruff and was wrapped.

Before that (`e58ba500`):

- **Notes are kept as written.** The filter of the questions replaced unknown words in a note, although a note never leaves the company. It no longer touches notes; for questions, titles and answers it is
  unchanged. First shown from the code that no note can enter a message to the provider, now held by two tests (`PHASE_11_ENGINE.md` section 15). Line breaks are allowed. Key of the month, 90 days,
  own user only, audit without text, 4000 characters stay. Consequence: a note may hold a name or an amount, and its writer can read it until the end even if he loses a right. Contract 0.18.0.
- **REV-1285:** old status lines here and in `TRACE_MAP.md`. **REV-1286:** two regression tests in `test_phase11_stale_texts.py`; section 3g of the runbook now has the full name of the migration.
- Shared files that still treat DEC-024 as open are listed in `OPEN_ITEMS.md` part b, 8. No migration, no permission.

Before that (`7dd18a10`):

- **DEC-138 (a)** (card, 2026-12-30 16:14 UTC): a suggestion is a note with a link to a page, shown on page 45. Pages come from a closed list of 32 (`ai/pages.py`); only a page the person may open can be
  chosen, and the link disappears when he loses the right. It executes nothing, creates no task and holds no address. Text rules unchanged: key of the month, 90 days, own user only, filter (taken away from notes since), audit without text.
  **Our reading:** which pages are in the list, the link is optional, the person keeps the note himself, a closed page shows its number. Needs the assistant (DEC-140) and the permissions (DEC-134).
- **DEC-024 (a)** (card, 16:15 UTC): safe stop only. `requestJobForceCancel` refuses for good with its own reason, no longer «waiting for a decision». Page 36 says so. The limits of two older
  services were not on the card and stay an open question (`OPEN_ITEMS.md` part a, 9).
- No migration (the column for the page was there), no permission. Contract 0.17.0. The gateway stays OFF.

Before that (`c595281d`):

- **Names on pages 42 and 47:** author, approver, publisher, and who asks for and decides a retirement. Only for a reader who holds `platform.identity.user.read`
  for the whole factory, as in the user directory. For everybody else the answer has neither the name nor the property. Answers of a write never have it, because
  they are stored and shown again. A layout now shows its publisher too. No new permission; contract 0.16.0.
- **Fewer statements, same answers:** four lists and the tool list no longer read per row, health and queues read each figure once. Old and new code gave equal answers
  on the same data; counts are in section 5.
- **Side effect:** the queues and the health of the events no longer depend on the figures of imports, drawings, BOM and assistant. If one of those cannot be read, the events still are.

Before that (`4cb9f688`):

- **DEC-139 (a) is APPROVED** by the employer (card, 2026-12-30 13:17 UTC; a default since 2026-12-28): the owner and IT see page 36 and repeat, only the owner discards for good.
  «Housekeeping jobs only» was not on the card and is our reading. Page 36 no longer says «موقت». Nobody holds the permissions, so everybody still gets 403.
- **REV-1272:** retry, replay and discard ask for a fresh MFA in the code, also when the permission has no MFA flag.
- **REV-1271:** the rollback command in section 8 stops at `0064_dec011_style_time_groups`; before, it would also have taken back the approved DEC-011. **REV-1273:** outdated texts.

Before that (`6f6c5cd2`):

- **DEC-144 (a) is APPROVED** by the employer (card of 2026-12-27 05:09 UTC; default since 2026-12-24 14:44 UTC). The card named factory and style. The order of product, line and unit
  between them is our reading. Nothing in the calculation changed.
- DEC-139 (a) was applied as a default. Approved since, see above. Way back: `docs/engine/PHASE_11_ENGINE.md` section 14.
- **No permission was granted:** as delivered, owner and IT still get 403 on these three operations.
- **Gap closed:** the retry of a job asked for the permission only. It now asks for the role too, as the dead letters did.

Before that (`45951b3d`): page 47 and the documents say that the simulation leaves out published versions that have not started (REV-1261). `--first-run` stops when a key would leave
the copy by it, and the refusal points to the runbook (REV-1262). These reports are up to date after the merge; the time of the DEC-144 default is 14:44 UTC everywhere, as in
the decision log. It said 14:47 before (REV-1263).

Before that (`6ebbb524`):

- **Simulation (REV-1252):** for each order it compares the version that applies today over all scopes with the one that would apply. Before, it compared one scope only and could say
  0 although an order would lose its result. It gives one figure; losses and first results are in it, not apart. An apart figure needs a change of the guard in migration 1102.
- **Lookup (REV-1254):** a style brings its product and a line its unit. Written down: a value for one style hides the factory value there for good.
- **Copy of the keys (REV-1253):** refused on another machine that carries the same `copy-id`.
- **REV-1255:** «the same people also publish a layout» is marked as our reading. **REV-1251:** the log row of DEC-144 came with the merge `565a7f90`.

Before that (`f170ef1c`): DEC-144 (a) was built as a default (2026-12-24 14:44 UTC). When several scopes of one rule fit, the most specific applies. Approved since, see above.

Before that (`abce904d`):

- **Copy of the keys:** a file in the copy that cannot be read is no longer replaced (REV-1242). The key directory and its copy carry the same id, written once by hand
  (`--first-run`); without it, or with different keys of one month, nothing is changed (REV-1243). Tried on real local mounts too.
- **Damaged key:** the text says «فعلاً باز نمی‌شود», and a waiting question says why it waits (REV-1245).
- **Pages 36, 42, 47:** older versions of a rule or a layout can be read; «حفاظت‌شده» shows up to 100 runs of each kind.
- **DEC-134, a further part:** a new layout is approved by the configuration approver or the owner, never by its author. No grant is seeded.

Earlier (`c6cb96e0`):

- **Keys:** the hourly copy is a tested script, `ops/backup/copy_ai_keys.py`. An idle server whose key volume is not mounted is noticed.
  `--key-lost` needs a named person and has no dead end. A damaged key closes its own rows only. Details: `step-7/FOLLOWUP_KEYS.md`, round 3.
- **Page 47:** times in the comparison are Jalali, in Tehran time (page 42 too). The last simulation stays after a reload.
- **Page 42:** each parameter is a card at 641 to 1000 px.
- **Operations:** three more timer templates; log lines of a failed question or simulation carry its id.

### Database: temporary numbers, not merged

| Migration | Content | Reverse |
|---|---|---|
| `1101_phase11_schema` | tables, two extended PHASE_01 tables | yes, while no PHASE_11 data exists |
| `1102_phase11_db_guards` | functions, triggers | the same |
| `1103_phase11_seed_rollback_guard` | one row: the gateway, `OFF` | refused with `PHASE11_ROLLBACK_REFUSED` as soon as data exists |
| `1104_phase11_two_people` | retirement of a field by two people (DEC-135) | the same refusal |

They follow `0064_dec011_style_time_groups`. 1101 and 1102 were changed in place, so a database that already has them must be built again. ERD: `docs/db/PHASE_11_ERD.md`
(21 new tables, 2 extended). `ops/backup/phase11_guards.txt` names 373 guards. No permission, rule, field, limit or provider is seeded.

### API

- `docs/api/planned/phase-11.yaml`, version `0.20.0-unmerged`: **85 operations on 71 paths**, all routed; separate from `openapi-draft.yaml`. Behaviour: `docs/api/PHASE_11_RUNTIME.md`.
- 34 permissions are used; 4 exist since PHASE_01, 30 are proposals. No matrix migration.
- Closed until a decision: 5 operations (DEC-140), a part of another (DEC-134). `createAiActionProposal` is open by DEC-138; `retryJob`, `replayDeadLetter` and `discardDeadLetter` by DEC-139. `requestJobForceCancel` refuses for good (DEC-024). List: `OPEN_ITEMS.md` part a.

### Engine, runners and operations

- `backend/platform_core/rules/`, `params/`, `ops/`, `jobs/`, `ai/`, `identity/key_store.py`. Description: `docs/engine/PHASE_11_ENGINE.md`.
- Commands `run_rule_simulations`, `run_ai_requests`, `run_ai_retention`; timer templates in `ops/systemd/`. **Installed nowhere.**
- Every new event type is version 1. The phase has no consumer.

### UI

Pages 36 `#/ops`, 42 `#/parameters`, 45 `#/assistant`, 47 `#/rules`; Persian, right to left, four sizes.
**No form of a module reads a layout yet**, so a published layout changes no form today; page 42 says so.

## 3. Data integrity

- Published rules and layouts never change. Going back is a new revision (`test_phase11_rules.py::test_rollback_is_a_new_revision_from_now_on`).
- No author approves or publishes, the owner included. The database enforces it by person.
- Codes are text. A mandatory new field never makes an old record invalid.
- The assistant cannot write business data: its tools run in a `READ ONLY` transaction, and no writing function is imported.
- Its texts are sealed with a key per month. The key is destroyed 90 days after the month (DEC-137).
- All data in tests, screenshots and drills is synthetic.

## 4. Security evidence

`docs/security/PHASE_11_SECURITY_CHECKLIST.md` maps 23 threats to tests. Its signature rows are empty. Open there: R-18, R-19 and R-22 (employer),
readable field values and customer data in dumps, the log of the database server, the place of the keys, the disk (IT), and the npm tools.

| Check | Result | Log (`step-7/logs/`) |
|---|---|---|
| Deliberate faults, 11.7 | 15: 13 caught by a test, 2 held by a second layer | `deliberate_faults.log` |
| Deliberate faults, follow-up | 7 of 7 caught | `followup-deliberate_faults.log` |
| Deliberate faults, last round | 13 of 13 caught | `step-8/logs/r15-deliberate_faults.log` |
| Deliberate faults, `2b39a323` | 21 of 21 caught | `step-8/logs/r14-deliberate_faults.log` |
| Deliberate faults, `09bee24b` | 22 of 22 caught | `step-8/logs/r13-deliberate_faults.log` |
| Deliberate faults, `e58ba500` | 13 of 13 caught; number 5 (notes sent by a call that no search for words finds) is caught by the test that runs the questions | `step-8/logs/r11-deliberate_faults.log` |
| Deliberate faults, `7dd18a10` | 18 of 18 caught. The first run caught 16: number 8 (names read per note) was a real gap in the test, closed; number 18 was not run because of a mistake in the script. Both were run again (`r10-deliberate_faults_2.log`) | `step-8/logs/r10-deliberate_faults.log`, `step-8/logs/r10-deliberate_faults_2.log` |
| Deliberate faults, `c595281d` | 19: 18 caught by a test. One real gap (the class of a tool permission), closed by a new case and caught since. The first log says 17: its script did not recognise the message of number 19, run again | `step-8/logs/r9-deliberate_faults.log`, `step-8/logs/r9-deliberate_faults_2.log` |
| Deliberate faults, `4cb9f688` | 10 of 10 caught; the test for a session that never had an MFA was not in the first selection and was run after it (`r7-deliberate_faults_2.log`) | `step-8/logs/r7-deliberate_faults.log` |
| Deliberate faults, `6f6c5cd2` | 18 of 18 caught. The first run counted 16: its script misread the output of the two frontend cases; both were run again | `step-8/logs/r6-deliberate_faults.log`, `step-8/logs/r6-deliberate_faults_ui.log` |
| Deliberate faults, `45951b3d` | 4 of 4 caught | `step-8/logs/r5-deliberate_faults.log` |
| Deliberate faults, `6ebbb524` | 23 in the first run: 19 caught; the other four were gaps in the tests, closed, and caught since | `step-8/logs/r4-deliberate_faults.log`, `step-8/logs/r4-deliberate_faults_2.log` |
| Deliberate faults, DEC-144 | 18: 17 caught; one is caught only by a test that is red until the log has its row, shown in a copy that has the row | `step-8/logs/dec144-deliberate_faults.log` |
| Deliberate faults, `abce904d` | 25: 21 caught in the first run; two real gaps, closed by new test cases; one caught by a test that the first run had not selected; one held by a second layer | `step-8/logs/r3-deliberate_faults.log` |
| Deliberate faults, `c6cb96e0` | 35 in the first run: 32 caught; one real gap, closed by a new test and caught since; two held by a second layer, caught when both layers are taken away | `step-8/logs/r2-deliberate_faults.log` |
| Deliberate faults, monthly keys | 32 of 32, 23 of 23, 23 of 23 caught | `keys-deliberate_faults.log`, `keys-deliberate_faults_titles.log`, `keys-r2-deliberate_faults.log` |
| Roles of the database | 337 passed, 0 failed | `step-8/logs/r6-roles_check.log` |
| Shipped packages, known vulnerabilities | none on the day of the scan | `dependency_and_secret_scan.log` |
| Build and test tools (npm) | **11 findings: 2 critical, 1 high, 8 moderate; open** | the same |
| Secrets, with history (at 11.7) | 0 | the same |
| Secrets, files only | 0 | `step-8/logs/r15-secret_scan.log` |

## 5. Test evidence

**Last round (REV-1294..1296)**, on 07a57d2e plus its uncommitted changes, only what it touched. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Permissions, privacy, housekeeping, monitoring, events, contracts and API flows of PHASE_11 | 239 passed | `r15-pytest_phase11.log` |
| PHASE_01 (without its performance test), route parity, events between modules, monitoring | 5884 passed, 1 skipped (no virus scanner here) | `r15-pytest_phase01.log` |
| Frontend unit tests | 325 passed | `r15-frontend_unit.log` |
| Playwright: PHASE_11 pages 36 and 47, PHASE_01 | 20 passed, and 1 with the backend stopped | `r15-playwright.log` |
| ruff, format, mypy, makemigrations, tsc, eslint | clean | `r15-mypy.log` |

**The round before (REV-1290..1293, viewing managers, three repeats)**, on edb2c36d plus its uncommitted changes, only what it touched. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Assistant, notes, limits, monthly keys, statements, stale texts, schema | 1270 passed | `r14-pytest_assistant.log` |
| Rights, privacy, fields, rules, contracts, API flows, monitoring, housekeeping | 379 passed | `r14-pytest_api_rules.log` |
| Rights once more, after a change of one import in the test | 8 passed | `r14-pytest_permissions.log` |
| PHASE_05 (planning/read_models.py) | 341 passed, 3 deselected | `r14-pytest_phase05.log` |
| Answer of the PHASE_05 page, old and new code on the same rows (temporary test, not in the repository) | 1 passed, same bytes | `r14-phase05_page_before_after.log` |
| Frontend unit tests | 324 passed | `r14-frontend_unit.log` |
| Playwright page 45, before the change of the repeats (backend only) | 4 passed, and 1 with the backend stopped | `r14-playwright.log` |
| ruff, format, mypy, makemigrations, tsc, eslint | clean | `r14-mypy.log` |

**Before that (labels and options, limits of a user)**, on aaff7963 plus its uncommitted changes, only what it touched. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Limits of a user, notes, planned contract, HTTP flows, registry, races, rules, fields, authorization engine | 339 passed. The first run had 2 failures: a mistake in a new test, and the limits imported the module of the notes, which the test of the notes forbids; both corrected | `r13-pytest_rules_flows.log` |
| HTTP, events, integration, monitoring, drill checks, permissions, privacy, contracts, route parity | 5488 passed | `r13-pytest_api.log` |
| Limits, notes, both contract tests, fields again, after the last change in the program | 161 passed | `r13-pytest_limits_notes_contract.log` |
| Assistant, filter, keys, schema, statements | 1224 passed | `r13-pytest_assistant.log` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `r13-playwright.log` |
| Frontend unit tests | 323 passed | `r13-frontend_unit.log` |
| Fidelity of pages 42 and 45, enforced, modified tree | lowest 96.1 % | `r13-fidelity.md` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `r13-*.log` |

**Before that (notes as written, REV-1285, REV-1286)**, on 7c93ecd9 plus its uncommitted changes, only what it touched. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Notes, the two stale texts, assistant, filter, keys | 1141 passed | `r11-pytest_assistant.log` |
| Contract, HTTP flows, hardening, privacy, permissions, events, schema, statements, rules, registry, drill checks | 332 passed | `r11-pytest_contract_api.log` |
| Browser tests of page 45 | 2 passed, 1 with the server stopped. The first run had 1 failure: the test filled a field while it changed from text to list; the test was corrected | `r11-playwright.log` |
| Frontend unit tests | 319 passed | `r11-frontend_unit.log` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `r11-*.log` |

No test is red: the rows of DEC-138 and DEC-024 are in the decision log since 7c93ecd9.

**Before that (DEC-138, DEC-024)**, on 3ab6eafe plus its uncommitted changes, only what it touched. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Notes, rules, fields, planned contract, registry, HTTP flows, races, authorization engine | 311 passed, **3 failed**: two wait for the log rows (below); the third did not know DEC-138 in the registry, corrected | `r10-pytest_rules_flows.log` |
| Registry and notes again, after the correction | 34 passed | `r10-pytest_registry.log` |
| The two red tests with their files, in a temporary copy with both log rows | 93 passed | `r10-pytest_with_log_rows.log` |
| HTTP, events, integration, monitoring, drill, permissions, privacy, contracts, route parity | 5478 passed | `r10-pytest_api.log` |
| Assistant, keys, schema, statements, jobs, outbox, operations | 1281 passed | `r10-pytest_assistant_ops.log` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `r10-playwright.log` |
| Frontend unit tests | 319 passed | `r10-frontend_unit.log` |
| Restore drill | PASS, 55 checks | `r10-drill.log` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `r10-*.log` |

**Two tests were red until `control/decisions/DECISION_LOG.csv` said APPROVED for DEC-138 and DEC-024** (merged since):
`test_phase11_rules.py::test_the_numbers_of_the_proposals_are_those_of_the_decision_log` and
`test_api_contract_planned_phase11.py::test_blocked_operations_are_refused_and_decided_ones_are_logged`.

**Before that (names, fewer statements)**, on ce4c1180 plus its uncommitted changes, only what it touched. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| New: statements, equal answers, names for both kinds of reader | 9 passed | `r9-pytest_statements_names.log` |
| Rules, fields, planned contract, registry, HTTP flows, races, authorization engine | 255 passed. The first run had 2 failures: two tests compared the views with the contract and did not know the new optional names; corrected | `r9-pytest_rules_flows.log` |
| HTTP, events, integration, monitoring, drill, permissions, privacy, contracts, route parity | 5478 passed | `r9-pytest_api.log` |
| Contract, hardening, permissions, privacy, monitoring again, after the last change in the program | 130 passed | `r9-pytest_api_final.log` |
| Assistant, keys, PHASE_06 contract and engine services, jobs, outbox | 1318 passed | `r9-pytest_assistant_ops.log` |
| Performance; no target exists | 4 passed | `r9-perf.log`, `r9-perf.json` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `r9-playwright.log` |
| Frontend unit tests | 317 passed | `r9-frontend_unit.log` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `r9-*.log` |

Statements before and after, the old code (`ce4c1180`) and the new one on the same rows of one database. The answers were equal in every line; times and ages of the
reading itself were left out of the comparison (`r9-before-after.log`; the comparing script is not in the repository):

| Page | Rows | Before | After |
|---|---|---|---|
| Rules | 50 | 152 | 20 |
| Versions of a rule | 11 | 29 | 17 |
| Questions of a conversation | 25 | 313 | 25 |
| Dead letters | 30 | 44 | 15 |
| Tools (administrator / user) | 10 | 73 / 61 | 37 / 31 |
| Queues / one queue | 6 / 1 | 107 / 107 | 49 / 24 |
| Health of the parts | 20 | 216 | 148 |

**Before that (REV-1271..1273, DEC-139 approved)**, on 4ce59a59 plus its uncommitted changes, only what it touched. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Rules, planned contract, registry, HTTP flows, races, authorization engine | 199 passed, **2 failed** (they wait for the log row, see below) | `r7-pytest_rules.log` |
| The same two with their files, in a temporary copy that has the row | 112 passed | `r7-pytest_with_log_row.log` |
| HTTP, events, integration, monitoring, permissions, contracts, route parity | 5418 passed | `r7-pytest_api.log` |
| Contract and engine services of PHASE_06, monitoring, jobs, outbox | 209 passed | `r7-pytest_phase01_06.log` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `r7-playwright.log` |
| Frontend unit tests | 311 passed | `r7-frontend_unit.log` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `r7-*.log` |

**Two tests were red until the decision log said APPROVED for DEC-139 (merged since):**
`test_phase11_rules.py::test_the_numbers_of_the_proposals_are_those_of_the_decision_log` and
`test_api_contract_planned_phase11.py::test_blocked_operations_are_refused_and_decided_ones_are_logged`.

**Before that (DEC-144 approved, DEC-139 default)**, on 08467f25 plus its uncommitted changes. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Rules, expression, planned contract, registry, HTTP flows, races, copy of the keys | 267 passed, **2 failed** (they waited for the log rows, merged since in a544b55f) | `r6-pytest_rules.log` |
| The same two with their files, in a temporary copy that has both rows | 112 passed | `r6-pytest_with_log_rows.log` |
| HTTP, events, integration, permissions, contracts, route parity | 5417 passed, **1 failed** (it still counted 10 closed operations; now 7, corrected) | `r6-pytest_api.log` |
| That file again | 42 passed | `r6-pytest_contract_final.log` |
| Contract and engine services of PHASE_06, monitoring, jobs, outbox | 209 passed | `r6-pytest_phase06.log` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `r6-playwright.log` |
| Frontend unit tests | 311 passed | `r6-frontend_unit.log` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `r6-*.log` |

**Before that (REV-1261..1263)**, on 63d978ea plus its uncommitted changes. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Copy of the keys, rules, registry, planned contract, permissions | 131 passed | `r5-pytest.log` |
| Frontend unit tests | 294 passed | `r5-frontend_unit.log` |
| ruff, format, mypy, type check, eslint, secrets (files) | clean | `r5-*.log` |

**Before that (REV-1252..1255)**, on 031ab334 plus its uncommitted changes. Logs: `step-8/logs/`.

| Group | Result | Log |
|---|---|---|
| Rules, expression, planned contract, registry, HTTP flows, copy of the keys, races | 253 passed, **2 failed** (they waited for the first log row of DEC-144) | `r4-pytest_rules.log` |
| Rules and copy of the keys again, after the last test cases | 80 passed, **1 failed** (one of these two) | `r4-pytest_rules_final.log` |
| HTTP, events, integration, monitoring, drill, permissions, privacy, contracts, route parity | 5406 passed | `r4-pytest_api.log` |
| Queries of a simulation with 1 and with 5 styles | before 86 and 98, now 83 and 83 | `r4-queries_before.log`, `r4-queries_after.log` |
| Performance, 3001 orders, one style | 51 queries before and now; no target exists | `r4-perf_before.log`, `r4-perf_after.log` |
| Copy of the keys on real tmpfs mounts, second machine id | as expected | `r4-key_copy_real_mounts.log` |
| Restore drill | PASS, 55 checks | `r4-drill.log` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `r4-playwright.log` |
| Frontend unit tests | 290 passed | `r4-frontend_unit.log` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `r4-*.log` |

**The round of DEC-144**, on 62d72dac plus its uncommitted changes:

| Group | Result | Log |
|---|---|---|
| Rules, expression, planned contract, registry, HTTP flows | 193 passed, **2 failed** (below) | `dec144-pytest_rules.log` |
| HTTP, events, integration, drill, permissions, privacy, contracts, route parity | 5371 passed | `dec144-pytest_api.log` |
| The two red tests and the registry, in a copy of the tree with the missing log row | 44 passed | `dec144-pytest_with_log_row.log` |
| Restore drill | PASS, 55 checks | `dec144-drill.log` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `dec144-playwright.log` |
| Frontend unit tests | 290 passed | `dec144-frontend_unit.log` |
| ruff, format, mypy, missing migrations, type check, eslint, secrets (files) | clean | `dec144-*.log` |

Two tests were red in both rounds because the row of DEC-144 was not yet in `control/decisions/DECISION_LOG.csv`; they compare the program with that log:
`test_phase11_rules.py::test_the_numbers_of_the_proposals_are_those_of_the_decision_log` and
`test_api_contract_planned_phase11.py::test_blocked_operations_are_refused_and_decided_ones_are_logged`.

**Before that** (`abce904d`) covers what it touched, on b01585a2 plus its uncommitted changes:

| Group | Result | Log |
|---|---|---|
| Assistant, keys, copy of the keys, schema of the phase | 1255 passed | `r3-pytest_assistant_keys.log`; the copy again with one case more, 30 passed: `r3-pytest_key_copy.log` |
| HTTP, events, integration, monitoring, drill, permissions, privacy | 177 passed | `r3-pytest_api.log` |
| Contracts, route parity, rules, fields | 5374 passed | `r3-pytest_contracts_rules.log` |
| Copy of the keys on real tmpfs mounts of one machine, 9 cases | as expected | `r3-key_copy_real_mounts.log` |
| Browser tests of the four pages | 13 passed, 1 with the server stopped | `r3-playwright.log` |
| Frontend unit tests | 289 passed | `r3-frontend_unit.log` |
| Restore drill | PASS, 55 checks | `r3-drill.log`, `r3-drill_report.json` |
| ruff, format, mypy, missing migrations, type check, eslint | clean | `r3-ruff_check.log`, `r3-ruff_format.log`, `r3-mypy.log`, `r3-makemigrations.log`, `r3-frontend_typecheck.log`, `r3-frontend_eslint.log` |

From c6cb96e0, not repeated: races, expression, migrations and related tests of other phases, 398 passed and 1 skipped (`r2-pytest_engine.log`), the
migration tests in `r2-pytest_api.log`, and the roles check (`r2-roles_check.log`).

Rollback rehearsal A to M: run again on ce4c1180 after the merge of migration 0064, PASS, 105 checks (`r8-rollback_rehearsal_ce4c1180.txt`); no migration of this phase changed since. The runs before it:
`step-7/logs/keys-r2-rollback_rehearsal.log` and `keys-r2-perf.log` (performance; the newest is `r9-perf.log`).

Earlier runs are in the step reports. They are not added up here, because the groups overlap.

**Not run:** full CI; tests with private sources; a real provider; a real server, timer or mount; Windows; several web servers.

## 6. Demo / UI snapshots

- All four pages: `step-8/screenshots/`; 36 as a viewing manager sees it (`phase11-page36-manager-*`) taken in the last round, the others in earlier ones. The sets of pages 36 and 45 in step-5 are outdated: `page36-replay-waiting` shows the closed gate. The sets in step-5 and step-6 still show the notice «قاعده موقت» of DEC-135, which was removed.

| Page | 1440 | 1180 | 768 | 390 | Source |
|---|---|---|---|---|---|
| 36 | 97.3 | 97.1 | 98.7 | 98.5 | `step-8/logs/r15-fidelity-36.md` |
| 42 | 96.7 | 97.2 | 98.1 | 96.1 | `step-8/logs/r13-fidelity.md` |
| 45 | 98.2 | 99.0 | 98.8 | 98.7 | `step-8/logs/r14-fidelity-45.md` |
| 47 | 98.2 | 96.1 | 96.4 | 96.5 | `step-8/logs/r9-fidelity.md` |
All are above 95 %, but **they are not a Gate baseline**: the tree had uncommitted files. The reviewer measured pages 42 (96.6, 97.2, 98.1, 96.1) and 47 (98.2, 96.1, 96.4, 96.5) on the clean commit
`baf98513` (`REVIEW_DRAFT.md`). Pages 36, 42 and 47 also depend on long lists scrolling inside a fixed
height. Without that limit pages 36 (87.8 to 91.1) and partly 42 and 47 fall below 95 % (`step-5/REPORT.md`).

## 7. Issues, conflicts and decisions

- 17 conflicts, P11-C-01 to P11-C-17: `docs/discovery/PHASE_11_DISCOVERY.md` section 4. Still open: C-06 (migration, backup and restore leave no job run). C-04 and C-11 are settled by DEC-024 and DEC-138.
- Answered: DEC-023 in part, DEC-024, 110, 111, 133, 135, 136, 137, 138, 139, 144, and three parts of DEC-134: the switch of the assistant for the owner only, the approval of layouts, page 36 for the owner and IT.
- Open: DEC-134 (rest), 140, 141, 142, the limits of two older services (no number), and the values of the first real rule. `OPEN_ITEMS.md` part a. DEC-140 is P1 in the register; the discovery papers proposed P0.

## 8. Rollback

- Not merged, so today: revert the commits of the phase and build test databases again.
- After a merge and before use: `migrate platform_core 0064_dec011_style_time_groups` (or the migration before the renumbered first one).
- With data in the tables the migrations refuse to go back. What helps instead is in `docs/ops/ROLLBACK.md`, section 3g: put a rule or layout back, turn the assistant off, roll back the code only, restore.

## 9. Review request

An advisory review of the last round (REV-1294..1296): does each row of `TRACE_MAP.md` say the truth, is anything missing from `OPEN_ITEMS.md`? No Gate review is asked for.

## 10. Next step

None inside the phase until the six conditions at the top. What could still be built before that is in `OPEN_ITEMS.md` part f.
