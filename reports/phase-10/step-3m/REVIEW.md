VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3m (cancelling an approved pay change before its start, P10-D11 (a)). COMMIT: c9f9e05 (diff from 574bc01); tests run on HEAD 1076104. Advisory: work ahead of the formal start.
No P0 or P1. One P2 (page, next step), one P3.

CHECKS (own runs, own databases, synthetic data)
- R01 ✔ Only P10-D11; no permission added, matrix stays 10.3.
- R02 ✔ The answer (a), "until the start date, with a reason and the owner's approval", is in the packet with its time; seven own choices are listed apart, among them that the last possible day is the day before.
- R03 ✔ Both orders against the pay job: cancelled first, the job finds nothing; paid first, `PAY_CANCEL_TOO_LATE`. Two requests or two decisions at once leave one. Without the engine lock the row of the change decides. An undecided cancellation becomes LAPSED with the change and is in the audit.
- R04 ✔ 1012 down equals 1011 and up equals the head, schema and catalogue. Reverse refused while a cancellation exists. It rebuilds two triggers of 1002 with one more edge and one more end state; the way back restores them exactly.
- R05 ✔ ruff, ruff format, makemigrations --check clean (own run). mypy: log of the report only.
- R06 ✔ Ask: only an HR officer, not about himself, also not when he is the owner too (probe). Decide: the owner, or his deputy for a change about the owner. Refused: who asked for the cancellation, who asked for the change, the person concerned. Probe: an HR officer who is also the deputy asks and cannot decide; the owner can neither ask, approve nor refuse for himself. A deputy who refused once gets 404 afterwards, and again when the subject has lost the owner role.
- R07 n/a No page in this step; see REV-1529.
- R08 ✔ Past the engine: changing the stage to CANCELLED without an approved cancellation, or after a refused one; inserting a finished cancellation; moving it to another change; changing reason, note or start date; deciding on or after the start; leaving CANCELLED; pay for a cancelled change; delete; switching off the guards: all refused (tests, probes, `roles_check`, part of it as the application role). That the decider holds the stage is checked by the engine only, as documented.
- R09 ✔ All within HR; the costing and PHASE_01 modules are not changed.
- R10 ✔ Same runs as 10.3l: 43, 119, 70, 184, 239, 34 and 9 passed, seven own probe tests passed, `roles_check` 403/0, drill 32/0. Round trip of phase 05: log of the report, not repeated. Changed older tests only learn the new table, operations and head.
- R11 ✔ The list costs the same number of queries for any number of open cancellations.
- R12 ✔ Contract, runtime, matrix, tables, jobs and events match the code.
- R13 ✔ Probe with a marked text in accepted and refused calls (400, 403, 404, 409, 412): neither the text nor the amount is in an answer of a write, problem, audit row, event, stored answer or log line. The reason is closed to the read-only role. A view needs a purpose and is logged.
- R14 n/a Owner acceptance at the Gate.

Midnight in Tehran: engine and database use the clock of the database. Today is too late, tomorrow is possible, and midnight between check and write is an ordinary 409 (tests).

ISSUES
- REV-1529 [P2] frontend/src/pages/HrPay.tsx:228, frontend/src/pages/HrSkillsPage.tsx:89 — the page does not know the stage CANCELLED. `PAY_STAGE[d.stage].label` has no entry for it, so opening such a request fails while drawing; the list shows the raw code, and the HR page counts it as open. Found by reading, not run. It can only happen once somebody cancels through the API, because the page has no button for it. Fix: stage, two actions, reasons `PAY_CANCEL_TOO_LATE` and `PAY_CANCEL_PENDING` in the page step, before the server part is used. Regression test: list and view of a cancelled request.
- REV-1530 [P3] backend/platform_core/hr/pay_cancel.py:1 — nobody is told that a cancellation waits or that the start date is near; if the owner does not look, the change is paid, and the only trace is LAPSED. The report and packet say so. Fix: at least show on the page how many days are left and put waiting cancellations first. Regression test: page test with a near start date.

EMPLOYER ATTENTION
- لغو تغییر حقوق تا پایان روز پیش از تاریخ شروع ممکن است: منابع انسانی با دلیل می‌خواهد و شما تأیید می‌کنید.
- اگر تا آن روز تصمیم نگیرید، تغییر حقوق اجرا می‌شود و سامانه به شما هشدار نمی‌دهد. آیا یادآوری لازم است؟
- برای تغییر حقوق خود شما، جانشین شما تصمیم می‌گیرد؛ تا جانشین تعیین نشود، لغو آن ممکن نیست مگر با یک مالک دوم.
