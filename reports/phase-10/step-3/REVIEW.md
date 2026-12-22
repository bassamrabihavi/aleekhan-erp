VERDICT: REWORK (advisory: ahead of the formal start, DEC-036 open; one P1, three P2)
PHASE/STEP: PHASE_10 / 10.3 part 1 (costing engine) COMMIT: bfea8fc (base 63f1f9e, read in the worktree /tmp/wt102 at b20c55f); reviewed 2026-12-22

CHECKS:
- R01 ✔ `git show --stat`: costing services, event types, tests, own docs. No `control/`, `handoff/`, `openapi-draft.yaml` change. Part 2, API and UI are named as not included.
- R02 ✔ Nothing seeded; open rules are `COMPONENT_POLICY_MISSING` (policy.py). An unknown output unit is treated as known: REV-1044.
- R03 ✔ No migration; `makemigrations --check`: no changes. Database guards of 10.2 unchanged.
- R04 ✔ Write, audit and event in one unit of work; race and replay tests re-run and pass.
- R05 ✘ Golden amounts recomputed by hand (216.8 and 179.3) and correct; rounding and hash as described. Failing: REV-1041, 1042, 1044.
- R06 ✔ Permission constants of the services equal the 20 costing / labour-run operations of the contract (compared by the reviewer). API itself is 10.4.
- R07 n/a no UI.
- R08 ✘ Field filtering, stale MFA, lists, audit, events and stored answers hold no hidden figure (tests re-run, code read). The refusal of a large result reveals them: REV-1041. No secret in the diff; synthetic data only.
- R09 ✔ Writes only `costing_*`, `hr_pay_access_log`, audit, outbox and idempotency rows.
- R10 n/a. R11 ✘ one row can break a whole list: REV-1043.
- R12 ✔ Reviewer runs: engine + events + contract tests 82 passed in 105.39 s; ruff, format, mypy (521 files) clean. Log 05 (115 passed) read, not re-run; full suite not run.
- R13 ✔ Events and limits documented, except REV-1042 and 1044.
- R14 n/a employer, at Gate time.

Own probes: 17 tests in a scratch copy, synthetic data; test databases dropped. Passed the attack: maker as decider (proposer or writer), older revision issued over a newer one, expired price, refused unknown references.
Reachability today: no PHASE_10 permission exists and no labour rate can be proposed, so nothing below is exploitable on a real database yet. It must be closed before 10.4.

ISSUES:
- REV-1041 [P1] backend/platform_core/costing/estimates.py:212, :235 (limit in pure.py:91, :487) — the refusal "more than 18 digits" is an oracle for hidden cost and for the labour rate, which is pay data. `quantity` may be up to 10^18 - 1, so a caller finds by bisection the largest accepted quantity Q; 10^18 / Q is the hidden amount per unit.
  Repro 1 (shipped policy, no patching): `phase10_world.world()`, a material price that has expired on `as_of`; caller with ONLY `costing.estimate.manage`; bisect `create_estimate(quantity=...)`. 60 calls gave the labour rate 10.000000000000000125 (true 10) after division by the 1.25 minutes.
  Repro 2 (test policy): 60 calls gave 45.6000000000000037, the exact variable cost per unit, while `get_estimate` showed no cost field to that caller. In both, no restricted-read audit row and no pay access row; refused calls leave no estimate or audit row.
  Expected fix: overflow must not depend on hidden figures. Set technical upper limits on quantity and on entered amounts so that no allowed combination overflows, and refuse at input by those limits alone. A named problem instead of the refusal is not enough: `completeness` and `problem_count` would reveal the same.
  Regression test: caller without margin / breakdown / payroll; for two worlds that differ only in the labour rate (and only in a price), every allowed quantity gives the same accept / refuse answer, including the maximum.
- REV-1042 [P2] backend/platform_core/costing/quotes.py:78 (withdraw: :301) — "after expiry a new revision needs fresh prices" (discovery 6.3) can be avoided. Repro, each with an issued revision whose `valid_until` was yesterday:
  (a) withdraw it: accepted, status WITHDRAWN, no longer seen by `_fresh_prices`; the same old estimate is then revised, reviewed and ISSUED;
  (b) an estimate with `as_of` 2098-01-01: always "later" than the expiry, so it is reused and ISSUED;
  (c) a new quote for the same customer with the same old estimate: ISSUED.
  Fix: an ended revision becomes EXPIRED, not WITHDRAWN (or count WITHDRAWN rows whose validity ended); compare also with the day the estimate was calculated, or refuse a future `as_of` for a quote; for (c) decide and document whether the rule is per quote or per estimate. Regression test: one per path.
- REV-1043 [P2] backend/platform_core/costing/views.py:136, quotes.py:97 — `unit_cost` raises `OutOfRange` (a ValueError, not a client error) when quantity is below 1 and the unit cost has more than 18 digits. The estimate is stored, then `get_estimate`, `create_quote` and the whole page of `list_estimates` fail. Repro: price 999999999999999999, quantity "0.1", caller with margin and payroll permission. A typing error by one person blocks the list for others, and rows cannot be deleted. Fix: check the unit cost at creation; the limits of REV-1041 should cover it. Regression test: smallest quantity with the largest amount, then read, list and quote.
- REV-1044 [P2] backend/platform_core/costing/pure.py:372 — a standard whose output unit is unknown (NULL, allowed for a PUBLISHED one) is calculated as if its unit were the priced one. INV-10-06 demands a named problem; for shoes, minutes per piece would be charged per pair, half the labour. Repro: all standards of `phase10_world.world()` have `output_uom` NULL and the estimate is COMPLETE, 216.8. Fix: NULL gives `UOM_CONVERSION_MISSING`, or a cited rule that NULL means the OPC unit. Regression test: NULL and PIECE against PAIR.
- REV-1045 [P3] backend/platform_core/costing/estimates.py:104 — a PUBLISHED standard with `effective_from_utc` in 2099 and `revalidation_required` = true is used without a sign (repro: COMPLETE, 216.8). `find_published` ignores both as well, so this is inherited. Fix: honour the start date against `as_of`, or document both and show the flag. Regression test: future start, flagged standard.
- REV-1046 [P3] backend/platform_core/costing/pure.py:419 — measured person or machine minutes of a `WAIT` operation are dropped silently: with waiting NOT_CHARGED the golden case with one operation changed to WAIT and 5 person-minutes is COMPLETE at 184.3. Fix: measured minutes there are priced or are a named problem. Regression test: WAIT with person_min > 0.
- REV-1047 [P3] backend/platform_core/costing/pure.py:10, estimates.py:212 — very small quantities give a COMPLETE estimate with zero amounts: quantity 0.000001 shows material 0 and unit cost 80000000. A product is counted in pieces or pairs. Fix: whole quantities for counted units, or a documented minimum. Regression test: fractional quantity.
- REV-1048 [P3] backend/platform_core/costing/p10common.py:57, :66 — bad input that is a server error instead of 400: a NUL character (DataError), a lone surrogate (UnicodeEncodeError), an integer of more than 4300 digits (ValueError). Fix: refuse them in `text` and `decimal_in`. Regression test: the three inputs give `INVALID`.

EMPLOYER ATTENTION:
- در P10-D8 علاوه بر حداقل تعداد گروه، این مورد هم باید روشن شود: با اضافه یا کم شدن یک نفر، از مقایسهٔ دو نرخ پیاپی می‌توان حقوق او را حساب کرد، حتی اگر گروه بزرگ باشد.
- مبنای دقیقه، سربار، راه‌اندازی، ابزار، بسته‌بندی و هزینهٔ ثابت هنوز تصمیم‌گیری نشده‌اند؛ تا آن زمان هیچ برآوردی کامل نمی‌شود.
- آیا بعد از پایان اعتبار یک پیشنهاد قیمت، پیشنهاد جدید برای همان مشتری هم باید با قیمت‌های تازه باشد؟ پیشنهاد ممیز: بله.
