VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3h (P10-D16 (a), PROVISIONAL). COMMIT: 8c0aede (parent e954692). Advisory: work ahead of the formal start.
No P0 or P1. One P2 (REV-1461) should be closed before the page is built on this. Backend only; the page was not reviewed.

CHECKS (own runs on own databases, synthetic data)
- R01 ✔ Only P10-D16: product diff of 12 files (with `1007`), tests, docs, report. P10-D17, `control/`, `openapi-draft.yaml` and migrations 1001-1006 untouched.
- R02 ✔ The rule is option (a) of the packet, marked PROVISIONAL with its times. The three extra reads of the owner are recorded there as our reading and not as an answer (packet, "Built in 10.3h", item 3). See EMPLOYER ATTENTION.
- R03 ✔ `reviewed_by`, state and version are written under the lock. Two owners at once: the second waits and gets VERSION_CONFLICT (probe). Same key: the stored answer.
- R04 ✔ 1007 compared with an archive of e954692: `pg_dump` schema identical at base, head, down and up. Catalogue base = down, head = up; base to head differs in five rows only: four grants and `owner_admin` 10.1 -> 10.2. Down after a review and with an owner assigned: not refused, the review stays.
- R05 ✔ ruff, ruff format (594 files), mypy (594 files), makemigrations --check: clean.
- R06 ✔ with REV-1461. Probes: owner role held for one unit only, a custom role with the review permission, and the same plus `hr.payroll.read` are all refused on a hidden estimate (`ESTIMATE_REVIEW_BY_OWNER`); cost officer and commercial manager 403; maker refused also as owner; wrong version 412 and unknown id 404 come first. Owner role withdrawn while the review waits for the lock: refused.
- R07 n/a No page in this step. The page still needs `review_by`, both refusal texts and the MFA case of REV-1461.
- R08 ✔ with REV-1462. One DENIED row per refusal, holding code and reason only; the typed note is not in it, no outbox event, no second row on a replay. Owner views of hidden amounts are logged (`test_the_owner_sees_the_amounts_he_decides_on_and_each_look_is_logged`).
- R09 ✔ The rule sits in `costing/`; `authz` is used through its public functions; no other module changed except the migration head constant.
- R10 ✔ Related tests: 115 + 149 + 187 passed; migration round trips of phases 03 (5), 04 (9), 05 (5), 06 (9) passed. Phase 04 was cut by my own time limit after 6 passes; the last 3 were run separately and passed. 7 own probes. Full suite not run.
- R11 ✔ `review_by` costs no further query: the same number of queries for 2 and 5 estimates.
- R12 ✔ Contract 10.10.0-draft, matrix v10.2, tables, API_RUNTIME and discovery match the code. Gaps: REV-1464.
- R13 ✔ No pay value, password or personal data in the diff, reports and logs. The refusals name no cause; hidden and ordinary estimates have the same keys for the commercial officer, only `review_by` tells them apart (REV-1463). `roles_check` 384/0 and `phase10_drill` 32/0 are from the logs of the report, not run again.
- R14 n/a Owner acceptance at the Gate.

Older tests: the changed ones let Finance review an estimate with a group of one. That is what P10-D16 forbids, so the change is right; no assertion was weakened. The other changes are pins of the head, the owner version and the grants.
Owner approvals stay at 34; the three guard functions are unchanged (schema dumps identical).

ISSUES
- REV-1461 [P2] backend/platform_core/costing/estimates.py:167 (`_right_reviewer`) — the owner can review a hidden estimate without being able to see its amounts. P10-D16 exists so that nobody approves an unseen total, but the review asks for no fresh MFA while the amounts need one. Repro: owner session without fresh MFA; `getEstimate` has no total, unit cost or lines; `reviewEstimate` answers 200, REVIEWED; no row in the access log. — Expected fix: when the needed reviewer is OWNER, require the same fresh MFA as for `hr.payroll.read` (MFA_REQUIRED, not stored for the key), and say so in the contract. — Regression test: stale MFA refused and state unchanged, fresh MFA accepted; an estimate reviewed by Finance needs no MFA, as today.
- REV-1462 [P3] backend/platform_core/costing/commands.py:102 — the DENIED row is written after the refusal has been stored for the key. Repro: let that audit write fail once; the caller gets an error, the repetition with the same key gives the stored 403, and no DENIED row ever exists. A direct call of `estimates.review_estimate` writes none either. — Expected fix: write the row with the stored refusal in one transaction, or state the limit. — Regression test: failing audit, then a repetition; one row in the end.
- REV-1463 [P3] backend/platform_core/costing/read.py:175 — `review_by` = OWNER tells the commercial officer that a labour rate in this estimate is hidden. Before, he could not tell: he sees no amounts in any estimate. Low harm (no rate, group or person) and stated in the report. — Expected fix: leave `review_by` out for callers without `costing.margin.read` or `costing.estimate.review`, or let the employer accept it. — Regression test: key absent for `commercial_officer`.
- REV-1464 [P3] docs/security/PHASE_10_SECURITY_CHECKLIST.md:35 — still says matrix v10.1; T2 and T10 do not say that the owner account now also reads every estimate with its amounts and reviews hidden ones. Rollback: with 1007 undone and the new code still running, nobody can review a hidden estimate (probe: owner without permission, Finance refused). The report names both steps but not that they belong together. — Expected fix: update 2.3, T2 and T10; add that sentence to PHASE_10_TABLES. — Regression test: none.

EMPLOYER ATTENTION
- تأیید نهایی P10-D16: برآوردی که مبلغش از مالی پنهان است را مالک بازبینی کند و بقیه را مدیر مالی. فعلاً موقت اجرا شده است.
- برای این کار، مالک همه برآوردها را با جمع کل، بهای واحد و ریز هزینه می‌بیند. این برداشت ماست و باید تأیید شود.
- اگر خود مالک برآورد را ساخته باشد، بازبینی آن به شخص دومی با نقش مالک نیاز دارد.
- پیشنهاد قیمت روی چنین برآوردی مثل قبل است: مدیر بازرگانی آن را بدون دیدن حاشیه سود صادر می‌کند. آیا قابل قبول است؟
