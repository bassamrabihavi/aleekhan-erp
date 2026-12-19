VERDICT: PASS
PHASE/STEP: PHASE_05 / 05.1 — Discovery & Contract    COMMIT: 00e560a (report sha fixed in 31aef4c, status in 0ebb28f)
REVIEWER: aleekhan-reviewer (independent, read-only), 2026-12-19, cloud-vm (ALEEKHAN_PRIVATE_DIR not set)

CHECKS:
- R01 ✔ Scope = 05.1 only: `git diff --numstat 00e560a~1 00e560a` -> docs/discovery, docs/api, docs/security, CHANGELOG, 1 constant (`backend/platform_core/api/views.py:32` CONTRACT_VERSION), contract tests, report. No migration, model, view, UI, fixture or real data; "no real data mutated" requirement of PHASE_05.md 05.1 met.
- R02 ✔ No invented business rule/number: every recommendation labelled «فقط پیشنهاد» (`docs/discovery/PHASE_05_DECISION_INPUTS.md` header, §1–§4); generic calendar option explicitly rejected (§2 option c); DEC-034 "10/12 people" not used (§3); only SWU figure is the handoff proposal, cited (`TC/03` l.32) and not recommended as a 2h default. Private-source gap stated honestly (REPORT §1).
- R03 ✔ Design only (no DDL in 05.1): constraints/uniques/exclusions planned in `docs/discovery/DATA_TABLE.md` (INV-05-01…20, e.g. EXCLUDE on absences l.812); `makemigrations --check --dry-run` re-run -> "No changes detected".
- R04 ✔ Planned: transfers in one transaction, idempotent forecast consumption (UNIQUE per order line × program version, `PHASE_05_DISCOVERY.md` l.79), WHAT_IF never applied (only `applyScenarioRun` creates ScheduleVersion), audit+outbox per write (INV list). Contract test pins Idempotency-Key / If-Match.
- R05 n/a No engine in 05.1; unresolved rules are wired as 409 RULE_NOT_APPROVED / pending-proposal (REQUIRED_BLOCKS / REQUIRED_PENDING in `backend/platform_core/tests/test_api_contract_planned_phase05.py:47-66`).
- R06 ✔ OpenAPI change strictly additive: `git diff --diff-algorithm=patience` on openapi-draft.yaml shows only 2 removed lines (`version`, summary). Re-validated: 3.1.0, 0.13.0-draft, 393 paths / 485 ops; 99 planned ops on 76 paths with `x-aleekhan-step: '05.4'`; 0 planned ops with `security: []`. Per-action permission + MFA set pinned by tests.
- R07 n/a No UI in this step; page binding documented (`docs/discovery/MOCK_UI_BINDING.md` §10), sign-off of pages 3/30/31/32/51 requested (DISCOVERY §8).
- R08 ✔ `python3 tools/secret_scan.py` -> findings=0 PASS; grep of phase-05 docs/reports for home paths, emails, phone numbers, passwords -> none (only matrix row names / "fe_sendauth" error text); WorkforceMember has no HR/salary field and no cost/price/salary/SWU property (contract test). No private file read.
- R09 ✔ Ownership table `PHASE_05_DISCOVERY.md` §5 (l.205ff): Planning reads orders/OPC/standards/tools/calendars/machines, never edits them; Machine/Downtime -> Maintenance, Calendar -> Production (interim) consistent with ARCHITECTURE_OVERVIEW_FA.md l.13/20; Demand is a read model (C-194).
- R10 n/a No integration; Rahkaran stays read-only (§5 "Rahkaran owner" row).
- R11 n/a No ops change; solver timeout/cancel semantics planned (STATE_TRANSITIONS §8, TIMED_OUT/CANCELLED never OPTIMAL).
- R12 ✔ Reproduced: `ruff check` All checks passed, `ruff format --check` all formatted; `mypy .` Success, 388 source files; `pytest test_api_contract.py test_api_contract_planned*.py test_api_phase0[1-4]_contract.py` with PostgreSQL (db test_rev051_a) -> **908 passed in 390.23s** (matches orchestrator log `logs/orchestrator-pytest-contract-db.log`); REPORT.json parses.
- R13 ✔ CHANGELOG, API_RUNTIME §20, CONFLICTS (C-146…C-200), DATA_TABLE, STATE_TRANSITIONS §8, RISKS (R-77…R-94), PERMISSION_MATRIX_DRAFT §13 (PROPOSED v5.0, not seeded) updated; all append-only (0 deleted lines per numstat).
- R14 n/a Left to the employer at Gate time.

ISSUES:
- REV-0501 [P3] reports/phase-05/step-1/logs/ruff.txt:3 — log says "630 files already formatted"; reviewer run from repo root gives 634 (different invocation dir / file set). Result identical (pass). — repro: `ruff format --check ..` from backend/ — expected fix: record the exact working dir in future ruff logs — regression test: none.
- REV-0502 [P3] reports/phase-05/step-1/REPORT.md §5 — implementer's own DB-backed run was not possible; evidence for the 2 edited DB-case files comes from the orchestrator log and this review's re-run (908 passed). No action beyond keeping the orchestrator log linked.
- Note (not a defect): the step cannot close P0 decisions itself; DEC-013 (P0) and DEC-012 (P0, Phase-5 Gate link) remain OPEN and block firm commit / the Gate, as the report states. N5-1…N5-10 still need DEC ids (next free DEC-084) and packets in control/decisions before 05.2 relies on them.

EMPLOYER ATTENTION:
- تصمیم DEC-013 (تقویم کاری: شیفت، استراحت، تعطیلات) لازم است؛ پیشنهاد: تقویم را خود کارخانه در سیستم وارد و نفر دوم تأیید کند (بدون عدد پیش‌فرض). بدون آن تعهد قطعی و Gate ممکن نیست.
- DEC-012 (SWU): آیا تعریف SWU به فاز ۷ منتقل شود؟ پیشنهاد فعلی: در فاز ۵ فقط دقیقه نمایش داده شود.
- پیشنهادهای جدید N5-1 تا N5-10 (مجوزها، نفرات، ماشین‌ها، قاعده تعهد قطعی، ...) باید شماره DEC و تصمیم بگیرند؛ N5-1/2/3/4/6/8 گام 05.2 را مسدود می‌کنند.
- امضای برگه روش زمان‌سنجی (DEC-011) هنوز نیست؛ بدون استاندارد منتشرشده هیچ تعهد قطعی روی داده واقعی ساخته نمی‌شود.
- اطلاعات منابع خصوصی (بخش ۶ E–G) باید روی سیستم محل کار خوانده شود.
