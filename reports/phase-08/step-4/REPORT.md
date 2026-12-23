# PHASE_08 step 08.4 — Backend / API, independent part (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.4, partial scope
COMMIT SHA: fde06c9
BRANCH/PR: claude/project-thread-30sdj2 (base 8c1ff2a)
STATUS: PARTIAL by design - what needs nothing from PHASE_07 / PHASE_09
TIME OF REPORT (UTC): 2026-12-23
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. Purpose and limits
(since REV-1280: 62 operations on 47 paths, four file reads added; step-2 REPORT §15) 58 operations on 43 paths under `/api/v1/quality/`: grade codes, standards, sampling plans, defect codes, defect reports, NCR, CAPA, deviation
permits, with their reads. With it: two decisions of the employer (§3) and the findings of the 08.3 review (§3a).
- **Not usable in the product:** no quality permission is seeded (N8-1), so every operation answers 403. Tests seed their own permissions.
- **Not built:** every operation that needs inspections, submissions, dispositions, release records, product holds or returns; UI; permission seed.

## 2. Actual changes
| File | Content |
|---|---|
| NEW `backend/platform_core/api/phase08/` | `common`, `bodies`, `serializers`, `standard_views`, `case_views`, `urls`; included in `api/urls.py` |
| NEW `backend/platform_core/tests/test_api_phase08_contract.py`, `test_api_phase08_flows.py` | 29 tests |
| `quality/{models,commands,refusals,gates,inputs}.py`, `services/{standards,grades,permits}.py`, `devtools/phase08_factories.py`, `engine/events.py` (two descriptions) and both golden files | §3, §3a |
| `migrations/0057_wa08a_…`, `0057_wa08b_…` | §3, §3a; unmerged migrations, edited in place |
| `quality/services/reads.py` | `visible()`: the record set of a reader, used by the lists of the API and by `list_records` |
| `docs/api/planned/phase-08.yaml` | 43 paths `implemented-work-ahead`; the reason why 4 independent paths stay planned; material rule; §6 |
| `tests/openapi_contract.py`, `tests/test_api_contract.py`, `tests/test_api_contract_planned_phase08.py` | §4 |
| `tests/test_phase08_schema.py`, `test_phase08_engine_services.py` | §3, §3a (also `test_phase08_db_races.py`, `test_phase08_engine_pure.py`, `phase08_world.py`) |
| `docs/discovery/PHASE_08_{DISCOVERY,DECISION_INPUTS,DECISION_PACKET_DRAFT,INTEGRATION_NOTES}.md` | §3, §3a, §3b; INTEGRATION_NOTES §13 – §18 |
| `reports/phase-08/step-2/REPORT.md` §12, `step-3/REPORT.md` §10 | rework notes |

## 3. Decisions of the employer that were built
1. **Materials — DECIDED (employer card, 2026-12-23 04:32 UTC):** one factory standard per material, the same for all customers. Product standard: customer
   compulsory (DEC-019 Q3). Database: `ck_quality_spec_customer_by_subject`, `uq_quality_spec_material_scope`. Engine: a material standard with a customer is
   refused (`SUBJECT_REFERENCE_MISMATCH`). The provisional label and the undo steps are gone.
2. **DEC-019 Q6 — DECIDED (employer card, 2026-12-23 04:34 UTC):** a permit for a lower grade needs the quality manager and the commercial manager, two
   different people, with the customer's written consent. The gate is open for GRADE_DIFFERENCE. Engine and database refuse one person in both capacities
   (`APPROVER_ALREADY_APPROVED`) and an approval without the file (`DEVIATION_CONSENT_MISSING`). Other kinds stay closed (N8-8).
   **Not decided: the longest window of a permit.** No limit is enforced and none was invented.

## 3a. Findings of the 08.3 review
| Finding | Done |
|---|---|
| REV-1240 | a permit fits the product type and the period of its standard; engine and database |
| REV-1241 (P2) | A+, A, B, C and a grade used by an approved standard are not retired; engine, database, race test |
| REV-1242 | broken text and times outside 2000 – 2199 answer 400; tested through the API |
| REV-1243 | the three missing tests |
| REV-1244 | both points named under N8-6 in the decision inputs; no code change |
| REV-1245 | `retireQualitySpecRevision` takes a later `effective_to`, so a customer changes the level of his standards without a gap; steps in DISCOVERY §6.1 |

## 3b. PHASE_09, documents and planned contract only
Booking once per shipment, permits in id order, lock order: recorded as agreed. A wrong dispatch or receipt goes through return, quarantine and QC (employer
card, 2026-12-23 04:33 UTC): two new origins, `receipt_id` or `shipment_line_id` (exactly one), no give-back by `reverseDispatch`, quantity given back when the
return is decided. Compared with the pushed texts of PHASE_09 (eeca1c2) and PHASE_07 (5267ec3); nine findings in DISCOVERY §4.2c. **Two are contradictions between
those texts:** PHASE_07 refuses the new receipt under a release that comes from a return, and refuses rework or scrap after the receipt was taken back.
N8-1 (roles) is recorded as ASKED. (Later, REV-1262: answered on 2026-12-23 06:06 UTC, now DEC-143; built in step 08.2, REPORT section 13.)

## 4. Contract tests and the routes
The route parity test compares all routed urls with `openapi-draft.yaml` only, so the new routes break it. Smallest change: `openapi_contract.py`
reads the planned PHASE_08 file as a second source, only for paths marked `implemented-work-ahead`; one line in the parity test adds these paths.
`openapi-draft.yaml` and `CONTRACT_VERSION` are unchanged. A path that stays `planned` still fails when it is routed.

## 5. Verification (`logs/`, PostgreSQL 16.16, related tests only, DEC-083)
All logs are from after the last change of code and contract; afterwards only documents and reports changed.

| # | Command | Outcome | Log |
|---|---|---|---|
| 1 | `ruff check .`, `ruff format --check .` from the repository root | PASS, 842 files | `01_ruff.log` |
| 2 | `mypy .` | PASS, 534 files | `02_mypy.log` |
| 3 | `makemigrations --check --dry-run`, `check` | PASS, no changes | `03_makemigrations_check.log` |
| 4 | pytest: new API tests | PASS, 29 passed | `04_pytest_api_phase08.log` |
| 5 | pytest: 08.2 schema, race, migration tests, 08.3 engine tests, planned PHASE_08 contract | PASS, 193 passed | `05_pytest_phase08_schema_engine.log` |
| 6 | pytest: contract, planned contract, route authorisation, PHASE_06 API | PASS, 5052 passed | `06_pytest_related_api.log` |
| 7 | migrate head → `0057_phase06` → head, schema compared | PASS, 0 lines of difference both ways | `07_migrate_roundtrip.log` |
| 8 | `ops/db/roles_check.sh` | PASS, 307 checks, 0 failed | `08_roles_check.log` |
| 9 | 9 broken API rules in a copy of the repository | PASS, 9 of 9 detected | `09_mutation.log` |
| 10 | pytest: PHASE_01 – 05 contract tests, BOLA, PHASE_05 privacy (they read the routes too) | PASS, 1091 passed | `10_pytest_other_contracts.log` |
| 11 | `tools/secret_scan.py` | PASS, 0 findings | `11_secret_scan.log` |
| 12 | 31 broken rules of the rework (engine, database, API) in a copy of the repository | PASS, 31 of 31 detected | `12_mutation_rework.log` |
| 13 | pytest: tests of the event catalogue (two descriptions changed) | PASS, 17 passed | `13_pytest_event_catalogue.log` |

What the new tests cover: every operation without a session, without permission, with a role that holds other quality permissions, and without fresh MFA;
every ACTIVE role of the product (all 403); missing and malformed key and `If-Match`, stale version on real records; replay and changed payload; the open gates (five of six) on
records in the right state, nothing written; approval of a lower-grade permit by two people, with the gates as the product ships them; `NO_APPROVED_SPEC`; evidence not CLEAN (409) or not visible (404); foreign and unknown record give the same 404; paging,
filters; error shape; rate limit; request id; no criterion, name or note in a log line or an event. Every answer is checked against the contract.

Not run: full suite, frontend, Playwright, the API as the restricted database role (`roles_check.sh` runs the tables, not the API).

## 6. Deviations and choices to review
1. `approveSamplePlanRevision` takes only a note. The contract had `effective_from`, but a sampling plan revision has no such column and the engine no such
   argument. The planned contract was changed (`QualityNoteRequest`).
2. Four independent operations are not routed, because they have no service: `getEffectiveQualitySpec` (DEC-019 Q5), `listDeviationUses`,
   `getQualitySummary`, `listQualityActivity`.
3. `work_batch_id`, `qc_submission_id`, `inspection_id`, `product_hold_id` are refused with 409 `UPSTREAM_PHASE_NOT_AVAILABLE` while they carry a value.
4. `reserved_quantity` and `dispatched_quantity` of a permit are 0, because no release record exists.
5. For the N8 gates `decision_id` stays empty and the proposal is named in `detail` (as in 08.3).
6. A closed gate answers before the record is looked up (409 also for an unknown id), except for `approveQualityGrade` and `approveDeviationPermit`, which must read the record
   first.
7. The migrations `0057_wa08a` / `b` were edited in place, because they are not merged. A database that applied the earlier version must go back first.
8. New request body `QualitySpecRetireRequest` (`reason`, optional `effective_to`) for REV-1245.
9. A permit without overlap with its standard answers 409 `NO_APPROVED_SPEC`, not 400.
10. "In use" (REV-1241) also covers an approved standard that starts later. Retiring such a grade needs the standard to end first.
11. An empty consent is refused at the first approval, not at submission, so such a permit can still be rejected.

## 7. Known gaps
- **No material standard can be approved yet:** it needs criteria on approved material grades, and their list is open (DEC-019 Q2).
- No read of the approved standard of a material exists; the incoming inspection will need one.
- Quality records name no unit, so a role limited to a unit reaches none of them (fail closed).
- `content_editors` is not shown: it is not in the contract.
- No role `quality_manager` exists (N8-1), so in the product nobody can approve a permit yet.
- A planned end of a standard (REV-1245) leaves the customer without one when the new standard is not approved by then; grading then refuses.
- Outside this step: the shared idempotency hash of other phases still answers 500 for a lone surrogate. Proposal in INTEGRATION_NOTES §18.

## 8. Open questions
- Employer: longest window of a permit; N8-1 (answered 06:06 UTC, now DEC-143); DEC-019 Q4, Q5, Q7 and the material grade list; N8-2 … N8-9, N8-6 with the two points of REV-1244.
- PHASE_09 and PHASE_07: DISCOVERY §4.2c nos. 1, 3, 4, 5, 7, 9.

## 9. Rollback
Revert the commit. No data: no permission is seeded, so no row can be written over the API. A database that applied the changed `0057_wa08a` goes back to
`0057_phase06_count_entry_mark` first (row 7).
