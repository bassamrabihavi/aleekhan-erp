VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3s (advisory; work ahead of the formal start) COMMIT: f156434f (merge of 54edaa21 and 4153dad1) + fd8d0a59, read and tested at c13be066

CHECKS:
- R01 scope ✔ part 2 changes `costing/quotes.py`, its tests and docs only. The merge adds the shape of `check_body`, two PHASE_10 test expectations and contract text.
- R02 no invented rule ✔ "renew once" is PROVISIONAL (DEC-068 default); per quantity, "the offer just before" and both consequences are in the packet, "Built in 10.3r" 1 to 3.
- R03/R04 data ✔ no migration came with the merge; `makemigrations --check`: no changes. Issue takes the chain lock before it reads, and `issued_at` is the statement time of the UPDATE after it, so the order of issue is the order of the lock.
- Merge ✔ `git diff 4153dad1 f156434f -- control handoff` is empty, also against c13be066; our side had changed nothing there since the merge base, so nothing was lost. `--remerge-diff` shows no conflict, only the additions named in the report. Versions: ours 0.24.0-draft, theirs 0.23.0-draft, result 0.24.0-draft in contract, `CONTRACT_VERSION` and all pins. `with_group_standard` is in schema, code and tests; no frontend code reads `standard_coverage`.
- R05 tests ✔ own runs, all green: renewal + outdated 60; parser, PHASE_10 contract, integration, auth 75; contracts 05 + 06 308; contracts 03 + 04 560; general, planned, 01 contracts 191; contract 02, flows 01, utilities 227; group time and flows 05 47; races and services of PHASE_10 64; own probes 8. Changed expectations are justified: a refusal now says `body` / `UNKNOWN_FIELD`, stricter than before; the renewal tests follow the new rule and add cases.
- R06/R08 permissions ✔ unchanged.
- R07 UI: no page change; hint text is out of date, REV-1651.
- R09 ✔ shared files come from the PHASE_06 side, except the agreed shape of `check_body`.
- R10 contract ✔ 409 `QUOTE_RENEWAL_USED` described with the new key (10.18.0-draft).
- R11 audit ✔ a refused issue writes nothing (test run).
- R12 privacy ✔ unknown names are neither answered nor stored (probe below).
- R13 static ✔ ruff, ruff format (whole backend), mypy on the three files: clean.
- R14 left to the employer.

OWN PROBES, RENEWAL (days = last valid day from today; old estimate unless stated):
| Scenario | Result |
|---|---|
| two offers with the same issue time, 10 and 20, then 30, 40, 50 | never more than one renewal in total |
| estimate with exactly the time of the renewal's issue | counts as old, refused (strict side) |
| renewed to 20; fresh estimate F until 5; old until 6 | issued; refused |
| F until 30, F until 31, old until 31 | issued (renewal of F), refused, refused |
| next fresh estimate G until 40; F until 41; G until 41; G until 42 | issued, refused, issued, refused |
| reviewed for another day, issued until 21 / 20 | refused / issued: the day at issue decides |
| near quantity alternating with the first one | each quantity has its own single renewal (known, accepted in the packet) |
No bypass within one quantity was found, and by the code there is none: every later day on old figures is counted, and an estimate is free again only if it was calculated after the last one. Two issues at once (one quote, two quotes): second waits and is refused (tests run).

EARLIER FINDINGS:
- REV-1621 **closed**. Probe: resolveConflict with an unknown key answers `body` / `UNKNOWN_FIELD`; the typed text is in no model table, also not in the stored idempotency record. `phase01/common.py` `_object` (also nested) and `phase01/document_views.py` read: no name is repeated.
- REV-1622 **closed** (three orders of three quantities; the mistyped day is a stated consequence). REV-1623 **closed** (withdrawn, shortened, shortened in another quote).
- REV-1624 **closed**: the label exists (`labels10.ts:38`); its hint is REV-1651.
- REV-1625 **closed** at c13be066: checklist T12 and both places of the packet are corrected.

ISSUES:
- REV-1651 [P3] frontend/src/lib/labels10.ts:176 — the hint for `QUOTE_RENEWAL_USED` advises a day not later than "the offers issued to this customer for this style". Now only the last offer for the same quantity counts: after 20 then 12, following the hint with 20 is refused again. Named in the report. — expected: "last offer for the same customer, style and quantity". — regression test: label text.
- REV-1652 [P3] docs/discovery/PHASE_10_DISCOVERY.md:138-140 — says the rule holds per customer and style revision and then "prolonged once", without the quantity. — expected: add the quantity. — no test.

EMPLOYER ATTENTION: قاعده «تمدید فقط یک بار» هنوز موقت است و پاسخ شما لازم است. اکنون برای هر تعداد جداگانه حساب می‌شود؛ پس پیشنهاد با تعدادی کمی متفاوت، تمدید به حساب نمی‌آید.
