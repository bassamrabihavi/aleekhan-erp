VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.8, interim report on the parts without PHASE_07 / 09 (ahead of the formal start, advisory) COMMIT: 7ae9939 (report), da379e0 (code it describes)

PASS as an INTERIM report only. It is not a review of the finished step and no basis for a Gate. No P0 or P1. Two P2 and four P3: the P2 must be corrected before the report is used for the employer.

## Is every number in the log it names?
| Claim | Found |
|---|---|
| PHASE_10 tests 396 | `step-3g/logs/pytest_phase10.log`: 396 passed. The label is wrong: REV-1448 |
| PHASE_06 and shared 521, conflicted files 305 | ✔ `pytest_phase06_ops_hardening.log`, `pytest_conflicted_files_schema_events_contract.log` |
| round trips 05 and 06: 14; 03 and 04: 14 | ✔ `orch_mig_0..2.log` 5 + 5 + 4; `pytest_migrations_03_04.log` 14 |
| database roles 384 / 0; drill | ✔ `roles_check.log`; `phase10_drill.log` 32 / 0 |
| 354 unit tests, 21 browser tests | ✔ `step-5f/logs/rework/`; my own run at 7ae9939 gave the same, 20 + 1 |
| fidelity 34 pages, 55 rows, lowest 95.2 | ✔ counted in `step-5f/fidelity/rework/BASELINE.md`. My run of page 34 gave 95.1 for its lowest cell |
| browser suites of phases 01 to 06: 62 | ✔ 10+10+8+7+9+12 and 6 x 1; the logs name build commit da379e0 |
| 49 operations, all routed except one | ✔ 49 in the contract; the contract test asserts 48 and `getPerformanceSummary` |
| migrations 1001 to 1006 on 0061; down to 0061 refused with rows | ✔ `phase10_drill.log` |
| owner approvals 32 -> 34, three guards | ✔ `step-3g/REPORT.md`, checked in `step-3g/REVIEW.md` |
| last verdicts of the steps | ✔ all PASS, see REV-1449 for what came after |

## Does the trace map claim more than is proved?
- **Gate (a) partly, Gate (b) not met:** ✔ honest.
- **Gate (c), HR-01:** ✔ proved for access: each role against each operation, refusals audited. It does not say in the table that pay can still be worked out in some cases (T4, REV-1245); sections 4 and 7 do.
- **TC20:** ✘ REV-1446.
- **Gate (d), FIN-01:** ✔ "for the standard cost" is right; the tests that calculate again and compare the hash exist (`test_phase10_engine_pure.py`, `test_phase10_engine_services.py`), but the map names only folders: REV-1451.
- **P34, P35, P38 QA:** ✔ P35 is limited openly to the mechanism.

## Gate
✔ Clear in the title, the head, "What this is not", section 9 and `REPORT.json`: not started, no Gate requested, checklist not signed, verdicts advisory. The six risks are correctly kept out of the general approval.

CHECKS:
- R01 ✔ only `reports/phase-10/step-8/`; no code, `control/` or `handoff/`.
- R02 ✔ no rule is decided; one question lacks its record: REV-1447.
- R03 to R06, R08 to R10 ✔ statements agree with the step reviews; not tested again here.
- R07 ✔ pages and screenshots exist; page 37 is named as empty.
- R11 ✔ synthetic data only; no MFA secret in the new logs.
- R12 ✔ logs exist for each figure; "Not run" names the full suite, `ci_local.sh`, Edge and golden tests.
- R13 ✘ REV-1446 to REV-1451.
- R14 n/a left to the employer.

ISSUES:
- REV-1446 [P2] `reports/phase-10/step-8/REPORT.md:13` — TC20 is given as "met". The case also asks for 403 and audit when the confidential **performance** API is called (`docs/discovery/PHASE_10_DISCOVERY.md:30`). `getPerformanceSummary` is not routed, so that half cannot be tested. Expected: TC20 "met for pay; the performance API waits for PHASE_07". Regression test: with that operation.
- REV-1447 [P2] `reports/phase-10/step-8/REPORT.md:66` — "asked P10-D16" with a pointer to the decision packet, but the packet has no P10-D16; the report and its JSON are the only places that name it. Nobody can see what was asked, when, or with which options, and after two hours a default could be applied. Repro: `grep -rn D16 docs reports control`. Expected: the question with its time, options and recommendation in the packet. Regression test: none.
- REV-1448 [P3] `reports/phase-10/step-8/REPORT.md:52` — "PHASE_10 tests 396 passed" is the log of "all OTHER PHASE_10 tests". Schema, matrix, jobs and bases are in `pytest_schema_matrix_jobs_one_failure_summary.log` (1 failed, 113 passed) and `pytest_phase10_schema_and_bases_rerun.log` (62 passed). The failure was a mistake in a new test and is told in `step-3g/REPORT.md`, but not here. Expected: all three logs and the failed run. Regression test: none.
- REV-1449 [P3] `reports/phase-10/step-8/REPORT.md:49` — only the fix of 10.5f is named as not reviewed again. The same holds for 455fe62 (REV-1345 to 1347: `grants.sql`, `backup_role.sql`), made after the third round of 10.7. The fix of 10.5f is reviewed now (R2, PASS). Expected: name 455fe62. Its text change is small and fits the three findings; I did not run it separately. Regression test: exists, roles check.
- REV-1450 [P3] `reports/phase-10/step-8/REPORT.md:64-75` — section 7 is not complete. Missing: REV-1204 (the HR officer role opens everybody's pay and is active without a second approval; `step-4/REPORT.md` calls it a question for the employer, the packet does not have it; due before a person gets the role); REV-1202 and 1203 (reverse of 1004, due with the renumbering); from the checklist: encrypted backups, second copy of the keys and TLS (3.4), the job timer that is not installed (3.5), recovery time (3.8), and the conditions of its section 4 before real pay is entered; from the outputs of the phase file: `tests.xml`. Expected: add them. Regression test: none.
- REV-1451 [P3] `reports/phase-10/step-8/REPORT.md:12-16` — four of the "met" rows (FIN-01, P34, P38, P35) name folders instead of a test. Expected: test names, as in the row of HR-01, so that the Gate reader can run them. Regression test: none.

Known and correctly listed: REV-1431, REV-1432 (now only the hint text), REV-1245, REV-1084.

EMPLOYER ATTENTION:
- این گزارش میانی است و تأیید فاز از شما خواسته نمی‌شود. فاز ۱۰ هنوز رسماً شروع نشده است.
- شش خطر امنیتی باقی‌مانده پاسخ جداگانه شما را لازم دارد؛ تأیید کلی قبلی شما آن‌ها را شامل نمی‌شود.
- نقش «کارشناس منابع انسانی» حقوق همه را می‌بیند و الان بدون تأیید نفر دوم فعال می‌شود. آیا تأیید دوم لازم باشد؟ پیش از دادن این نقش به کسی باید روشن شود.
