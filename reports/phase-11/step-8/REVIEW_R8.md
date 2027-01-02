VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)
PHASE/STEP: PHASE_11 / 11.8, rounds r12 (REV-1287..1289) and r13 (labels and options in the preview, limits of a user)
COMMIT: a1d4a126 (ac4f8275..a1d4a126; work commits 58e1044c, aaff7963, 09bee24b). The content of the merged branch is out of scope.

## Answers to the five questions

1. **REV-1287, 1288 and 1289 are closed.** A note now has the key of its question; the changed assertion in `test_phase11_text_keys.py` is right, it held the old rule.
   Question whose key is missing, damaged or destroyed (own test over HTTP): 503, no note is stored, no new key is made, the text is not in the log. Once the file is back, the same `Idempotency-Key` works.
   For a destroyed key the answer "try again later" is wrong, see REV-1292.
2. **Preview and effective layout: no label or option of a closed field gets out.** Both describe only what `shown_to` lets through; hidden fields, masked fields and classes the person may not read are left out first.
   The options of a status equal the values of the model. Customer, brand, class and order type are null. One rare crash: REV-1293.
3. **`GET /ai/limits`: nothing about provider, price, amount or another person; `budget_state` only with `ai.gateway.read`.** The counts come from the function that refuses. But **two values are not enforced as they are described**: REV-1290 and REV-1291.
4. **Contract 0.19.0-unmerged, documents, TRACE_MAP and OPEN_ITEMS match the program**, apart from these two descriptions.
5. **The merge is sound.** No combined change, no change in backend, frontend, `ops/` or `docs/`; it brings control files and the reports of 07.1.

## Own runs (a1d4a126, PostgreSQL 16, one database at a time)

| Run | Result |
|---|---|
| Notes, limits, fields, stale texts, assistant, keys, rules, contract, HTTP flows, hardening, privacy, permissions, statements, schema (20 files) | 1100 passed |
| Own temporary test: three key faults, a slow pass of the queue, a field published between two reads, order form (removed) | 6 passed; they show REV-1290, 1292 and 1293 |
| Five faults at once: class check off, mask off, ceiling for everybody, note with the key of today, one status missing (reverted) | 6 tests fail in the matching files, 87 pass |
| ruff check, ruff format, mypy (618 files), `makemigrations --check` | clean |
| vitest `phase11`, `phase11b`, `notePages`, `formOptions`; `tsc --noEmit`; eslint of four changed files | 74 passed; clean |

Not rerun, read from the logs only: Playwright (13 + 1), page fidelity, the 5488 set. Backup drill, roles check and migration tests were not run for this range; it has no migration and no change in `ops/`.

CHECKS:
- R01 ✔ `git diff ac4f8275 a1d4a126`: PHASE_11 code, contract, tests, evidence; the rest is the merge. No change in `handoff/`.
- R02 ✔ no new business rule. «در حال تولید» and the unfiltered note are marked as our own reading (`PHASE_11_ENGINE.md`, `OPEN_ITEMS.md`).
- R03 ✔ no migration; `makemigrations --check` finds nothing.
- R04 ✔ refused note: nothing stored, same key works later (own test).
- R05 ✔ own runs above, all green.
- R06 ✔ `params/layouts.py:530-552`, `ai/my_limits.py:34`; the faults on these checks are caught.
- R07 ✔ screenshots of page 45 (off) at 1440 and 390 looked at: OFF is said plainly, table readable, right to left. Browser run from `r13-playwright.log`.
- R08 ✔ 403 without `ai.assistant.use`, in the engine too (`test_only_for_users_of_the_assistant`).
- R09 ✔ lists that belong to a module are not offered; status words only, compared with the model and the pages.
- R10 ✔ `docs/api/planned/phase-11.yaml` 0.19.0-unmerged; contract tests pass. Two descriptions: REV-1290, REV-1291.
- R11 ✔ merge without combined changes; head 1104 unchanged.
- R12 ✔ runbook sentence "up to 31 days longer" is true again with REV-1287.
- R13 ✔ note text not in the log (own test); `r13-secret_scan.log` 0 findings; synthetic data only.
- R14 n/a (employer)

ISSUES:
- REV-1290 [P2] `backend/platform_core/ai/runner.py:131-137`, `:182-193`; `docs/api/planned/phase-11.yaml` (`queue_timeout_seconds`); `frontend/src/pages/AssistantPage.tsx` (row «انتظار در صف») — The page and the contract say that a question which waited longer than 15 minutes is not sent. The program checks this only once, at the start of a pass. A pass runs up to five questions of up to 3 minutes each, and `_start` does not look at the age. — Repro: two questions in one pass; while the first runs, the second passes its 15 minutes; it was sent after a wait of 20 minutes. — Fix: in `_start`, close a question older than `queue_timeout` with `QUEUE_TIMEOUT` before anything is reserved. — Regression test: this case. Not urgent while the assistant is OFF; to be fixed before it is turned on.
- REV-1291 [P3] `backend/platform_core/ai/my_limits.py:29`, `docs/api/planned/phase-11.yaml` (`max_rows_per_read`), page 45 «ردیف در هر بار خواندن داده» — "Rows one reading tool gives at most: 50" is not exact. The limit counts per list: `serial_tracking` can give 50 versions and 50 events, and `line_load` of `planning_overview` is not cut by it. — Repro: `ai/tools.py:257-290`, `product_identity/reads.py:71-102`. — Fix: say "per list" and cut `line_load` too, or limit the sum. — Regression test: every list of every tool result has at most `max_rows` rows.
- REV-1292 [P3] `backend/platform_core/ai/proposals.py:61` — A note on a question whose key was destroyed or declared lost answers 503 "try again in a little while", although it can never work. It can happen after the restore of an old database or after `--key-lost`. — Repro: destroy the key, then create a note. — Fix: answer 409 `STATE_NOT_ALLOWED` for `KeyMissing` of a destroyed name; keep 503 for a damaged file or an unusable directory. — Regression test: the three cases.
- REV-1293 [P3] `backend/platform_core/params/layouts.py:574-583`, `:626-640` — The published fields are read twice, once here and once in `shown_to`. A field published between the two reads makes `_described` fail with `KeyError`, so a 500. Since r13 this concerns the preview too. — Repro: let the first `_dynamic` lack the field. — Fix: read once and pass the result to `shown_to`. — Regression test: this case for both functions.

EMPLOYER ATTENTION:
- اکنون تصمیمی لازم نیست. صفحه ۴۵ حدهای استفاده هر کاربر را نشان می‌دهد؛ دستیار همچنان خاموش است. عبارت «در حال تولید» برای وضعیت سریال را ما گذاشته‌ایم و می‌توانید عوضش کنید.
