# PHASE_03 step 03.6 — Integration

Machines: work-windows (Aio-Prog) for `4aba31b..e9479bd`; **cloud-vm** (Claude Code cloud session, Ubuntu 24.04, Python 3.12, PostgreSQL 16, Node 24.22) for `f7921a4..86bce2e` and the full verification run. Aio-Prog went offline around 2026-12-15 16:58 UTC; its lock (since 2026-12-15 14:49 UTC) had expired (>12 h) and was taken by `cloud-vm` without `--force`. Implementer: `aleekhan-implementer`; verification run by the orchestrator on `86bce2e`.

## Inputs
`handoff/03_PHASE_PLAN/PHASE_03.md` (03.6: only related Source/Events; staging, retries, backoff, compensation, freshness and conflict queue; no direct change to another module), 03.4/03.5 reviews (REV-0334, REV-0336, REV-0337 carried to 03.6), DEC-007, DEC-008, DEC-009, DEC-061, DEC-068, packet `control/decisions/DEC-069_PACKET.md`.

## Scope delivered
- `4aba31b` server-side die tracker + cliche imports on the PHASE_01 import framework (dry run, apply with retries, idempotent re-import, conflict items, never destructive); console commands `import_die_tracker`, `import_cliche_book`; REV-0334 golden run only from an APPLIED tracker batch whose hash = `source_workbook_sha256`; REV-0336 row order/formula flag stored. Migration **0037_phase03_integration**.
- `c3a14e5` REV-0337: `engineering.tool_location_projection` outbox consumer (inbox dedupe, rebuild); toolroom no longer writes the engineering table. Outbox dispatcher command (lease recovery, backoff, dead letter + compensation record). DXF extraction job runner (retries with backoff, all-or-nothing publication, RUN_STALE).
- `2481f65`, `bb13fc4` last-import freshness on pages 8/11; E2E seed through the server reader; docs (integration README §11, EVENT_CATALOGUE, OpenAPI, API_RUNTIME).
- `e9479bd` decision packet DEC-069..073; `f7921a4` all five applied **PROVISIONAL (DEC-068 default)**: 069 (a), 070 (a), 071 (b), 072 (a), 073 (a).
- `87d5887` decision work:
  - **DEC-073 (a)**: `POST /engineering/extraction-runs/{id}/retry` (`engineering.extraction_run.retry`, engineering_approver only; If-Match + Idempotency-Key; 202 new QUEUED run, failed run unchanged). Migration **0038_dec073_dxf_run_retry** (`attempt_no` 1..3, `retry_of_id`, unique/check constraints, guard trigger; matrix v3.2 for engineering_approver). Refusals `RUN_NOT_FAILED`, `RUN_ALREADY_RETRIED`, `EXTRACTION_ATTEMPTS_EXHAUSTED`, `RETRY_PARSER_CHANGED`; event `engineering.extraction_run.requeued`; audit.
  - **DEC-071 (b)**: `POST /engineering/die-code-rules`, `GET .../{id}`, `POST .../{id}/golden-run` (body `{import_batch_id}` only), `POST .../{id}/activate`; permission `engineering.die_code.issue` (MFA step-up, existing mechanism), creator ≠ activator (`ACTIVATOR_IS_MAKER` + DB CHECK). OpenAPI extension `x-aleekhan-provisional-by` marks operations resting on PROVISIONAL decisions.
- `86bce2e` infra found by this run: (1) CI installs with `-c backend/requirements.lock` — transitive drift (asgiref, cffi, fonttools, pycparser, pyparsing) had made the GitHub `tools` stage fail on every main push since the drift (last green run 2026-11-05); (2) **Django 5.2.18 → 5.2.20** (released 2026-12-02, meets the ≥14-day rule) — pip-audit found 9 CVEs in 5.2.18 (gate FAIL in security and artifacts stages before the bump).

## Evidence — orchestrator run on `86bce2e` (`reports/phase-03/step-6/logs/`, `tools/ci_local.sh`, all stages)
| Stage | Result | Log |
|---|---|---|
| lint (ruff check + format) | PASS | 01_lint.log |
| type (mypy strict) | PASS | 02_type.log |
| tools unit tests (incl. lock check) | PASS | 03_tools.log |
| unit/integration pytest | PASS — 2308 passed, 7 skipped (private golden / clamd / planning golden: sources only on the work machine) | 04_unit.log, pytest-unit-integration.xml |
| migration (up / zero / up, schema diff, makemigrations --check) incl. 0037, 0038 | PASS | 05_migration.log |
| API contract | PASS — 18 passed | 06_contract.log |
| authorization | PASS — 2461 passed | 07_authz.log |
| frontend (lint, typecheck, vitest 116/116, build) | PASS | 08_frontend.log |
| E2E (Playwright, real backend) | PASS — 40 passed + backend-down 1 passed; 179 screenshots | 09_e2e.log, ../screenshots/ |
| perf smoke | PASS | 10_perf.log |
| security (secret scan history, lock check, pip-audit runtime, npm audit) | PASS | 11_security.log |
| ops (roles, backup/rollback drill) | PASS | 12_ops.log |
| artifacts (SBOM, hashes) | PASS | 13_artifacts.log |

Implementer run on the decision work (before `86bce2e`): `pytest -k phase03` 522 passed, 5 skipped; `test_phase03_dec071_dec073.py` 6 passed (wrong role, missing MFA, maker = activator, 4th attempt via engine/HTTP/DB, replayed and conflicting Idempotency-Key, stale/missing If-Match, refusal codes, DB guards).

### Environment deviations (cloud-vm)
- PostgreSQL **16** locally (CI uses 17); the ops drill ran with PG 16 client tools.
- Playwright 1.64.1 expects Chromium build 1248 (156.0.8078.4); the Playwright CDN is blocked here, so the pre-installed Chromium 158.0.8127.88 (build 1243 directory) was mapped in its place via `PLAYWRIGHT_BROWSERS_PATH`. Screenshots are from that browser.
- **Private golden tests did not run** (`ALEEKHAN_PRIVATE_DIR` is not set on cloud-vm; never faked). DEC-069's "1049/1049 matched" comes from the Aio-Prog session (commit message of `4aba31b`/packet); there is **no committed log** for it yet. It must be run on Aio-Prog (`pytest platform_core/tests/test_phase03_golden_import.py test_phase03_golden_harness.py` with private sources) and the log added before the PHASE_03 Gate.

## Not in this step
Rule-admin page (DEC-071 option a, polish phase); browser upload of tracker/cliche books (DEC-072 a: console only); re-queue button on page 7 (API only); `retire_rule_revision` over HTTP.

## Risks / open
1. DEC-069..073 are PROVISIONAL (DEC-068 default) and must be listed in the PHASE_03 Gate packet; a later employer answer wins (rework).
2. Private golden evidence for DEC-069 missing (see above) — needs Aio-Prog.
3. Retry (`engineering.extraction_run.retry`) has no MFA flag (operational re-queue, decision text says "audited" only). Open question for the employer; one flag + matrix bump if MFA wanted.
4. Max 3 attempts is a DB CHECK; changing it needs a migration.
5. Work since `e9479bd` is on branch `claude/project-thread-gezt1z`, not yet merged to `main`; Aio-Prog may hold unpushed local changes after `e9479bd` (to be checked when it is back).
6. Django bump is a patch release within 5.2 LTS; full suite + E2E re-run on it (this table).

## Rollback
`manage.py migrate platform_core 0036` (0038 reverse refuses while a second attempt exists — by design, no silent delete; 0037 reverse per its test), then revert `86bce2e..4aba31b`. Django pin: revert `86bce2e`.
