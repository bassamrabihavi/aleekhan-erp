VERDICT: REWORK
PHASE/STEP: PHASE_10 / 10.3b (advisory: work ahead of the formal start) COMMIT: b950e0d with WIP b16a253, base e249e89, `backend/` and `docs/` only

One P1: Finance can compute a person's exact yearly pay when a known general rise starts on two different days.
Everything else that was checked holds.

CHECKS:
- R01 ✔ Diff limited to labour rate runs, hiding, overhead, approvers, 1005 and their documents. `control/`, the lock and `openapi-draft.yaml` are not in the diff.
- R02 ✔ Employer answers used by the code (overhead per labour minute, one Jalali year, approvers, comparison way (i)) are all in the packet with card times; threshold 3 is marked PROVISIONAL; own choices are listed as such in "Built in 10.3b". I could not see the original cards, only the packet. One protection that the packet promises is not kept: REV-1241.
- R03 ✔ 1005 run down and up on a throwaway database: schema and catalogue equal afterwards; works with holders of `production_manager` / `owner_admin` and with an approved overhead rate present. Reverse refused with a run, a priced overhead line and a `RATE_MISSING` overhead line; not refused with a `COMPONENT_POLICY_MISSING` line, as documented.
- R03 ✔ The three owner guards: the text diff is one comment and two added entries in each list, nothing else. `search_path` kept. Still refused: `owner_admin` with `hr.payroll_hr.decide` or `costing.rate.approve`; another technical role with `hr.payroll_management.decide`. No later migration touches these functions, so the reverse restores the right bodies.
- R04 ✔ Run, inputs, audit and event in one unit of work; repeated key makes one run; two simultaneous runs are serialised (`test_phase10_hr_races.py`, passed).
- R05 ✘ Calculation right: Jalali year 365 / 366 days, leap years 1391, 1395, 1399, 1403, 1408, 1412, 1416, 1420 checked with my own probe; known answers and overhead goldens pass. The hiding rule is incomplete: REV-1241, REV-1242.
- R06 ✔ Contract, access and pay API tests pass; the new list needs `costing.rate.read` and gives no count or minutes.
- R07 n/a Frontend of this piece is not built yet.
- R08 ✘ Because of REV-1241. No leak found in refusals, lists, estimates and quotes, audit, events, idempotency records or logs (`api/logging.py` drops the exception message). The production manager opens an amount only while it waits at his stage, with fresh MFA and a log row; otherwise 404. No secret in the diff.
- R09 ✔ No direct write to a table of another module; calendars, skills and assignments are only read.
- R10 n/a No import. The new event has two ids only.
- R11 ✔ Lock time of the hiding rule measured and stated as a limit (up to about 6 s in the heavy case).
- R12 ✔ Re-run by me: labour, disclosure, matrix, pure 93 passed; races, services, contracts, events 134 passed; schema, roles 153 passed; PHASE_06 migrations, API access and pay, privacy 51 passed. ruff, format, mypy, makemigrations clean. Migration tests of PHASE_03 to 05: log read, not re-run.
- R12 ✔ Changed tests of other phases only move the migration head, the matrix versions, the two owner approvals and counts. The two narrowed tests ("no event name with `rate`", "no function changes") now name the exact exception; not weakened.
- R13 ✔ Contract, runtime notes, tables, events, matrix and packet updated; small points in REV-1244.
- R14 n/a Left to the employer.

ISSUES:
- REV-1241 [P1] `backend/platform_core/hr/disclosure.py:123-140` (`reveals`, second view) — A known general rise that starts on different days for different people is not covered: each start day gets its own random factor, although the percentage is the same and known. Whoever did not get the rise then stands out, and Finance computes his full yearly pay.
  Repro: 7 members, run 1. Six get the same known percentage, three from one day and three from the next day; the seventh gets nothing. Run 2. Both runs have `reveals_pay = false`. From the two rates Finance sees, (factor x sum 1 - sum 2) / (factor - 1) gave the pay of the seventh person with a relative error of 0.00002. With one common start day the second run is hidden, as intended. Realistic: a rise may not start on or before a person's newest record, so different days happen; the percentage of a general rise is widely known.
  Expected fix: a further view in which all later records share one factor (factor ^ number of later records). I checked that it hides this case. Correct the claim in the module text and in packet item 8.
  Regression test: this case in `ATTACKS`, and through the service with the `Reader` of `test_phase10_labour.py`; the `SAFE` cases stay visible.
- REV-1242 [P2] `backend/platform_core/hr/disclosure.py:15-24,33-34`, packet "Known limits" — Two more gaps, neither covered nor written down. (a) Everybody gets a rise on the same day and one person a different percentage: both runs stay visible, and the extra rise of that person can be computed. (b) Three people have a second later record with an unchanged value: the person without a rise stands out exactly as in REV-1241.
  Repro: 7 members; (a) all `[D1]`; (b) A, B, C `[D1, D2]`, D, E, F `[D1]`, G none: `reveals(..., below=3)` is false for both.
  Expected fix: (b) do not count a record whose value equals the one before it, or add a view for it; (a) close it or state it in the module and in the packet, and tell the employer.
  Regression test: (b) in `ATTACKS`; (a) as an attack or as a named accepted limit.
- REV-1243 [P3] `backend/platform_core/hr/pay.py` (`_listed`) — The production manager's list also shows a request about himself while it waits at his stage (that it exists, start day, requester; no amount), although opening it is 403. Found by reading. Expected fix: leave it out, or write it down as accepted. Regression test: list of a decider with a request about himself.
- REV-1244 [P3] `reports/phase-10/step-3b/REPORT.json:3` — `step` says "10.3" instead of "10.3b". Expected fix: correct it. No regression test.

EMPLOYER ATTENTION:
- پس از رفع REV-1241 باید تصمیم بگیرید: اگر همه در یک روز افزایش بگیرند و درصد یک نفر متفاوت باشد، مالی می‌تواند مبلغ اضافهٔ او را حساب کند. پذیرفتنی است یا نرخ در این حالت هم پنهان شود؟
- درخواست تغییر حقوق مدیر تولید یا خود شما تا وقتی نفر دومی همان نقش را نداشته باشد منتظر می‌ماند. آیا جانشین تعیین می‌کنید؟
- هر کس نقش مالک سیستم (`owner_admin`) را بگیرد، حقوق همه را می‌بیند و تأیید نهایی حقوق را هم می‌دهد.
