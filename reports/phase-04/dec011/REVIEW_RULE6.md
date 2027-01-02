VERDICT: PASS
PHASE/STEP: PHASE_04 follow-up / DEC-011 signed sheet item 6 (style time groups), round 2 after rework 1   COMMIT: 30aae84 (rework) on 34feced; head f376c64 (adds CI fix in test_phase03_schema.py), branch claude/project-thread-gezt1z
Reviewer: aleekhan-reviewer (independent, read-only on source). Advisory while DEC-036 is open.
Scope of this round: re-run what the rework changed (REV-1116..1119) plus the CI fix f376c64. Round 1 is kept below as history.

## Reviewer re-runs (this machine; PG 127.0.0.1:5432; repo .venv; logs outside the repo in /tmp/rev6b)
- `git diff --stat 34feced 30aae84 -- backend frontend ops`: only 3 test files change (test_phase04_style_time_groups.py, test_schema.py, test_api_phase06_flows.py). No production code or frontend change, so the round-1 E2E/vitest/roles results still apply to the code.
- `git diff 30aae84 f376c64 -- backend`: only test_phase03_schema.py. Other files in that range are control/ decision files and one log.
- pytest --create-db test_phase04_style_time_groups + test_schema + test_api_phase06_flows -> 41 passed, exit 0.
- pytest -rA -k "new_revision or newest_qualifying" -> both new REV-1117 tests PASSED (2 passed, 22 deselected).
- pytest --create-db test_phase03_schema.py (on f376c64) -> 32 passed. This matches ci_fix_phase03_schema.log.
- ruff check (4 changed test files): all passed. ruff format --check platform_core/tests: 153 files already formatted. mypy platform_core: no issues in 512 source files. This matches rule6rw1_mypy.log. Round 1 said 520; that count included the 8 extra paths in the ruff scope, and the difference is not a regression.
- `grep -rln style_time_group docs/`: now 7 files, including PERMISSION_MATRIX_DRAFT.md section 17 (line 674), API_RUNTIME.md, ERD.md, PHASE_04_SECURITY_CHECKLIST.md and ERROR_CODES.md.
- E2E log rule6rw1_e2e.log:91 says "build commit ef35f1399eb8" (14:24 UTC 2026-12-30). ef35f13 has the same frontend and production backend as 30aae84. The 8 `phase04-dec011-group-*` screenshots are present in screenshots_rule6/. I looked at group-approved-390: RTL, Persian labels, approved group panel with two member styles, a synthetic-data banner, and no horizontal overflow. The fixed header and bottom nav appear mid-page; this is a full-page capture artefact, as the report says.
- Not re-run: E2E, vitest, drill, rollback rehearsal and roles_check. No code they exercise changed since my round-1 re-runs. I accepted the fresh rule6rw1_* logs (drill PASS; rehearsal failures 0; roles 302/0; vitest 249 passed; E2E 9 + 1 passed).
- Privacy grep over rule6rw1_* logs and RULE6_REPORT.* for passwords, mail addresses and home paths: no hits.

## Round-1 issues
- REV-1116 CLOSED: RULE6_REPORT.md + RULE6_REPORT.json exist. Section 7 lists 11 reversible interpretations, including all the ones named in round 1, plus "same machine = full resource list", "no retire", "style in several groups" and "who reads".
- REV-1117 CLOSED: test_new_revision_of_the_same_style_reuses_its_earlier_time_when_only_material_differs and test_the_newest_qualifying_revision_of_a_source_style_wins (test_phase04_style_time_groups.py:578-613) pass on my run. The first one also asserts restudy_differences == [] and shows there is no reuse before the group exists.
- REV-1118 CLOSED: fresh rule6rw1_* logs (2026-12-30, build ef35f13) and 8 group screenshots at 1440/1180/768/390 are committed.
- REV-1119 CLOSED: the docs are updated (see grep above).

## CHECKS
- R01 ✔ The rework changes only tests, docs and evidence, plus 2 test fixes the orchestrator asked for (test_schema 0064 tables; exact price assertion in the Rahkaran HTTP test) and the CI pin fix f376c64. None of them adds a feature.
- R02 ✔ The rule source is DECISION_LOG.md:582. The interpretations are disclosed as reversible in RULE6_REPORT.md section 7 and listed below for the employer.
- R03 ✔ Unchanged since round 1 (0064 guards). test_schema now includes the 0064 TABLES (test_schema.py:124-141) and passes.
- R04 ✔ Unchanged since round 1 (unit_of_work, locks, If-Match, audit + outbox).
- R05 ✔ The gap from round 1 is now covered: same-style revision reuse and newest-revision-wins are tested and pass.
- R06 ✔ Unchanged since round 1. The f376c64 fix pins matrix v6.3/v6.4 to the migration constants (0062.ROLES, 0064.PREVIOUS_VERSIONS/GRANTS/NEW_PERMISSIONS) at test_phase03_schema.py:295-352. It does not loosen anything: engineering roles may hold only the 0040 + 0064 grants, and only the 0064 new permissions are excused from the "outside actions carry no MFA/BA/SoD flag" check. 32 passed.
- R07 ✔ The 8 group screenshots are committed (screenshots_rule6/phase04-dec011-group-{dialog,approved}-*). E2E log: 9 + 1 passed, real backend.
- R08 ✔ The Rahkaran test now checks exact leaf values and that the staged keys exclude IGNORED_SENSITIVE (test_api_phase06_flows.py:358-449), which is stronger than the old substring check. Privacy grep is clean.
- R09 ✔ Unchanged (engineering owns its tables; planning reads only).
- R10 n/a No import or integration code change. The Rahkaran change is in a test assertion only.
- R11 ✔ rule6rw1_rollback_rehearsal.log (failures 0; 0064 reversed) and rule6rw1_drill.log PASS. There is no migration in the rework.
- R12 ✔ Reproduced by me: 41 + 2 (targeted) + 32 backend tests; ruff, format and mypy clean.
- R13 ✔ The docs are updated (REV-1119 closed).
- R14 n/a Left to the employer at Gate time.

## ISSUES
- REV-1120 [P3] reports/phase-04/dec011/RULE6_REPORT.md:5,60 (and the "Rework 1 (uncommitted)" / "final tree = ef35f13 + uncommitted rework" wording). Problem: the report still says the rework is "NOT YET COMMITTED". It is now commit 30aae84 (and f376c64 adds the CI fix). Repro: `grep -n "NOT YET COMMITTED\|uncommitted" reports/phase-04/dec011/RULE6_REPORT.md`. Expected fix: orchestrator updates the COMMIT SHA line to 34feced + 30aae84 (+ f376c64 CI fix) and fixes the same field in RULE6_REPORT.json. Regression test: no. This does not block PASS.

No P0/P1/P2 issue remains. PASS (advisory while DEC-036 is open).

## EMPLOYER ATTENTION (فارسی)
- بند ۶ (گروه‌های زمان مدل) از بازبینی دوم گذشت. حالا نسخه جدید یک مدل که فقط جنسش عوض شده، زمان نسخه قبلی را به‌کار می‌برد. شرطش این است که آن مدل در یک گروه تأییدشده باشد. آزمون این مورد نوشته شده و قبول شده است.
- برداشت‌های زیر برگشت‌پذیرند و به تأیید شما نیاز دارند. پیشنهاد ما برای همه «تأیید» است:
  - گروه دست‌کم دو مدل دارد.
  - اگر شکل قطعه ثبت نشده باشد، زمان دوباره به‌کار نمی‌رود.
  - اگر دو منبع زمان مناسب باشند، هیچ‌کدام به‌کار نمی‌رود (میانگین گرفته نمی‌شود).
  - زمانِ «تخمین» به‌کار می‌رود، ولی تعهد قطعی نمی‌شود.
  - یک مدل می‌تواند عضو چند گروه باشد.
  - گروه بازنشسته نمی‌شود. برای بیرون آوردن یک مدل، نسخه تازه گروه تأیید می‌شود.
- آزمون پذیرش (UAT) روی صفحه ۱۶ (زمان‌سنجی) با داده ساختگی انجام می‌شود.

---
# ROUND 1 (history)

VERDICT: REWORK
PHASE/STEP: PHASE_04 follow-up / DEC-011 signed sheet item 6 (style time groups; closes REV-1115)   COMMIT: 34feced (parent 152dd22, branch claude/project-thread-gezt1z)
Reviewer: aleekhan-reviewer (independent, read-only on source). Advisory while DEC-036 is open.
Rule source: control/decisions/DECISION_LOG.md:582 (2026-12-24 11:33 UTC, item 6 "a time may be reused for other styles in groups approved by engineering"; item 8 re-study causes).
Background: reports/phase-04/dec011/REPORT.md, REVIEW.md (REV-1115). There is no REPORT.md / REPORT.json for this commit. The commit message calls it "WIP ... not yet reviewed".

## Reviewer re-runs (this machine; PostgreSQL 127.0.0.1:5432; repo .venv; logs outside the repo in /tmp/rev6)
- pytest --create-db test_phase04_style_time_groups + test_phase04_dec011 + test_api_phase04_contract + test_integration_events -> 262 passed, exit 0.
- pytest --create-db phase03/04/05/06 migrations -> 28 passed, exit 0 (45 min). This includes test_0038_..., which failed in rule6_pytest_related.log.
- pytest --create-db phase04 schema / engine services / step7 privacy, phase01 schema, phase05 schema, phase06 matrix, phase03 step7 privacy, api contracts 03/05/06 -> 863 passed, exit 0.
- ruff check: all passed. ruff format --check: 520 files formatted. mypy: no issues in 520 files.
- frontend: tsc --noEmit exit 0. vitest (phase04, phase06.gating, phase06.wiring) 51 passed. eslint on the 4 changed files exit 0.
- ops/db/roles_check.sh -> passed=302 failed=0.
- E2E, real backend, `E2E_SPECS=e2e/phase04-dec011.spec.ts`, installed Chrome channel: 2 passed (including "DEC-011 item 6: style time group ...") + backend-down 1 passed. The 8 group screenshots (dialog and approved, at 1440/1180/768/390) went to /tmp/rev6/shots, outside the repo. I looked at the 390 and 1440 images: RTL, Persian labels, no overflow seen.
- Not re-run: drill.sh, rollback_rehearsal.sh. I accepted rule6_rollback_rehearsal.log (failures 0; 0064 reversed in K/L) and rule6_drill.log (PASS).
- Evidence provenance: rule6_e2e.log, rule6_vitest.log, rule6_roles_check.log and rule6_drill.log are dated 2026-12-25. The e2e build commit is d09c1d5, which is older than the parent 152dd22. So these logs are from an earlier working tree, not from 34feced. My re-runs above replace them for E2E, vitest and roles. rule6_pytest_related.log has 1 failure. After the fix, only that one file was re-run.

## CHECKS
- R01 ✔ The change is limited to sheet item 6 (time_groups.py, 0064, matrix v6.4, resolution + PHASE_05 snapshot read, UI panel). It is a scheduled DEC-011 follow-up (DECISION_LOG.md:582 "code change scheduled after the PHASE_06 Gate packet"). No control or status edits are in the commit.
- R02 ✘ (documentation) The rule itself comes from the signed sheet. The commit takes several readings of it, and they are written down only in the time_groups.py docstring (lines 1-33). They are not in a report or the decision log for the employer: the operation key is the template operation_code; part shape = PART node DXF sha256 + die revision; a shape not on record blocks reuse; the output unit must match; the newest source style revision wins; two sources -> no value; an ESTIMATE source may be reused; a group needs at least 2 styles. See REV-1116.
- R03 ✔ 0064 adds UNIQUE (code, revision_no), one APPROVED per code, decided_by != created_by, reason CHECKs and the code regex. Triggers: no delete, terminal immutable, lifecycle, frozen after DRAFT; members are append-only and insert only while DRAFT. The reverse is refused while groups exist. test_0064_reverse_restores_v63_and_forward_restores_v64 and test_0064_rollback_is_refused_while_a_group_exists passed (my run). grants.sql:95-98 revokes delete from the app role.
- R04 ✔ create/submit/decide run in unit_of_work with select_for_update/lock + If-Match (time_groups.py:132-160, 167-182, 211-258). Each change writes one audit row and one outbox event (_write -> record4). Supersede and approve happen in one transaction. Test: test_group_maker_approver_mfa_audit_and_outbox passed.
- R05 ✔ Reuse only for APPROVED groups while DEC-011 is in the registry, and with exactly one qualifying source; there is never an average (time_groups.py:330-379). Exact scope first; an ambiguous exact scope never falls back (time_standards.py:779-818). PHASE_05 is FIRM only from a MEASURED, unflagged source (test_phase05_schedules_the_reused_standard_firm_only_if_measured passed). Causes are covered by parametrised tests (MACHINE_OR_TOOL, METHOD, PERSON_COUNT, PART_SHAPE, shape not on record, OPERATION_CODE). Gap: REV-1117.
- R06 ✔ openapi-draft.yaml 0.23.0-draft = CONTRACT_VERSION (views.py:32). test_api_phase04_contract passed. The new endpoints use If-Match + Idempotency (write()). Permission per action: manage=engineering_officer, approve=engineering_approver with MFA+BA+SoD, read=ENG/ENGA/PLM/PM (0064 GRANTS). The maker and the submitter cannot approve (time_groups.py:216-217). owner_admin gets no grant (DEC-003).
- R07 ✔ (evidence not committed) Real-backend E2E passes (my re-run). The engineer has no approve button; approval needs a fresh MFA step-up; planning only reads; axe passes. Persian RTL panel and dialog; empty, loading and error states come through DataView. The resolution label «زمان استاندارد گروه» is covered by vitest only. The group screenshots are not in the repo (REV-1118).
- R08 ✔ Payloads hold UUIDs, codes and counts only. Members show style number and name only. No person data. A grep of the rule6 logs for password/e-mail/home paths found nothing ("PGPASSWORD set: no" only).
- R09 ✔ Engineering writes only its own new tables. Planning only reads (snapshot.py:465-467 via find_for_operation).
- R10 n/a No import or integration change.
- R11 ✔ rule6_rollback_rehearsal.log PASS (failures 0). rule6_drill.log PASS. Head pin is 0064 (events.py:46), and test_integration_events passed.
- R12 ✔ (by reviewer re-run) 262 + 28 + 863 backend, 51 vitest, roles 302/0 and E2E 2+1 were all reproduced on this tree. The committed E2E/vitest/roles/drill logs are from an older tree (see provenance).
- R13 ✘ Only openapi-draft.yaml and EVENT_CATALOGUE.md are updated. Matrix v6.4 and the new tables/endpoints are missing from docs/security/PERMISSION_MATRIX_DRAFT.md, docs/api/API_RUNTIME.md, docs/db/ERD.md, docs/security/PHASE_04_SECURITY_CHECKLIST.md and docs/engine/ERROR_CODES.md. The previous DEC-011 step updated all of these. See REV-1119.
- R14 n/a Left to the employer at Gate time.

## ISSUES
- REV-1116 [P2] commit 34feced (no reports/phase-04/dec011 rule-6 REPORT.md/.json); backend/platform_core/engineering/time_groups.py:1-33. Problem: there is no step report. The rule-6 interpretations (operation key = template code; part shape = DXF + die, a missing shape blocks reuse; same output unit; newest source revision; ambiguity -> no value; ESTIMATE reusable; at least 2 styles per group; PLM/PM read) are not listed for the employer as reversible interpretations. Repro: `git show --stat 34feced | grep REPORT` finds nothing; grep DECISION_LOG.md for "item 6" shows only line 582. Expected fix: write REPORT.md + REPORT.json (handoff template) with an "Interpretations taken" list and the true evidence log set. Regression test: no.
- REV-1117 [P2] backend/platform_core/tests/test_phase04_style_time_groups.py (no case). Problem: the commit says it closes REV-1115, but no test covers REV-1115's scenario: a new revision of the SAME style (material-only change) reuses the time of the earlier revision. The "newest source revision per style" rule (time_groups.py:371-375) is not tested either. From reading the code it should work (the style is a member of its own group; the exact revision is excluded), but nothing proves it. Repro: grep the test file for a second chain revision of one style; there is none. Expected fix: add tests for (a) style A rev 2 reusing A rev 1 inside an approved group when only the material differs; (b) two revisions of the source style that both qualify -> the newest is used. Regression test: yes (those two).
- REV-1118 [P2] reports/phase-04/dec011/screenshots/ (no phase04-dec011-group-* files); logs/rule6_e2e.log:8,91 (2026-12-25, build d09c1d5). Problem: the UI evidence for the new panel is not committed, and the committed E2E/vitest/roles/drill logs are from an earlier tree than 34feced. Repro: `ls reports/phase-04/dec011/screenshots | grep group` returns nothing; `git merge-base --is-ancestor d09c1d5 152dd22` is true. Expected fix: re-run E2E (E2E_SPECS=e2e/phase04-dec011.spec.ts, screenshots to the step folder), vitest, roles_check and drill on the reviewed commit, and commit the logs and the 8 screenshots. Regression test: the existing E2E.
- REV-1119 [P2] docs/security/PERMISSION_MATRIX_DRAFT.md, docs/api/API_RUNTIME.md, docs/db/ERD.md, docs/security/PHASE_04_SECURITY_CHECKLIST.md, docs/engine/ERROR_CODES.md. Problem: matrix v6.4 (3 new permissions, 4 role version bumps), the two new tables with their guards, the 6 endpoints and the reuse resolution block are not documented. Repro: `grep -rln style_time_group docs/` lists only openapi-draft.yaml and EVENT_CATALOGUE.md. Expected fix: update these docs like the 0062/0063 step did. Regression test: no.

No P0/P1 issue found. REWORK because R02 (documentation) and R13 lack evidence. After REV-1116..1119 are fixed, this should be re-reviewed quickly.

## EMPLOYER ATTENTION (فارسی)
- بند ۶ برگه روش ساخته شد. مهندسی مدل‌ها را گروه می‌کند و مدیر مهندسی گروه را تأیید می‌کند. بعد از آن، زمان منتشرشده یک مدل برای همان عملیات در مدل دیگر گروه به‌کار می‌رود. شرط این است که ماشین یا ابزار، روش، تعداد نفرات و شکل قطعه یکسان باشد. تفاوت جنس مانع نیست.
- یک مدل تنها نمی‌تواند گروه شود (دست‌کم دو مدل). یعنی نسخه جدید یک مدل که فقط جنسش عوض شده، فقط وقتی زمان قبلی را می‌گیرد که آن مدل عضو یک گروه تأییدشده باشد. آیا درست است؟ پیشنهاد: بله.
- اگر شکل قطعه (فایل الگو یا قالب) ثبت نشده باشد، زمان دوباره به‌کار نمی‌رود و مطالعه جدید لازم است. اگر دو مدل گروه هر دو زمان مناسب داشته باشند، هیچ‌کدام به‌کار نمی‌رود (میانگین گرفته نمی‌شود). پیشنهاد: تأیید.
- زمانِ «تخمین» هم با همان برچسب در مدل دیگر گروه به‌کار می‌رود، ولی هیچ‌وقت تعهد تحویل نمی‌شود. پیشنهاد: تأیید.
