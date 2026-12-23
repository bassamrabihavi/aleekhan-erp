# PHASE_11 step 11.5 — UI, part A: pages 36 and 47 (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.5 UI, part A (page 36 system health and jobs, page 47 rules and master data)
COMMIT SHA: PENDING_COMMIT_SHA (base 85bff40; WIP ea65dde)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: part A is written and tested. Part B (42, 45) is not started. No step status, PASS or Gate is claimed.
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
```

## 1. Summary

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

Revert the commit. There is no migration and no data.
