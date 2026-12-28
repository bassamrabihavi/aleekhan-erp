VERDICT: PASS
PHASE/STEP: PHASE_04 follow-up / DEC-011 signed time-study method sheet   COMMIT: 9519475 (parent ee46243, branch claude/project-thread-gezt1z)
Reviewer: aleekhan-reviewer (independent, read-only on source). Advisory while DEC-036 is open.

Rule source checked: control/decisions/DECISION_LOG.md:582 (2026-12-24 11:33 UTC, items 1-8; item 8 part shape per 11:34 UTC card).

## Reviewer re-runs (this machine, PostgreSQL 127.0.0.1:5432, repo .venv; logs outside the repo in /tmp/rev011)
- `pytest --create-db platform_core/tests/test_phase04_dec011.py` -> 20 passed (78 s).
- `pytest --create-db` on 20 related modules (phase04 engine services / api flows / api contract / migrations / schema / privacy grid / step7 privacy; phase05 migrations / schema / api contract; phase06 matrix / migrations / engine services / api contract; phase03 migrations / api contract / step7 privacy; phase01 schema; engine rules state; integration events) -> 1200 passed, exit 0 (55 min). These cover every file of the 42 failures in pytest_full_run1_before_pin_fixes.log.
- `ruff check .` -> All checks passed; `ruff format --check .` -> 831 files already formatted; `mypy .` (backend) -> no issues in 517 source files.
- frontend: `tsc --noEmit` exit 0; `vitest run src/phase04.test.tsx src/phase06.gating.test.ts src/phase06.wiring.test.tsx` -> 47 passed; eslint on the 3 changed source files exit 0.
- Not re-run by the reviewer: Playwright E2E, roles_check.sh, drill.sh, rollback_rehearsal.sh (I accepted the committed logs: orchestrator_e2e_phase04_05.log 16 + 1 passed; roles_check.log passed=294 failed=0; drill.log PASS; rollback_rehearsal.log failures 0). Full suite not re-run after the pin fixes, by me or by the report.

## CHECKS
- R01 ✔ The scope matches sheet items 1-5, 7 and 8 (time_method.py, time_standards.py, matrix 0062, schema 0063, PHASE_05 firm gate). Rule 6 was not built and the report says so. One unrelated control edit is included (REV-1113).
- R02 ✔ The values are the signed ones (time_method.py:33-41: 3/3, MEDIAN, UNRATED, 0.05/0.07/0.07; MATERIAL never a cause). The report lists four interpretations as reversible (REPORT.md "Interpretations taken"). Interpretations 2 and 4 change numbers or behaviour and need the employer (REV-1114, REV-1115).
- R03 ✔ 0063 adds CHECKs ck_..._operator_no (1..99), _basis, _allowance (both or neither, 0<=f<1), _restudy_cause (only with the flag, never MATERIAL). The frozen trigger gets revalidation_cause and its reverse is byte-identical. test_0062_0063_reverse_restores_v62_and_forward_restores_v63 passed, and rollback_rehearsal.log has 0 failures.
- R04 ✔ flag_for_tool_change runs inside the approve_revision unit of work (tools.py:756-760; time_standards.py:704) with select_for_update. Every write goes through _std_write (audit + outbox). test_item5_publish_audit_and_outbox and test_item8_a_new_die_revision_... passed.
- R05 ✔ The DEC-011 gate opens only through the reviewed registry line (engine/rules.py:85). The policy must equal the sheet field by field on create, submit and approve. The sampling rule is checked again at approval (time_standards.py:550). An estimate cannot supersede a measured standard (:607). Planning never makes an estimate or a flagged standard FIRM (snapshot.py:473, apply.py:74/326). Tests: test_items7_8_planning_..., test_sheet_constants_are_the_signed_values.
- R06 ✔ openapi-draft.yaml is bumped to 0.22.0-draft and matches CONTRACT_VERSION (views.py:32; test_api_phase04_contract passed). There is a new submitTimePolicy with If-Match + Idempotency. The bodies validate operator_no 1..99, allowance_class and cause. Publish moves to planning_manager with MFA/BA/SoD unchanged (0062 asserts).
- R07 ✔ (with P2 gap) The E2E runs against the real backend: the sampling verdict «نمونه کافی نیست», the «تخمین» label, and no approve/publish buttons for the engineer. expectNoAxeViolations passes. The page is RTL and the labels are Persian (TimeStudyPage.tsx). However E2E_SCREENSHOT_DIR was unset (orchestrator_e2e_phase04_05.log header), so there are no 1440/1180/768/390 artefacts. The approve/publish/re-study/policy UI paths are not covered by E2E (REV-1112).
- R08 ✔ operator_no is a study-local number and stores no identity (DEC-080 kept; time_study.py validation, serializer only exposes the number). The committed reports/logs have no password, e-mail, home path or names (grep over the 5885 added report lines found nothing). The PGPASSWORD value is never printed.
- R09 ✔ Planning only reads engineering.TimeStandard (snapshot.py, apply.py:_standards_firm). Engineering writes its own table, also from engineering/tools.py.
- R10 n/a No import/integration changes.
- R11 ✔ drill.log PASS, rollback_rehearsal.log failures 0. Head pin is 0063 (events.py:46).
- R12 ✔ 20 + 1200 backend tests and 47 vitest re-run by the reviewer. E2E log committed. The full suite was not re-run after the pin fixes, but every previously failing file passed in the reviewer run.
- R13 ✔ API_RUNTIME.md, openapi-draft.yaml, ERROR_CODES.md, PERMISSION_MATRIX_DRAFT.md and PHASE_04_SECURITY_CHECKLIST.md are updated. Module docstrings name the decision.
- R14 n/a left to the employer at Gate time.

## ISSUES
- REV-1112 [P2] frontend/e2e/phase04.spec.ts:332, reports/phase-04/dec011/logs/orchestrator_e2e_phase04_05.log:1-5. The UI evidence is incomplete. No 4-width screenshots were saved (E2E_SCREENSHOT_DIR unset). No E2E covers the new policy register/submit/approve box, standard approve by the engineering approver, publish by planning_manager, or the re-study dialog. Repro: read the log header and grep the spec for ts-policy-approve / ts-std-publish clicks. Expected fix: an E2E with a 3-operator MEASURED sample through policy approve, standard approve, planning publish and re-study with a cause; screenshots 1440/1180/768/390 saved under reports/phase-04/dec011/. Regression test required: yes (that E2E).
- REV-1113 [P3] control/decisions/DECISIONS_ADDENDUM.csv:124-125. DEC-158/DEC-159 change from OPEN to PROVISIONAL inside a DEC-011 feature commit. The change is consistent with DECISION_LOG.md:597-598, but it is out of scope for this commit. Expected fix: none needed now; keep control reconciliations in [control] commits. Regression test: no.
- REV-1114 [P2] backend/platform_core/engineering/time_method.py:44,164. Interpretation 2 applies the allowance only to the person durations; machine and setup-machine keep the plain median. The sheet says "allowance on basic time" without this split. The interpretation is documented and reversible, but it changes standard values. Expected fix: confirm with the employer. If he rejects it, extend ALLOWANCE_DURATIONS and update test_with_allowance_applies_only_to_the_person_durations. Regression test: yes (that unit test).
- REV-1115 [P2] REPORT.md "Interpretations" 4 + rule 6 not built. A new style/OPC revision is a new exact scope, so a material-only change that creates a new style revision has no published time and needs a new study. That is stricter than sheet item 8 until rule 6 (style-group reuse) exists. Expected fix: a follow-up step for item 6 (style groups approved by engineering, reuse resolution) after employer confirmation. Regression test: yes, when built.

No P0/P1 issue found.

## EMPLOYER ATTENTION (فارسی)
- فرجه (۵٪/۷٪/۷٪) فقط روی زمان کار نفر اعمال شده، نه روی زمان ماشین و انتظار. آیا درست است؟ پیشنهاد: بله.
- بند ۶ برگه (استفاده دوباره از زمان برای مدل‌های یک گروه) هنوز ساخته نشده است. تا وقتی ساخته نشود، هر نسخه جدید مدل، حتی اگر فقط جنس آن عوض شده باشد، مطالعه زمان جدید لازم دارد.
- تأیید استاندارد زمان هنوز برای مالک (owner_admin) هم باز است (استثنای DEC-074). تأیید برگه روش هم برای مدیر تولید باز مانده است. لطفاً تأیید کنید.
- تست UAT صفحه زمان‌سنجی (۳ اپراتور، تأیید، انتشار توسط برنامه‌ریزی) هنوز با تصویر ثبت نشده است.
