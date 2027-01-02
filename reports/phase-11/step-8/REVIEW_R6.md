VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)
PHASE/STEP: PHASE_11 / 11.8, round r9 (names of people, fewer statements), fixes of REV-1281..1284, two merges of the PHASE_06 branch
COMMIT: 3ab6eafe (014bb14b..3ab6eafe; main commit c595281d). The content of the PHASE_06 branch is out of scope.

## Answers to the five questions

1. **REV-1281, 1282 and 1283 are closed; 1284 is closed in the header and the step table.** The log has `DEC-139,APPROVED` (line 323) and both formerly red tests pass.
   The full rollback rehearsal A to M on ce4c1180 is logged: 105 PASS, no FAIL, exit 0 (`r8-rollback_rehearsal_ce4c1180.txt`). Two text checks I had asked for were not added and some status lines are old: REV-1285, REV-1286.
2. **Names: I found no leak.** The check is the one of `GET /admin/users`: factory-wide right, then the same filter. My own temporary test over all six GET addresses showed:
   - the right is taken away in the middle of a session: the next GET has neither name nor key;
   - a reader whose right has a sensitivity cap sees nobody in the directory, and here too no name. The keys are there with null, as the contract says;
   - answers of approve, publish, a refused reject (409) and the approval of a retirement hold no name key;
   - answers are `no-store`, and `If-None-Match` gives no 304.
   By reading: `with_names` is called in GET handlers only, and every GET that returns one of the three schemas uses it. The stored idempotency answer is covered by the implementer's test.
3. **Fewer statements: same answers, same checks.** By reading, I compared old and new code for rules, versions, questions, dead letters, tools, queues and health. Rights are read once per page inside `request_cache`, which ends with the
   page; the call of a tool still asks `closed_for` again. `queue()` still checks the permission before it says "not found". One difference without effect: the 15-minute warning of the drawing and solver queue
   now uses whole seconds and includes exactly 15:00.
4. **Contract 0.16.0-unmerged and the runtime document match the program.** The names are optional, `published_by` of a layout is required and always sent.
5. **The merges are sound.** 5bea95ca has no combined change; in 3ab6eafe only `test_schema.py` has one, and it keeps the tables of both sides.

## Own runs (3ab6eafe, PostgreSQL 16, one database at a time)

| Run | Result |
|---|---|
| Statements and names, schema, rules, fields, planned contract, registry state, monitoring, HTTP flows, assistant (4 files), API contract | 1044 passed |
| Own temporary test: right revoked, capped right, ETag, answers of writes, event figures against the old snapshot (removed) | 3 passed |
| Three faults at once (directory check off, class of a tool permission ignored, dead letters count earlier events too; reverted) | the 3 matching tests fail, 6 pass |
| ruff check, ruff format, mypy (613 files), `makemigrations --check` | clean |
| vitest `phase11.test.tsx`, `phase11b.test.tsx`; `tsc --noEmit`; eslint of the four changed pages | 68 passed; clean |

Not rerun, read from the logs only: Playwright (13 + 1), page fidelity, performance, the 5478 set, the migration tests, the rollback rehearsal. The before/after comparison (`r9-before-after.log`) cannot be
repeated from the repository, as the report says; the new test compares with a separate row-by-row reading instead.
No backup drill and no roles check of this branch after the second merge; it brings no migration and no change in `ops/`.

CHECKS:
- R01 ✔ `git show --stat c595281d`: PHASE_11 code, contract, tests and evidence only. No change in `handoff/`.
- R02 ✔ no new business rule; the names use the existing right of the user directory (`api/phase11/common.py:132-144`). No permission is granted.
- R03 ✔ no migration in this range; `makemigrations --check` finds nothing.
- R04 ✔ write answers and idempotent replay have no names (`test_the_answer_of_a_write_never_holds_a_name`, own test).
- R05 ✔ own runs above, all green.
- R06 ✔ right revoked or limited to one unit: no name. Tools: `closed_for_all` equals `closed_for` for six kinds of person.
- R07 ✔ names screenshots exist for pages 42 and 47 in four widths; own vitest 68 passed. Browser run from `r9-playwright.log`.
- R08 ✔ `test_phase11_statements.py::test_the_questions_of_a_conversation`: rights are asked again at the next display.
- R09 ✔ health reads the module figures through `ops/monitoring.py`, no new direct write or read across modules.
- R10 ✔ `docs/api/planned/phase-11.yaml` 0.16.0-unmerged, `docs/api/PHASE_11_RUNTIME.md`; contract tests pass.
- R11 ✔ merge: `test_schema.py` passes with the tables of 0064 and of PHASE_11.
- R12 ✔ `r8-rollback_rehearsal_ce4c1180.txt`; `docs/ops/ROLLBACK.md` section 3g names 0064.
- R13 ✔ display name only, no user name or contact data; synthetic names in tests and screenshots; `r9-secret_scan.log` 0 findings.
- R14 n/a (employer)

ISSUES:
- REV-1285 [P3] `reports/phase-11/step-8/PHASE_REPORT_DRAFT.md:294`, `TRACE_MAP.md:17`, `TRACE_MAP.md:79` — Old status lines. The report says the rollback rehearsal was not repeated since step 7, and TRACE_MAP cites only the old log, although the full run on ce4c1180 is in `logs/r8-rollback_rehearsal_ce4c1180.txt`. Row G5 says REV-1271..1273 are not reviewed yet; `REVIEW_R5.md` did that. — Repro: read the three lines. — Fix: cite the r8 log and REVIEW_R5/R6. — Regression test: not required.
- REV-1286 [P3] `backend/platform_core/tests/` — The regression tests asked for in REV-1281 and REV-1283 do not exist, and nothing says they were left out on purpose. Both faults were stale texts that had come back after an earlier round (REV-1271, REV-1273). — Repro: `grep -rn "IMPLEMENTED_OPTION\|ROLLBACK.md" backend/platform_core/tests` gives nothing. — Fix: two short checks: no text of `IMPLEMENTED_OPTION` says PROVISIONAL for an APPROVED decision; section 3g names the parent of 1101. The second one matters when 1101 is renumbered. — Regression test: these two.

EMPLOYER ATTENTION:
- در صفحه‌های ۴۲ و ۴۷ نام نویسنده، تأییدکننده و منتشرکننده فقط به کسی نشان داده می‌شود که اجازه دیدن فهرست کاربران کل کارخانه را دارد. بقیه فقط شناسه کوتاه را می‌بینند. اکنون کاری لازم نیست.
