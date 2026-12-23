# PHASE_11 step 11.5 — UI: part A (pages 36, 47) and part B (pages 42, 45) (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.5 UI, pages 36, 42, 45 and 47
COMMIT SHA: part A dc909ca (base 85bff40; WIP ea65dde); part B and rework 5f153b9 (WIP 0885fc9); second rework (section 16) PENDING_COMMIT_SHA
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: both parts are written and tested. No step status, PASS or Gate is claimed.
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
```

**Read sections 10 to 16 first; section 16 is the newest.** Sections 1 to 9 describe part A as delivered in dc909ca. Its logs, screenshots and fidelity
files were overwritten by the later run, so the counts and scores that hold today are in sections 13 and 14.

## 1. Summary (part A)

- Page 47 is new (`#/rules`). Page 36 (`#/ops`) keeps its PHASE_01 part and has the layout of the mockup.
- Fidelity is at least 95 % for both pages at all four sizes. Lowest: 97.2 % (page 36, 1180) and 96.3 % (page 47, 390).
- **As delivered nobody can open page 47**: its permissions do not exist before DEC-134. The page says so. Page 36 opens
  with the PHASE_01 permissions; retry and dead letters need the new ones.
- The API got one read operation and one field (section 3).

## 2. What the pages do

**Page 47**
- Lists every rule by family, with value, revision and state. Rules of other modules are read-only and link to their page
  where there is one (DEC-133). A family without a rule is empty; no sample value of the mockup is shown.
- For new rules: define a rule, write or change a draft (scope, inputs, formula from closed operators, effective date), add
  or change golden cases, submit, approve, reject, publish, difference to the current revision, simulation.
- Shows what a revision was tested with, read from the server, each case marked right or wrong.
- The author's approve, reject and publish buttons are disabled with the reason (DEC-111). The server refuses too.
- Master data is a list of links to the owning pages, not a second copy.

**Page 36**
- Measured parts as state words, queues, events, jobs with filters and progress, dead letters, and the PHASE_01 panels below.
- Safe cancel works as before. Force stop is visible, always disabled, with DEC-024.
- No percentage, CPU or memory figure is shown, because nothing measures them.

**Open decisions.** Rollback (DEC-135), job retry and dead-letter replay or discard (DEC-139), and publication of a rule whose own
decision is not approved stay visible. The answer reads «این اقدام منتظر تصمیم کارفرما است (DEC-…)» and «این خطا نیست». It is
a status, not an alert. DEC-136 is approved and is not listed as waiting.

## 3. Contract and backend additions (`docs/api/planned/phase-11.yaml` 0.6.0-unmerged)

| Addition | Why |
|---|---|
| `listRuleGoldenCases`: `GET /admin/rules/{rule_id}/revisions/{revision_id}/golden-cases`, `platform.rule.read` | closes the known gap; each case has its `passed` result, and a restored revision shows the cases that count for it |
| `Rule.in_review_count` (null for a module rule) | the card «در انتظار تأیید» without reading every revision |

Three backend tests. No migration, no permission key, no grant. `openapi-draft.yaml` and `CONTRACT_VERSION` are unchanged.

## 4. Fidelity (DEC-061 harness; `fidelity/BASELINE.md`, `logs/fidelity.txt`)

| Page | 1440 | 1180 | 768 | 390 | Lowest |
|---|---|---|---|---|---|
| 36 | 97.5 % | 97.2 % | 98.6 % | 98.6 % | 97.2 % |
| 47 | 98.5 % | 98.7 % | 98.8 % | 96.3 % | 96.3 % |

- Weights, thresholds and tolerances are unchanged. The structure part alone is lower (72 to 88 %),
  because the content differs from the sample rows.
- The scored regions are those of the mockup. Excluded, as for other pages: its demo rows and sample values. The PHASE_01
  panels, queues and dead letters lie below the mockup regions; the harness lists them as free.
- At 390 the panel «گیت تغییر پیکربندی» of page 47 sits lower than in the mockup (more rule families, longer text).
- **The other 30 pages were not scored again.** Pages 36 and 47 use their own synthetic viewer, so the others keep their menu.
  The run was made on a modified tree; a Gate needs a clean one.

## 5. Tests

| Group | Result | Log |
|---|---|---|
| New unit tests of both pages (16) with the PHASE_01 and PHASE_06 page tests (40) | 56 passed | `vitest.txt` |
| E2E of both pages, real stack | 7 passed, and 1 with the backend stopped | `e2e-phase11.txt` |
| E2E of PHASE_01 (its page 36 flow) | 10 passed, and 1 with the backend stopped | `e2e-phase01.txt` |
| PHASE_11 HTTP contract and flows, planned contract | 93 passed | `pytest-api-phase11.txt` |
| Route parity of the main contract | 1 passed | `pytest-route-parity.txt` |
| Type check, eslint, build, ruff, mypy, Django check, missing migrations, OpenAPI validation, fit CSS, secret scan (no history) | clean | the logs of the same name |

- E2E flow of page 47: the author defines a rule, is refused without a golden case, adds one and submits. A second person approves
  with MFA. Publication then waits for the invented DEC-999, and nothing has changed.
- Also covered: rollback, module rule, failed case, simulation in the queue, retry, replay, loading, error and stale states
  (simulated), keyboard, denied roles, axe on five views.
- 32 screenshots at four sizes, each with a check that the page is not wider than the screen: `screenshots/`.
- Synthetic only: the seeds create the permission rows and invented roles in the throw-away database. Published
  synthetic rules come from the database builders, because no gate lets one be published over HTTP.
- Skipped: full CI (DEC-083), migrations up/down (none changed), tests with private sources.
- `makemigrations --check` could not compare with a database (no development one here); it reports no change.
- Environment: Playwright 1.64.1 wants browser build 1248 and the container has 1243. A private link outside the repository
  points to 1243, and `--trace off` was added there. `[WebServer]` request lines were removed from the E2E and fidelity logs.

## 6. Gaps and risks

- **Simulations have no result yet.** No timer runs them, and the API has no list: after a reload the page forgets the number.
- The history of health is empty until DEC-142, so the event list is made of failed runs, the last audit check and failed logins.
- People are shown by a short id, not by name: the API gives ids only.
- «تغییر ناسازگار» counts the open family only. The list of revisions shows the newest 20.
- The filter «حفاظت‌شده» joins the newest 25 runs of each protected type; it has no further pages.
- An effective date starts at midnight, Tehran time. A draft keeps its exact time if the day is not changed.
- Rules for die codes, waste and time policy have no web page in their modules; the dossier says so.
- On a phone the jobs and rules tables scroll sideways inside their panel. The job controls are reached that way.
- Not tried in the browser: a scope of unit, line, product or style, rejection, discard. Rejection and scopes have no UI test at all.

## 7. Out of scope / proposed

- Part B: shared helpers are ready in `pages/phase11Shared.tsx`, `api/phase11.ts` and `lib/labels11.ts`.
- API: a list of simulations per revision, and names of the author and approver.
- A server timer for `run_rule_simulations`.

## 8. Questions

1. DEC-134: who gets the permissions of page 47?
2. Should the whole fidelity run (32 pages) be repeated before the Gate only, or already with part B?

## 9. Rollback

Revert the commits. There is no migration and no data.

## 10. Part B: what the pages do

**Page 42 (`#/parameters`)**, the existing page extended. The PHASE_01 parameter list is unchanged and stands below.
- Five forms only (DEC-136): customer, product, style, order, serial.
- Layout: create, draft from the current or the module fields, move by keyboard or mouse, place, access, mandatory or mandatory
  by condition, add and remove, save, preview with trial values, submit, approve, reject, publish, difference, history.
- Fields: define, label and options, publish. An author sees why he may not approve or publish; the owner is no exception.
- **Rollback of a layout and retirement of a field stay visible and wait for DEC-135** (section 11, REV-1175).
- The preview shows what the person himself may see, and names what stops the submission.

**Page 45 (`#/assistant`)**
- As delivered: «دستیار هوشمند خاموش است», waiting for the employer's decision on the provider (DEC-140). No question field, no
  sample conversation, answer or figure of the mockup. Without a permission of the assistant the page says that the
  state is not visible to this person and sends no request (REV-1183, section 16).
- Which data may leave (DEC-110), which never, and the 90 days (DEC-137) are always shown.
- Switched on (tested only with the scripted provider of the test environment): a question, the exact outbound text, confirmation
  or cancellation by the person, the answer with sources and trace, archive, notes.
- Switch, cost ceiling and taking a tool away: the owner alone. IT sees state and reason, with disabled buttons, also when it holds
  the permission. No amount is suggested in the ceiling form.
- After a cost stop everybody reads that the system stopped itself and that only the owner can turn it on again.
- Administration: use of 30 days, tools per role (a second person decides), who asked when, without any text.

## 11. Review items

| Issue | What changed |
|---|---|
| REV-1171 (P1) | The self-test reads the result of each part: all read, «N از M بخش خوانده نشد», or «اندازه‌گیری انجام نشد». The message is visible, and old cards get a stale mark. Test: full, partial, failed |
| REV-1172 | A list with a height limit says under it how many rows are in view («۵ از ۱۷ …»), counted in the browser. Parts of the system are sorted by state, unhealthy first. The CSS comment tells the truth. Larger least heights at 768 for the rules and the parts. Section 13 gives the scores without the limits |
| REV-1173 | The API names every author (`author_ids`); creator, editor and submitter see disabled buttons. Test: an editor who is not the creator |
| REV-1174 | `MEASURED_PHASES` contains 11; heading test; measured again |
| REV-1175 (P1) | `rollbackFormLayout` and `retireDynamicField` wait for DEC-135 in the same gate as `rollbackRule`: 409, contract marker, runtime document, UI text. Tests with the real registry: author and second person are both refused. If the answer is «two persons», `ROLLBACK_NEEDS_REVIEW` sends layouts to a second person as well; **a retirement would need a new step** |
| REV-1176 | (b) fixed: a name glued to an id the model invented is found (4,200 texts tested). (a) not fixed: figures on both sides of an id with only spaces between stay refused, because reading them apart would weaken REV-1165. The sentence in `step-4/REPORT.md` is corrected |
| REV-1177 | The rollback command of the ERD stops at `0060_dec015_matrix_v61` |

## 12. Contract and backend additions of part B (`phase-11.yaml` 0.8.0-unmerged)

| Addition | Why |
|---|---|
| `listFormLayoutFields`: `GET /admin/form-layouts/{layout_id}/fields`, `platform.config.layout.read` | names, types and options of the fields a layout may use; `previewFormLayout` stays as it was |
| `author_ids` on rule revisions, layout revisions and field options | the UI can tell every author, not only the creator |
| `listMyAiTools` also answers `state`, `stopped_by`, `blockers` | a user without administration rights learns why the assistant is off (small read-only function in `ai/gateway.py`) |
| DEC-135 markers on two operations | REV-1175 |

No migration, no permission key, no grant. `openapi-draft.yaml` and `CONTRACT_VERSION` are unchanged.

## 13. Fidelity (one enforced run of all 34 pages; `fidelity/BASELINE.md`, `logs/fidelity.txt`)

| Page | 1440 | 1180 | 768 | 390 | Lowest |
|---|---|---|---|---|---|
| 36 | 97.3 % | 97.1 % | 98.7 % | 98.5 % | 97.1 % |
| 42 | 96.7 % | 97.2 % | 98.2 % | 96.2 % | 96.2 % |
| 45 | 98.0 % | 98.6 % | 98.8 % | 98.6 % | 98.0 % |
| 47 | 98.2 % | 96.1 % | 96.4 % | 96.5 % | 96.1 % |
| lowest of the other 30 | 95.5 % (page 20) | 95.0 % (page 24) | 95.0 % (page 16) | 95.1 % (page 18) | 95.0 % (page 24) |

All 34 pages reach 95 % at every size. No older page is below it.

**The numbers of pages 36, 42 and 47 depend on height limits of long lists.** Without the limits:

| Page | 1440 | 1180 | 768 | 390 | Measured by |
|---|---|---|---|---|---|
| 36 | 88.5 % | 87.8 % | 89.3 % | 91.1 % | the reviewer; my repetition gives the same |
| 47 | 95.7 % | 96.1 % | 94.1 % | 93.8 % | the reviewer; my repetition gives the same |
| 42 | 96.7 % | 97.4 % | 98.2 % | 93.7 % | this step |
| 45 | 98.0 % | 98.6 % | 98.8 % | 98.6 % | this step; the page has no limit |

- Page 45 is scored as delivered (OFF). Excluded from the mockups: demo fields, values, the sample conversation.
- Weights, thresholds and tolerances are unchanged; no spec of an older page was touched.
- The run was made on a tree that is not committed yet (`BASELINE.md` names the files); a Gate needs a clean one.

## 14. Tests of the final state

| Group | Result | Log |
|---|---|---|
| Unit tests: pages 36, 42, 45, 47, PHASE_01 and PHASE_06 pages, fidelity scorer | 103 passed | `vitest.txt` |
| E2E of the four pages, real stack | 11 passed, and 1 with the backend stopped | `e2e-phase11.txt` |
| E2E of PHASE_01 | 10 passed, and 1 with the backend stopped | `e2e-phase01.txt` |
| PHASE_11 HTTP contract, flows, hardening, planned contract | 109 passed | `pytest-api-phase11.txt` |
| fields, rules, review, schema, races | 235 passed | `pytest-engine.txt` |
| assistant engine, filter, reviews, system ids | 1005 passed | `pytest-assistant.txt` |
| contracts and route parity | 5190 passed | `pytest-contracts.txt` |
| Type check, eslint, build, ruff, mypy, Django check, missing migrations, OpenAPI validation, fit CSS, secret scan (no history) | clean | the logs of the same name |

- After the last backend runs only two docstrings changed.
- E2E covers: field and layout with two people, author blocked, keyboard move, preview, rollback and retirement waiting; a wrong draft;
  the assistant off, owner and IT; on with the scripted provider: ceiling, tool for a role, confirmation, sources, note, cancel,
  cost stop, tool taken away; axe; four sizes.
- **ON is tested on a second, test-only server** (`e2e/phase11_fake_server.py`). It opens DEC-138 and DEC-140 in its own process,
  runs only on the throw-away database and makes no connection outside. The ordinary server of the suite stays closed.
- The screenshots folder was overwritten on purpose (`E2E_SCREENSHOT_OVERWRITE=1`).
- Skipped: full CI (DEC-083), migrations up/down (none changed), tests with private sources.

## 15. Gaps, risks and questions of part B

- **As delivered the new parts of page 42 are closed for everybody** until DEC-134 names who gets the permissions.
- DEC-136 says nobody publishes his own layout. The page blocks it. Added by the orchestrator after this
  round: the server refuses an author as **publisher** of a layout too, as it did as approver and as publisher of a field.
- The places of a form («مشخصات سفارش» …) are names of the UI only; the server accepts any key. No module form draws its
  fields from a layout yet, so a published layout changes no form today.
- A new conversation gets a date as its title. Unknown words in questions, titles and notes are replaced by «[نامشخص]» on the
  server; the page says so.
- «نوع تحلیل» only tells what the assistant can read. It adds nothing to the question.
- An automatic stop sends no message to the owner; he sees it on the page.
- People and roles appear as short id or code. The list of layout revisions shows the newest 20.
- Rejection of a layout and of a tool, REFERENCE fields, conditions («اجباری به شرط») and a ceiling per day have no browser test.
- Out of scope / proposed: use the layouts in the module forms; `run_ai_requests` as a service.

Questions: DEC-135 (one person or two, for rules, layouts and fields), DEC-134 (permissions), DEC-138 (notes), DEC-140 (provider).

## 16. Second rework: REV-1181 to REV-1184 (PENDING_COMMIT_SHA)

| Issue | What changed |
|---|---|
| REV-1181 (P1) | «هنوز هیچ فرمی از این چیدمان‌ها و فیلدها استفاده نمی‌کند.» is the line under the title of page 42. The dialogs for publishing and going back (layout) and for publishing and retiring (field) say it too, with «این کار فرم‌ها را تغییر نمی‌دهد». Corrected: «جاری» is now «آخرین منتشرشده»; "Field Permissions" says the forms do not read it yet; the texts on mandatory fields, preview, a form without a layout, creation and the page help. The sentence is one constant, `NOT_IN_FORMS`, to be removed when the forms read layouts |
| REV-1182 (P2) | `phase11_fake_server.py` refuses `DATABASE_URL`, an `ALEEKHAN_ENV` other than dev or test (also unset), and a missing marker. After `django.setup()` it asks the real connection for the database name and its comment. `scripts/e2e.sh` writes a random marker of the run as that comment. The gates are opened only after these checks |
| REV-1183 (P3) | Without a permission the page says «وضعیت دستیار برای شما دیده نمی‌شود», sends no request and names neither OFF nor DEC-140. No server change was needed. Found on the way: an OFF state without an open decision no longer names DEC-140 as its reason |
| REV-1184 (P3) | The refusal names DEC-111 (rules) and DEC-136 (layouts and fields); `publishFormLayoutRevision` says that an author is refused. The contract version stays 0.8.0-unmerged (text only) |

| Check | Result | Log |
|---|---|---|
| Unit tests (same six groups as section 14) | 105 passed | `vitest.txt` |
| E2E of pages 42 and 45, real stack | 4 passed, and 1 with the backend stopped | `e2e-pages-42-45.txt` |
| Refused cases of the test server (11), and `runserver_e2e` (5) | 16 passed | `pytest-fake-server-guard.txt` |
| PHASE_11 HTTP contract, flows, hardening, planned contract | 109 passed | `pytest-api-phase11.txt` |
| Contracts and route parity | 5190 passed | `pytest-contracts.txt` |
| Type check, eslint, build, ruff, mypy, OpenAPI validation, fit CSS, secret scan (no history) | clean | the logs of the same name |

Fidelity, enforced, own folder `fidelity-rework/` (`fidelity-42-45.txt`):

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 42 | 96.6 % | 97.2 % | 98.1 % | 96.1 % |
| 45 | 98.0 % | 98.6 % | 98.8 % | 98.6 % |

- These rows replace those of pages 42 and 45 in section 13. The other 32 pages were not measured again.
- As a separate box in the designer panel the sentence cost page 42 its score at 390 (93.5 %); therefore it is the line under the
  title, in place of the general description that stood there.
- Page 45 is scored as OFF for a person with permission; the text for a person without one is not scored.
- The E2E of pages 36 and 47 and of PHASE_01 was not repeated. `scripts/e2e.sh` serves every phase and now also writes the marker.
- `[WebServer]` lines were removed from the two saved browser logs.
- The tree was not committed during the runs. No migration, no permission, no change in backend code except one new test file.
