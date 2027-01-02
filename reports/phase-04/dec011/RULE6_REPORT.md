```
PROJECT: Aleekhan
PHASE: PHASE_04 (follow-up after the PHASE_06 Gate packet: DEC-011 signed sheet item 6)
STEP: DEC-011 rule 6 - style time groups (report field "step" = 04.8 in RULE6_REPORT.json, the last PHASE_04 step; there is no own step number)
COMMIT SHA: 34fecedefed7fa85e9f349bf1a1a1abc2574fc6d (rule 6) + rework 1 (REV-1116..1119) NOT YET COMMITTED on top of ef35f13
BRANCH/PR: claude/project-thread-gezt1z
STATUS: COMPLETE (pending review)
TIME OF REPORT (UTC): 2026-12-30
IMPLEMENTER: Claude Code (aleekhan-implementer)
SOURCE BASELINE: handoff v1.0; rule source control/decisions/DECISION_LOG.md 2026-12-24 11:33 UTC (signed method sheet, item 6 + item 8)
```

## 1. PURPOSE & ACCEPTANCE IDs
- Signed DEC-011 sheet item 6: "a time may be reused for other styles in groups approved by engineering"; item 8:
  re-study only on machine / tool, method, number of people, part shape (never material). Closes REV-1115 (a new
  revision of a style whose only change is material had to be re-studied).
- In scope: style time group revisions (engineering makes, head of engineering approves), the reuse resolution in
  `resolveTimeStandard` and in the PHASE_05 snapshot, the UI panel on the time-study page (page 16).
- Rework 1 (this report): REV-1116 (this report + interpretations), REV-1117 (two new tests), REV-1118 (fresh logs
  and screenshots of the final tree), REV-1119 (docs); plus two test fixes asked by the orchestrator (test_schema
  table list for 0064; an exact assertion in the Rahkaran HTTP test).
- Out of scope: any re-study workflow change, retire of a group, automatic grouping.

## 2. ACTUAL CHANGES
Rule 6 (commit 34feced; unchanged by the rework):
- `backend/platform_core/engineering/time_groups.py` (create / submit / decide, `find_reusable`, `restudy_differences`),
  `time_models.py` (StyleTimeGroup, StyleTimeGroupMember), `time_standards.py` (`find_for_operation`, `reuse` on the
  resolution), `planning/snapshot.py` (`time_reuse`), `api/phase04/*` (7 endpoints), `engine/events.py` (5 events, head 0064).
- Migration `0064_dec011_style_time_groups` (two tables, guards, matrix v6.4). Contract `0.23.0-draft`.
- UI `frontend/src/pages/TimeStudyPage.tsx` panel «گروه‌های زمان مدل», `frontend/src/api/phase04.ts`, e2e spec.

Rework 1 (uncommitted):
- `backend/platform_core/tests/test_phase04_style_time_groups.py`: `_source(on=...)`, `_next_revision`, and
  `test_new_revision_of_the_same_style_reuses_its_earlier_time_when_only_material_differs` (REV-1117 a),
  `test_the_newest_qualifying_revision_of_a_source_style_wins` (REV-1117 b).
- `backend/platform_core/tests/test_schema.py`: the 0064 `TABLES` join the expected table set.
- `backend/platform_core/tests/test_api_phase06_flows.py`: the price check compares exact values (`_leaf_values`,
  `PRICE`) and checks the staged `mapped` keys never include `IGNORED_SENSITIVE`, instead of a substring search for
  "1234" (which matched a random UUID once).
- Docs: `docs/security/PERMISSION_MATRIX_DRAFT.md` section 17 (v6.4), `docs/api/API_RUNTIME.md` (0.23.0-draft
  endpoints and the reuse block), `docs/db/ERD.md` section 12 (0062-0064), `docs/security/PHASE_04_SECURITY_CHECKLIST.md`
  (threat row + 1.3 / 1.4), `docs/engine/ERROR_CODES.md` (no new code; reasons, DB names, rollback refusal).
- Evidence: `reports/phase-04/dec011/logs/rule6rw1_*.log`, `reports/phase-04/dec011/screenshots_rule6/` (77 PNG,
  among them the 8 `phase04-dec011-group-*`).

## 3. DATA INTEGRITY
- 0064: UNIQUE (group_code, revision_no), one APPROVED per code, decided_by != created_by, reason CHECKs, code regex;
  triggers: no DELETE, terminal REJECTED / SUPERSEDED, lineage immutable, lifecycle, frozen after DRAFT; members
  UNIQUE (group, style), append-only, insert only while DRAFT. grants.sql revokes DELETE (group) and UPDATE / DELETE
  (members) from the app role.
- create / submit / decide run in one unit of work with row locks and If-Match; approval and supersede of the old
  revision are one transaction; one audit row + one outbox event per change.
- The reuse is computed at read time and never stored; nothing in a standard changes.

## 4. SECURITY EVIDENCE
- Matrix v6.4: read = ENG, ENGA, PLM, PM; manage = ENG; approve = ENGA (MFA + BA + SoD); owner_admin none (DEC-003).
- Maker / submitter cannot decide (engine + DB CHECK); stale MFA -> 401 MFA_REQUIRED; tests listed in the security
  checklist row "Style time groups". roles_check passed=302 failed=0.
- No person data: payloads hold UUIDs, codes, counts; members show style number and name.

## 5. TEST EVIDENCE (final tree = ef35f13 + uncommitted rework; machine: Linux container, PG 16 127.0.0.1:5432)
| Check | Result | Log |
|---|---|---|
| ruff check / ruff format --check | all passed / 520 files already formatted | logs/rule6rw1_ruff_check.log, logs/rule6rw1_ruff_format.log |
| mypy platform_core | no issues in 512 source files | logs/rule6rw1_mypy.log |
| pytest phase04 set (style groups, dec011, engine services, api phase04 contract + flows, phase04 schema, privacy grid, step7 privacy, test_schema, phase01 schema, phase03 step7 privacy, integration events, rules state) | 474 passed | logs/rule6rw1_pytest_phase04.log |
| pytest phase05/06 set (phase06 matrix, phase05 schema, phase05 engine services incl. snapshot, api phase05 / phase06 / phase03 contract, api phase06 flows (Rahkaran test), phase06 engine services) | 791 passed | logs/rule6rw1_pytest_phase05_06.log |
| pytest migrations phase03/04/05/06 | 28 passed | logs/rule6rw1_pytest_migrations.log |
| ops/db/roles_check.sh | passed=302 failed=0 | logs/rule6rw1_roles_check.log |
| ops/backup/drill.sh | drill PASS | logs/rule6rw1_drill.log |
| ops/backup/rollback_rehearsal.sh | rehearsal PASS (failures: 0; 0064 reversed in K and L) | logs/rule6rw1_rollback_rehearsal.log |
| frontend tsc --noEmit / eslint . | exit 0 / exit 0 | logs/rule6rw1_tsc.log, logs/rule6rw1_eslint.log |
| vitest run | 22 files, 249 passed | logs/rule6rw1_vitest.log |
| E2E phase04 + phase04-dec011 (real backend; bundled chromium from PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb) | 9 passed + backend-down 1 passed | logs/rule6rw1_e2e.log |

Screenshots 1440 / 1180 / 768 / 390: `screenshots_rule6/phase04-dec011-group-dialog-*` and `...-group-approved-*`
(plus the other phase04 states). The build stamp in the footer reads ef35f13 because the rework is not committed
(the rework changes no frontend file). Full-page captures show the fixed top bar / bottom navigation painted in the
middle of the long page (capture artefact of fixed elements, seen in earlier runs too), not a layout overlap.
The earlier `rule6_*.log` files are superseded by `rule6rw1_*.log` (REV-1118).

## 6. DEMO
Test environment, synthetic data only. As `engineering_officer`: page 16 (زمان‌سنجی) -> «گروه‌های زمان مدل» ->
«گروه جدید»: code, name, at least two styles -> ثبت -> ارسال. As `engineering_approver` (fresh MFA): تأیید. Then a
style of the group whose operation (same template code, same machine / method / people / part shape) has no own
published standard shows the other style's time labelled «زمان استاندارد گروه».

## 7. ISSUES / DECISIONS - Interpretations taken (reversible; listed for the employer)
Each reading below is how the code behaves today; a different employer answer changes only `time_groups.py` (and,
for 7, the lifecycle edges) and its tests.
1. **Operation key = template code.** "The same operation" of two styles = the two OPC operations carry the same
   `operation_code` of the operation template they were created from. An operation without a template is never
   reused (no stable key).
2. **Part shape not on record blocks reuse.** Part shape = the operation's PART node: pattern DXF SHA-256 + die
   revision. If either side has no shape on record (no node, not a PART, neither pattern nor die), the two cannot be
   shown equal and the time is not reused (re-study needed).
3. **Ambiguous match gives no reuse.** If after the rules more than one source standard remains (two styles, or two
   method variants, both qualify) nothing is reused (never an average, never a pick). Also, if the exact scope has
   two published variants it stays ambiguous and never falls back to a group.
4. **Estimate can be reused but never FIRM.** A source standard with basis ESTIMATE (or flagged for re-study) is
   reused with its label «تخمین»; PHASE_05 never makes it a FIRM commitment. Only a MEASURED, unflagged source is
   FIRM-eligible.
5. **A group needs at least two styles.** A one-style group is refused (400 REQUIRED). Consequence: a new revision of
   style A (material change only) reuses A's earlier time only when A is in an APPROVED group with at least one other
   style (test `test_new_revision_of_the_same_style_reuses_its_earlier_time_when_only_material_differs`).
6. **Output unit must match.** A time per piece is never used for a time per pair (DEC-058); a different output unit
   blocks reuse (it is not a re-study cause of item 8, but the time is not comparable).
7. **Same machine = same resource class and quantity.** Machine / tool is compared on the full resource requirement
   list of the operation: resource class, quantity, concurrency and the die / jig / cliche revision. Any difference
   blocks reuse (cause MACHINE_OR_TOOL).
8. **No retire; only a new revision supersedes.** A group revision goes DRAFT -> SUBMITTED -> APPROVED / REJECTED;
   an APPROVED revision ends only when a newer revision of the same code is approved (SUPERSEDED). There is no
   retire / delete; to stop reuse engineering approves a new revision without the style.
9. **A style may be in more than one group.** Members are unique per group only, so a style can belong to several
   APPROVED groups. The code collects the source candidates from all styles that share any approved group with the
   target; the one-source rule (3) applies across all of them. The reuse block names the first shared group by
   `group_code` (alphabetical) that contains the source style.
10. **Newest source revision wins.** Per source style, only its newest style revision *among the qualifying
    standards* counts (test `test_the_newest_qualifying_revision_of_a_source_style_wins`). If the newest revision's
    standard does not qualify (e.g. its shape changed), an older qualifying revision of that style can still be
    used. The target style's other revisions count as sources too (the style is a member of its own group).
11. **Who reads.** planning_manager and production_manager read groups (they see why a time was reused); only
    engineering_officer makes and engineering_approver approves; the owner has no grant (DEC-003).

Open: none blocking. Question for the orchestrator: the report schema needs a step number; "04.8" is used.

## 8. ROLLBACK
`python manage.py migrate platform_core 0063_dec011_time_method` on an environment without groups (the reverse is
refused while a group row exists: `STYLE_TIME_GROUP_ROLLBACK_REFUSED`). Proven by
`test_0064_reverse_restores_v63_and_forward_restores_v64`, `test_0064_rollback_is_refused_while_a_group_exists` and
`logs/rule6rw1_rollback_rehearsal.log`. The rework itself has no migration.

## 9. REVIEW REQUEST
Request PASS. Check: section 7 interpretations; the two REV-1117 tests; docs (REV-1119); logs `rule6rw1_*` and
`screenshots_rule6/phase04-dec011-group-*` (REV-1118).

## 10. NEXT STEP
Proposal only: orchestrator commits the rework, then re-review of rule 6.
