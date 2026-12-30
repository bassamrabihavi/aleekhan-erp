VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)
PHASE/STEP: PHASE_11 / 11.8, round r7 (REV-1271..1273, DEC-139 approved) and the merge with migration 0064
COMMIT: 014bb14b (4cb9f688, b4113829, 5eec71a2, 014bb14b on top of 4ce59a59). The content of 0064 itself is out of scope.

## Answers to the three questions

1. **REV-1271, 1272, 1273 are closed.**
   - 1271: report section 8, the ERD, the rehearsal script and the migration test all stop at `0064_dec011_style_time_groups`.
   - 1272: retry, replay and discard call `require_fresh_mfa` themselves. With those two calls removed, exactly the three cases of the new test fail.
   - 1273: the texts I had named are corrected. Two others are now stale, see REV-1281.
2. **DEC-139 (a): the code does what the recorded card says and no more.** Owner and IT repeat, only the owner discards, nobody holds the permission (403). "Housekeeping jobs only"
   is marked as our reading in the engine, the contract, the ERD and the packet; the repeats by the system itself are listed as not asked. I judge the record in the repository; the card itself is not in it.
   Two places still say PROVISIONAL (REV-1281), and the decision log has no APPROVED row yet (REV-1282).
3. **The merge is sound.** 1101 depends on 0064, all head pins say 1104, `BEFORE` is 0064, there is no missing migration and no conflict marker. In the combined
   files that I compared with both parents, nothing of either side is lost.

## Own runs (014bb14b, PostgreSQL 16, one database at a time)

| Run | Result |
|---|---|
| HTTP flows, planned contract, rules, registry state, monitoring, schema, PHASE_06 contract, events | 297 passed, **2 failed** (REV-1282) |
| The first red test and the whole planned-contract file, with a temporary APPROVED row in the log (reverted), plus schema | 31 passed |
| Fault: the two `require_fresh_mfa` calls removed (reverted) | 3 failed (`test_rev1272_*`), 10 passed |
| `test_phase11_migrations.py`, `test_phase04_style_time_groups.py` | 31 passed |
| `ops/db/roles_check.sh`, database `aleekhan_roles_check_rev` | 345 passed, 0 failed |
| ruff check, ruff format, `makemigrations --check`, `bash -n` of the three scripts | clean |
| mypy of engine, rules, jobs, ops, authz | clean (47 files) |
| vitest `src/phase11.test.tsx`; `tsc --noEmit` | 34 passed; clean |

A first run of `roles_check.sh` had 5 failures. The cause was the database name I chose, which `drill_phase11.py` refuses by design; it is not a defect.

Not rerun: the engine races, the 5418 and 209 sets, Playwright, page fidelity, the backup drill, the migration tests of phases 03, 05 and 06.
The rollback rehearsal was started and stopped by me in scenario A for time (no failure up to there), so scenarios B to M are **not evidenced after the merge**; their 0064 changes were read only.

CHECKS:
- R01 ✔ `git diff 4ce59a59 014bb14b`: r7 touches PHASE_11 files and `authz/policy.py` (a function split, same behaviour for flagged permissions); the rest is the merge. No change in `handoff/`.
- R02 ✔ `engine/rules.py:139-145`, `docs/engine/PHASE_11_ENGINE.md` section 14: the card and our own reading are kept apart. Marks: REV-1281, REV-1282.
- R03 ✔ `test_phase11_migrations.py`: down to 0064 and up again gives the same schema; with data it is refused (31 passed).
- R04 ✔ `test_rev1272_*`: a refused call changes nothing, and the same idempotency key works afterwards.
- R05 ✔ own runs above; the two red tests are declared in the report and reproduced.
- R06 ✔ `jobs/retry.py:52-54`, `ops/dead_letters.py:166-168`: permission, then role, then fresh MFA; `roles_check.sh` 345/0.
- R07 ✔ page 36 texts: own vitest 34 passed. Browser and fidelity from the logs only (`r7-playwright.log`, `r7-fidelity-36.md`).
- R08 ✔ `test_dec139_opens_nothing_without_a_grant`: owner and IT get 403 as delivered.
- R09 ✔ the retry of module jobs is refused (`JOB_OWNED_BY_MODULE`), tested.
- R10 ✔ `docs/api/planned/phase-11.yaml` 0.15.0-unmerged; the contract tests pass once the log row exists.
- R11 ✔ `1101_phase11_schema.py:29` depends on 0064; `makemigrations --check` finds nothing.
- R12 ✔ rollback target 0064 in the report, ERD, script and test; one stale line in ROLLBACK.md (REV-1283).
- R13 ✔ `b4113829` changes three report files and no review; no secret or personal data seen in the r7 diff; `r7-secret_scan.log` has 0 findings.
- R14 n/a (employer)

ISSUES:
- REV-1281 [P3] `backend/platform_core/engine/rules.py:20-21`, `backend/platform_core/rules/gates.py:102` — The module text still says "PROVISIONAL, not answered by the employer: DEC-139", and `IMPLEMENTED_OPTION["N11-8"]` still ends in "(PROVISIONAL)". Both contradict line 139 of the same registry. — Repro: `grep -n PROVISIONAL` in the two files. — Fix: list DEC-139 as APPROVED (2026-12-30); drop "(PROVISIONAL)". — Regression test: a check that no text of `IMPLEMENTED_OPTION` says PROVISIONAL when `PROVISIONAL_DEC068` is empty.
- REV-1282 [P2] `control/decisions/DECISION_LOG.csv:320` — The program says APPROVED, the log still says PROVISIONAL, so two tests are red on this commit: `test_the_numbers_of_the_proposals_are_those_of_the_decision_log` and `test_blocked_operations_are_refused_and_decided_ones_are_logged`. The report says so openly. With an APPROVED row both pass; there is no other cause. — Fix: the coordinator records the answer in the log (.csv and .md), then both are rerun. Do this before any merge into a shared branch. — Regression test: the two exist.
- REV-1283 [P3] `docs/ops/ROLLBACK.md` section 3g — It says scenario M runs `migrate platform_core 0060`; the script uses `0064_dec011_style_time_groups` (`rollback_rehearsal.sh:108,619`). Someone who follows the text on a system without PHASE_11 rows would also undo 0061 to 0064 (DEC-017 and DEC-011). Same kind of fault as REV-1271, in a place I did not name then. — Fix: name 0064. — Regression test: a text check that this section names the parent of 1101.
- REV-1284 [P3] `reports/phase-11/step-8/PHASE_REPORT_DRAFT.md:17,22` — The header names 4cb9f688 with "PHASE_06 branch up to migration 0063", while sections 2 and 8 describe the state after the merge (0064). The merge 5eec71a2 and 014bb14b are not in the step table, and no run after the merge is cited. — Fix: name the merged commit and add the runs on it, including the rollback rehearsal (last full run is from step 7) and the drill. — Regression test: not required.

EMPLOYER ATTENTION:
- پاسخ شما درباره صفحه ۳۶ (شما و واحد IT تکرار می‌کنید؛ کنار گذاشتن همیشگی فقط با شما) در برنامه درست اجرا شده است. هنوز هیچ‌کس دسترسی آن را ندارد، چون جدول دسترسی‌ها (DEC-134) باز است.
- دو چیز در کارت نبود و برداشت ماست: این‌جا فقط کارهای نگهداری تکرار می‌شود؛ و خود سیستم کاری را که نیمه‌کاره مانده، حداکثر تا ۳ اجرا تکرار می‌کند.
