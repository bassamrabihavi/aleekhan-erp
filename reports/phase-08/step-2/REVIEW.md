# R2 — rework in bf895c9

VERDICT: PASS (R2; advisory: work-ahead, PHASE_08 not formally started, DEC-036 open; partial scope of 08.2)
PHASE/STEP: PHASE_08 / 08.2 — Database, independent part, rework of REV-1220 – REV-1226    COMMIT: bf895c9 (report sha b7bbea4, base b5bf1a5)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-23, detached worktree at b7bbea4; probes in a scratch copy, databases `test_rev*`

No P0 / P1 / P2 open in this step. REV-1220 – REV-1226 are fixed. REV-1227 stays open with the orchestrator.

EARLIER ISSUES (R1):
- REV-1220 FIXED. `content_editors` is written by the database. My four R1 probes (grade, standard rows, permit, action plan) are refused now. Rejecting or revoking a permit by an editor is refused by the engine only; the database accepts the rejection (probed; declared in REPORT §11).
- REV-1221 FIXED. VERIFIED needs a file added after the last plan approval, and the database sets the time (`phase08_ncr_guard`, `phase08_ncr_evidence_guard`; test passes). A file added after that approval but before the effectiveness check still counts at database level; the engine adds its files in the verify command itself.
- REV-1222 FIXED as written: approved revision of the customer, package of the serial, open window. Two cases remain: REV-1240 in `step-3/REVIEW.md`.
- REV-1223 FIXED. The insert is refused (`ck_quality_grade_approved`, probed; `ck_quality_defect_approved`, test).
- REV-1224 FIXED. The mix is refused in both directions (exclusion constraint, test).
- REV-1225 FIXED. Subject of the defect code compared (test); an approval without a start is refused (probed).
- REV-1226 FIXED. Tests added; log 11 shows both triggers detected. I did not repeat that mutation run.
- REV-1227 OPEN (orchestrator). `grep "DEC-019" control/decisions/DECISION_LOG.md` still ends at Q2 on this branch.

CHECKS:
- R01 ✔ Rework touches the quality models, migrations a and b, factories, tests and documents only.
- R02 ✔ Nothing seeded; new guards on proposed rules are listed in INTEGRATION_NOTES §7.
- R03 ✔ Reviewer runs: `db_roundtrip.sh` ROUNDTRIP OK, schema diff empty (41282 lines); `makemigrations --check` no changes. Periods of one standard never overlap (`ex_quality_spec_revision_in_force`). The migrations were edited in place, which is acceptable only while they are applied to no lasting database; I did not check other machines.
- R04 ✔ Race tests pass, including two approvals of one standard and a retirement against a permit approval.
- R05 ✔ Life cycles equal the engine state machines (test).
- R06 ✔ Contract valid; `effective_to` and the refusal reasons added.
- R07 n/a No UI.
- R08 ✔ `secret_scan.py`: findings=0. `roles_check.sh`: passed=307, failed=0 (reviewer run).
- R09 ✔ No write to a table of another module.
- R10 n/a No integration code.
- R11 ✔ Rollback guard tests pass.
- R12 ✔ Reproduced: schema and race tests 53 passed; contract files plus 08.2 migration tests 1233 passed; ruff 826 files; mypy 525 files. Not repeated: PHASE_03 – 06 migration tests (log 07 is from before the rework, declared; the migration names did not change), related tests of log 06.
- R13 ✔ Discovery §5 / §6.1, contract, report and integration notes updated and in agreement.
- R14 n/a Left to the employer at Gate time.

ISSUES: none new in this step. Engine and permit points: REV-1240 – REV-1245 in `reports/phase-08/step-3/REVIEW.md`.

EMPLOYER ATTENTION: مورد تازه‌ای نسبت به نوبت اول نیست.

---

# R1 — first review

VERDICT: PASS (R1; advisory: work-ahead, PHASE_08 not formally started, DEC-036 open; partial scope of 08.2)
PHASE/STEP: PHASE_08 / 08.2 — Database, independent part    COMMIT: df5bbc5 (follow-ups 797a000, d8695f0; base 57ab5f8)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-23, detached worktree at d8695f0 (ALEEKHAN_PRIVATE_DIR not set)

No P0 / P1. Two P2 (REV-1220, REV-1221) are gaps in the second-person and evidence rules. Nothing can use these tables yet: no API, and no quality permission is seeded. Both must be settled before 08.3 opens an approval command. This PASS covers the 19 tables only; the rest of 08.2 is not built.

CHECKS:
- R01 ✔ `git diff --name-only 57ab5f8 d8695f0`: quality module, three migrations, tests, PHASE_08 documents, role / round-trip scripts, and the migration-head updates the new head forces. No change in `control/`, `handoff/` or `frontend/`; no API or UI. What is not built is listed (REPORT §1) and pinned by `test_tables_models_and_rollback_guard_agree`.
- R02 ✔ Nothing is seeded (`test_nothing_is_seeded_and_no_quality_permission_exists`); no criterion, limit, sample size or defect code. "Per customer only" (DEC-019 Q3) agrees with the employer's card answer in the session record. Narrowing by product type and the N8 guards are labelled proposals. The decision log does not have Q3 yet: REV-1227.
- R03 ✔ Reviewer runs: `db_roundtrip.sh` ROUNDTRIP OK, schema diff empty (41063 lines); `makemigrations --check` no changes; reverse refused while a row exists. 94 triggers and 18 functions counted, as reported. FK, CHECK, UNIQUE and exclusion constraints read in models and guards. Gaps: REV-1220 to REV-1225.
- R04 ✔ (database part) Six two-session race tests pass; the case history is written by the database only. Audit, outbox and idempotency are deferred to 08.3 and declared (REPORT §8.6), so they are not evidenced here.
- R05 ✔ (database part) P08-INV-26 walked through a chain of failed answers; Q4 – Q7 and N8 stay open and are listed. Engine and golden tests are 08.3.
- R06 ✔ Reviewer run: OpenAPI 3.1.0 valid, 78 paths / 97 operations / 59 writes, trial merge valid (667 operations), no collision with the PHASE_07 / 09 / 11 drafts. No operation is routed. Three of my contract mutations (customer_id optional, needs-customer-standard off, remaining_quantity removed) are caught.
- R07 n/a No UI.
- R08 ✔ `secret_scan.py`: findings=0. `roles_check.sh`: passed=307, failed=0 (reviewer run). The runtime role cannot delete masters, change evidence or write the history. No personal data or password value found in the diff.
- R09 ✔ No write to a table of another module. The guards read documents, holds, customers and product classes; the customer row is only locked.
- R10 n/a No integration code.
- R11 ✔ Rollback guard and grants tested; renumbering plan in INTEGRATION_NOTES §2. Permit remainder is not stored.
- R12 ✔ Reproduced: ruff and format (505 files), also from the repository root; mypy 505 files; new tests 76 passed; related tests 65 passed. I dropped 9 generic triggers one at a time: 7 caught, 2 not (REV-1226). Not repeated: PHASE_03 – 06 migration tests (log 07: 25 passed in 2728 s) and the 19 implementer mutations (log 11). Full suite not run (DEC-083).
- R13 ✔ Discovery revision 7, contract, report and integration notes agree on tables, counts and open points, except the sentence in REV-1220.
- R14 n/a Left to the employer at Gate time.

EARLIER ISSUES:
- REV-1208 FIXED. No EXHAUSTED state in table, triggers or contract.
- REV-1209 FIXED in the text and contract (DISCOVERY §4.2b, one formula). The database check waits for the release table of PHASE_07.

ISSUES:
- REV-1220 [P2] backend/platform_core/migrations/0057_wa08b_quality_core_guards.py:11-12, :388, :424, :731; REPORT.md:96 — the text says an approver never approves something he changed himself. That is not true. Only the author (`created_by`) and the submitter are excluded; a person who edited the content earlier, in a separate statement, can approve it. Maker-checker for grades is a rule of the security baseline (l.7). — repro (all four accepted): B changes the rank of A's PROPOSED grade, then approves it; B writes the characteristics and criteria of A's DRAFT standard, A submits, B approves; B raises A's DRAFT permit to 5000, A submits, B approves; B rewrites a PLANNED action, then approves the plan. — expected fix: also refuse the last content editor and the authors / editors of child rows, or record all editors. If this is left to the 08.3 engine, correct both sentences and list it as an engine rule. — regression test required: these four cases.
- REV-1221 [P2] backend/platform_core/migrations/0057_wa08b_quality_core_guards.py:486 — verification evidence from an earlier round counts for a later one. The tests say it is "never collected in advance", but it can be. — repro (accepted): plan approved, VERIFICATION file added before any action is done, action 1 NOT_EFFECTIVE, case back to INVESTIGATED, action 2 planned, approved and EFFECTIVE, then VERIFIED without a new file. The effectiveness check of action 2 still has its own evidence. — expected fix: require a VERIFICATION file added after the current plan approval, better after the last effectiveness check. — regression test required: this path is refused, and accepted with a new file.
- REV-1222 [P3] backend/platform_core/migrations/0057_wa08b_quality_core_guards.py:700 — a permit can be approved although it names a DRAFT standard of another customer, or its window is already over. The match rule §4.2a would refuse to use it, so nothing wrong ships, but an approved permit would be useless. The factory `permit()` builds such a permit by default. — repro: `f.approve_permit(f.submit(f.permit()))`; the serial's customer differs from the standard's customer and the revision is DRAFT. — expected fix: at submission or approval require an APPROVED revision of the serial's customer, a package of the serial and `valid_to` in the future; or name these as engine checks. — regression test required: one case each.
- REV-1223 [P3] backend/platform_core/quality/models.py:92, :140 — a PROPOSED grade or defect may already carry `approved_by` / `approved_at`. The author can fill in another person's name at creation and later change only the status. Revisions, cases and permits exclude this by CHECK. — repro: `f.grade("A+", maker=a, approved_by=b, approved_at=Now())`, then status APPROVED by a: accepted, approver b. — expected fix: CHECK that both columns are NULL while PROPOSED. — regression test required: that insert is refused.
- REV-1224 [P3] backend/platform_core/migrations/0057_wa08b_quality_core_guards.py:348 — a sampling row "for every class" (NULL) may overlap a row for one class. For 1 – 10 pieces a table can hold sample size 5 for every class and 20 for CRITICAL, and it is not defined which one applies. — repro: insert both rows and approve the plan: accepted. — expected fix: say that the specific class wins, or refuse the mix. — regression test required: the chosen rule.
- REV-1225 [P3] backend/platform_core/migrations/0057_wa08b_quality_core_guards.py:548; backend/platform_core/quality/models.py:381 — two smaller gaps: a defect code for MATERIAL can be recorded on a serial case, and a standard can be APPROVED without `effective_from`, although the model says it is "given with the approval". — repro: both inserts accepted. — expected fix: compare `applies_to` with the subject of the case; require `effective_from` on approval or define NULL as "from the decision". — regression test required: one case each.
- REV-1226 [P3] backend/platform_core/tests/test_phase08_schema.py — no test needs `trg_quality_capa_action_d_step_columns` or `trg_quality_deviation_permit_d_step_columns`. REPORT §5 does say its mutation run left out the generic triggers. — repro: drop either trigger, run the file: 34 passed. — expected fix: tests that the completion note of an action and the approval time of a permit are not rewritten later. — regression test required: those two.
- REV-1227 [P3] control/decisions/DECISION_LOG.md:510 (orchestrator, not the implementer) — the log on this branch ends at DEC-019 Q2. Other branches (project-thread-gezt1z, l.518) still log Q3 as the provisional family standard, which the employer's later answer replaced. "New production only" (19:54 UTC) was not found in the log either. — repro: `grep "DEC-019" control/decisions/DECISION_LOG.md` on each branch. — expected fix: record both answers with their time and mark the provisional entry as replaced. — regression test required: none.

EMPLOYER ATTENTION:
- هر مشتری فعال باید معیار گرید تأییدشده داشته باشد؛ بدون آن، محصول او در سیستم گرید نمی‌گیرد و آزاد نمی‌شود.
- مواد ورودی هنوز مشتری ندارند. آیا برای مواد، استاندارد خود کارخانه لازم است؟
- آیا یک نفر می‌تواند یک مجوز را در دو نقش تأیید کند؟
- فعلاً چیزی برای تست شما آماده نیست.
