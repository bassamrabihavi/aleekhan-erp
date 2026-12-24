VERDICT: REWORK
PHASE/STEP: PHASE_06 / 06.8 (Report & Review: final wiring of approved decisions, full CI, fidelity, phase documents)
COMMIT: 38e35bf (reviewed range 8e328ce..38e35bf; code head 000b4cc)
REVIEWER: aleekhan-reviewer (independent, fresh context), machine cloud-vm, 2026-12-24; ALEEKHAN_PRIVATE_DIR not set

Re-run by the reviewer on a clean detached worktree of 38e35bf (`git worktree add --detach /tmp/rev068wt 38e35bf`,
`PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres`, `tools/ci_local.sh <out> <stage>`):

| Stage | Result | Evidence (reviewer run) |
|---|---|---|
| lint | PASS (ruff check clean, 822 files formatted) | /tmp/rev068ci/01_lint.log |
| type | PASS | /tmp/rev068ci/02_type.log |
| tools | PASS | /tmp/rev068ci/03_tools.log |
| migration | PASS, incl. 0061 unapply/apply round trips | /tmp/rev068ci2/05_migration.log |
| contract | PASS (OpenAPI 3.1.0 valid, 0.20.0-draft; 18 passed) | /tmp/rev068ci2/06_contract.log |
| authz | PASS (4631 passed) | /tmp/rev068ci2/07_authz.log |
| security | PASS | /tmp/rev068ci2/11_security.log |
| frontend (Node 24) | PASS (lint, typecheck, vitest 18 files / 225 tests, build) | /tmp/rev068ci3/08_frontend.log |
| **unit** | **FAIL: 1 failed, 3485 passed, 8 skipped, 26 deselected (1:17:31)** | /tmp/rev068ci2/04_unit.log |
| e2e, perf, ops, artifacts, fidelity | not re-run (time); the implementer's logs were read: ci_final/09,10,12,13, fidfix_* | reports/phase-06/step-8/logs/ |

CHECKS:
- R01 ✔ (with P3) Wiring is limited to the approved PHASE_06 P0 decisions (WIRING.md §1–§7; gates.py:113-134, rules.py:32-79). Commit 38cac85 also brings in a PHASE_05 page-3 change from PHASE_07 (PlanningTowerPage.tsx LineLoad, phase05.css, phase05.test.tsx; REV-1058) that is not listed in REPORT.md §2 or WIRING.md (REV-1101).
- R02 ✔ Every wired option matches DECISION_LOG.md:546-570 (DEC-015 a, 016 c, 097 a, 096 a, 098 a, 017 b, 101 a, 106 a). The GAP cancel limited to warehouse manager matches the DEC-098 (a) card text (0061 docstring; gaps.py CANCEL).
- R03 ✔ 0061 is reversible and leaves no schema diff; the migration stage PASSED at 38e35bf with 0061 unapply/apply (05_migration.log). makemigrations --check is clean.
- R04 ✔ allocate_receipt (gaps.py) locks the GAP and the lot (REV-0611), runs the over-allocation check (used + q > e.qty, q > qty_open) under those locks, auto-closes in the same unit_of_work, and writes record6 audit and outbox for both the allocation and the close. No negative or double allocation path was found.
- R05 ✔ No PHASE_06 rule gate closes an approved decision. Unapproved P1 items (DEC-099..105) stay NOT_YET_ASKED (gates.py:123).
- R06 ✘ The contract still names APPROVED decisions as `x-aleekhan-provisional-by` (6 operations: approveCalendarRevision DEC-034, approveProgramVersion DEC-090, registerMachine / approveMachineSlots DEC-087, approveResourceTransfer DEC-091, approveFastTrackRequest DEC-014; docs/api/openapi-draft.yaml:19163, 20023, 20959, 21102, …). Its own contract test fails on this (REV-1100).
- R07 ✔ UI evidence: vitest 225 passed (reviewer run). The implementer's e2e phase06+04 (19+1 passed) and enforced fidelity for 30 pages × 4 widths (min 95.17, exit 0) are in fidfix_e2e_phase06_phase04.log and fidfix_fidelity_all30.log. Screenshots are in step-5/screenshots. Not re-run by the reviewer. Stale label: CalendarsPage.tsx:71 says "DEC-034 موقت" for a decision that is now APPROVED (part of REV-1100).
- R08 ✔ Security stage PASSED at 38e35bf (secret scan, licences, pip-audit). Reviewer grep of the step diff found no passwords, home paths, e-mails or phone numbers (the 09… hits are fidelity IoU floats).
- R09 ✔ GAP allocation writes only warehouse-owned tables (GapReceiptAllocation, GapCase). Receipt and ledger are only read.
- R10 ✔ DEC-101 (a) raw cells: gates opened, formula text restricted (WIRING.md; step7 privacy tests in the authz/unit suites). No change to the import hashing.
- R11 ✔ (not re-run) The implementer's drill, rehearsal and roles_check logs report roles 292/0 (ci_final/12_ops.log, rolescheck_fix.log).
- R12 ✘ The claim "Full CI PASS / 13/13" (REPORT.md header and §5, PHASE_REPORT, GATE_PACKET_FA) does not hold for the reviewed commit. Batch 1 (unit included) ran on 38cac85, before afacf80 changed control/PROJECT_STATUS.json. The delta was re-checked only with roles_check, so the unit suite was never run on the post-afacf80 tree. Reviewer run at 38e35bf: unit FAIL (REV-1100).
- R13 ✘ The phase documents state "No PROVISIONAL decision left" (REPORT.md §7, GATE_PACKET_FA.md:4), but the contract and one UI label still mark 5 decisions as PROVISIONAL (REV-1100).
- R14 n/a Left to the employer at Gate time. DEC-152 moves the employer's hands-on UAT to the pilot. REPORT.md §6 correctly says Claude's e2e runs are not employer UAT.

ISSUES:
- REV-1100 [P1] backend/platform_core/tests/test_api_phase05_contract.py:238 + docs/api/openapi-draft.yaml (x-aleekhan-provisional-by at 19163, 20023, 20959, 21102 and 2 more) + frontend/src/pages/CalendarsPage.tsx:71
  - Problem: afacf80 (employer final approval of all PROVISIONAL items, 2026-12-24 08:23 UTC) moved DEC-014, 034, 087, 090 and 091 to APPROVED in control/PROJECT_STATUS.json, but the contract still lists them under `x-aleekhan-provisional-by`. The unit suite is therefore red at the reviewed commit, and the "full CI PASS, 13/13" claim is not true for 38e35bf.
  - Repro: in a worktree of 38e35bf, `cd backend && pytest -q platform_core/tests/test_api_phase05_contract.py::test_every_phase05_operation_needs_session_and_a_matrix_v5_permission` gives `AssertionError: ('approveProgramVersion', 'DEC-090') ... 'APPROVED' == 'PROVISIONAL'`. Full stage: `tools/ci_local.sh <out> unit` gives 1 failed / 3485 passed.
  - Expected fix:
    - Move these markers to `x-aleekhan-decided-by` and bump the contract version with a changelog entry.
    - Update the PROVISIONAL / DECIDED tables in test_api_phase05_contract.py (and any PHASE_05 / other contract pins), the frontend "موقت" labels, and any runtime label that still says PROVISIONAL for these decisions.
    - Sweep the whole contract for any provisional-by marker whose decision is APPROVED.
    - Re-run the full unit stage, plus contract and frontend, on the final commit, and update REPORT.md, PHASE_REPORT.* and GATE_PACKET_FA.md so the CI evidence names the commit it ran on.
  - Regression test required: a contract test, ideally cross-phase over all operations, asserting that no `x-aleekhan-provisional-by` names a decision whose status is APPROVED. The existing test already catches it for PHASE_05, and it must be green in a full unit run on the reviewed sha.
- REV-1101 [P3] commit 38cac85 (frontend/src/pages/PlanningTowerPage.tsx, frontend/src/styles/phase05.css, frontend/src/phase05.test.tsx)
  - Problem: a PHASE_05 page-3 change carried over from the PHASE_07 thread (REV-1058) is in a PHASE_06 commit but not in REPORT.md §2 or WIRING.md.
  - Repro: `git show --stat 38cac85`.
  - Expected fix: list it in REPORT.md §2 or WIRING.md with its origin and tests (vitest "page 3 with many lines").
  - Regression test: already present (phase05.test.tsx).
- REV-1102 [P3] REPORT.md §5: the CI evidence is split over 38cac85, 07013c9 and 9e96829, plus partial checks on 000b4cc. After REV-1100, run every stage on one final sha, or give an explicit per-stage justification of the delta (the afacf80 control-file delta showed that "control files only" can break tests).

EMPLOYER ATTENTION:
- تأیید نهایی شما (۲۴ دسامبر، ۰۸:۲۳) در فایل وضعیت ثبت شد، ولی هنوز در قرارداد API و یک برچسب صفحه وارد نشده است. ۵ تصمیم (DEC-014، 034، 087، 090، 091) هنوز «موقت» نوشته شده‌اند و یک آزمون به همین دلیل رد می‌شود. این اصلاح فنی است و تصمیم تازه‌ای از شما لازم ندارد.
- مالک (شما) با استثنای DEC-056 تأییدکنندهٔ «مانده افتتاحیه» است (0060). طبق DEC-003 هنگام پذیرش Gate این را آگاهانه تأیید کنید.
- پذیرش Gate فاز ۶ فقط با خود شماست و پیش‌فرض ۲ ساعته شامل آن نمی‌شود. آزمون دستی طبق DEC-152 به پایلوت منتقل شده است.
