# PHASE_10 / 10.8 — Report on the parts that do not need PHASE_07 / 09 (INTERIM, no Gate)
PROJECT: Aleekhan | PHASE: PHASE_10 | STEP: 10.8 | STATUS: **PARTIAL** | IMPLEMENTER: Claude Code (cloud machine, no private sources)
COMMIT SHA: da379e0147cc20cbcb1d9620110b2ca8715fce52 | BRANCH: `claude/project-thread-nqm510`, PHASE_06 merged up to `a421e26`

**What this is not.** PHASE_10 is NOT STARTED. It depends on PHASE_07 and PHASE_09, which are not accepted. No step state is recorded, no
Gate is requested, the checklist is not signed and all review verdicts are advisory (DEC-036). At the formal start the steps are
completed with the missing parts of section 7 and reviewed again.

## 1. Purpose and acceptance cases (trace map)
| Case | State | Evidence |
|---|---|---|
| FIN-01 pricing cost traces to its inputs; Gate (d) reproducible | met for the standard cost | `test_phase10_engine_pure.py::test_golden_every_line_and_the_total`, `::test_the_hash_names_the_inputs_but_no_amount`; `test_phase10_engine_services.py::test_golden_estimate_is_stored_with_its_sources` |
| HR-01, Gate (c), pay half of TC20: pay only for the roles allowed | met for pay; **TC20 also names the performance API, which waits for PHASE_07** | every role against every pay operation: `test_phase10_matrix.py`, `step-7/REVIEW.md` |
| P34 QA an issued offer stays fixed; a new one needs fresh prices | met | `test_phase10_schema.py::test_an_issued_quote_is_frozen_except_its_later_status_and_is_the_only_one`; `test_phase10_outdated.py::test_an_issued_offer_stays_and_is_renewed_only_while_nothing_changed` |
| P38 QA three approvers, requester is none of them | met | `step-3b/`, `step-5b/` |
| P35 QA source time shown, unknown stays unknown | met by the mechanism; no metric is approved yet (P10-D7) | `test_phase10_metrics_engine.py::test_a_snapshot_is_stored_once_with_its_lineage`; `test_phase10_known_and_empty.py` |
| Gate (a) dashboard traceable to the ledger | **partly**: lineage is built, no real metric yet | after P10-D7, PHASE_07 |
| Gate (b) unapproved SWU refused; WIP-03, TC15; P37 QA | **not met, waits for PHASE_07** | page 37 says that there is no production data |
| AI-01 | belongs to PHASE_11 | no service account holds a pay permission |

## 2. Actual changes
- Modules `backend/platform_core/{costing,hr,analytics}`, `jobs/phase10.py`, `api/phase10/`; contract `docs/api/phase10-planned.yaml`
  (10.9.0-draft; 49 operations, all routed except `getPerformanceSummary`).
- Migrations 1001 to 1006 (temporary numbers, on top of 0061): schema, guards, rollback guard, roles, labour rate and overhead, jobs.
- Pages 34, 35, 37 (empty state only) and 38, with rates and material prices.
- Shared files of other phases that changed: owner approvals 32 → 34 and three owner guards (1005), event catalogue, job runner,
  idempotency (`prepare`, `transient`), `ops/db/{roles,grants}.sql`, `backup_role.sql`, version and head pins in tests. List and reasons: `step-3g/REPORT.md`.

## 3. Data integrity
Approved figures, issued offers and pay records are immutable in the database; writes are transactional and idempotent, with audit and
outbox; money is `numeric` in rial, never float; a missing input is a named problem and removes the total. `docs/db/PHASE_10_TABLES.md`.

## 4. Security
`docs/security/PHASE_10_SECURITY_CHECKLIST.md` (**not signed**), `PHASE_10_PERMISSION_MATRIX.md` v10.1. Pay is encrypted, each view is
logged, Finance never sees it. Six remaining risks need the employer's own answer: T2, T3, T4, T6, T8, T11. The general approval of
2026-12-24 08:23 UTC does not cover them.

## 5. Reviews and tests
| Step | Subject | Last verdict (advisory) |
|---|---|---|
| 10.1, 10.2, 10.3, 10.4 | discovery, tables, engine, API | PASS |
| 10.3b, 10.3c | labour rate from real pay, overhead, complete cost | PASS |
| 10.3d, 10.3e, 10.3f | outdated estimates; names, run outside the lock; basis by name | PASS |
| 10.3g | merge of PHASE_06 | PASS |
| 10.5, 10.5b, 10.5d (with 10.5c), 10.5e, 10.5f | pages | PASS |
| 10.6 | jobs | PASS |
| 10.7 | security, backup, rollback (third round) | PASS |

The fix of the four P3 findings of 10.5f (da379e0) was reviewed again: PASS (`step-5f/REVIEW.md`, R2). The fix of REV-1345 to 1347 in
`grants.sql` and `backup_role.sql` (455fe62) came after the last review of 10.7; the roles check covers it, no reviewer ran it separately.

Tests on the merged code (each figure is in the log named):
- PHASE_10: 396 passed (all but schema, matrix, jobs and bases). Those four: first run 1 failed, 113 passed (a mistake in a new test,
  `pytest_schema_matrix_jobs_one_failure_summary.log`); after the correction the schema file and the bases 62 passed
  (`pytest_phase10_schema_and_bases_rerun.log`). PHASE_06 and shared tests 521 passed, conflicted files 305 passed: `step-3g/logs/pytest_*.log`.
- Migration round trips of phases 05 and 06: 14 passed, `step-3g/logs/orch_mig_*.log`; phases 03 and 04: 14 passed, `pytest_migrations_03_04.log`.
- Database roles 384 passed, 0 failed: `step-3g/logs/roles_check.log`. Backup drill: `step-3g/logs/phase10_drill.log`.
- Frontend 354 unit tests passed, PHASE_10 browser suite 21 passed, fidelity of 34 pages (55 rows × 4 widths) all >= 95 %, lowest cell
  95.2: `step-5f/logs/rework/`.
- Browser suites of phases 01 to 06 on this commit: 62 passed, 0 failed (`step-8/logs/e2e_summary.txt`).
- **Not run:** the full suite and the whole `tools/ci_local.sh` (DEC-083: once, before the Gate); Edge; golden tests with private files.

## 6. Demo
`frontend/scripts/e2e.sh` with `E2E_SPECS=e2e/phase10.spec.ts` builds a throw-away database with synthetic data. Screenshots at four widths:
`step-5f/screenshots/`, `step-5e/screenshots/`, `step-5d/`.

## 7. Open
**Waits for other phases:** actual cost and variance (07, 09), SWU and page 37 (07), quality figures (08), on-time delivery (09).
**Waits for the employer** (`docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md`): provisional P10-D3, D4, D15, D16 (D16 is not built yet);
asked P10-D17 (second approval for the HR officer role, REV-1204, due before anyone gets it); not asked yet
P10-D5, D6, D7, D10, D11, D12, a deputy for pay requests about the production manager or the owner, the six risks, who reviews the log of pay
views, who holds the backup role, how long pay is kept. Who holds the four new roles.
**Known defects, all P3 unless said:** REV-1431 (shared JSON parser repeats a typed field name to its sender), REV-1432 (hint text of a
guard), REV-1245 (personal allowances in a group can still reveal pay to somebody with other knowledge), REV-1084 (endless early renewal of
an offer), REV-1202 and 1203 (reverse of migration 1004, due with the renumbering); `34-hidden` at 1440 has a thin fidelity margin (95.1); no list of own runs for HR and of own decisions for the production manager.
**Before real pay is entered:** section 4 of the security checklist, with encrypted backups, a second copy of the keys and TLS (3.4), the
job timer installed (3.5), somebody who reviews the pay log (3.7) and the recovery time measured on the server (3.8).
**Before the formal start:** final DEC, migration and matrix numbers; `phase10-planned.yaml` into `openapi-draft.yaml`; shared registers
(ERD, event catalogue, permission matrix, CHANGELOG); full CI.

## 8. Rollback
Down to 0061 without rows, refused while rows exist: `step-3g/logs/rollback_rehearsal.log`, `phase10_drill.log`. No production exists.

## 9. Review request
Advisory: is this report true and complete against the phase file, the reviews and the logs?

## 10. Next step (proposal)
Ask the employer the open questions one at a time and build the answers. Follow PHASE_06 merges. Continue with actual cost and SWU when the
PHASE_07 ledger is stable.
