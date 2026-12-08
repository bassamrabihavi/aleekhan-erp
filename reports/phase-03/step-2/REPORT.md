# PHASE_03 step 03.2 — Database

Machine: work-windows. Commits: 6dc6b2e (schema + guards), c1c3b1f (seed + matrix v3.0), 45daaf5 (tests), d5a856a (docs + logs), ab40ec3 (contract notes follow the 2026-12-07 decisions).

## Inputs
- Decisions of 2026-12-07 (`control/decisions/DECISION_LOG.md`): DEC-007 C, DEC-008 B, DEC-009 A, DEC-029 A (no maker-checker), DEC-062 matrix v3.0, DEC-063 REJECTED, DEC-064 A. Open: DEC-065/066/067 (P1/P2, not blocking).
- Facts from the private engineering sources (counts only): `docs/discovery/PHASE_03_SOURCE_FACTS.md`; intake hashes in `control/SOURCE_INTAKE.csv`.

## Scope delivered
| Migration | Content | Reverse |
|---|---|---|
| 0030_phase03_engineering_schema | 33 tables: `engineering_*` (DXF artifact/run/candidate, die, die code (issued codes, unique) + rule revision + type segments, tracker import/rows/links, cliche + variants + conflicts, jig, skiving plan, revisions, change requests, technical package), `supply_*` (fabrication request, promises), `toolroom_*` (instance, receipt, movement, inspection), `commercial_cliche_artwork_approval` | drop tables |
| 0031_phase03_db_guards | trigger guards: allowed state transitions, content frozen after DRAFT, append-only/immutable columns, table checks; FK names `fk_*` | drop functions/triggers, restore names |
| 0032_phase03_seed_sources | two read-only sources `legacy_die_tracker_xlsx`, `legacy_cliche_xlsx` (no data) | delete rows |
| 0033_dec062_matrix_v30 | 4 roles + 38 permissions (no user assigned); owner direct-approval list 6 → 13 actions; reused roles to v3.0 | restores the 0022 guard bodies byte-identically, owner at matrix 2.2 |

Key rules in the DB:
- 14-digit die code is text with `^[0-9]{14}$`, equal to its five segments.
  - Issuing is refused (`RULE_NOT_APPROVED`) without an ACTIVE rule revision, activated by a user other than its creator.
  - **No literal prefix/type values are seeded or in Git.**
  - Legacy non-conforming codes keep their reason and are never corrected.
- One CURRENT_APPROVED DXF per (style revision, purpose); sha256 unique; units stored as read from the file (`$INSUNITS`; real samples are cm).
- Cliche code unique only among ACTIVE cliches; duplicates become DISPUTED variants plus one conflict; disputed cliches are blocked from packages and fabrication requests.
- Package RELEASED refused until PHASE_04 (DEC-063).
- Toolroom: receipts within the requested quantity; every receipt has exactly its copies and RECEIVE movements (deferred check); MISSING/QUARANTINED change only by inspection.
- Skiving F label and thickness: separate nullable columns (DEC-065 open).

Docs: `docs/db/ERD.md` §8 (final, rollback steps), `DATA_TABLE.md` (03.2 result), `STATE_TRANSITIONS.md` §6.11, `PERMISSION_MATRIX_DRAFT.md` §9 APPROVED v3.0, `ops/db/grants.sql`, OpenAPI 0.9.1-draft, `API_RUNTIME.md` §16.

## Evidence — orchestrator re-run (`reports/phase-03/step-2/logs/orchestrator/`)
- Full backend suite:
  - **3236 passed, 0 failed, 2 skipped** — `pytest_tail.log`, `pytest.xml`.
  - The skips are the clamd scanner test (clamd not configured on this machine) and the golden file test (its env var was not set in the full run).
- Planning golden harness with the real extract: **7 passed** — `pytest_golden_planning.log`.
- Migration round trip:
  - up → rollback → up again: **ROUNDTRIP OK** — `roundtrip.log`, `roundtrip/`.
  - After rollback to 0029: 0 PHASE_03 tables, 0 functions, 0 DEC-062 permissions, owner at matrix 2.2.
  - Schema diff EMPTY (17740 lines compared).
- `ruff check`: clean. `mypy` (strict): no issues in 270 files.
- Implementer logs: `logs/pytest.log`, `mypy.log`, `ruff.log`, `makemigrations_check.log` ("No changes detected"), `db_roundtrip.log`.
- Secrets: no prefix/segment values, private paths or workbook content in the diff (grep checked); logs redacted (paths, host).

## Changed existing tests
The role set, versions and owner-approval expectations changed in the PHASE_01/02 tests to follow matrix v3.0.

The event catalogue golden file follows the new migration head 0033.

`test_api_contract_planned_phase03.py`:
- `REQUIRED_BLOCKS` was replaced by `REQUIRED_DECIDED` and `REQUIRED_GUARDS`.
- The open-only rule for `x-aleekhan-blocked-by` is unchanged.

## Not in this step
- Audit/outbox writes and the DXF extraction job: 03.3 engine.
- Permission checks for activating a die-code rule (uses `engineering.die_code.issue`, and the activator must not be the golden runner): 03.3.
- `ops/db/roles_check.sh` not run.

## Risks / open
- DEC-008 can only issue codes once engineering supplies the full product-type → T table.
- DEC-065/066/067 still open.

## Rollback
`python manage.py migrate platform_core 0029` (verified by the round trip), then revert commits ab40ec3..6dc6b2e.

## Review follow-up (REVIEW.md, PASS advisory)
- REV-0321 [P3]: wording fixed above (no separate allocation table; issued codes live in `engineering_die_code`).
- REV-0322 [P2]: the owner (DEC-056 exception) does **not** hold `commercial.cliche_artwork.approve` or `engineering.package.release` (strict reading of the employer's "only" in DEC-062). Employer confirmed 2026-12-08: stays denied (DECISION_LOG DEC-062 amendment).
- REV-0323 [P2]: concurrency tests (two parallel receipts on one request; two parallel die-code issues for the same product/name/material) carried into the 03.3 brief.
- REV-0324 [P3]: `ops/db/roles_check.sh` against a database carried to 03.7.
