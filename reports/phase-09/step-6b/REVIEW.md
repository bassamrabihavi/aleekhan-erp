VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open)
PHASE/STEP: PHASE_09 / 09.6 follow-ups (09.6b)   COMMIT: 76a7b43c, base 46e92906
REVIEWED: 2027-01-02, detached worktree at 76a7b43c, throw-away databases. New findings REV-1947 to 1949: 1 x P2 (older than this step), 2 x P3, no P0/P1.

REV-1941 to 1946 are closed; REV-1941 leaves a rest when two orders share one forecast line (REV-1947).
REV-1948 should be closed before planning is used with real orders. It is not caused by this step.

## EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1941 | closed for the reported case; rest in REV-1947 | `planning/programs.py:725-733`; own test run: total 22 and not 17, second lowering right; log 07: 17 on the old code |
| REV-1942 | closed | `planning/snapshot.py:251-253`, `:444`, `:461-462`, `planning/apply.py:308`; own: frozen and open operations, scope, hold, no new commitment; old code fails (log 07) |
| REV-1943 | closed | `commercial/changes.py:251`, `:507`, `:541`, `:590` and the guard in 0909; own: approve and apply refused, reject and withdraw work, also for an approved one; only the requester. The order row is locked before its state is read |
| REV-1944 | closed | `0909`, `bring_along`; own: the two new migration tests, and a probe with a two-line order (one line gone, one not) and a serial re-opened by a counted return: all got their right states |
| REV-1945 | closed | `api/phase02/serializers.py:349`, `OrdersPage.tsx:665`, `ChangesPage.tsx:374-377`; screenshots looked at: order 768, form 390 |
| REV-1946 | closed | Docstring and labels changed; PARTIAL in `REPORT.json` is explained by the schema (notes section 37) |

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = a temporary test, deleted afterwards.

- R01 ✔ No change in `handoff/`, `control/`, `openapi-draft.yaml` or `STATE_TRANSITIONS.md` (`git diff --stat`, own). The changes in PHASE_02 and PHASE_05 are those of the findings. The goods list and the serial numbers are named in the report.
- R02 ✔ DEC-127, DEC-128 and DEC-131 applied as answered. The withdrawal of an approved request is a technical way out, listed as open question 2, and works only while the order is FULFILLED.
- R03 ✔ Own: `test_phase09_migrations.py` passed (texts restored word for word, second run changes nothing, reverse refused while a delivery state exists, unclear state stops the migration). `makemigrations --check`: no change. PHASE_05, 07 and 08 migrations: logs 34 and 35.
- R04 ✔ The commands still write audit and event in one transaction. The migration writes neither for the older departures; this is disclosed, and only development and test databases can have such rows today.
- R05 ✔ with REV-1947 and REV-1948. A run of snapshot version 1 is refused without a write (own).
- R06 ✔ Own: store flows, delivery flows and both contract tests, 73 passed. `listFgCountGoods` needs `fg.count.manage`, answers 404 outside the scope, 409 after the submit, and has no quantity. `shipped_qty` is absent while it is 0.
- R07 ✔ Logs 40, 41, 42: Playwright 22 + 1 and 10 + 1 passed, fidelity 2 passed. Three of the twelve screenshots looked at: RTL, inside the page, Persian labels. Not repeated.
- R08 ✔ No permission seeded. No secret or real data found in the diff, report and logs. The blind list is blind; the rest of REV-1924 (other windows) is open question 1.
- R09 ✔ Commercial asks the delivery only through `commercial/ports.py`. Planning only reads `phase09_serial_facts`, the function its demand view already uses.
- R10 n/a No import.
- R11 ✔ Rollback described and guarded. Races: 89 + 90 passed (logs 30, 31), not repeated.
- R12 ✔ Own: 127 passed (planning, status, PHASE_02 changes, PHASE_09 migrations) and 73 passed (API) on the exact commit; ruff, format and mypy clean. The orchestrator's logs 30 to 35 name the tree 40473055 with the changes not yet committed, so they do not prove the commit by themselves; the own runs do for the main parts. Failed first runs are kept and explained.
- R13 ✔ with REV-1949. Section 37 lists what the shared registers need at the integration.
- R14 n/a Left to the employer.

## ISSUES
- REV-1947 [P3] `planning/programs.py:728-733` (`demand_buckets`) — **with two orders on one forecast line the total is too high after one is lowered.** The freed forecast is given back in full, although the second order had found only a part of it and has more pieces than its ledger row says. It can never consume the rest: an order consumes once, and `consumption_pending` stays false. The flag `consumption_stale` is set, so it is not silent.
  Repro (probe, ledger and demand as test doubles): forecast 25; A orders 20 and consumes 20, B orders 10 and consumes 5; A is lowered to 10 → firm 20, remaining 10, total **30**. By INV-05-01 (`bucket_total`) right is max(20, 25) = 25. (The code before this step said 20.)
  Fix: take as valid `min(forecast, sum of the ordered quantities of the lines that have a ledger row and still match)`; keep the rule that a delivery alone gives nothing back. Test: the repro, for both orders.
- REV-1948 [P2, older than this step] `planning/snapshot.py:427-429`, `:444-445`, `:569-572`; `planning/apply.py:131-142` — **one started operation whose standard or route is no longer valid stops every later plan, and a delivered serial stays in all plans, so this risk never ends for it.** Every operation that starts before the freeze limit counts as frozen, also one that is long past, and is copied into each new version. If the serial then cannot be built, it is dropped from the run, and the apply answers `FROZEN_OPERATION_MOVED` for the whole plan.
  Repro (probe): committed plan, first operation frozen, all 10 pieces gone, no published standard for that style any more → `NO_APPROVED_STANDARD` (HARD) for a serial that owes nothing, and the apply of all other serials is refused. The same happens for a serial that is not delivered, so the cause is in PHASE_05. By reading also with a new released route without the old operation.
  Fix: take a frozen operation from the committed version as it is, without asking for a valid standard or route; and decide with open question 3 when past operations of a delivered serial leave the plan. Test: the repro, with a second serial that is planned normally.
- REV-1949 [P3] `docs/discovery/PHASE_09_INTEGRATION_NOTES.md`, section 37, open question 3 — the text says that a delivered serial keeps its frozen operations "until they are past". They stay also afterwards (probe: horizon 1, 2 and 3 days later, the operation is in each run with a negative start, 960 to 3840 minutes before the horizon). The employer would decide on a wrong fact. Fix: correct the sentence, or the behaviour with REV-1948.

## EMPLOYER ATTENTION
- سه سؤال باز است: پنهان‌کردن موجودی دفتری در پنجره‌های دیگر هنگام شمارش کور؛ چه کسی درخواست تأییدشده سفارشِ کامل ارسال‌شده را می‌بندد؛ حذف عملیات ثابتِ سریال تحویل‌شده از برنامه.
- پیش از پاسخ به سؤال سوم بدانید: این عملیات اکنون برای همیشه در برنامه می‌ماند، نه فقط تا گذشتن زمان آن (REV-1949).
- پیش از استفاده واقعی از برنامه‌ریزی، REV-1948 باید رفع شود؛ وگرنه نامعتبر شدن زمان استاندارد یک سریال می‌تواند اعمال کل برنامه را متوقف کند.
