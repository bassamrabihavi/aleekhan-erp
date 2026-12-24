VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3b, second review R2 (advisory: work ahead of the formal start) COMMIT: 7b594a1 (diff base b950e0d), worktree at a80d198

REV-1241 to REV-1244 are fixed. No P0 or P1 is left. Two P2 concern the hiding rule: REV-1245 must be corrected in the packet before the
employer reads it, REV-1246 before the rates are used with real pay.

EARLIER ISSUES:
- REV-1241 ✔ fixed. The rule compares real pay; start days are no input. The case is hidden through the service, with one and with two start days.
- REV-1242 ✔ fixed. (a) another percentage for one person and (b) a later record without a change are both hidden through the service.
- REV-1243 ✔ fixed. A request about the production manager himself is not in his list and is 404 on opening and deciding. The owner still sees his own and gets `OWN_RECORD`.
- REV-1244 ✔ closed. `REPORT_SCHEMA.json:9` allows only "10.3"; my request was wrong. Remaining text: REV-1250.

CHECKS (only what changed; the rest as in R1):
- R01 ✔ Hiding rule, own request, texts. No migration, permission or contract field changed.
- R02 ✔ No new business rule; threshold 3 stays PROVISIONAL. One sentence of the packet promises too much: REV-1245.
- R04 ✔ The comparison runs in the transaction of the run; the race test passes.
- R05 ✔ with REV-1245 to REV-1247. Own attacks that are hidden: six people with nearly equal pay (spread 0 to 1 %) and one outlier with seven different rises; three-run attacks with 60 to 290 other people and up to 3 yearly rises, in 300 random worlds.
- R06 ✔ API, contract, access and pay tests pass.
- R08 ✔ The decrypting step writes no pay to audit, events or messages; `api/logging.py` drops exception texts and local variables. Django's own error report would show pay from generator frames: REV-1248 (not used by the API).
- R11 ✔ Lock time read from `r1_performance.log`: up to about 4.5 s in the heavy case, decrypting about 0.01 s for 2000 records. Stated in the report; not measured again by me.
- R12 ✔ Re-run by me: 107 passed (labour, disclosure, races, matrix) and 151 passed (services, contracts, access, pay, known-and-empty). ruff, format, mypy, makemigrations clean. Two old expectations of 403 became 404, as REV-1243 asks; not weakened.
- R13 ✔ with REV-1245, REV-1249, REV-1250.
- R07, R10, R14 n/a (UI has its own reviewer; owner acceptance is the employer's).

Ordinary situations, two runs, 400 random groups each (share hidden without need or on the safe side):
| Common members | 20 % for all, rounded | 20 % and one fixed amount | 20 % and 0 to 3 child allowances | own rises of 15 to 25 % |
|---|---|---|---|---|
| 3 | 0 % | 100 % | 99 % | 100 % |
| 5 | 0 % | 1 % | 95 % | 47 % |
| 7 | 0 % | 0 % | 61 % | 6 % |
| 10 | 0 % | 0 % | 27 % | 1 % |
| 15 | 0 % | 0 % | 5 % | 0 % |

ISSUES:
- REV-1245 [P2] `backend/platform_core/hr/disclosure.py` ("Not covered"), packet item 8 and "Known limits" — Fixed amounts that differ per person are not covered and not written down. The packet says that one person "without the general rise, hides the run"; that is not always true.
  Repro, through the service: 7 members; six get 20 % and a known allowance for 0 to 3 children, the seventh gets nothing. Both runs are visible. Whoever knows the percentage, the allowance and the number of children computes the pay of the seventh with a relative error below 0.000001.
  Expected fix: correct the sentence, add the limit to both lists, ask the employer. No rule can cover a reader who knows the rise of everybody else, except hiding many more rates.
  Regression test: the case as a named accepted limit.
- REV-1246 [P2] `backend/platform_core/hr/disclosure.py` (`_changes`) — Check 2 misses some unsafe sets of four or more visible runs when groups get different percentages in several steps. The entries are rounded one by one, so products of rises (1.1 x 1.25 = 1.375) no longer cancel exactly modulo the prime. My exact comparison (the `by_definition` of the test file with the real pay) found 43 misses in 6000 random worlds, all in the fourth run or later.
  Repro: A to H; runs ABDEG, then three times ABCDEFGH; factors since the first run for ABC / DEF / GH: 1 / 1 / 1, 1 / 1.1 / 1.1, 1 / 1.375 / 1.21, 1.2 / 1.71875 / 1.5125; pay in whole multiples of 10^9. All four runs are visible, the definition calls the set unsafe. The present random test uses only one factor (1.1) and cannot see it.
  Expected fix: make consistent entries, for example recognise the rise of each step and multiply the recognised values modulo the prime (suggestion, not tested by me). Otherwise state the limit in the module and the packet.
  Regression test: this case, and several classes with several factors in the random test.
- REV-1247 [P3] `backend/platform_core/hr/disclosure.py` (`_changes`, the grouping loop) — Equal changes are recognised in a chain, over all people and runs. With many slightly different rises the chain joins values that are far apart, and check 2 then sees no difference.
  Repro: runs ABCD and EFGH, then two runs of 200 other people, 40 with the general rise and 160 with rises spread evenly down to that of C; then A to H with 1.2 and C with 1.17: visible, and C's pay follows exactly. Without the others it is hidden. In 300 random worlds with natural rises it did not happen.
  Expected fix: limit the width of one group. Regression test: this case.
- REV-1248 [P3] `backend/platform_core/hr/disclosure.py` (`reveals`, `any(... for run in visible)`) — `sensitive_variables` does not cover a generator: with an error inside `_stands_out`, Django's `ExceptionReporter` shows `run` and `new` of the `<genexpr>` frame, that is, pay values. The API does not use this report and its log holds no local variables, so nothing leaks today.
  Expected fix: no generator over pay in the decorated functions (a plain loop or a list). Regression test: an error raised inside, no pay in `get_traceback_frames()`.
- REV-1249 [P3] packet "Known limits", module "Small groups", report section 11 — "More is hidden than necessary in groups with 3 or 4 common members" is too mild: see the table above, up to about 10 members with personal allowances. Expected fix: say so. No regression test.
- REV-1250 [P3] `reports/phase-10/step-3b/REPORT.md` section 11 — It still says that `step` is "10.3b"; the file has "10.3". Expected fix: correct the line. No regression test.

EMPLOYER ATTENTION:
- اگر مالی درصد افزایش و مبلغ حق اولاد همه را بداند، می‌تواند حقوق کسی را که افزایش نگرفته حساب کند. پذیرفتنی است یا نرخ‌های بیشتری پنهان شود؟
- در گروه‌های کوچک (تا حدود ۱۰ نفر) که مزایای ثابت افراد فرق دارد، نرخ دستمزد بعد از افزایش سالانه اغلب از مالی پنهان می‌ماند.
- پرسش‌های قبلی هنوز باز است: جانشین برای درخواست حقوق مدیر تولید یا خود شما، و اینکه چه کسی نقش `owner_admin` را می‌گیرد.

---
# R1 (commit b950e0d), kept as written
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
