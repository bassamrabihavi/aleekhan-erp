VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3k (REV-1461 to 1464, `may_review`, P10-D12 (b)). COMMIT: 7adb21e (parent 226dda5). Advisory: work ahead of the formal start.
No P0, P1 or P2. Two P3.

EARLIER ISSUES
- REV-1461 closed. The owner's review of a hidden estimate needs the fresh MFA of `hr.payroll.read`: 401, state unchanged, same key works afterwards. Also for somebody with both roles (probe). Finance needs none; the wrong reviewer gets his 403 and is not asked for an MFA.
- REV-1462 closed. Row and stored refusal are one transaction, for costing and for pay. Four identical requests at once: one refusal, one row (probe). A direct call of the service writes no row; stated in the report.
- REV-1463 closed. `review_by` and `may_review` are absent for the commercial officer in read and list.
- REV-1464 closed. Checklist 2.3, T2, T10 and the rollback note are there.

CHECKS (own runs on own databases, synthetic data)
- R01 ✔ Only the named items. P10-D18, P10-D19 and REV-1476 are recorded, not built.
- R02 ✔ P10-D12 (b) is in the packet as the employer's answer, with its time; the four own choices are listed apart from it.
- R03 ✔ Races: tests of the step (deactivation against create, submit and approve, with and without the engine lock). Own probe with the database alone: approval first, the deactivation waits 1.2 s, the approval stays.
- R04 ✔ 1009 down equals a new 226dda5, up equals a new head (schema and catalogue). It adds one function and three triggers, nothing else. A waiting request survives both ways.
- R05 ✔ ruff, ruff format, mypy (602 files), makemigrations --check: clean.
- R06 ✔ `may_review`: all five roles that read estimates and two pairs of roles, each with six estimates (hidden, visible, incomplete, outdated, outdated and hidden, reviewed), in read and list. In all 42 cases it was true exactly when the review then worked. Not the maker and a stale MFA: tests of the step.
- R07 n/a No page in this step; see REV-1512.
- R08 ✔ The refusal for an inactive person stores neither amount, reason nor person for the key. Whoever may not know the request gets the answer of an unknown id. HR manager, production manager and finance manager get 403 on create before any state is told. The refusal is not audited; the caller may read the roster or already knows the request.
- R09 ✔ with REV-1511. `engine/idempotency.py`: without the new argument, or when it answers None, the old path runs unchanged. It is not asked for a replay, MFA, transient refusal or a failure (probe). The two other callers (`engine/commands.py`, `api/idempotent.py`) do not pass it. A claim taken over in between: the row is rolled back, the caller may repeat.
- R10 ✔ 126, 219 and 154 passed. The last group closes a gap of the report: tests of the idempotency engine and flows of phases 01, 02 and 06 that use it. Six own probe tests and an SQL script. `roles_check` 392/0, drill 32/0 and the migration round trips of phases 03 to 06: logs of the report, not run again. Full suite not run.
- R11 ✔ `may_review` costs no query per row (41 queries for 2 and for 4 estimates).
- R12 ✔ Contract 10.11.0-draft, runtime, matrix, tables, events and discovery match the code.
- R13 ✔ No pay value, name or password in the diff and logs.
- R14 n/a Owner acceptance at the Gate.

As the application role with SQL, for an inactive person: a new request in any stage, the submission, an approval at each of the three stages, skipping a stage, moving a request to this person, turning a rejection into an approval, and switching off or replacing the guard are all refused. Rejecting at each stage and withdrawing a draft work.

ISSUES
- REV-1511 [P3] backend/platform_core/engine/idempotency.py:325 — the new hook is called outside the block that releases the claim. If the hook itself fails, the key stays IN_PROGRESS and a repetition gets `IDEMPOTENCY_IN_PROGRESS` until the lease ends; the comment promises a release. Repro: `refused` that raises; then the same key again. Today's two hooks only read values in memory, so it does not happen now; the file is shared. — Expected fix: call it inside the `try`. — Regression test: a hook that raises leaves FAILED_RETRYABLE.
- REV-1512 [P3] frontend/src/pages/PricingPage.tsx:292 — until the page follows, this commit makes it wrong on the branch: without `review_by` the commercial officer reads that it is unknown who reviews the estimate and that he should refresh, which never helps. `PAY_MEMBER_INACTIVE` has no Persian text either, so its code is shown. The report names the first one only as "see hand-back", which is not in the repository. — Expected fix: with the page step: use `may_review`, show nothing about the review when the fields are absent, add the text. — Regression test: page test without the two fields, and one with the refusal.

EMPLOYER ATTENTION
- طبق تصمیم شما، برای شخص غیرفعال تغییر حقوق ثبت، ارسال یا تأیید نمی‌شود.
- اگر تغییری پیش از غیرفعال شدن شخص کامل تأیید شده باشد، در تاریخ شروع خودش اعمال می‌شود و فعلاً راهی برای توقف آن نیست. پاسخ P10-D11 (لغو پیش از شروع) این را روشن می‌کند.
- درخواستی که منتظر تأیید مانده و شخصش غیرفعال شده، باز می‌ماند تا کسی آن را رد کند؛ سامانه به کسی خبر نمی‌دهد.
