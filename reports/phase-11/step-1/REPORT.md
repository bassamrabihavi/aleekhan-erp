# PHASE_11 step 11.1 — Discovery & Contract (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.1
COMMIT SHA: PENDING_COMMIT_SHA (rework of 075ce5d)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: COMPLETE = the preparatory documents are written. No step status, PASS or Gate is claimed.
TIME OF REPORT (UTC): 2026-12-22
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
SOURCE BASELINE: handoff v1.0 (repo copy without 09_PRIVATE), base commit 0277598
```

PHASE_11 depends on PHASE_06 (in progress) and PHASE_07 (not started). The employer asked for several phases to be worked
on in parallel, so this step was prepared early. It must be re-checked at the formal start.
Updated after the employer answered DEC-023 with (b), external cloud service (2026-12-22 16:46 UTC, provider kind only), and N11-5 with option 1 (16:47 UTC: orders, serials, plan and
stock without customer names).

## 1. Purpose and acceptance IDs
Discovery and planned contract for the assistant, rules, job / health monitoring and form layout (pages 36, 42, 45, 47).
Acceptance: AI-01, AI-02, SEC-02 (`docs/discovery/PHASE_11_DISCOVERY.md` §1). They are designed for, not tested end to end.
What depends on PHASE_06 / PHASE_07 and what does not: Discovery §2.

## 2. Actual changes
All files are new; no existing file was changed.
- `docs/discovery/PHASE_11_DISCOVERY.md`: 17 conflicts, 19 invariants, 23 risks, dependency table (23 rows).
- `docs/discovery/PHASE_11_DECISION_INPUTS.md`, `PHASE_11_DECISION_PACKET_DRAFT.md`: DEC-023 and N11-5 (answered), DEC-024, N11-1 … N11-10.
- `docs/api/planned/phase-11.yaml`: 72 planned operations on 62 paths (0.4.0-planned); none is routed.
- `backend/platform_core/tests/test_api_contract_planned_phase11.py`: 26 test cases, no database.
- No migration, model, service, view or UI code.

## 3. Data integrity
Proposed only (Discovery §5): immutable published revisions, rollback as a new revision, idempotency and version checks.

## 4. Security evidence
The contract test pins: session and permission on every operation; AI writes limited to `platform_ai_*`; AI tools are
existing GET operations with their own permission; no payroll, price or contact field; no success answer for force cancel;
every operation that starts, confirms or enables an AI call stays refused by N11-6 or N11-9, with DEC-023 absent from
or APPROVED in the decision log; the outbound allow-list field by field (four approved categories,
no customer name, contact or free text); only filtered data may be sent and the user can see the outgoing text. No permission is seeded. Secret scan: no finding.

## 5. Test evidence
| Command | Result | Log |
|---|---|---|
| `ruff check .` and `ruff format --check .` (repository root) | PASS | `logs/ruff.txt` |
| `mypy .` (backend) | PASS, 493 files | `logs/mypy.txt` |
| `pytest test_api_contract_planned_phase11.py` | 26 passed | `logs/pytest-planned-phase11.txt` |
| existing contract tests, `-m "not django_db and not perf"` | 86 passed, 1111 deselected | `logs/pytest-contract-static-existing.txt` |
| OpenAPI validation, new and main file | PASS | `logs/openapi-validate.txt` |
| `reports/phase-11/step-1/negative_check.py`: 31 deliberate contract violations | each caught by its test | `logs/negative-check.txt` |
| `tools/secret_scan.py` | PASS | `logs/secret_scan.txt` |
| `REPORT.json` against the schema | PASS | `logs/report-json-schema.txt` |

Not run: database-backed tests (no PostgreSQL server is running here), Playwright (no UI change), migrations (none), golden
tests (private sources are not used).

## 6. Demo
None: nothing is served.

## 7. Issues and decisions
- Answered: DEC-023 (b) and N11-5 (option 1, read narrowly). Neither is in the decision log yet; the entries,
  the DEC id of N11-5 and the CHANGELOG line follow at integration. The exact card text is in the decision inputs.
- Open: DEC-024 (P1), N11-1, N11-3, N11-9 (P0), N11-2, N11-4, N11-6, N11-7, N11-8, N11-10 (P1).
- Capacity, machine downtime, GAP and production were not named on the N11-5 card: buildable, but not releasable to the cloud
  before N11-10. Stock waits for the PHASE_06 Gate.
- N11-9 and N11-10 have no DEC-068 default.
- The contract test passes before and after DEC-023 is recorded. When DEC-024 becomes APPROVED, it fails until the blocked marker is changed. This is the existing
  convention.
- Found in existing code, not changed: `force_kill` writes no audit row and does not name the protected type (P11-C-07);
  migrate / backup / restore do not create job runs (P11-C-06); redaction checks key names only (P11-C-08).
- The mockups of pages 36, 42, 45 and 47 have no sign-off row.

### Rework after the independent review (REV-1101 … REV-1107)
| Id | Fix |
|---|---|
| REV-1101 | question and answer are stored with placeholders; a name is filled in at display time only for a holder of `identity.customer.read` for that record; for a user without it, unrecognised words get one fixed marker, so the filter does not confirm who is a customer |
| REV-1102 | each question is sent alone; placeholders are new for each question |
| REV-1103 | local exact lookup of order number, serial number and material code with the user's permission, before sending; D17a added, D17 and D18 corrected |
| REV-1104 | `getAiBudget`, `setAiBudget` (owner, MFA, audited); use = provider-reported tokens × owner-entered tariff; reservation before sending; stop at the ceiling; no values |
| REV-1105 | exact property sets of `AiToolCall`, `AiAuditRow`, `AiTrace`; outbound and budget rules pinned word for word; the reviewer's three mutations now fail |
| REV-1106 | exact card texts in the decision inputs and contract; log entry, DEC id and CHANGELOG at integration (coordinator) |
| REV-1107 | P11-INV-04 restated: closed list of read functions, `READ ONLY` transaction per call, audit written separately by the gateway |

Limit: these are contract and wording checks. The behaviour tests with a fake provider belong to 11.3 / 11.7.

## 8. Rollback
Revert the commit. Documents, contract and one test only.

## 9. Review request
Advisory review of the preparatory documents. Check first: Discovery §2 (dependencies), §10 (AI threats), the contract test.

## 10. Next step
Proposal only: 11.2 after a formal start by the employer.
