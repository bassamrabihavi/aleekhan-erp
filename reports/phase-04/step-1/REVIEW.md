VERDICT: PASS
PHASE/STEP: PHASE_04 / 04.1 Discovery & Contract   COMMIT: 04a77e6 (report commit 3b4c946, status commit 24011ef; step diff 8379392..24011ef)
REVIEWER: aleekhan-reviewer (fresh context, read-only), 2026-12-17 ~05:35 UTC, machine cloud-vm (no ALEEKHAN_PRIVATE_DIR)
Advisory while DEC-036 is open.

## Verification re-run by the reviewer (not copied from the report)
- `ruff check .` -> "All checks passed!"; `ruff format --check .` -> "509 files already formatted".
- `cd backend && mypy .` -> "Success: no issues found in 325 source files".
- ci_local contract-stage validator (tools/ci_local.sh:95-98) -> "OpenAPI valid 3.1.0 0.11.0-draft 317 paths 386 operations".
- `pytest -q platform_core/tests/test_api_contract.py test_api_contract_planned.py test_api_contract_planned_phase04.py test_api_phase02_contract.py test_api_phase03_contract.py test_phase03_step7_privacy.py` (PostgreSQL 127.0.0.1) -> "595 passed in 227.19s" (wider than the report's runs: includes route parity, PHASE_02 contract and PHASE_03 privacy suites).
- `DJANGO_SETTINGS_MODULE=aleekhan.settings_test manage.py makemigrations --check --dry-run` -> "No changes detected"; `git diff --stat 8379392..HEAD -- '*migrations*'` touches only the log file (no migration).
- `python tools/secret_scan.py` -> "findings=0 -> PASS".
- Additivity: parsed 8379392:docs/api/openapi-draft.yaml vs HEAD; every old path, every component entry, every tag and every `x-aleekhan-conventions` key is equal; only `info.version`, `info.summary`, `info.description` changed; +79 paths. `git diff --diff-algorithm=patience --stat` -> 8977 insertions, 2 deletions.

## CHECKS
- R01 ✔ Scope = 04.1 only: docs, planned (unrouted) contract, contract test, CONTRACT_VERSION bump (backend/platform_core/api/views.py:32). No migration, engine, view or UI code; out-of-scope list pinned in `x-aleekhan-conventions.out_of_scope_phase_04`. No mutation of real data.
- R02 ✔ Sources cited per row (docs/discovery/PHASE_04_DISCOVERY.md §1-§2 cite handoff 05_06 / 13_20 / TC files); everything not confirmed is labelled PROPOSED or OPEN with a decision id; mockup sign-off dates verified against docs/ui/MOCKUP_SIGNOFF.md rows 5/6/15/16; private-source facts explicitly not read (deferred to §7 questions A-G), source file names/hashes cited only from handoff SOURCE_REGISTRY.csv and control/SOURCE_INTAKE.csv.
- R03 ✔ (design only) Invariants INV-04-01..16 (docs/discovery/DATA_TABLE.md), ERD §9 DRAFT; no DDL; makemigrations check clean (re-run above).
- R04 ✔ (design only) Every planned mutation carries Idempotency-Key, PATCH/actions carry If-Match/412; audit+outbox stated in INV-04-*; pinned by test_phase04_mutations_require_idempotency_and_if_match (passed).
- R05 ✔ Unresolved decisions block publish: approve/publish ops for DEC-010/DEC-011/DEC-031 declare 409 RULE_NOT_APPROVED and are pinned by REQUIRED_BLOCKS (test_api_contract_planned_phase04.py:56-64); test asserts the decisions are registered and not APPROVED. Golden tests: n/a in 04.1 (no engine; private sources absent, not faked).
- R06 ✔ OpenAPI diff additive (verified programmatically above); every PHASE_04 op needs session + `material.*|engineering.*` permission, 401/403/429, 404 on scoped paths (BOLA); MFA set pinned; no route served for planned paths (test_api_contract route parity passed).
- R07 n/a No UI change in this step (UI binding documented in docs/discovery/MOCK_UI_BINDING.md §9 only).
- R08 ✔ secret_scan findings=0 (re-run); no password, credential, customer or salary data in diff (grep of added lines: only policy wording "no salary field"); no cost/price/salary property in any PHASE_04 schema (test_durations_stay_separate_and_no_money_field_exists passed); operator identity withheld pending DEC-080; no permission seeded to any role.
- R09 ✔ Owner per entity documented (PHASE_04_DISCOVERY.md §2); paths under owning-module prefixes `/materials/`, `/engineering/` (test asserts); PHASE_03 `releaseTechnicalPackage` unchanged; Rahkaran read-only import only.
- R10 n/a No integration in 04.1 (import apply blocked by DEC-031; staging/provenance only designed).
- R11 n/a No runtime/ops change.
- R12 ✔ All claimed logs reproduced by the reviewer with equal or wider scope (595 passed). Golden BOM/DXF reconciliation honestly SKIPPED (no private dir) and recorded as R-61.
- R13 ✔ CHANGELOG.md, docs/api/API_RUNTIME.md §18, ERD §9, DATA_TABLE, STATE_TRANSITIONS §7, RISKS R-61..R-76, PERMISSION_MATRIX_DRAFT §12 (marked PROPOSED, not seeded) updated.
- R14 n/a Left to the employer at Gate time.

## ISSUES (no P0/P1)
- REV-0401 [P3] reports/phase-04/step-1/REPORT.md:7 — header still reads "COMMIT SHA: (not committed by the implementer; the orchestrator commits and fills it in)" while REPORT.json has 04a77e6 — repro: `sed -n 7p reports/phase-04/step-1/REPORT.md` — fix: put 04a77e6 in the header — regression test: none (doc).
- REV-0402 [P3] docs/api/openapi-draft.yaml (`x-aleekhan-pending-proposal: N-4` / `N-6`), backend/platform_core/tests/test_api_contract_planned_phase04.py:65 (REQUIRED_PENDING), docs/discovery/PHASE_04_DECISION_INPUTS.md §5 — proposals N-1..N-7 were registered as DEC-074..DEC-080, but the N->DEC mapping exists only in control/decisions/DEC-010_PACKET.md; no doc or contract cites DEC-074..080 (`grep -rln "DEC-07[4-9]\|DEC-080" docs backend` -> empty) — fix: add the mapping table to PHASE_04_DECISION_INPUTS §5 now, and in 04.4 (or earlier) convert the pending-proposal markers to `x-aleekhan-blocked-by: [DEC-077]` / `[DEC-079]` — regression test: extend test_blocked_operations_name_open_registered_decisions to cover them.
- REV-0403 [P3] frontend/src/phase03.paging.test.tsx:70 — mocked `/version` still returns `0.10.0-draft`; harmless (fixture, not asserted against backend) but stale — fix: update when the next frontend step touches it — regression test: none.
- REV-0404 [P3, process] control/decisions/DEC-010_PACKET.md — one packet asks 10 decisions (3 register + 7 new + an open cell) with a single 2-hour DEC-068 deadline (07:30 UTC); CLAUDE.md asks for one topic/question at a time with the employer. Content is sound (every recommendation is approval-gated and reversible; Gate stays blocked while DEC-010/011/074/075 open), but ask the employer in order of need (DEC-074 first, needed before 04.2 seeds) — no code fix.

## Notes for the orchestrator
- If DEC-010/011/031 become PROVISIONAL under DEC-068, the planned 409 guards stay as designed (they only gate how values get approved); the test asserts status != APPROVED, so a later employer APPROVED will force a deliberate contract update — intended.
- Gate item (b) (BOM/DXF sample reconciliation) cannot be evidenced on cloud-vm; it needs PHASE_04_DECISION_INPUTS §7 answered on the work machine.

## EMPLOYER ATTENTION
- تصمیم‌های باز فاز ۴: DEC-010 (تأیید مسیر عملیات/OPC و کفش، P0)، DEC-011 (روش زمان‌سنجی و تأیید/انتشار زمان استاندارد، P0)، DEC-031 (چند متریال/خرجکار/پرت) و DEC-074..080 (جدید). پیشنهاد هر کدام فقط «روش تأیید» را تعیین می‌کند و هیچ زمان یا مسیری را خودکار تأیید نمی‌کند.
- اولویت پاسخ: DEC-074 (ماتریس دسترسی فاز ۴) قبل از گام 04.2 لازم است.
- تطبیق نمونه BOM با DXF (بند b گیت) فقط روی سیستم محل کار با فایل‌های خصوصی قابل انجام است.
