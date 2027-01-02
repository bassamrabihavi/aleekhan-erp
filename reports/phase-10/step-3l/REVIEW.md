VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3l (named pay deputies P10-D18 (b), label of estimated times DEC-011 item 7, REV-1511). COMMIT: 574bc01 with its first part 2a0f5b1, read as `git diff 7adb21e 574bc01`; tests run on HEAD 1076104. Advisory: work ahead of the formal start.
No P0 or P1. One P2 (page, next step), two P3.

EARLIER ISSUES
- REV-1511 closed. The hook is called inside the block that releases the claim; `test_a_refusal_that_cannot_be_recorded_releases_the_claim` passes for a failing hook and a failing record.
- REV-1476 closed on the server. Line, estimate, list and offer carry `estimated_time`.

CHECKS (own runs, own databases, synthetic data)
- R01 ✔ Only the three named items; `control/`, `handoff/` and `openapi-draft.yaml` untouched by the step.
- R02 ✔ P10-D18 (b) is in the packet with question and answer times; five own choices are listed apart. The two names and a deputy for the HR stage are left open, not guessed.
- R03 ✔ A role revoked while the deputy decides: refused (test with two sessions). Every pay write holds the lock of the unit of work.
- R04 ✔ 1009 > 1010 > 1011 > 1012 and back: schema dump, roles, grants, versions and permission flags identical at each step, and again after going up. 1010 is refused once anybody was named, also if it ended. See REV-1526.
- R05 ✔ ruff, ruff format, makemigrations --check clean (own run). mypy: log of the report only.
- R06 ✔ A deputy gets 404 for a worker, for the other holder, at another stage, for a draft, for a finished request and after his decision; the answer equals that of an unknown id. Probes: a deputy with a unit scope sees nothing; if the subject keeps his role for one unit only, or loses it, the deputy loses the request. No pay record, rate, estimate or employee list.
- R07 n/a No page in this step; see REV-1527.
- R08 ✔ Becoming a deputy: the owner alone is refused by engine and database, also for the first one. Probe: owner and target who both hold `workflow_approver` cannot approve it, nor can the owner for himself. A role made by hand cannot be activated outside the matrix. Two stages: HR manager who is also the owner's deputy, and one deputy for both, get `PAY_STAGE_ALREADY_DECIDED`. The requester is refused.
- R09 ✔ The change in PHASE_01 `workflow/approvals.py` is one check for these two rights; another role keeps DEC-055 (test). The database guard fires only for a self-approval.
- R10 ✔ 43 (deputies, label, cancellation), 119 (HR services, races, matrix, idempotency), 70 (pay API, access, schema), 184 (labour, jobs, inactive, pay role, DEC-055, security, disclosure, reviewer), 239 (pins 01 to 06, events, contract, costing), 34 and 9 (round trips 03, 04, 06, DEC-011) passed. Seven own probe tests passed. `roles_check` 403/0, drill 32/0. Round trip of phase 05: log of the report, not repeated. Changed older tests only learn the new roles, tables and head.
- R11 ✔ `waiting_for` costs the same number of queries for any page.
- R12 ✔ Contract, runtime, matrix, security checklist and packet match the code; one stale sentence, REV-1528.
- R13 ✔ No pay value, name or password in diff, logs or audit. Each view of a deputy is one log row and needs purpose and fresh MFA.
- R14 n/a Owner acceptance at the Gate.

The label: read by five roles on a hidden and an open estimate. It tells only whether a time was measured; the lines stay hidden from Finance and total, hash and completeness are unchanged. The database writes it whatever is sent, and it cannot be changed later. Estimates from before say null.

ISSUES
- REV-1526 [P3] backend/platform_core/migrations/1010_phase10_pay_deputies.py:155 — the reverse looks only at assignments of its own two roles. If another role, for example a draft made on the role page, holds one of the two rights, it stops with a raw foreign key error instead of a named refusal. Nothing of 1010 is lost; 1012 and 1011 are already undone. Repro: draft role with `hr.payroll_management.deputise`, migrate to 1009. Fix: count such roles in the refusal and name them. Regression test: that case.
- REV-1527 [P2] frontend/src/pages/HrPay.tsx:127,151 — the page offers the decision only to holders of the stage right, so a deputy has no way to decide on the page. `waiting_for`, the two roles and `estimated_time` are not shown either. The report says that pages follow. Fix: in the page step, before a deputy is named. Regression test: page test as a deputy with one request.
- REV-1528 [P3] docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md, P10-D17 item 4 — still calls the exception for the first HR manager an open question; P10-D19 (a) has answered it. Five migration tests also say "1001-1011" beside the head 1012. Fix: text only. Regression test: none.

EMPLOYER ATTENTION
- نام دو جانشین (مدیر تولید و خود شما) را پیش از ورود حقوق واقعی تعیین کنید. هر کدام را باید یک نفر دوم هم تأیید کند.
- برای درخواست حقوق خود مدیر منابع انسانی جانشینی تعریف نشده است؛ فقط یک مدیر منابع انسانی دیگر می‌تواند آن را تأیید کند. لازم است تصمیم بگیرید.
- پرونده پرسنلی شما و مدیر تولید باید به حساب کاربری‌تان وصل باشد؛ وگرنه سامانه نمی‌فهمد درخواست درباره خود شماست.
