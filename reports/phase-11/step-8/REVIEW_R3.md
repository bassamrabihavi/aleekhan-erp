VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)

PHASE/STEP: PHASE_11 / 11.8 draft, round 3   COMMIT: `565a7f90` (code in `6ebbb524`; only the fixes of REV-1251..1255)

No P0/P1/P2. REV-1251..1255 are fixed. The condition of `REVIEW_R2.md` is met: DEC-144 is logged as PROVISIONAL and the two red tests pass. Three new P3.

## Own runs

| Run | Result |
|---|---|
| pytest: rules, fields, key copy, registry state, API flows, planned contract, engine races | 226 passed; the 4 performance tests are deselected by default and were not run |
| own simulation tests (temporary, removed) | 4 passed, figures below |
| `copy_ai_keys.py`, real directories, mount question and machine id replaced | below |
| `ruff check`, `ruff format --check`, `mypy .`, `tsc` | clean |
| vitest `phase11.test.tsx`, `phase11b.test.tsx` | 65 passed |

Not rerun: full backend suite, drill, Playwright, fidelity, performance, real mounts.

**Simulation, quantity 10, factory limit 5 in force**

| Draft | Before | Now | Right |
|---|---|---|---|
| style, needs a due date the order lacks | 0 | 1 | yes |
| style, same content as the factory version | 1 | 0 | yes |
| factory, the style has its own version | 1 | 0 | yes |
| factory, 4 orders of 4 styles; then 2 of the styles get their own version | - | 4, then 2 | yes |
| gate of DEC-144 closed: factory draft with those 2 styles / style draft with the same content | - | 2 / 1 (loses its result) | yes |
| product draft 50, then really published | - | 1; the lookup gives 10 before and 20 after, from a place that names only the style | yes |
| style version published, starts in 48 h; factory draft that starts in 96 h | - | 1 | see REV-1261 |

The number of queries stays the same with 1 and 5 styles (`test_simulation_reads_no_version_per_style`, in my run).

CHECKS:
- R01 ok — only the five fixes; no migration, no permission.
- R02 ok — DEC-144 is PROVISIONAL in csv, md, addendum and status file; publishing of layouts is marked as our reading; DEC-134 stays OPEN.
- R03 ok — copy: a test server with the real `copy-id` is refused, exit code 1, the good key stays; the real server goes on.
- R04 ok — lookup and simulation share `effective.choose`; the version in force per scope comes from one query.
- R05 ok — contract text follows the new meaning of `affected_count`; no field changed.
- R06 ok — unchanged.
- R07 ok — page 47 says what the figure contains and that line and unit versions are left out.
- R08 ok — unchanged.
- R09 ok — `scopes_of` reads style and line only; an unknown one is refused.
- R10 ok — copy: lost or damaged server name, missing or linked machine id are refused; `--first-run` repairs; bringing the whole copy back works.
- R11 ok, with REV-1263.
- R12 ok — the copy holds a hash, not the machine id; no key or path in the output.
- R13 ok — the three cases, several scopes, closed gate, query count, product/unit completion and copy guard all have tests.
- R14 n/a — employer, at Gate time.

ISSUES:
- REV-1261 [P3] `backend/platform_core/rules/simulation.py:233, 256-271` — The figure takes the versions in force at the moment of the run and ignores the start times. A factory draft that starts in 96 h is counted for an order whose style gets its own published version in 48 h, although the draft never reaches that order; in the other order of times an effect could be missed. "Everything else unchanged" hints at it, but neither the limits in `PHASE_11_ENGINE.md` section 5, nor OPEN_ITEMS, nor the page say that published versions waiting for their start are left out. — Fix: one sentence in the limits and on the page; or judge at the start time of the draft, with a decision which time counts. — Regression test: only if the calculation changes.
- REV-1262 [P3] `ops/backup/copy_ai_keys.py:179` — The refusal on another machine names `--first-run` as the way on. On a test server filled from the real keys that is exactly the dangerous step: it is accepted there (documented) and its first run already deletes. — Fix: let the message point to the runbook ("a test server: do not mount this copy"), and let a takeover from another server stop when it would remove a key. — Regression test: required if the takeover changes.
- REV-1263 [P3] `reports/phase-11/step-8/PHASE_REPORT_DRAFT.md:65, 173`, `TRACE_MAP.md` (G5), and the DEC-144 time — After the merge the texts are out of date: REV-1251 "still open", two tests "are red until the row". The decision log dates the default 14:44 UTC, the code and documents say 14:47. — Fix: update, one time everywhere. — Regression test: not required.

EMPLOYER ATTENTION:
- DEC-144 هنوز موقت است. اگر آن را تأیید کنید بدانید: وقتی یک استایل مقدار خودش را گرفت، مقدار تازه کارخانه دیگر به آن استایل نمی‌رسد و هنوز دکمه‌ای برای برگشت به مقدار کارخانه ساخته نشده است.
- این بررسی مشورتی است و هیچ گام یا Gate را تأیید نمی‌کند.
