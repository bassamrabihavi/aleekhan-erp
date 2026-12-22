VERDICT: PASS (advisory: PHASE_10 is NOT_STARTED, DEC-036 open)
PHASE/STEP: PHASE_10 / 10.1 — Discovery & Contract    COMMIT: 4fbb3f1 (rework R1 of 276cf33; report in 82824fa)
REVIEW ROUND: R2. REVIEWER: aleekhan-reviewer (independent, read-only), 2026-12-22, cloud, no ALEEKHAN_PRIVATE_DIR

The P1 is fixed. No P0/P1 is open. One new P2 and three P3 remain; settle REV-1010 before the 10.2 estimate tables.

CHECKS:
- R01 ✔ `git diff --stat 276cf33..4fbb3f1`: only the four step files and the step report. No runtime code, migration or shared register.
- R02 ✔ No factory value added; tooling, packaging and fixed cost stay OPEN under DEC-021 (P10-C22).
- R03 n/a No migration. Design wording: REV-1012.
- R04 n/a No writes. Pay writes no longer return a value that an idempotency record would store.
- R05 ✔ (design) Unapproved component policy keeps an estimate INCOMPLETE. Golden tests belong to 10.3.
- R06 ✔ 42 operations on 32 paths, all references resolve; submit and retire carry Idempotency-Key and If-Match. Schema gap: REV-1010.
- R07 n/a No UI.
- R08 ✔ `is_sensitive_key` run on every renamed pay and money field: True; `redact({'salary_value': '1'})` gives `[REDACTED]`. Secret scan re-run: findings=0.
- R09 ✔ Unchanged; no write to another module's tables.
- R10 n/a. R11 n/a.
- R12 ✔ Re-run: 10 passed (3.67s); ruff check, ruff format and mypy on the file pass. Four contract breaks on a temporary copy each fail the test: rename to `pay_value`, rename to `margin_rial`, withdraw returning the value, `monthly_income` in PerformanceSummary. Full suite not run (no runtime change).
- R13 ✔ REPORT §11 matches the diff; shared documents deferred and disclosed.
- R14 n/a Employer, at Gate time.

R1 ISSUES:
| Issue | Status | Evidence |
|---|---|---|
| REV-1001 P1 | fixed | fields renamed; P10-C16/C17 corrected; `test_every_pay_and_money_field_is_known_to_the_redaction_guard` |
| REV-1002 P2 | fixed | `costing_material_cost_snapshot`, `costing_variance` in §5, deferral in §2, trace row in §11 |
| REV-1003 P2 | fixed | TOOLING, PACKAGING, FIXED_ORDER, `COMPONENT_POLICY_MISSING`; P10-C22; DEC-021 packet |
| REV-1004 P2 | fixed in documents | P10-C24 and packet; no evidence here that the employer was told on the card |
| REV-1005 P2 | fixed | create, submit, decide and withdraw answer `PayChangeRequestSummary`; `test_pay_writes_answer_without_the_value` |
| REV-1006 P2 | fixed | price is the input, signed margin, cost absent without `costing.margin.read` (P10-C23); remainder REV-1011 |
| REV-1007 P2 | mostly fixed | submit, retire, REJECTED, `proposed_by`; remainder REV-1012 |
| REV-1008 P3 | fixed | changeable columns named, overlap over SUPERSEDED rows, 4 decimals, `rate_unit` |
| REV-1009 P3 | fixed | wider `PAY_WORD`, checked by mutation |

ISSUES (open, none blocks this step):
- REV-1010 [P2] docs/api/phase10-planned.yaml `EstimateLine` — `source_id` (uuid) and `source_revision_no` (>= 1) are required and not nullable, but a line with `COMPONENT_POLICY_MISSING` has no policy to name. An implementer would have to invent an id or drop the line. The same applies to `TIME_STANDARD_MISSING` with source `TIME_STANDARD`. Expected fix: allow null for both exactly when the source itself is missing, or name another real source (such as the OPC operation). Regression test required: a missing-policy line validates without an id; a line with an amount does not.
- REV-1011 [P3] phase10-planned.yaml `Estimate`, `QuoteRevision` — a reader with `costing.breakdown.read` but not `costing.margin.read` can add up the lines and get the hidden cost. State that breakdown requires margin read. Also `margin_basis` is free text that the redaction guard does not match, so a percentage typed there would reach audit in clear; keep it out of audit values. Regression test: in 10.4.
- REV-1012 [P3] discovery §5, §6 — leftovers: `analytics_metric_revision` still lists `approved_by` while the schema has `proposed_by`, `decided_by`, `decided_at`; the rate, price and skill enums keep `DRAFT` although propose is the only create operation; no test ties each state to an operation. Expected fix: align before 10.2. Regression test: yes, state reachability.
- REV-1013 [P3] discovery §5 `costing_variance` — variance columns are named without `amount`, `price` or `unit_cost` rules or a sign. Apply the P10-C16 naming rule and state signed values when the table is designed. Regression test: the 10.2 column-name test.

EMPLOYER ATTENTION:
- دسترسی به حقوق (DEC-022): در جدول نقش‌های اولیه، مالی «بخش تأییدشده‌ای از حقوق» را می‌بیند؛ در گزینهٔ پیشنهادی (الف) مالی حقوق افراد را نمی‌بیند. لطفاً با دانستن این تفاوت پاسخ دهید.
- هزینهٔ قالب و ابزار، بسته‌بندی و هزینهٔ ثابت سفارش چطور حساب شود؟ (همراه DEC-021)
- این بازبینی مشورتی است؛ فاز ۱۰ رسماً شروع نشده و الان تست کاربری لازم نیست.

---

# R1 (276cf33), kept for history

R1 VERDICT: REWORK (advisory: PHASE_10 is NOT_STARTED, DEC-036 open)
PHASE/STEP: PHASE_10 / 10.1 — Discovery & Contract    COMMIT: 276cf33 (report in 97f7e80)
REVIEW ROUND: R1. REVIEWER: aleekhan-reviewer (independent, read-only), 2026-12-22, cloud, no ALEEKHAN_PRIVATE_DIR

One P1 (REV-1001). The rest of the step is sound; the fix is small (documents, contract, one test).

CHECKS:
- R01 ✔ `git show --stat 276cf33`: 4 new files (2 discovery, 1 planned contract, 1 test), 4035 insertions, 0 deletions. No migration, runtime code or shared register changed; ahead-of-start status is disclosed. Coverage gaps: REV-1002, REV-1003.
- R02 ✘ No rate, price, pay, margin or target value invented; mockup numbers rejected (P10-C7); DEC-012 and DEC-086 checked APPROVED in DECISION_LOG.csv; mockup citations spot-checked and found. But P10-C16 / C17 state a control that does not exist for this contract (REV-1001), and a source conflict on DEC-022 is missing (REV-1004).
- R03 n/a No migration. Proposed table reviewed as design: REV-1008.
- R04 n/a No writes. Design keeps audit, outbox (ids only) and idempotency; stored pay replay is REV-1005.
- R05 ✔ (design) Missing input removes the total (INV-10-06); no approved SWU scale -> `RULE_NOT_APPROVED`. Golden tests belong to 10.3.
- R06 ✘ 40 operations, all with permission, 401/403/429; every reference resolves. Gaps: REV-1005, REV-1006, REV-1007.
- R07 n/a Binding only; all four pages stated DRAFT, unsigned.
- R08 ✘ `python3 tools/secret_scan.py` re-run: findings=0; no PII or private data in the diff. Pay leak path not closed: REV-1001, REV-1005.
- R09 ✔ INV-10-15 and §4; `workforce_member` / `workforce_skill_validity` stay owned by PHASE_05.
- R10 n/a No integration in this step.
- R11 n/a No runtime change.
- R12 ✔ Re-run: planned contract test 8 passed (2.81s); ruff check and format on the file pass; mypy pass. Mutations on a temporary copy: salary field in PerformanceSummary, pay value in the list row, and MFA removed from the pay view each fail the test. A field named `monthly_income` is NOT caught (REV-1009). Full suite not run (no runtime change).
- R13 ✔ Shared registers, permission matrix, CHANGELOG and openapi-draft deferred on purpose and disclosed (REPORT §3).
- R14 n/a Employer, at Gate time.

ISSUES:
- REV-1001 [P1] docs/discovery/PHASE_10_DISCOVERY.md §3 P10-C16, P10-C17 — both rely on `engine/redaction.py` to keep pay and money out of outbox and audit ("RESOLVED: kept as is"). It does not match the names this contract uses. Repro: `is_sensitive_key` returns False for `pay_value`, `proposed_pay_value`, `value_rial`, `total_rial`, `margin_rial` (and `labour_cost`; "cost" matches only as a whole key); `redact({'pay_value': '1'})` returns it unchanged; `sensitive_paths({'pay_value': 1, 'margin_rial': 2})` is empty. Built as written, pay would be stored in clear in audit before/after, against INV-10-07 and HR-01 (P0). No leak today: nothing is routed. Expected fix: correct C16/C17 (not RESOLVED) and either rename the fields so the guard matches or record a required deny-list extension for 10.2/10.3 that lands before any pay or price write. Regression test required: every field that refers to `PayValueRial` or `MoneyRial` is matched by `is_sensitive_key` or is in an explicit list of required additions.
- REV-1002 [P2] PHASE_10_DISCOVERY.md §2, §5 — the phase file requires "Pricing/variance" and `MaterialCostSnapshot`. Variance (standard against actual) appears nowhere, and `MaterialCostSnapshot` is neither mapped nor deferred; `costing_actual_snapshot` has no planned operation. Repro: `grep -i varian` on the three documents gives no result. Expected fix: map both, name what waits for PHASE_07/09, add a Gate/trace row. Regression test: no.
- REV-1003 [P2] phase10-planned.yaml `CostComponent` — the P34 `cost_breakdown` contract lists materials, labour, machine, tooling, packaging, overhead, and the mockup has a fixed-cost row. Tooling, packaging and allocated fixed cost are neither in the enum nor recorded as a conflict, so an estimate could be `COMPLETE` while omitting them. `EstimateProblem` also has no value for a missing overhead basis. Expected fix: register the conflict, put the treatment in the DEC-021 packet, add the components or state where each is counted. Regression test: yes (enum covers the agreed list).
- REV-1004 [P2] PHASE_10_DECISION_PACKET_DRAFT.md DEC-022; discovery P10-C19 — ROLE_PERMISSION_MATRIX_FA gives Finance/Costing "R approved payroll subset". Recommended option (a) says Finance sees no individual pay; the difference is not recorded or shown to the employer, although this P0 card is already asked and can default at 18:38 UTC. Expected fix: add the conflict and tell the employer in one line with the card. Regression test: no.
- REV-1005 [P2] phase10-planned.yaml `createPayChangeRequest`, `withdrawPayChangeRequest`, `decidePayChangeRequest` — all return `PayChangeRequest` with `proposed_pay_value`. (i) Create and withdraw have no MFA step-up, so withdraw returns a pay value without fresh MFA or a purpose, against the test's own header ("every payroll read need fresh MFA") and SECURITY_BASELINE §1. (ii) These carry `Idempotency-Key`, and `platform_idempotency_record.response_body` stores the response as plain JSON unless `secret_free_body` is used, so pay would sit outside `hr_pay_*`, against INV-10-07. Expected fix: return a value-free summary from the three writes (or MFA plus a stated `secret_free_body` rule). Regression test required: no response of an idempotent operation reaches `PayValueRial`.
- REV-1006 [P2] phase10-planned.yaml quote schemas against P10-D4 and P10-C18 — (i) P10-D4 (a) says Commercial enters the margin per quote, but no request has a margin field. (ii) Margin has its own field permission, yet `unit_price_rial` and `estimate_id` (quote.read) with `unit_cost_rial` (estimate.read) give it by subtraction, and §4 lets Commercial read both. (iii) `margin_rial` is non-negative, so a below-cost quote cannot be shown. Expected fix: say whether margin or price is the input, allow a signed margin, and record who may hold both reads or hide unit cost. Regression test: yes for the schema.
- REV-1007 [P2] discovery §6.4, §6.5 against the contract — states and operations do not match. Pay request: no operation moves `DRAFT` to `PERFORMANCE_REVIEW`; if create submits directly, `WITHDRAWN` (allowed only from DRAFT) is unreachable. Metric: `decideMetricRevision` accepts REJECT but the status enum has no `REJECTED`; nothing reaches `RETIRED`; the proposer is not in the schema, so maker-checker is not visible. Expected fix: a transition-to-operation table and the missing operations or states. Regression test: yes (each state reachable by a named operation or job).
- REV-1008 [P3] discovery §5, §6.1 — an APPROVED revision is "immutable", yet a new approval sets the old one's end date and `SUPERSEDED`; name the allowed columns, and extend the no-overlap rule so past dates still resolve to one row. `MoneyRial` allows 6 decimals but the table is `numeric(24,4)`: silent rounding or refusal is not specified. `CostRateRevision` has no unit, so an overhead rate's basis is free text. Regression test: in 10.2.
- REV-1009 [P3] test_api_contract_planned_phase10.py `PAY_WORD` — a pay field with another name (`monthly_income`, `compensation`, `bonus`) passes. Expected fix: widen the word list or pin the property list of the HR and performance schemas. Regression test: is the fix.

EMPLOYER ATTENTION:
- دسترسی به حقوق (DEC-022): در جدول نقش‌های اولیه، مالی «بخش تأییدشده‌ای از حقوق» را می‌بیند؛ در گزینهٔ پیشنهادی (الف) مالی حقوق افراد را نمی‌بیند. لطفاً با دانستن این تفاوت پاسخ دهید.
- هزینهٔ قالب و ابزار، بسته‌بندی و هزینهٔ ثابت در بهای تمام‌شده چطور حساب شود؟ (همراه DEC-021)
- این بازبینی مشورتی است؛ فاز ۱۰ رسماً شروع نشده و الان تست کاربری لازم نیست.
