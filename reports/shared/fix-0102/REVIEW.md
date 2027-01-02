VERDICT: PASS
PHASE/STEP: shared fix (no phase step): DEC-011 sheet item 6 release view / demand coverage + REV-1431   COMMIT: fcb61347 (parent fcb61347~1 = bde8bc06), branch claude/project-thread-gezt1z
Reviewer: aleekhan-reviewer (independent, read-only). Diff: `git show fcb61347` (19 files, +366/-36). There is no REPORT.md; the commit message is the report. Working tree at review time = fcb61347, clean (`git status --short` empty).

Re-run by the reviewer (PG 127.0.0.1:5432, user postgres, ALEEKHAN_ENV=test, --create-db, one DB per run, logs kept outside the repo under /tmp/rev2001/):
- test_phase04_style_time_groups.py (DB test_rev2001_a): 26 passed, exit 0
- test_api_integration.py (DB test_rev2001_b): 9 passed, exit 0
- test_api_phase01_flows.py -k unknown (DB test_rev2001_c): 1 passed, 11 deselected, exit 0
- test_api_phase05_flows.py (DB test_rev2001_d): 9 passed, exit 0
- extra regression: test_phase04_engine_services + test_api_phase01_contract + test_api_phase02_flows + test_api_phase03_flows (DB test_rev2001_e): 239 passed, exit 0
- extra: test_api_phase05_contract + test_phase05_engine_services (DB test_rev2001_f): 209 passed
- `ruff check .` (repo root): All checks passed; `ruff format --check .`: 839 files already formatted; `mypy platform_core` (backend): Success, no issues in 512 source files
- Migrations: none in this commit (n/a).

CHECKS:
- R01 ✔ Scope limited to the two named items: engineering/release.py (release_time_view, TimeEntry.reuse, audit scope group_standards), api/phase05/program_views.py (_coverage, DemandsView), three unknown-field sites (integration_views.py:200-205, phase01/common.py:447-450, phase01/document_views.py:168-170), tests and one OpenAPI schema. No control/, handoff/ or status edits (`git show --stat`).
- R02 ✔ No invented rule. Reuse source is DECISION_LOG.md:582 item (6) and DEC-167 (DECISION_LOG.md:611); the new code calls the existing find_for_operation (time_standards.py:779-817), the same call the snapshot uses (planning/snapshot.py:69,467). find_reusable stays gated by is_rule_approved(DEC_011) (time_groups.py:351).
- R03 n/a No schema/migration change.
- R04 ✔ FIRM unchanged: no change to planning/snapshot.py or planning/apply._standards_firm. New test test_release_time_view_and_firm_demand_use_the_snapshot_resolution[MEASURED|ESTIMATE] (test_phase04_style_time_groups.py:748-846) asserts firm_ok True only for MEASURED, False for ESTIMATE, and False after the MEASURED source is flagged revalidation_required; passed in reviewer run. Release audit keeps one audit row, adds only a count (release.py:253).
- R05 ✔ Resolution order unchanged (exact scope first; ambiguous exact scope never falls back; exactly one group source, never an average). Tests cover before-group (no value, committable False, counts 0/0/0), after-group (reuse marker with group + source, committable True, 1/1/1), the source's own package (no reuse marker), and the flagged source.
- R06 ✔ Contract: DemandStandardCoverage keeps additionalProperties: false and adds with_group_standard to required + properties (openapi-draft.yaml:44157-44177); server always emits it (program_views.py:496-500); response validated by oc.validate_response in both new and existing phase05 tests. Release time_view "reuse" key is not exposed over HTTP (check_release is called only from tests; `grep -rn check_release backend/platform_core` outside release.py = tests only), so no contract drift. Error shape: body/UNKNOWN_FIELD validates against the error schema (refused(...) + oc.validate_response in the tests); known fields keep their names (test asserts parent_revision_id/INVALID_UUID; phase02/03/04 flow tests that assert UNKNOWN_FIELD code sets still pass).
- R07 n/a No UI change (frontend does not consume standard_coverage; only labels.ts mentions UNKNOWN_FIELD).
- R08 ✔ REV-1431: unknown names are no longer echoed: the error names "body" or the enclosing known path (prefix is built only from spec names). Tests send a probe name and assert it is absent from the response bytes (test_api_phase01_flows.py:1183-1222, test_api_integration.py:243-251) for top-level, multiple, nested JSON, multipart form field and multipart file name. The idempotency record stores only response_body/headers + a SHA-256 request hash (models.py:274-292), so the sent name is not stored. No secrets or private data in the logs (`grep -rniE "password|secret"` = only "PGPASSWORD set: no").
- R09 ✔ Engineering reads engineering time standards/groups; phase05 view reads through the engineering resolver (read-only); no cross-owner writes.
- R10 n/a No import/integration data path changed (the conflict resolve change is validation only).
- R11 ✔ (with P3 note REV-2003) No queue/backup change; demand scan cap unchanged (_SCAN_CAP 1000).
- R12 ✔ All claimed suites re-run by the reviewer with the results above; implementer logs under reports/shared/fix-0102/logs/ match (e.g. pytest_new.log: 36 passed, exit 0).
- R13 ✔ Docstrings of release.py, program_views.py and the OpenAPI description updated; no ADR needed.
- R14 n/a Left to the employer at Gate time.

ISSUES:
- REV-2001 [P3] backend/platform_core/tests/test_api_integration.py:250-251 — `assert all(probe not in ... for x in stored)` is vacuously true if no idempotency record was written for bad_key, so the "not stored in the idempotency record" claim is only proven if the record exists. Repro: read the two lines; no `stored.exists()` assertion. Expected fix: assert exactly one record for bad_key with response_status 400 before the `all(...)` check. Regression test: the same test, strengthened. Does not block PASS.
- REV-2002 [P3] backend/platform_core/material/rahkaran_import.py:131-132 — parse_layout still puts the first unknown layout key into the LAYOUT_INVALID refusal field. It is an operator file read by the import_rahkaran_items management command (not an HTTP body), so it is outside REV-1431's HTTP scope, but it is the same pattern. (engine/events.py:149 also lists unknown keys, but those are event payload keys written by code, not user input.) Expected fix: decide whether REV-1431 covers operator-side files; if yes, use a fixed field ("layout") and test it. Regression test: only if fixed. Does not block PASS.
- REV-2003 [P3] backend/platform_core/api/phase05/program_views.py:435-441 — _coverage now calls find_for_operation per operation. When there is no exact standard, find_reusable runs several queries per candidate (time_groups.py:353-389). That is N+1 per style revision on the demand list, with no performance evidence. Expected fix: none needed now; add a query-count or timing check in the next PHASE_05/10 performance pass. Regression test: an optional django_assert_max_num_queries bound on /planning/demands.
- REV-2004 [P3] traceability — REV-1431 is not found in any review or report file in the repo (`grep -rln REV-1431 reports control docs` gives only the commit itself), so the reviewer cannot check the fix against the original finding text. Expected fix: the orchestrator names the source review (file or thread) in the next report. Regression test: no.

EMPLOYER ATTENTION:
- آزمون کاربری: در فهرست «تقاضای قطعی»، مدلی که زمان استانداردش از مدل دیگری در «گروه زمانی» مصوب گرفته شده، اکنون قابل تعهد نشان داده می‌شود (شمارنده with_group_standard). قطعی بودن (FIRM) مثل قبل فقط برای زمان اندازه‌گیری‌شده و بدون نیاز به مطالعه مجدد است. لطفاً در UAT با یک گروه نمونه بررسی شود.
- تصمیم تجاری جدیدی لازم نیست.
