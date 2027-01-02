VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3n (named deputy for the HR stage, P10-D20 (a); REV-1526, 1528, 1530). COMMIT: a520686 (parent e00bb5e); tests run on HEAD 743803c, which changes nothing in backend or ops. Advisory: work ahead of the formal start.
No P0 or P1. One P2, one P3.

EARLIER ISSUES
- REV-1526 closed. Own run on a database at 1013: a draft role with each of the three rights, then migrate to 1009. Each time `PHASE10_DEPUTY_ROLLBACK_REFUSED` names the role, the head stays 1013, schema and grants are unchanged. A database that stands at 1012 still gets the bare error; the report says so.
- REV-1528 closed. Packet item and the five comments are right.
- REV-1530: the reason for not building it on the server holds. The contract of `GET /me/decision-inbox` allows four kinds and is closed in this step; the page prints an unknown kind as its raw code. The feed opens without a fresh MFA, so that is a decision of its own. What I had asked for at least (waiting cancellations first, days left) is on the pay page since e00bb5e (read in the code; that page has its own review). The open question is written in the packet, marked as not asked yet.

CHECKS (own runs, own databases, synthetic data)
- R01 ✔ Only the named items; no file of `control/`, `handoff/` or `openapi-draft.yaml`.
- R02 ✔ P10-D20 (a) is in the packet with both times; four own choices are listed apart; the name is open.
- R03 ✔ Same lock and same path as 10.3l; no new write.
- R04 ✔ 1012 > 1013 > 1012 > 1013, and 1013 > 1009 > 1013: schema, roles, grants and flags identical. The difference of 1013 is exactly two functions, one role, one permission, three grants. Somebody who is this deputy: refused at 1013, nothing undone. See REV-1567 for the two others.
- R05 ✔ ruff, ruff format, mypy, makemigrations --check: nothing in the product (own run).
- R06 ✔ Probe of the reach: requests about a worker, the production manager, the owner and an HR officer, at every stage: not in his list, 404 for view and decision, no row in the pay log. About the HR manager: only at the HR stage, gone after his decision. No pay record. The HR manager gets `OWN_RECORD`.
- R07 n/a No page in this step.
- R08 ✔ Becoming one: refused for the owner alone (DEC-055), for owner and target who both hold `workflow_approver`, and for the owner naming himself. Person with the HR and the owner stage: each deputy sees and decides only his own stage. See REV-1566 for a deputy who holds another stage. Database past the engine: a decision about a worker or himself at the HR stage is refused, about the HR manager accepted. As the application role: replacing the two rules or switching them off is refused (`roles_check`).
- Cancellation ✔ No part in it, also for a change he approved: not in his list, 404 for view and decision, 403 for asking. The owner decides.
- R09 ✔ PHASE_01 `workflow/approvals.py`: a comment only. The guard of cancellations (1012) is unchanged, rightly: it knows the management stage only.
- R10 ✔ 96 (deputies, cancellation, HR services, inactive person), 74 (matrix, pay role, DEC-055, contract, access), 203 (pins 01 to 06, events, schema, jobs, security), 10 (round trips 03 and 05) passed; six own probe tests passed; `roles_check` 404/0, drill 32/0. Round trips 04 and 06, labour rates: logs of the report, not repeated. Changed older tests only learn the new role and head.
- R11 ✔ No further query per row (test of the list).
- R12 ✔ Contract, runtime, matrix v10.4, tables, jobs and checklist match the code.
- R13 ✔ No pay value, name or password in diff and logs.
- R14 n/a Owner acceptance at the Gate.

ISSUES
- REV-1566 [P2] backend/platform_core/hr/pay.py:421, docs/security/PHASE_10_PERMISSION_MATRIX.md:177 — a deputy who also holds another stage blocks the request he was named for. Probes, request about the HR manager: (a) the owner is his deputy: he approves the HR stage as `DEPUTY`, then can neither approve nor refuse the management stage (`PAY_STAGE_ALREADY_DECIDED`), and `waiting_for` says `STAGE_HOLDER_MISSING`; a submitted request cannot be withdrawn, so it hangs until there is a second owner. (b) The production manager is his deputy: he decides the first stage, and the HR stage then says `DEPUTY_MISSING` although one is named. The same rule applies to the deputies of 10.3l. Nothing is approved wrongly, but nobody is warned when the deputy is named, and the documents speak only of a person who is deputy twice. Fix: say in matrix, packet and checklist that a deputy must hold none of the three stages, and warn or refuse when the role is assigned. Needed before the names are entered. Regression test: both cases.
- REV-1567 [P3] backend/platform_core/migrations/1013_phase10_hr_deputy.py:123 — when a deputy of the production manager or the owner is named, a way back to 1009 or further still stops only at 1010, after 1013, 1012 and 1011 are gone; the labels of estimated times are then lost for good. Own run: head 1010 after the refusal. Documented in PHASE_10_JOBS.md, and as before. Once the deputies are named this is the ordinary case. Fix: when the temporary numbers are replaced, ask for all three roles at the first step; until then a warning in the jobs document to take a backup first. Regression test: way back with a deputy of the owner leaves the labels.

EMPLOYER ATTENTION
- جانشین مدیر منابع انسانی نباید خود شما یا مدیر تولید باشد؛ وگرنه درخواست حقوق او در میانه راه گیر می‌کند. برای دو جانشین دیگر هم کسی را بگذارید که هیچ‌کدام از سه مرحله تأیید با او نیست.
- نام سه جانشین هنوز لازم است و هر کدام را باید یک نفر دوم تأیید کند.
- آیا یک خط یادآوری در صفحه «تصمیم‌های منتظر من» برای تغییر حقوق کافی است؟
