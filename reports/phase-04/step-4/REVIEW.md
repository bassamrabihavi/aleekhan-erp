VERDICT: PASS (advisory while DEC-036 is open)
PHASE/STEP: PHASE_04 / 04.4 (Backend/API)   COMMIT: 4d18ecd (+ the 04.4 files in 15c1f6a; pinned revision fields 3c9cc9a); reviewed tree af48e0c
REVIEWER: aleekhan-reviewer (fresh context), clean worktree /tmp/rv044 at af48e0c, own test DBs (test_rv044_a / test_rv044_b), date 2026-12-17

## Reproduced by the reviewer (worktree af48e0c, PG 127.0.0.1:5432, ALEEKHAN_ENV=test)
- `ruff check .` -> All checks passed; `ruff format --check .` -> 569 files already formatted
- `(backend) mypy .` -> Success: no issues found in 373 source files
- `(backend) manage.py makemigrations --check --dry-run` (settings_test) -> No changes detected (04.4 adds no migration)
- OpenAPI validation (ci_local contract stage command) -> `OpenAPI valid 3.1.0 0.12.0-draft 317 paths 386 operations`
- OpenAPI diff 15c1f6a^ (0.11.0) -> af48e0c (0.12.0): 0 operations removed, 0 added, 0 operationId renamed (the PHASE_04 ops were already in 0.11 as planned; 04.4 implements them)
- `pytest test_api_phase04_contract.py test_api_phase04_flows.py test_api_contract.py test_authz_route_parity.py test_phase04_engine_services.py` -> **3402 passed in 290.56s**
- `pytest test_api_phase03_flows.py test_api_phase03_contract.py test_api_phase02_contract.py test_integration_events.py test_log_redaction.py test_redaction_persian.py` (regression of the files 15c1f6a touched) -> **666 passed in 275.15s**
- Full-pipeline evidence: `reports/phase-04/step-3/logs/ci_3c9cc9a/summary.md` — recorded backend tree id `1436a44d…` == `git rev-parse 3c9cc9a:backend` (verified); all stages PASS except unit 1 failure (`test_phase02_migration_0029.py`, test isolation). `git diff 3c9cc9a af48e0c -- backend` touches only test helpers (migration_helpers.py, 0029/phase03/phase04 migration tests) = the f19f40f fix; no 04.4 runtime code changed after the CI run.
- Not re-run by the reviewer (constraints): full unit suite, migration round-trip, frontend/e2e/perf/ops (04.4 has no UI and no migration).

## CHECKS
- R01 ✔ scope = PHASE_04 04.4 API only: `backend/platform_core/api/phase04/*` + `engineering/phase04_reference.py`, `phase04_read.py`; routes = contract (route parity test in 3402 passed). Release endpoint switch (phase03/flow_views.py `release.release_technical_package`) is the DEC-075 rule set, in PHASE_04 scope.
- R02 ✔ closed operations follow APPROVED decisions (DECISION_LOG.md 2026-12-17 10:56): approveTimePolicy/approveTimeStandard/publishTimeStandard closed by DEC-011 (a) (`engineering/time_standards.py:349-367`, registry `engine/rules.py:26` is empty, so `method_sheet_signed()` is False); approveWasteRule/applyBomImport closed by DEC-031 (a) (`api/phase04/bom_views.py:502-594`); approveOperationTemplate closed by DEC-010 (a); approveOpcRevision open per style with maker != checker (DEC-010 (a), packet DEC-010_PACKET.md:14-17). DEC-081/082 PROVISIONAL logged (DECISION_LOG.md:445-449).
- R03 ✔ no schema change in 04.4 (makemigrations clean); child writes lock the owning DRAFT revision (`api/phase04/common.py:52-60`, `phase04_reference.py:797-812`) and check expected_version -> 412 (flows tests lines 186, 512-526, 940, 1144, 1310, 1541).
- R04 ✔ writes go through `phase03.common.write` + `unit_of_work` (audit + outbox); idempotent replay asserted (`test_api_phase04_flows.py:163,478,1155` `Idempotent-Replayed`); observation key = HTTP key; event catalogue test in the 666 passed run.
- R05 ✔ (API side) closed rules answer 409 `RULE_NOT_APPROVED` with engine reason (`test_api_phase04_contract.py:210`, `:464-476`); TIME-01 `NO_APPROVED_STANDARD`, never 0 (flows :819, :1351-1359); OPC-01 409 `OPC_DEPENDENCY_CYCLE` (flows :915). Engine itself reviewed in 04.3.
- R06 ✔ permission per operation = matrix v4.0 incl. MFA flags (`test_api_phase04_contract.py:188,244,333,347`); full role x operation grid incl. owner_admin without time_standard.publish (DEC-074 (a), contract test :106-133, :481); Idempotency-Key + If-Match required on every write (:410, :424); unknown id 404 never 500 (:452, :464); rate limit 429 per principal (flows :1630); request id / problem+json (flows :1608).
- R07 n/a — no UI in 04.4 (UI is 04.5).
- R08 ✔ BOLA: ORG_UNIT-scoped holder gets 404 / empty list (flows :1641); SoD maker != checker (flows :662 `APPROVER_IS_MAKER`); `map` body kind bounded (50 keys / 10 000 bytes, `api/phase01/common.py` diff in 15c1f6a); redaction tests pass; no secrets / home paths / PII in the 3 commits or step-4 logs (grep on `git show` of 15c1f6a 4d18ecd 3c9cc9a: no hits).
- R09 ✔ engineering services write only engineering tables (MaterialRole, ResourceClass, OperationTemplate, WasteRule*, BomImport, Bom*, Opc*, TimeStudy — `phase04_reference.py:137-971`); material master only read; material alias reason goes to audit only (`material/aliases.py` diff).
- R10 n/a for 04.4 — BOM import is staging only, apply closed (DEC-031 (a)); integration is 04.6.
- R11 ✔ perf stage PASS at 3c9cc9a (`ci_3c9cc9a/10_perf.log`); no new job/queue.
- R12 ✔ reproduced above (3402 + 666 passed, lint/type/openapi clean). Caveat: full unit stage at 3c9cc9a had 1 failure (isolation, fix f19f40f) — re-run evidence belongs to 04.3 and is not repeated here.
- R13 ✔ OpenAPI 0.12.0-draft + `CONTRACT_VERSION` (`api/views.py`), `docs/api/API_RUNTIME.md`, EVENT_CATALOGUE.md, CHANGELOG.md:768-790 updated. Minus: REPORT.json missing (REV-0441).
- R14 n/a — owner acceptance left to the employer at Gate time.

## ISSUES
- REV-0441 [P3] reports/phase-04/step-4/ — `REPORT.json` (handoff schema) missing; CLAUDE.md loop step 5 requires REPORT.md + REPORT.json (steps 04.1/04.2 have one) — repro: `ls reports/phase-04/step-4/` — fix: add REPORT.json with commits 15c1f6a/4d18ecd/3c9cc9a, test counts and log paths — regression test: none (process).
- REV-0442 [P3] commit 15c1f6a — 04.4 runtime changes (phase03 release switch, CONTRACT_VERSION, openapi 0.12, events, urls) committed under a `[04.3]` label; traceability only (already stated in REPORT.md / REV-0433) — fix: name both commits in the Gate packet trace map — regression test: none.
- REV-0443 [P2] api/phase04/sheet_views.py:117-124 — DEC-079 (a) (APPROVED) asks for an immutable snapshot **+ PDF**; `/production-sheets/{id}/pdf` always answers 404 (no renderer). Honest (not faked) and listed as open in REPORT.md §4, but it is an unmet part of an approved decision — fix: decide renderer / implement before the PHASE_04 Gate or record an explicit deferral decision — regression test: PDF of an issued sheet is byte-stable and matches the JSON snapshot.
- REV-0444 [P3] reviewer environment note (not part of the reviewed commit) — the main checkout `/home/user/aleekhan-erp` has uncommitted modifications to migrations 0004, 0007, 0019, 0030 and an untracked `frontend/reports/`; they are not in af48e0c and were not reviewed — fix: orchestrator to explain/revert before the next commit (applied migrations must not change).

No P0/P1 issue found.

## EMPLOYER ATTENTION
- خروجی PDF برگه تولید (DEC-079) هنوز ساخته نشده؛ فعلاً فقط پیش‌نمایش JSON. باید قبل از Gate فاز ۴ تصمیم/پیاده‌سازی شود.
- تأیید و انتشار زمان استاندارد تا امضای «برگه روش زمان‌سنجی» (DEC-011) بسته است؛ برای باز شدن، امضای شما لازم است.
- تصمیم‌های موقت DEC-081 و DEC-082 (DEC-068) منتظر نظر شما هستند.
- UAT: پس از گام 04.5 (رابط کاربری)، آزمون آزادسازی بسته فنی و صدور برگه تولید توسط شما.
