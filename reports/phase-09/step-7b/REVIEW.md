VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open; DEC-188 is PROVISIONAL)
PHASE/STEP: PHASE_09 / 09.7 follow-up (09.7b, F-2)   COMMIT: cef90330, base 4eaac57c
REVIEWED: 2027-01-02, tree at cef90330, throw-away database. New findings REV-1961 to 1964: 1 x P2, 3 x P3; no P0/P1.

Inside PHASE_09 the rule holds: I found no answer that gives the counter the quantity of his place. Outside it there is one way that the checklist does not name (REV-1961): close it or disclose it before PHASE_09 gets its permissions.

## THE RULE, CHECKED AGAINST THE CODE
- Every view of `api/phase09` was read. All reads and write answers with a store quantity pass through `blind.py`. Those left out (eligibility, summary of dispatch, locations, documents, goods list) have none; the closeout only says what has left.
- Who is hidden from: the starter, or whoever has a line (`Counting`). A line cannot be taken over by somebody else (`counts.py`, "only its counter corrects a line"), so nobody gets his sight back before the submit.
- Sums: the whole history of a release, `dispatchable_qty` of its other places, the commitments and the two figures of the summary are hidden too. Right: each one minus the visible rest gives the number.
- No refusal of `dispatch/` contains a stock number (own search).
- The switch `FG_COUNT_HIDES_STOCK = False` gives the former answers; tested for every read.
- The checklist says what stays open (paper, colleagues, pages of QC, first look before the first line, trial moves, a repeated key). That list is honest, except for REV-1961.

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = a temporary test, deleted afterwards.

- R01 ✔ `api/phase09`, its contract, pages 26 and 27, tests, notes, checklist. `dispatch/`, `handoff/` and `control/` untouched.
- R02 ✔ DEC-188 is in the decision log (branch of PHASE_06, 5fa42c9d): asked 10:10 UTC, default from 12:10 UTC, PROVISIONAL. The two open questions are left to the employer.
- R03 ✔ No migration; log 09: no changes detected.
- R04 ✔ No write, lock or rule changed, only answers. The stored answer of a key keeps what was shown then; disclosed.
- R05 n/a
- R06 ✔ Nullable quantities and the required `hidden_by_count`, the same in contract, code and client; the requests keep a number (`ShownPick`, `ShownOutcome` are answers only). Own: contract and blind tests passed.
- R07 ✔ with REV-1963 and REV-1964. Null is shown as "پنهان" with the reason, never as 0; the pick and receive dialogs stay usable. Own: `phase09.test.tsx` 49 passed. Log 40: E2E with backend up and down. Log 41: fidelity of both pages.
- R08 ✔ with REV-1961. No new permission. No secret or personal data in diff and logs; log 42: 0 findings.
- R09 ✔ Only reads of the own tables.
- R10 n/a
- R11 ✔ One query more for everybody, at most three in all for a counter, tested with pages of 1 and 50. Perf: log 04 and log 11 of step-7-merge2 (10 passed). Drill and rehearsal: logs 12 and 13, both PASS on 0f9ed872; no migration since.
- R12 ✔ Own: 35 tests passed (blind, contract, horizon, machine out of use). Logs 30 and 31: 51 and 55 passed. The 4 failures of logs 01 and 02 are old assertions without the new field. The folder `step-7-merge2/` has to be committed.
- R13 ✔ with REV-1961. Section 42, contract and checklist agree with the code otherwise.
- R14 n/a Left to the employer.

## ISSUES
- REV-1961 [P2] `api/phase07/serializers.py:249` (`fg_received_qty`), `docs/security/PHASE_09_SECURITY_CHECKLIST.md` row F-2 and 2.4 — **the counter can read what was received from a batch in the production answers.** Receiving goods itself needs `production.batch.read`, so both warehouse roles have it. If a batch lies in one place and nothing has left, that is exactly the book quantity; if something has left, the shipment lines give the rest. Checklist 2.4 says "nor in any other answer", and F-2 lists the other ways but not this one.
  Repro (probe): 7 pieces received into `a`, count started by `wo`. `GET /fg/stock` → `on_hand_qty` null. `GET /production/batches` and `GET /production/batches/{id}`, same person → `fg_received_qty: 7`, `finished_qty: 10`, `receivable_qty: 3`.
  Not P1: only the API gives it, no page shows the field; the count is approved by another person; the QC pages tell a similar number, which is disclosed.
  Fix: either hide `fg_received_qty` and `receivable_qty` there through a small port that PHASE_09 fills (owner: PHASE_07), or name it in F-2 and correct 2.4. Test: the repro; if it is only disclosed, no test.
- REV-1962 [P3] `api/phase09/blind.py` `returns`, `Counting.returns` — **hiding returned goods in a counted quarantine costs something and protects nothing.** Goods of a return cannot be counted, so their number is no answer to a count; the same person also reads it as `refused_qty` of the shipment line. The price is that he cannot close that return from the page until the submit.
  Repro (probe): 3 pieces refused and counted into `q`, count of `q` started. `getReturn` → `qty` and `counted_qty` null; `getShipment` → `refused_qty: 3`; the goods list of the count is empty.
  Fix: hide a return only when its good part went to the counted place as a release. Keep the rest visible, also in stock and ledger. Test: in a counted quarantine the return shows its parts and can be closed from the page; the case with a good part stays hidden.
- REV-1963 [P3] `frontend/src/pages/fgDialogs.tsx:32,58` — **the warning about a discrepancy disappears while the quantity is hidden.** With "this is the final count" ticked, a short receipt opens a discrepancy. The page says so only when it knows the difference; for the counter it stays silent.
  Fix: when the quantity is hidden and the box is ticked, say without a number that a discrepancy opens if fewer pieces than released are entered. Test: vitest for that case.
- REV-1964 [P3, disclosed in the report] evidence — no picture of pages 26 and 27 with hidden quantities exists in any of the four sizes. Fix: one E2E case in which a user counts and opens both pages, at 1440, 1180, 768 and 390, before the Gate packet.

## EMPLOYER ATTENTION
- DEC-188 هنوز موقت است: تا پایان شمارش، موجودی محل از چشم شمارنده پنهان می‌ماند. تأیید یا رد با شماست؛ برگشت با یک تنظیم ممکن است.
- شمارشی که اشتباهی شروع شده راه لغو ندارد و عددها را از شروع‌کننده پنهان نگه می‌دارد. پیشنهاد: شروع‌کننده بتواند تا قبل از ثبت اولین ردیف آن را لغو کند.
