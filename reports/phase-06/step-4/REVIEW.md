VERDICT: REWORK
PHASE/STEP: PHASE_06 / 06.4 (Backend/API) COMMIT: b82ce5d (0277598 only fills report sha + status)
REVIEW ROUND: R1. REVIEWER: aleekhan-reviewer (independent, read-only), machine cloud-vm, no ALEEKHAN_PRIVATE_DIR, 2026-12-22

## Re-run by the reviewer (not taken from the report)
Env: `PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres ALEEKHAN_ENV=test`, unique `ALEEKHAN_TEST_DB_NAME=test_rev064_*`, `--create-db`, venv `.venv`, PG 16. Targeted runs only, no full suite.
| Command | Result |
|---|---|
| `ruff check .` + `ruff format --check .` (repo) | All checks passed / 780 files already formatted |
| `mypy platform_core` | Success: no issues found in 484 source files |
| `manage.py makemigrations --check --dry-run` | No changes detected |
| openapi-spec-validator on `docs/api/openapi-draft.yaml` | valid, 0.17.0-draft, 465 paths |
| pytest test_api_phase06_flows + test_phase06_engine_races + test_engine_rules_state (DB a) | 37 passed, 174 s, exit 0 |
| pytest test_phase06_engine_services + _pure `-k "unlotted or replace or group or wave or dec095"` (DB b) | 10 passed, 111 deselected, exit 0 |
| pytest test_phase06_migrations (0056 reverse/forward, reverse refused with an UNLOTTED lot) + test_phase06_matrix (DB c) | 13 passed, 210 s, exit 0 |
| pytest test_api_phase06_contract + test_authz_route_parity (DB d) | 4585 passed, 308 s, exit 0 |
| Reviewer probe (temporary test file, deleted after the run, `git status` clean): unlotted opening 10, APPROVED group count of 9 (one new roll), then a receipt of 3 for the same material, then `post_opening_balance(PHYSICAL_COUNT)` | **FAILED**: entries `COUNT_ADJUSTMENT_OUT 3`, `COUNT_ADJUSTMENT_OUT 10`, `OPENING 9`; material total after = 9. Expected 12, which is what the docstring promises (see REV-0641) |

## CHECKS
- R01 ✔ The routes and contract are inside 06.4 (API + ETag + rate limit + pagination + request id + OpenAPI). DEC-095 (c) engine work (0056) is in scope because the employer approved it 13:33 UTC and the phase file lists the opening balance. 18 operations stay PLANNED, each with a reason (REPORT §2). No UI.
- R02 ✘ The DEC-015 opening follows DECISION_LOG l.497, and DEC-095 (c) follows l.500 and the packet's (b) wording ("one unlotted lot per material, no grade, no place; only orders without a grade requirement"). But `_replace_group`'s docstring promises "A receipt posted after the count stays", and the code does the opposite (REV-0641). The "once for the whole system" rule (`postings.py:1401`) is an engineering choice that was not asked (REV-0643).
- R03 ✔ 0056: named CHECK/UNIQUE match the model. The ledger trigger is `SET search_path`. Reverse is refused while an UNLOTTED lot exists, otherwise it restores 0055 (migration test passed, DB c). makemigrations is clean.
- R04 ✘ Group replacement reads the balances at **posting** time and ignores everything recorded after the count. A later receipt gets wiped by a COUNT_ADJUSTMENT_OUT, and stock issued after the count would come back by a COUNT_ADJUSTMENT_IN. Probe result above, REV-0641. The other parts are evidenced: replay/422/once, the advisory lock + UNIQUE race test (DB a), and reserved stock never uncovered (`test_dec095c_replacement_never_uncovers_reserved_unlotted_stock`, DB b).
- R05 ✔ `pure.unlotted_totals` / `replacement_plan` have unit tests and a hypothesis property test (DB b run). DEC-016/017/096/097/098/101 gates stay closed (`warehouse/gates.py` OPERATION_GATES; flows test 409 RULE_NOT_APPROVED).
- R06 ✔ Every route uses ScopedPermission with its contract permission (route parity: 4585 passed). Idempotency-Key goes to the engine for the 5 postings. If-Match is required (`api/phase06/common.py` expect_version). 401/403/404/412/428/429 are covered in test_api_phase06_flows (DB a). The blind count `expected_qty` is shown only to COUNT_APPROVE (`stock_views.py` `_count_body`).
- R07 n/a Backend step, no UI (UI is 06.5).
- R08 ✔ MFA step-up on the 7 flagged permissions; SoD refusals (Supply receipt, Warehouse QA release, self-approval) are in the flows test. No price/cost/tax/salary field in `api/phase06/*` (grep: only the doc lines that say there is none). Grep of `reports/phase-06/step-4/` for password, absolute home path, secret and the source password env name: no hit.
- R09 ✔ The writes go only through the warehouse/integration engine `unit_of_work`. Rahkaran stays read-only (no outward write in `import_views.py`).
- R10 ✔ Raw cells stay gated by DEC-101, the price column is never stored or returned (flow test), and the stale banner carries `threshold_basis` TECHNICAL_DEFAULT plus `blocked_by_decisions` [DEC-016].
- R11 n/a Ops/perf belong to 06.7. Note: posting responses are capped at 200 entries, with `entry_count`/`lot_count` (REPORT §6a).
- R12 ✘ The logs exist and my targeted re-runs match them. But no test covers the stated "receipt after the count stays" behaviour, and my probe shows the opposite (REV-0641).
- R13 ✔ CHANGELOG 06.4, `docs/api/API_RUNTIME.md` §24, OpenAPI 0.17.0-draft with decided-by/blocked-by/provisional-by markers, and the head pins moved to 0056.
- R14 n/a Owner acceptance is left to the employer at Gate time.

## ISSUES
- REV-0641 [P1] `backend/platform_core/warehouse/postings.py:1572-1601` (`_replace_group`):
  - Problem: the wave replacement compares the approved count with the **current** balances of the group. Every ledger movement of a group material after the count is silently overwritten:
    - a receipt (or return) is zeroed by COUNT_ADJUSTMENT_OUT;
    - stock issued from a counted lot is brought back by COUNT_ADJUSTMENT_IN (double count);
    - a moved lot is pushed back to its counted place.
  - The docstring says the opposite ("A receipt posted after the count stays"). The approve path for normal counts already refuses this case with `COUNT_STALE` (`postings.py` approve_count). The replacement path has no such guard.
  - Concurrency: only existing LotBalance rows are locked FOR UPDATE, so a receipt that commits concurrently with a new balance row is a phantom.
  - Repro: in the `test_phase06_engine_services` world, run `_unlotted(p, x)`, then `c = _group_count(p, [m1], [(m1, a, None, "9")])`, then `receive(p, m1, "3", a)`, then `post_opening_balance(p.whm2.caller, method="PHYSICAL_COUNT", cycle_count_id=c.pk, ...)`. The result is total 9 with a COUNT_ADJUSTMENT_OUT 3 of the received lot.
  - Expected fix, either of:
    - (preferred, matches COUNT_STALE) refuse with `COUNT_STALE` when any ledger entry of a group material was recorded after the count was submitted or approved, checked under the material locks. Receipts, returns, moves and issues of a material must take the same material lock (or the check must run in a way that blocks phantoms).
    - base the plan on the frozen count-time figures and carry later movements forward.
  - Fix the docstring to match.
  - Regression tests required:
    - services: receipt after count, issue/return after count, move after count, each either refused (COUNT_STALE, nothing written) or preserved;
    - races: a replacement concurrent with a receipt of the same material must not wipe the receipt.
- REV-0642 [P2] `backend/platform_core/warehouse/postings.py:1572` (`_replace_group`) together with REPORT §6a Q3:
  - Problem: a group count also moves **received, existing** lots to their counted quantity, and sets every uncounted (lot, place) of the group to 0 (COUNT_ADJUSTMENT_OUT with the count id). This is wider than "replace the unlotted opening". It is a business rule, the employer has not been asked, and Q3 presents it as settled.
  - Repro: `test_dec095c_group_count_replaces_...`, where rlot 3 becomes 2.
  - Expected fix: keep the behaviour (it is the safe "count = truth" reading), but label it in REPORT/DECISION_LOG as an engineering choice pending the employer. Put it as a sub-question of DEC-095 (or DEC-102, variances) and record its recommended option. It must stay reversible.
  - Regression test: the existing test, plus REV-0641's tests.
- REV-0643 [P3] `backend/platform_core/warehouse/postings.py:1401`:
  - Problem: the unlotted opening is allowed "once for the whole system". A material excluded from the first snapshot (DISPUTED, unit differs, balance not OK, zero) or created later can never get an unlotted opening, even after its data is fixed. It can only get a physical count. This is not stated in DEC-095 (c), and the report does not list it as a question.
  - Expected fix: add it to the employer questions (recommended: keep "once", since excluded materials wait for their physical count). An alternative needs its own rule: per material, only if it has no ledger entry.
  - Regression test: the existing once-test already covers the chosen behaviour.

## On the implementer's three DEC-095 (c) questions
- Q1 (waves by place): the question is legitimate. The packet's (a) says "material group / place". An unlotted lot has no place, so a place count cannot know how much of the Rahkaran total it replaces. Refusing place counts while unlotted stock exists is the safe default. Ask the employer and recommend group-only waves.
- Q2 (unlotted lots start in QUARANTINE): this applies DEC-099 (a), which has not been asked yet. It is consistent with the other opening lots and safe. In practice QA must release every material's unlotted lot before any reservation. Ask it with DEC-099. Recommendation: keep QUARANTINE, and consider a bulk QA release as a later UX need, not a rule change.
- Q3 (a group count adjusts received lots): see REV-0642. The reading is sound, but it is a business rule that needs the employer. It is only safe once REV-0641 is fixed. Right now it also destroys movements made after the count.

## Notes (no issue)
- DEC-015 (a) says the Rahkaran total is "never reserved", while DEC-095 (c), which the employer APPROVED, makes the Rahkaran totals reservable stock for ungraded lines. The explicit approval wins (the packet's (b) text says so). The employer should still see this consequence at the Gate.
- `warehouse.opening.post`, `issue.post`, `qa.material_hold.release` and `receipt.post` stay WITHHELD (matrix v6.0). The unlotted opening therefore answers 403 to every real user until a v6.1 grant decision. Accounting the snapshot is also gated by DEC-016. So REV-0641 cannot hit real data today, but it is an engine invariant that must hold before the gates open.

EMPLOYER ATTENTION:
- آغاز موجودی از مانده راهکاران (DEC-095 گزینه ج) ساخته شده. هنوز روی داده واقعی قابل استفاده نیست، چون دو چیز منتظر شماست:
  - تصمیم DEC-016 (پذیرش فایل راهکاران)؛
  - اعطای مجوز ثبت افتتاحیه به یک نقش.
- اشکال مهم (REV-0641): اگر بعد از شمارش و قبل از ثبت جایگزینی کالایی رسیده یا خارج شده باشد، آن حرکت پاک می‌شود. باید اصلاح شود.
- سه سؤال برای شما (یکی‌یکی پرسیده شود):
  1. شمارش موجی فقط به‌صورت گروه کالا باشد یا محل‌به‌محل هم بشود؟ پیشنهاد: فقط گروه کالا.
  2. موجودی افتتاحیه از راهکاران اول در قرنطینه باشد تا کنترل کیفیت آزادش کند؟ پیشنهاد: بله.
  3. شمارش یک گروه، لات‌های قبلاً رسیده را هم به عدد شمارش‌شده اصلاح کند؟ پیشنهاد: بله.
- افتتاحیه از راهکاران فقط یک بار انجام می‌شود. کالایی که در بار اول به دلیل ایراد داده کنار گذاشته شد، فقط با شمارش فیزیکی وارد سیستم می‌شود. پیشنهاد: همین بماند.
