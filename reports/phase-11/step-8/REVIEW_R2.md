VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)

PHASE/STEP: PHASE_11 / 11.8 draft, round 2   COMMIT: `bab5d0d7` (diff `b01585a2..bab5d0d7`, PHASE_11 parts only)

No P0/P1. REV-1241, 1242, 1244 and 1245 are fixed; REV-1243 is fixed except for a restored copy of the same server (REV-1253).
**Condition:** at this commit two tests are red. Do not merge it or call it green before the PROVISIONAL row of DEC-144 is in `DECISION_LOG.csv` (REV-1251).

## Own runs (worktree at `bab5d0d7`)

| Run | Result |
|---|---|
| pytest: text keys, key copy, rules, registry state, API flows, planned contract | 236 passed, 2 failed (the two announced ones) |
| those two, the planned contract and the registry state, with a temporary PROVISIONAL row for DEC-144 | 44 passed |
| the way back (b): the DEC-144 line removed, no log row; rules, API flows, contract, registry | 108 passed, 3 failed: only the marker lists that section 13 tells to change |
| own simulation test with an order and two scopes (temporary, removed) | results in REV-1252 |
| `copy_ai_keys.py` on real directories, mount question replaced | results in REV-1253 |
| `ruff check`, `ruff format --check`, `mypy .`, `tsc`, eslint on `src/pages` and `src/lib` | clean |
| vitest `phase11.test.tsx`, `phase11b.test.tsx` | 65 passed |

Not rerun by me: full backend suite, restore drill, Playwright, fidelity, real mounts in this round (their logs were read). The employer cards themselves are not in the repository; I judged only how they are recorded.

**The two red tests.** The missing log row is the only cause: the assertions are `('N11-12', 'DEC-144') ... True is (None is not None)` and `{None} <= {'PROVISIONAL'}`, and both pass with the row. A row with another status would keep them red, as it should.

**Must the simulation limit be corrected now?** It does not block this round: no rule is published, no module uses the result, and the phase is not started. But it is more than the documented limit: the figure can also be **too low** (REV-1252). Correct the wording now, and the calculation before the first real rule is published and before 11.3 or 11.8 gets a formal PASS.

CHECKS:
- R01 ok — PHASE_11 code, its documents and reports; no migration, no permission, no grant.
- R02 ok, with REV-1251 — DEC-144 is called PROVISIONAL and "not answered" in the registry, contract, runtime, engine, security and report texts and on page 47. DEC-134 stays OPEN; only the approval of layouts is recorded.
- R03 ok — copy: an unreadable key is never replaced; two different keys of a month stop the run before anything is removed.
- R04 ok — order style > product > line > unit > factory proven for all five levels, published in mixed order; a specific version wins from its own start, not before.
- R05 ok — contract `0.13.0-unmerged`; `getEffectiveRule` marked `x-aleekhan-provisional-by`, `matched_scope` names the scope.
- R06 ok — rights unchanged; layout approval for `config_approver` and `owner_admin`, never an author, is documented as planned and not granted.
- R07 ok — page 47 shows the temporary order in the list, the version file and the editor (screenshot 1440 seen); older versions load on click, a failed page keeps the rows.
- R08 ok — no change to audit; the waiting reason of a question is computed and not stored.
- R09 ok — the order lives only in `rules/effective.py`.
- R10 ok — copy: exit code 1 for a missing or other `copy-id`, swapped first run, refused `chown`; a repeated first run then works.
- R11 ok, with REV-1252 — report numbers match the `dec144-*` and `r3-*` logs; the two red tests are stated openly.
- R12 ok — `copy-id` is random and no key material; no key or path in the outputs of the script.
- R13 ok, with REV-1252 — tests exist for REV-1242, 1243, 1245 and DEC-144; none has an order with two scopes in the simulation.
- R14 n/a — employer, at Gate time.

ISSUES:
- REV-1251 [P2] `control/decisions/DECISION_LOG.csv` — The default is active in the code, but its record is missing; DEC-068 asks for the record in the log. The last word in `DECISION_LOG.md:536` and in the addendum is "OPEN". — Repro: the two red tests. — Fix: add the row (status `PROVISIONAL`, card id, 12:44 and 14:47 UTC, option (a)) in csv and md and bring the status file in line through `status.py`, before or together with the merge; list it in the Gate packet. — Regression test: exists.
- REV-1252 [P2] `backend/platform_core/rules/simulation.py:256-268` (`_count`), text in `RuleDossier.tsx:322`, `PHASE_11_ENGINE.md:401`, `OPEN_ITEMS.md:87` — The simulation compares only with the same scope, but since DEC-144 (a) the lookup does not. Seen with one order and a factory version in force:
  (1) a style draft that needs a due date the order does not have: the order loses its result, **counted 0**;
  (2) a style draft with the same content as the factory version: nothing changes, counted 1;
  (3) a factory draft while the style has its own version: nothing changes, counted 1.
  The texts name only (3), and page 47 still promises «تعداد سفارش و سریالی که نتیجه متفاوت می‌گیرد». An approver can therefore read 0 although results disappear. — Fix: per record compare the version found today over all scopes with the one found if this version were in force. Until then say on the page and in both documents that the figure can be too high or too low when a rule has several scopes. — Regression test: required, all three cases.
- REV-1253 [P3] `ops/backup/copy_ai_keys.py` (`belong_together`), `docs/ops/BACKUP_RESTORE.md:306-310` — `copy-id` is copied with the key directory. A test server that was filled from the real key directory or its copy carries the same id. If a key is destroyed there and the real copy is mounted, the good key is deleted from the copy, exit code 0, no fault. The runbook says that `copy-id` recognises staging. — Repro: copy the directory, replace one key by its `.destroyed` file, run the script. — Fix: one line in the runbook: on any other machine delete `copy-id` first and never mount the real copy there; correct the claim. — Regression test: not required.
- REV-1254 [P3] `backend/platform_core/rules/effective.py:114-124` (`find`), `:63-94` (`Place`, `place_of`) — Two consequences of (a) are written nowhere. (a) A version for one style, once started, hides the factory version for good: there is no operation that ends a scope, only new versions or a rollback inside it. (b) `Place(style_id=...)` without the product skips the product version and answers the factory value without an error; `getEffectiveRule` takes one entity, so for a style it cannot see a line or unit version. — Fix: name (a) in OPEN_ITEMS and in the question to the employer; for (b) refuse a style without its product, or fill it in, before the first module uses a rule. — Regression test: required for (b).
- REV-1255 [P3] `docs/discovery/PHASE_11_DECISION_INPUTS.md:71-72` — "Publishing follows approving, as for rules" is an interpretation: the card and the log row speak of approving layouts only, while the Discovery table gives the owner `.publish` too. — Fix: mark it as our reading and confirm it with the rest of DEC-134. Also the comment in `simulation.py:278` ("or has two scopes here") is out of date. — Regression test: not required.

EMPLOYER ATTENTION:
- DEC-144 هنوز پاسخ شما را ندارد و فقط موقت اجرا شده است: اگر یک قانون برای کارخانه و برای یک استایل مقدار جدا داشته باشد، مقدار استایل به‌کار می‌رود. تأیید می‌کنید یا تغییر می‌دهید؟
- از DEC-134 فقط «چه کسی چیدمان را تأیید می‌کند» پاسخ دارد؛ بقیه باز است.
- این بررسی مشورتی است و هیچ گام یا Gate را تأیید نمی‌کند.
