# PHASE_09 Trace Map (step 09.8) — DRAFT

**This is a draft.** PHASE_09 is built ahead of its formal start (`control/PROJECT_STATUS.json`: `NOT_STARTED`). Every place that has to be written
again carries the word PENDING. Outstanding at the time of writing (2027-01-02, state `f0f48e49`): PENDING formal start, PENDING merges of newer PHASE_07
and PHASE_08 (PHASE_08 at 56c992fe is merged since, 53943732), PENDING step 09.7d (cancel of a count), PENDING full CI on one commit, PENDING permission matrix with DEC-019.

**Scope sources**
- `handoff/03_PHASE_PLAN/PHASE_09.md`: data, backend / API / UI, engine rules, steps 09.1–09.8, cross-cutting requirements, Gate, forbidden area, mandatory outputs.
- Acceptance cases with `minimum_phase` 9 in `handoff/06_TEST_AND_ACCEPTANCE/GLOBAL_ACCEPTANCE_CASES.csv`: FG-01 and FG-02 (both P0). No other row has 9 or names
  PHASE_09. QC-01 and QC-02 (phase 8) are traced as consumers in §3.
- UI pages with PHASE_09 in `handoff/08_UI_AND_UX/UI_PAGE_PHASE_MAP.csv`: 26 and 27, both `DRAFT`, `approved=False`.
- Contract `docs/api/planned/phase-09.yaml`: 51 operations, 44 paths, 72 schemas; 7 operations ask for a fresh second factor; 2 are blocked by DEC-019.
- Invariants INV-09-01 … 14: `docs/discovery/PHASE_09_DISCOVERY.md` §6.1. Decisions: §8. Findings: §9.

Each row runs: requirement → implementing files → tests → evidence → review → status.

**Status values**
- **DONE:** built, with a log in git and an advisory review PASS. Never a Gate PASS.
- **DONE (not re-reviewed):** as DONE, but the last fix was checked by the orchestrator only.
- **PARTIAL:** part done; the rest is named with an owner.
- **GAP:** no proof exists.
- **GATED:** cannot be proven before DEC-019 and the matrix.
- **EMPLOYER:** needs the employer's act, answer or signature.
- **CARRIED:** unchanged from an earlier phase or left to the staging server.

Short code paths are relative to `backend/platform_core/`, test files are under `backend/platform_core/tests/`, `step-…` paths under `reports/phase-09/`; all other paths are from
the repo root. `::name` after a test file belongs to the same file. E2E tests are cited by title in `frontend/e2e/phase09.spec.ts`, vitest by title in
`frontend/src/phase09.test.tsx`. A script outside the repo checked names, paths and counts against `f0f48e49` (§10).

## Evidence sets
No single run covers PHASE_09 on one commit yet (PENDING full CI). The newest run of each group:

| Set | What | Result | Log | State it ran on |
|---|---|---|---|---|
| GS | the Gate sentence, four tests (five cases) | 5 passed | `step-8/logs/gate_sentence.log` | `f0f48e49`, clean export |
| S1 | engines, status, delivery planning, rules | 388 passed | `step-7-merge2/logs/01-p09-engine.log` | merge of PHASE_08 `beea2c7c` |
| S2 | migrations of PHASE_09 and PHASE_08 | 17 passed | `step-7-merge2/logs/02-p09-migrations.log` | the same, without 0910 |
| S2b | migrations of PHASE_09 with 0910 | 13 passed | `step-6d/logs/02_phase09_migrations.log` | tree of `0f9ed872` |
| S3 | races | 169 passed | `step-7-merge2/logs/03-p09-races.log` | as S1 |
| S4 | schema | 155 passed | `step-7-merge2/logs/04-p09-schema.log` | as S1; part A again with 0910: 38 passed, `step-6d/logs/10_phase09_schema_rerun.log` |
| S5 | API, privacy, shared and planned contracts | 191 passed | `step-7-merge2/logs/05-p09-api.log` | as S1 |
| S6 | blind count, privacy, contract, delivery flows | 72 passed | `step-7c/logs/30-orch-blind-privacy-contract.log` | tree of `a60e8af9` |
| S7 | planning with PHASE_09 | 106 passed | `step-7c/logs/31-orch-planning.log` | tree of `a60e8af9` |
| S7b | pure planning engine and machines after REV-1966 | 57 passed | `step-7c/logs/36-orch-rev1966.log` | tree of `f0f48e49` |
| S8 | E2E of PHASE_09, real backend | 23 passed; backend down: 1 passed | `step-7c/logs/40-orch-e2e-phase09.log` | tree of `a60e8af9` |
| S9 | vitest, whole frontend | 409 passed | `step-7c/logs/34-orch-vitest.log` | tree of `a60e8af9` |
| S10 | perf of phases 05 and 09 | 4 passed | `step-7c/logs/35-orch-perf.log` | tree of `a60e8af9` |
| S11 | database roles | passed=487 failed=0 | `step-7/logs/03_roles_check.log` | before `350c4b9b`, **without 0910** |
| S12 | backup and restore drill | PASS | `step-7-merge2/logs/12-drill.log` | with 0910 |
| S13 | rollback rehearsal A–N | PASS (failures: 0) | `step-7-merge2/logs/13-rehearsal.log` | with 0910 |
| S14 | secrets with history, licences, pip-audit, npm audit | PASS | `step-7/logs/06_security_scan.log` | before `350c4b9b`; tree only again: `step-7b/logs/42-orch-secret_scan.log` |
| S15 | static checks | exit 0 | `step-7c/logs/09_ruff_mypy.log`, `step-7c/logs/10_makemigrations_check.log` | tree of `a60e8af9` |
| S16 | fidelity 26 and 27, enforced at 95 % | 2 passed | `step-7c/logs/41-orch-fidelity.log` | tree of `a60e8af9`; the log holds **no percentages** |

## 1. Phase sections (PHASE_09.md)

### 1.1 Data («مرز فاز، دامنه DB و داده»)
| # | Requirement | Implementing files | Tests | Evidence | Review | Status |
|---|---|---|---|---|---|---|
| D1 | FGReceipt (with discrepancy) | `dispatch/stock_models.py`, `migrations/0903_phase09_fg_stock.py`, `migrations/0904_phase09_fg_stock_guards.py`, `dispatch/services/receipts.py` | `test_phase09_stock_schema.py::test_a_receipt_is_in_production_in_the_ledger_and_in_the_balance`; `test_phase09_stock_engine.py::test_a_receipt_is_booked_in_production_and_in_the_store`, `::test_a_final_count_that_is_short_opens_one_discrepancy` | S1, S4 | `step-2b/REVIEW.md`, `step-3b/REVIEW.md` | DONE |
| D2 | FGStockLedger (append-only, exact balance) | as D1; `dispatch/services/stock.py` | `test_phase09_stock_schema.py::test_nothing_is_deleted_and_the_ledger_never_changes`, `::test_nobody_writes_a_balance_directly`; `test_phase09_stock_engine.py::test_golden_sums_of_a_whole_path` | S1, S4, S11 | as D1 | DONE |
| D3 | DispatchOrder (shipment and Rahkaran sales document) | `dispatch/models.py`, `migrations/0900_phase09_dispatch_core.py`, `migrations/0901_phase09_dispatch_core_guards.py`, `dispatch/services/documents.py`, `dispatch/services/shipments.py` | `test_phase09_schema.py::test_shipment_edges_are_exactly_the_state_machine`, `::test_document_key_is_unique_and_stored_normalised`; `test_phase09_engine_services.py::test_gate_three_and_seven_of_ten_with_one_document` | S1, S4 | `step-2/REVIEW.md`, `step-3/REVIEW.md` | DONE |
| D4 | ShipmentLine and pick | `dispatch/models.py`, `dispatch/delivery_models.py`, `migrations/0906_phase09_delivery.py`, `migrations/0907_phase09_delivery_guards.py`, `dispatch/services/deliveries.py` | `test_phase09_schema.py::test_live_lines_of_a_serial_stay_within_the_ordered_quantity`; `test_phase09_delivery_schema.py::test_the_picks_of_a_line_are_its_quantity` | S4 | `step-2b/REVIEW.md` | DONE |
| D5 | DeliveryProof | `dispatch/delivery_models.py`, `dispatch/services/deliveries.py` | `test_phase09_delivery_schema.py::test_what_the_customer_said_has_a_proof`; `test_phase09_delivery_engine.py::test_the_receiver_is_stored_masked_and_named_nowhere_else`, `::test_the_file_is_clean_and_ones_own` | S1, S4, S6 | `step-3b/REVIEW.md`, `step-7/REVIEW.md` | DONE; how long proofs are kept: EMPLOYER (F-8) |
| D6 | Return (five origins) | `dispatch/services/returns.py`, `dispatch/partners.py` | `test_api_phase09_delivery_flows.py::test_every_origin_goes_through_quarantine_and_quality`; `test_phase09_delivery_schema.py::test_the_limit_of_every_origin`; `test_phase09_delivery_engine.py::test_a_wrong_receipt_goes_through_quarantine_and_comes_in_again` | S1, S4, S6 | `step-3b/REVIEW.md`, `step-4b/REVIEW.md` | PARTIAL: pieces reported lost and found later have no way back (REV-1902); the same for a piece found after a short wrong-grade count (REV-0978) |
| D7 | SerialCloseout | `dispatch/services/closeout.py`, `commercial/fulfilment.py`, `migrations/0909_phase09_delivery_status.py` | `test_phase09_delivery_schema.py::test_the_closeout_repeats_the_facts`; `test_phase09_delivery_status.py::test_an_order_is_fulfilled_when_every_living_line_is_closed` | S1, S4 | `step-6/REVIEW.md`, `step-6b/REVIEW.md` | DONE for the serial; who closes an **order** is open and stays refused |
| D8 | New data with source provenance | `dispatch/models.py` (`source`, raw number beside the normalised one), `dispatch/services/documents.py` | `test_phase09_engine_services.py::test_fg02_the_same_document_twice_is_one_record` (source `MANUAL`, raw text kept) | S1 | `step-3/REVIEW.md` | DONE for typed documents; no Rahkaran export is read, so nothing proves `RAHKARAN_IMPORT` (PHASE_12) |
| D9 | New data with commit, migration, backward compatibility | `migrations/0900_phase09_dispatch_core.py` … `migrations/0910_phase09_frozen_allocations.py`; older departures are brought along by 0909 | `test_phase09_migrations.py::test_departures_older_than_the_states_are_brought_along`, `::test_a_departure_in_an_unexpected_state_stops_the_migration` | S2b | `step-6b/REVIEW.md` | DONE; numbers are temporary, PENDING renumbering |

### 1.2 Backend, API and UI («Backend، API، موتور و UI اختصاصی»)
| # | Requirement | Implementing files | Tests | Evidence | Review | Status |
|---|---|---|---|---|---|---|
| B1 | Receipt count | `dispatch/services/receipts.py`, `api/phase09/stock_views.py`, `frontend/src/pages/FinishedGoodsPage.tsx`, `frontend/src/pages/fgDialogs.tsx` | `test_api_phase09_store_flows.py::test_a_short_receipt_and_its_discrepancy`, `::test_a_receipt_is_posted_once_for_its_key`; E2E «store: more than QC released is refused; 10 pieces are received and the Rahkaran number follows» | S5, S8 | `step-4b/REVIEW.md`, `step-5b/REVIEW.md` | DONE |
| B2 | Periodic blind count (DEC-131) | `dispatch/services/counts.py`, `api/phase09/blind.py` | `test_phase09_stock_engine.py::test_a_count_is_blind_and_posts_its_difference_with_a_reason`; `test_phase09_step7b_blind.py::test_every_read_hides_the_place_from_its_counters_and_from_nobody_else`; E2E «blind count: no book quantity for the counters, not even after the submit; another person approves the difference» | S1, S6, S8 | `step-7b/REVIEW.md`, `step-7c/REVIEW.md` | PARTIAL: PENDING 09.7d (cancel of a count); rest in the production answers, REV-1961 |
| B3 | Pick and ship workflow | `dispatch/services/shipments.py`, `dispatch/services/deliveries.py`, `dispatch/rules.py`, `api/phase09/delivery_views.py` | `test_phase09_rules_pure.py::test_shipment_machine`; `test_phase09_delivery_engine.py::test_a_pick_takes_goods_from_several_places`, `::test_a_departure_takes_the_goods_out_and_says_so_once`; E2E «3 of 10: plan, document, match, pick from the store, departure now» | S1, S8 | `step-3b/REVIEW.md`, `step-5b/REVIEW.md` | DONE in tests; GATED in the product (DEC-019) |
| B4 | Partial dispatch | as B3; `dispatch/services/goods.py` | `test_api_phase09_delivery_flows.py::test_gate_three_then_seven_of_ten`; `test_phase09_rules_pure.py::test_property_any_sequence_keeps_the_balance` | GS, S1, S6 | as B3 | DONE |
| B5 | Matching of customer documents | `dispatch/services/documents.py`, `dispatch/services/shipments.py` | `test_phase09_engine_services.py::test_the_matcher_did_not_enter_the_document`, `::test_other_content_under_the_same_number_stops_the_first_document`; E2E «one sales issue of 10 by one person, matched to both shipments by another» | S1, S8 | `step-3/REVIEW.md`, `step-5/REVIEW.md` | DONE; numbers are typed and not compared with Rahkaran (DEC-107) |
| B6 | Closeout API and UI | `dispatch/services/closeout.py`, `dispatch/services/delivery_reads.py`, `frontend/src/pages/DispatchPage.tsx` | `test_api_phase09_delivery_flows.py::test_the_closeout_shows_the_stored_status_and_has_no_etag`; vitest «the history of a serial: why it closed and opened, and no manual command» | S6, S9 | `step-4b/REVIEW.md`, `step-5b/REVIEW.md` | DONE |
| B7 | Delivery results, correction, reconcile | `dispatch/services/deliveries.py`, `frontend/src/pages/deliveryDialogs.tsx` | `test_phase09_delivery_engine.py::test_the_manager_corrects_a_result_and_the_old_numbers_stay`, `::test_a_shipment_is_reconciled_when_every_piece_is_known`; E2E «a correction needs a reason and MFA; goods sent back after acceptance; reconcile; the serial is open again» | S1, S8 | `step-3b/REVIEW.md` | DONE; correcting one's own entry: EMPLOYER (REV-1904) |

### 1.3 Engine rules («موتور کسب‌وکار/پردازش و قوانین»)
| # | Requirement | Implementing files | Tests | Evidence | Review | Status |
|---|---|---|---|---|---|---|
| E1 | No dispatch without a grade that QC accepted | `dispatch/rules.py`, `migrations/0907_phase09_delivery_guards.py` | `test_phase09_delivery_engine.py::test_a_lower_grade_leaves_only_under_its_permit`, `::test_an_ended_permit_stops_pick_and_departure`, `::test_pick_and_departure_ask_the_same_facts` | S1 | `step-3b/REVIEW.md` | DONE as far as DEC-019 is answered; an unknown required grade is refused; **DEC-019 is OPEN** |
| E2 | No dispatch without ERP documentation | as E1; `dispatch/services/documents.py` | `test_phase09_rules_pure.py::test_each_block_is_reported`; `test_phase09_schema.py::test_an_unusable_document_is_not_matched`; `test_phase09_delivery_races.py::test_a_departure_waits_for_a_conflict_of_its_document` | S1, S3, S4 | `step-3b/REVIEW.md` | DONE for the sales issue; a missing product receipt is a warning (DEC-107) |
| E3 | Quantity invariants | `dispatch/rules.py`, `migrations/0904_phase09_fg_stock_guards.py`, `migrations/0907_phase09_delivery_guards.py` | `test_phase09_engine_services.py::test_any_sequence_of_steps_keeps_the_sums`; `test_phase09_delivery_races.py::test_two_returns_of_one_line_never_exceed_it`; §5 below | S1, S3, S4 | `step-2b/REVIEW.md`, `step-3b/REVIEW.md` | DONE |
| E4 | Partial shipment idempotent | `dispatch/commands.py` | `test_phase09_delivery_engine_races.py::test_one_departure_message_sent_twice_posts_once`, `::test_a_shipment_leaves_once`; `test_api_phase09_flows.py::test_the_same_key_gives_the_same_answer_once` | GS, S3, S5 | `step-3b/REVIEW.md`, `step-4b/REVIEW.md` | DONE |
| E5 | Every documented rule has a golden test | — | `test_phase09_delivery_engine.py::test_golden_the_gate_story`; `test_phase09_stock_engine.py::test_golden_sums_of_a_whole_path`; `test_phase09_rules_pure.py::test_gate_three_then_seven_of_ten` | S1 | `step-3b/REVIEW.md` | **PARTIAL:** the Gate story and the stock sums have golden tests with the expected numbers in the code; the other rules have unit, schema and race tests; PHASE_09 has no golden fixture file that the business side approved |
| E6 | Every documented rule has a decision owner | `docs/discovery/PHASE_09_DECISION_INPUTS.md` | — (document) | §8 | `step-1/REVIEW.md` | DONE for the decided rules; seven questions open (§8) |
| E7 | Unknown → Block | `dispatch/rules.py`, `dispatch/refusals.py` | `test_phase09_rules_pure.py::test_only_listed_serial_statuses_ship`, `::test_impossible_quantities_are_refused`; `test_phase09_delivery_engine.py::test_the_departure_is_given_to_nobody_while_dec019_is_open` | S1 | `step-1/REVIEW.md`, `step-3b/REVIEW.md` | DONE |

## 2. Steps 09.1–09.8
| Step | Demand of PHASE_09.md | Commit | Report / review | Verdict (advisory) | Rework |
|---|---|---|---|---|---|
| 09.1 | conflicts C9-1 … C9-16, data table, states, OpenAPI draft, UI binding, risks, P0 decisions | `eeca1c2` | `step-1/REPORT.md`, `step-1/REVIEW.md` | PASS (round 4) | 1 (round 1 REWORK) |
| 09.2 part A | 0900–0902 | `3147ab4`, `528aef7` | `step-2/REPORT.md`, `step-2/REVIEW.md` | PASS (round 2) | 0 (PASS in both rounds) |
| 09.2 part B | 0903–0908 | `becc236` | `step-2b/REPORT.md`, `step-2b/REVIEW.md` | PASS (round 2) | 1 |
| 09.3 part A | locations, documents, plans | `f1c1a4c` | `step-3/REPORT.md`, `step-3/REVIEW.md` | PASS | 0 |
| 09.3 part B | stock, dispatch, returns | `dc310d4e` | `step-3b/REPORT.md`, `step-3b/REVIEW.md` | PASS | 0 |
| 09.4 part A | 16 operations | `b705da7` | `step-4/REPORT.md`, `step-4/REVIEW.md` | PASS | 0 |
| 09.4 part B | all 50 operations of that time | `a8bbd92a` | `step-4b/REPORT.md`, `step-4b/REVIEW.md` | PASS | 0 |
| 09.5 part A | page 27 up to the match | `e50c8bc` | `step-5/REPORT.md`, `step-5/REVIEW.md` | PASS | 0 |
| 09.5 part B | page 26, rest of page 27 | `043be848` | `step-5b/REPORT.md`, `step-5b/REVIEW.md` | PASS | 0 |
| 09.6 | states of the serial and its order, 0909 | `4973ebb9` | `step-6/REPORT.md`, `step-6/REVIEW.md` | PASS | 0 |
| 09.6b | REV-1941 … 1946, goods list of a count | `76a7b43c` | `step-6b/REPORT.md`, `step-6b/REVIEW.md` | PASS | 0 |
| 09.6c | REV-1947 … 1949 | `aebcb80e` | `step-6c/REPORT.md`, `step-6c/REVIEW.md` | PASS | 0 |
| 09.6d | REV-1951, 1952, 0910 | `0f9ed872` | `step-6d/REPORT.md`, `step-6d/REVIEW.md` | PASS | 0 |
| 09.6e | REV-1956, 1957 | `4eaac57c` | `step-6e/REPORT.md`, `step-6e/REVIEW.md` | PASS | 0 |
| 09.7 | security and operations | `350c4b9b` | `step-7/REPORT.md`, `step-7/REVIEW.md` | PASS; not the security acceptance of the phase | 0 |
| 09.7b | DEC-188, book stock hidden | `cef90330` | `step-7b/REPORT.md`, `step-7b/REVIEW.md` | PASS | 0 |
| 09.7c | REV-1959, 1960, 1962 … 1964 | `a60e8af9` (follow-up `f0f48e49`) | `step-7c/REPORT.md`, `step-7c/REVIEW.md` | PASS; the follow-up for REV-1965 / 1966 came after it | 0 |
| 09.7d | cancel of a count | PENDING | PENDING | PENDING | PENDING |
| 09.8 | report, trace map, STOP | PENDING | this draft | PENDING | PENDING |

What each step demands and where it is not met in full:
| Demand | State |
|---|---|
| 09.1 "no real data is mutated" | DONE: documents and pure rules only (`step-1/REVIEW.md` R01) |
| 09.2 "audit, outbox" | The tables came first; audit and events are written by the engine since 09.3: `test_phase09_delivery_engine.py::test_events_and_audit_name_ids_and_states_only` |
| 09.2 "migrate up / down and schema diff" | DONE: `test_phase09_migrations.py::test_reverse_to_the_phase08_head_and_forward_restore_the_same_schema`; S2b, S13 |
| 09.2 "non-sensitive seed" | DONE as test builders only (`devtools/phase09_factories.py`, synthetic); no migration seeds a row: `test_phase09_schema.py::test_nothing_is_seeded_and_no_dispatch_permission_exists` |
| 09.3 "tests before the UI" | DONE: 09.3 was reviewed before 09.5 in both parts |
| 09.4 "permission, rate limit, ETag / version, pagination, request id, OpenAPI, real tests" | DONE: `test_api_phase09_contract.py::test_every_operation_is_rate_limited`, `::test_key_and_version_are_asked_before_the_body`, `::test_the_request_id_is_echoed_and_named_in_a_problem`, `::test_every_operation_is_routed_or_named_with_a_reason`; `test_api_phase09_store_flows.py::test_lists_page_by_cursor_in_the_order_of_the_engine`. Merge into the shared contract: PENDING |
| 09.5 "loading / error / empty / stale, keyboard, four sizes, E2E" | DONE: E2E «[simulated failure] loading, error with retry, old data after a failed refresh, offline», «plan 3 of 10 with the keyboard; 8 more is refused and corrected to 7 with a new key»; screenshots in §6 |
| 09.6 "only the relevant sources and events" | DONE: `test_phase09_stock_engine_pure.py::test_no_partner_table_is_written_here`; the store changes serial and order only through `commercial/fulfilment.py` |
| 09.6 "staging, retries, backoff, freshness" | **Not applicable as built:** PHASE_09 has no import, job or consumer (`docs/ops/JOB_MONITORING.md`, 09.7 additions). To be confirmed at the Gate; no document of the phase claims it as tested |
| 09.6 "compensation" | DONE: a wrong departure or receipt is a mirrored return, never a reversal: `test_api_contract_planned_phase09.py::test_a_wrong_entry_is_never_reversed_in_place`; `test_phase09_delivery_engine.py::test_a_wrong_departure_and_the_same_document_again` |
| 09.6 "conflict queue" | PARTIAL: a document in CONFLICT is shown on page 27 and can be listed; nobody is notified (F-9), and it does not enter the conflict queue of the platform |
| 09.6 "no direct change of another module" | PARTIAL: at run time the store writes only through the functions of the owner; but this phase also changed code and database guards of PHASE_02, 05, 06 and 07 (0909, 0910, `planning/`, `commercial/`; notes §35, §37, §38, §41). The owners have to confirm it at the merge |
| 09.7 "security checklist signed" | **EMPLOYER / auditor / IT:** unsigned |

## 3. Acceptance cases
| Case | Expected | Tests | Evidence | Review | Status |
|---|---|---|---|---|---|
| FG-01 (P0) partial 3 of 10 then 7 of 10 | serial closed only after the full delivery | `test_phase09_delivery_status.py::test_three_of_ten_then_seven_of_ten`; `test_api_phase09_delivery_flows.py::test_gate_three_then_seven_of_ten`; `test_phase09_schema.py::test_fg01_one_document_of_ten_for_shipments_of_three_and_seven`; E2E «7 of 10: another day needs a reason; [simulated failure] the lost answer of the departure is repeated with the same key» | GS, S1, S4, S8 | `step-3b/REVIEW.md`, `step-6/REVIEW.md` | DONE. "Delivered" means "has left the factory" (DEC-020 (b)) |
| FG-02 (P0) repeated ERP dispatch message | no duplicate stock reduction | `test_phase09_delivery_engine_races.py::test_one_departure_message_sent_twice_posts_once`; `test_phase09_engine_services.py::test_fg02_the_same_document_twice_is_one_record`; `test_api_phase09_delivery_flows.py::test_gate_three_then_seven_of_ten` (document and departure sent again after the goods left: stock stays 3 / 7) | GS, S1, S3, S6 | `step-3b/REVIEW.md`, `step-4b/REVIEW.md` | DONE. No message comes from Rahkaran; the document is typed |
| QC-02 (phase 8, consumer) QC hold | shipping blocked | `test_phase09_delivery_schema.py::test_a_fact_that_is_gone_stops_the_pick_and_the_departure` (case "release held"); `test_phase09_delivery_engine_races.py::test_a_hold_of_quality_stops_the_departure_that_waits`, `::test_a_hold_of_quality_stops_the_pick_that_waits` | GS, S3 | `step-2b/REVIEW.md`, `step-3b/REVIEW.md` | DONE (our side) |
| QC-01 (phase 8, consumer) required against actual grade | rule of the customer enforced | `test_phase09_delivery_engine.py::test_a_lower_grade_leaves_only_under_its_permit`; `test_phase09_delivery_schema.py::test_the_same_or_a_higher_grade_leaves` | S1, S4 | `step-3b/REVIEW.md` | PARTIAL: DEC-019 OPEN |

## 4. Gate (PHASE_09.md «Gate پذیرش»)
One test per clause, all in `step-8/logs/gate_sentence.log` (GS: 5 passed).

| Gate item | Precise test | What it shows | Status |
|---|---|---|---|
| G-a «ارسال ۳/۱۰ و ۷/۱۰ درست» | `test_api_phase09_delivery_flows.py::test_gate_three_then_seven_of_ten` | over HTTP: 3 leave, 7 stay and are owed; 7 leave, 0 stay; one more is `SHIP_EXCEEDS_ORDER` | DONE, PENDING repeat in the full CI |
| G-b «دوباره‌کاری حواله دوبارکسر نکند» | `test_phase09_delivery_engine_races.py::test_one_departure_message_sent_twice_posts_once` (two cases: with and without the chain lock) | the same departure message twice at once: 4 pieces leave, not 8. The re-entered **document** is a step inside G-a; no test of its own asserts the stock for it | DONE, PENDING repeat |
| G-c «سریال تا تحویل کامل باز» | `test_phase09_delivery_status.py::test_three_of_ten_then_seven_of_ten` | after 3: PARTIALLY_DELIVERED and PARTIAL_FULFILLED, 7 owed; CLOSED and FULFILLED only after 7 | DONE, PENDING repeat |
| G-d «QA hold قابل ارسال نیست» | `test_phase09_delivery_schema.py::test_a_fact_that_is_gone_stops_the_pick_and_the_departure` (case "release held") | the database refuses pick and departure under a hold; without it the goods leave | DONE, PENDING repeat |
| General: no known Critical / P0 open | no P0 / P1 finding is open (§9) | **DEC-019 (P0) is OPEN** in `control/PROJECT_STATUS.json` | **NOT MET** |
| General: no mandatory test failed or skipped without reason | **not true for `f0f48e49`**: three tests of view shapes were red from `cef90330` on (`test_phase09_stock_engine.py`, `test_phase09_delivery_engine.py`, `test_phase09_engine_services.py`); S1 is older than that. Green since `afc5c925`: `step-7d/logs/30-orch-all-a.log` to `33-orch-rerun.log` (366 passed and 1 failed, 317, 172, and the failed one alone: 1 passed) | PENDING full CI on one commit | PENDING |
| General: migrations reversible or with an approved plan | S2b, S13; refusals by design `PHASE09_ROLLBACK_REFUSED` | DONE, PENDING repeat after renumbering and merges | DONE |
| General: permission matrix approved | the matrix has no PHASE_09 section; `test_api_phase09_contract.py::test_in_the_product_every_operation_is_403` | nobody can use the phase | **NOT MET** (EMPLOYER) |
| General: CI report linked to a commit | none for PHASE_09 | PENDING | **NOT MET** |
| General: real UI, no demo | S8 on the real backend; the permissions in E2E come from the test seed `frontend/e2e/phase09-seed.ts` | DONE in tests; the product shows the no-access state | PARTIAL |
| General: whole scope traceable | this file | draft | PENDING |
| General: employer and auditor acceptance | — | never defaulted (DEC-068) | **EMPLOYER** |
| Dependencies: PHASE_07 and PHASE_08 accepted | `control/PROJECT_STATUS.json`: both `NOT_STARTED` | the phase file forbids a dependent phase before their Gate | **EMPLOYER** |

## 5. Invariants INV-09-01 … 14
| Invariant | Test | Evidence | Status |
|---|---|---|---|
| 01 ledger append-only, exact balance | `test_phase09_delivery_schema.py::test_rows_are_never_deleted_and_history_never_changes`; `test_phase09_stock_engine.py::test_every_update_of_the_ledger_is_refused` | S1, S4 | DONE |
| 02 never more in stock than QC released | `test_phase09_stock_schema.py::test_the_ledger_never_takes_in_more_than_qc_released`; `test_phase09_stock_races.py::test_two_receipts_never_exceed_the_release` | S3, S4 | DONE |
| 03 no stock without a receipt, no dispatch but from stock | `test_phase09_stock_schema.py::test_a_receipt_and_its_ledger_entry_belong_together`; `test_phase09_delivery_engine.py::test_only_goods_that_are_here_and_free_are_picked` | S1, S4 | DONE |
| 04 all facts under lock at pick and departure | `test_phase09_delivery_schema.py::test_a_fact_that_is_gone_stops_the_pick_and_the_departure` | GS (hold), S4 (all facts) | DONE |
| 05 net shipped ≤ ordered | `test_phase09_engine_races.py::test_two_plans_never_exceed_the_order`; `test_phase09_delivery_status.py::test_the_database_keeps_what_has_left` | S1, S3 | DONE |
| 06 one document line, drawn ≤ its quantity | `test_phase09_db_races.py::test_two_matches_never_overdraw_one_document_line`; `test_phase09_rules_pure.py::test_repeated_document_changes_nothing` | S1, S3 | DONE |
| 07 CLOSED exactly when nothing is owed | `test_phase09_delivery_status.py::test_goods_that_come_back_open_the_serial_and_their_replacement_leaves`, `::test_no_statement_writes_another_state` | S1 | DONE |
| 08 one transaction with key, audit and event | `test_phase09_engine_services.py::test_a_command_inside_an_outer_transaction_rolls_back_with_it` | S1 | DONE |
| 09 no price, contact or receiver in events and logs | `test_phase09_step7_privacy.py::test_the_receiver_is_nowhere_but_masked_in_his_proof`; `test_api_phase09_flows.py::test_the_log_has_no_content` | S5, S6 | DONE |
| 10 returned goods leave quarantine only by the close | `test_phase09_delivery_schema.py::test_goods_of_a_return_are_outside_counts_and_moves`; `test_phase09_stock_engine.py::test_goods_of_a_return_are_not_received` | S1, S4 | DONE |
| 11 permit booked with the departure | `test_phase09_delivery_schema.py::test_the_permit_is_booked_with_the_departure` | S4 | DONE |
| 12 blocked goods leave only on a decision of QC | `test_phase09_stock_engine.py::test_blocked_goods_leave_in_parts_and_production_gets_exactly_them` | S1 | DONE in tests since 09.7e: Quality asks the store before a decision and before its end, `test_phase09_store_port.py`, `test_phase09_store_port_races.py` (notes §44) |
| 13 a wrong receipt goes back whole and is booked again | `test_phase09_delivery_engine.py::test_a_wrong_receipt_goes_through_quarantine_and_comes_in_again` (6 good, 1 rework, 1 scrap) | S1 | DONE; the text in `docs/discovery/PHASE_09_DISCOVERY.md` still says "not built yet" |
| 14 wrongly graded stock | `test_phase09_delivery_engine.py::test_wrongly_graded_goods_are_graded_again`; `test_phase09_delivery_schema.py::test_a_wrong_grade_takes_all_goods_of_the_held_release` | S1, S4 | PARTIAL: REV-0978 (b) |

## 6. UI pages
Fidelity (DEC-061, ≥ 95 % at every width): the newest run passed (S16) but its log has no percentages. The newest figures in git are older, from a modified tree on
`8a68ba5f`, before 09.6 and 09.7b / c changed these pages: `step-5b/fidelity/BASELINE.md`. PENDING: a run on a clean commit with the figures kept.

| Page | Route / file | Tests | Screenshots | Fidelity 1440 / 1180 / 768 / 390 | Review | Status |
|---|---|---|---|---|---|---|
| 26 انبار محصول | `/fg/store`, `frontend/src/pages/FinishedGoodsPage.tsx` | E2E «a short final count opens a discrepancy; the manager closes it; a move between two places», «09.7b: who opened a count reads «پنهان» on both pages until the submit; somebody else reads the numbers»; vitest «REV-1921 page 26: a figure whose re-read failed is «—» in the cards, the ring and the flow» | `step-5b/screenshots/`, `step-6b/screenshots/`, `step-7c/screenshots/` | 97.1 / 96.4 / 96.7 / 95.6 | `step-5b/REVIEW.md`, `step-7c/REVIEW.md` | DONE in tests; mockup DRAFT, sign-off EMPLOYER; «افزودن نمونه» not built |
| 27 ارسال | `/dispatch/shipments`, `frontend/src/pages/DispatchPage.tsx` | E2E «3 of 10: plan, document, match, pick from the store, departure now», «the refused goods: counted into quarantine, not reconciled before the close, closed with what QC decided» | as above and `step-5/screenshots/` | 96.3 / 95.6 / 96.0 / 95.4 | `step-5/REVIEW.md`, `step-5b/REVIEW.md`, `step-7c/REVIEW.md` | DONE in tests; mockup DRAFT, sign-off EMPLOYER; «فاکتور» and «صدور فاکتور» not built |
| 29, 33 (PHASE_02, touched by 09.6) | `frontend/src/pages/OrdersPage.tsx`, `frontend/src/pages/ChangesPage.tsx` | E2E «09.6: the order shows that a part has left, and its quantity cannot go below that» | `step-6/screenshots/`, `step-6b/screenshots/` | passed in `step-6b/logs/42-orch-fidelity.log` (2 passed), figures not kept | `step-6b/REVIEW.md` | DONE |

Only 1440 has a mockup; the other widths are measured against assumed boxes. No real phone and no Edge was used.

## 7. Cross-cutting requirements and mandatory outputs
| Area | Evidence | Status |
|---|---|---|
| DB: migration, FK / check / index, audit / outbox, rollback | 0900–0910, 16 tables; `test_phase09_schema.py::test_every_fk_is_indexed_and_protect_quantities_are_integers_and_stamps_are_utc`; `test_phase09_delivery_schema.py::test_names_follow_the_convention_and_every_fk_is_indexed`; S2b, S4, S13 | DONE |
| API: OpenAPI and schema compatibility, idempotency, auth, errors | `test_api_contract_planned_phase09.py::test_fragment_merges_into_the_shared_contract`; `test_api_phase09_flows.py::test_every_reason_arrives_with_its_code_and_without_content`; S5, S6 | PARTIAL: `docs/api/openapi-draft.yaml` has no PHASE_09 operation; PENDING merge |
| UI: RTL in four sizes, a11y, role-sensitive, real screenshots | S8 (with axe), §6 | DONE in tests |
| ENGINE: deterministic contract, sample and golden tests, traceability | E5 | PARTIAL |
| SEC: RBAC / ABAC, threats, redaction, logs, scan | `docs/security/PHASE_09_SECURITY_CHECKLIST.md`; `test_phase09_step7_privacy.py::test_no_answer_is_kept_by_a_browser_or_a_proxy`; `test_api_phase09_contract.py::test_outside_the_scope_a_record_is_404_and_a_list_empty`; S6, S14 | PARTIAL: "every role × every operation" cannot be written before the matrix (GATED) |
| QA: unit, integration, E2E, race, property, migration, security; independent evidence | GS, S1–S16; reviewers' own runs in each review file | DONE per step; PENDING full CI |
| Ops: perf, backup / rollback, monitoring | S10, S12, S13; `docs/ops/JOB_MONITORING.md` | PARTIAL: `ops/monitoring.py` has no PHASE_09 block; old picks and conflicts are reported to nobody (F-9) |

| Mandatory output | Where | Status |
|---|---|---|
| CHANGELOG | `CHANGELOG.md` has no PHASE_09 entry; the text waits in the notes §4, §13, §17, §23, §35 | **GAP**, PENDING integration |
| migration IDs | 0900–0910, `PHASE_REPORT.md` §2 | DONE, PENDING renumbering |
| updated ERD | `docs/db/ERD.md` has no PHASE_09 section; the text waits in the notes §3, §27, §28 | **GAP**, PENDING integration |
| updated OpenAPI | `docs/api/planned/phase-09.yaml` | PARTIAL, PENDING merge |
| event catalogue | `docs/integration/EVENT_CATALOGUE.md` has to take our events; the texts wait in the notes | **GAP**, PENDING integration |
| diff | PENDING (base not fixed before the merges) | PENDING |
| tests.xml / logs | `step-*/logs/` | logs DONE; no `tests.xml` exists; PENDING full CI |
| security artifacts | `step-7/logs/` | DONE, PENDING repeat |
| UI screenshots | §6 | DONE |
| recorded conflicts | `docs/discovery/PHASE_09_DISCOVERY.md` §3 (C9-1 … C9-16) | DONE; not in the shared `docs/discovery/CONFLICTS.md` |
| evidence links | this file | draft |
| signed checklist | `docs/security/PHASE_09_SECURITY_CHECKLIST.md` | **EMPLOYER** |
| new decisions | §8 | PARTIAL |
| rollback instructions | `docs/ops/ROLLBACK.md` §3g, `PHASE_REPORT.md` §8 | DONE |

## 8. Decisions
Sources: `control/PROJECT_STATUS.json` and `control/decisions/DECISION_LOG.md` of this branch, and the newer log on the branch of PHASE_06 (`claude/project-thread-gezt1z`), which holds
the entries after 2026-12-24.

| Decision | State | Rule |
|---|---|---|
| DEC-019 (P0) | **OPEN** (parts answered: same or higher grade, order of product grades, criteria per customer, permit by two managers with the customer's consent) | grade table and deviation permit; blocks pick and departure |
| DEC-020 (P0) | APPROVED (b) | a serial closes when its full quantity has left; a return re-opens it |
| DEC-107 | APPROVED (a) | only the sales issue is required; a missing receipt is a warning |
| DEC-108 | APPROVED (b) | the warehouse roles of DEC-094 |
| DEC-109 | APPROVED (b) | new production only; half-delivered orders enter with the remaining quantity |
| DEC-125, 126, 127, 128 | APPROVED (a) | returns to quarantine and QC; short receipt opens a discrepancy; lost goods are owed; never more than ordered |
| DEC-129 | APPROVED (b) | no reversal; a wrong entry is a return |
| DEC-130, 131, 132 | APPROVED (a) | no swap between serials; blind count with a second person; content of the proof |
| DEC-148 | APPROVED (a) | other content under a known number stops the first document |
| DEC-155 | APPROVED (a), employer 2026-12-30 | the warehouse manager corrects a delivered quantity. **This branch's log still says PROVISIONAL** |
| DEC-157 | APPROVED (a), employer 2026-12-30 | a late departure with its real time and a reason. **This branch's log still says PROVISIONAL** |
| DEC-188 | **PROVISIONAL (DEC-068 default)**, 2027-01-02, card unanswered | the book stock of a place is hidden from its counters. **Not in this branch's log** |

Open questions without an approved rule; each is refused or unchanged today:
1. The permission matrix of PHASE_09 (with DEC-019).
2. N9-16: lost pieces that are found later; the card was not sent (REV-1902, F-6).
3. May the manager correct his own entry (REV-1904, F-3), and how late may an entry be (REV-1903, F-5)?
4. What may stand in a reason, and how long are proofs kept (F-4, F-8)?
5. When is an old pick reported or given back (F-9)?
6. Six order questions of 09.6 (notes §35): who closes an order, more pieces after a departure, a lower quantity before one, changes of a FULFILLED order, work in progress of a lowered line, a new schedule after a departure.
7. Planning: when past work leaves the plan; what "started" means; open work of a closed line; the pinned route (notes §37, §38, §41). Who withdraws an approved request of a fulfilled order (§37).

## 9. Review findings REV-1901 … REV-1966
Numbers 1907–1910, 1916–1920, 1933–1940 and 1950 were not used. "Closed, checked again" = a later independent review confirms it; "closed" alone = fixed and tested, checked by the orchestrator, no second review.

| REV | Sev. | Subject | State |
|---|---|---|---|
| 1901 | P2 | DEC-019 gate only in prose | closed in `d7453b9b`; `test_phase09_delivery_engine.py::test_the_departure_is_given_to_nobody_while_dec019_is_open` |
| 1902 | P2 | lost pieces found later | **OPEN**, employer (N9-16); needed before the pilot |
| 1903 | P3 | late departure cannot be older than the match | **OPEN**, employer (F-5); DEC-157 did not ask it |
| 1904 | P3 (P2 in the checklist, F-3) | the manager corrects his own entry | **OPEN**, employer; DEC-155 did not ask it |
| 1905 | P3 | lock order of the count of a return | closed in `d7453b9b`; `test_phase09_delivery_engine_races.py::test_a_count_takes_the_locks_in_the_order_of_quality` |
| 1906 | P3 | numbers in the report of 09.3 | closed in `d7453b9b` (text) |
| 1911 | P2 | receiver name for a right of one unit | closed in `f926ce7d`; `test_api_phase09_delivery_flows.py::test_the_name_of_the_receiver_is_shown_masked_in_one_place` |
| 1912 | P3 | deeply nested JSON gave 500 | closed in `f926ce7d`; `test_api_phase09_store_flows.py::test_unreadable_input_is_400_and_never_500` |
| 1913 | P3 | NUL in a cursor gave 500 | closed in `f926ce7d`; the same test |
| 1914 | P3 | an older count told the books | closed in `f926ce7d`; `test_api_phase09_store_flows.py::test_an_open_count_hides_what_an_older_count_of_the_place_knew` |
| 1915 | P3 | text about the stored refusal | closed in `f926ce7d` (text) |
| 1921 | P2 | old figures look current | closed in `e44e358b`; vitest «REV-1921 page 26: a figure whose re-read failed is «—» in the cards, the ring and the flow» |
| 1922 | P2 | "no open alert" could be false | closed in `e44e358b`; vitest «REV-1922: a waiting count behind ten newer ones is found; a cut answer never says «no alert»» |
| 1923 | P2 | receiver name dropped in silence | closed in `e44e358b`; vitest «REV-1923: the %s form says that the recorded name and proof do not stay by themselves» |
| 1924 | P2 | the count dialog loaded the books | closed in `e44e358b`, rest in `76a7b43c` and `cef90330` (DEC-188), checked again in `step-7b/REVIEW.md` |
| 1925 | P2 | a count stayed wrong after a lost answer | closed in `e44e358b`; vitest «REV-1925: 5 (answer lost), 6, 5 again: the third is a new request; the note of a repeat stands in the dialog» |
| 1926 | P3 | third alert not named | closed in `e44e358b`; vitest «REV-1926: with three open alerts the third is named too» |
| 1927 | P3 | clock of the PC | closed in `e44e358b`; vitest «REV-1927: without the time of the server there is no «now»; the clock of the PC is not used» |
| 1928 | P3 | wrong departure called refused | closed in `e44e358b`; vitest «REV-1928: pieces of a departure recorded by mistake are not called refused, and the customer has not answered» |
| 1929 | P3 | long location code | closed in `e44e358b` (E2E with a code of 32 characters) |
| 1930 | P3 | phone screenshots taken too early | closed in `e44e358b` (pictures taken again) |
| 1931 | P3 | small table window on a phone | eased in `e44e358b`: a hint and a button; the window stays; vitest «REV-1931: the table of a phone says that it scrolls and opens completely» |
| 1932 | P3 | note and focus | closed in `e44e358b` |
| 1941 | P2 | demand after a lowered quantity | closed in `76a7b43c`, checked again (`step-6b/REVIEW.md`); `test_phase09_delivery_status.py::test_a_lowered_quantity_gives_its_forecast_back` |
| 1942 | P2 | delivered serial planned in full | closed in `76a7b43c`, checked again; `test_phase09_delivery_planning.py::test_planning_makes_only_what_is_still_owed` |
| 1943 | P3 | open request of a fulfilled order | closed in `76a7b43c`, checked again; `test_phase09_delivery_status.py::test_a_request_of_a_fulfilled_order_is_not_approved_and_has_a_way_out` |
| 1944 | P3 | older departures | closed in `76a7b43c`, checked again; `test_phase09_migrations.py::test_departures_older_than_the_states_are_brought_along` |
| 1945 | P3 | pieces that have left not shown | closed in `76a7b43c`, checked again; `test_api_phase09_delivery_flows.py::test_the_order_says_how_many_pieces_have_left` |
| 1946 | P3 | documentation | closed in `76a7b43c`, checked again |
| 1947 | P3 | two orders on one forecast line | closed in `aebcb80e`, checked again (`step-6c/REVIEW.md`); `test_phase09_delivery_status.py::test_two_orders_of_one_forecast_line_cover_it_together` |
| 1948 | P2 | invalid standard of started work stopped every plan | closed in `aebcb80e`, checked again; `test_phase09_delivery_planning.py::test_frozen_work_is_carried_over_as_it_was_committed` |
| 1949 | P3 | wrong sentence in an open question | closed (notes §37), checked again |
| 1951 | P2 | retired machine stopped every plan | closed in `0f9ed872` (0910), checked again (`step-6d/REVIEW.md`); `test_phase09_machine_out_of_use.py::test_planned_work_stays_when_who_did_it_is_out_of_use` |
| 1952 | P2 | work that does not fit made the run infeasible | closed in `0f9ed872`, checked again; `test_phase09_delivery_planning.py::test_open_work_that_does_not_fit_is_left_out_and_the_others_are_planned` |
| 1953 | P2 | `roles_check.sh` could drop any database | closed in `595ef2d8`, checked again (`step-6d/REVIEW.md`) |
| 1954 | P3 | evidence of 09.7 | closed, checked again (rest was 1958) |
| 1955 | P3 | writes of PHASE_01–08 without `no-store` | **OPEN**; owner: the shared helper `api/idempotent.py` (no thread has taken it) |
| 1956 | P2 | started work lost its precedence | closed in `4eaac57c`, checked again (`step-6e/REVIEW.md`) |
| 1957 | P3 | horizon with seconds | closed in `4eaac57c`, checked again; rest was 1959 |
| 1958 | P3 | missing logs | closed in `dd004922` (folder committed) |
| 1959 | P3 | older version with seconds | closed in `a60e8af9`, checked again (`step-7c/REVIEW.md`); `test_phase09_machine_out_of_use.py::test_rev1959_a_version_with_seconds_is_planned_again` |
| 1960 | P3 | meaning of "started" | closed (notes §41), checked again; the rule itself: employer |
| 1961 | P2 | `fg_received_qty` in the production answers tells the counter | **OPEN**, PHASE_07 builds the port; we connect it at the merge, PENDING; must be closed before permissions are seeded |
| 1962 | P3 | returned goods hidden without use | closed in `a60e8af9`, checked again; `test_phase09_step7b_blind.py::test_returned_goods_in_a_counted_quarantine_are_shown` |
| 1963 | P3 | silent discrepancy warning | closed in `a60e8af9`, checked again |
| 1964 | P3 | no picture with hidden quantities | closed in `a60e8af9`, checked again (`step-7c/screenshots/`) |
| 1965 | P3 | a return can be calculated | named in the checklist F-2 in `f0f48e49`; accepted rest, no code |
| 1966 | P3 | checker merged real overlaps | closed in `f0f48e49`; `step-7c/logs/36-orch-rev1966.log` (57 passed) |

Open: 1902, 1903, 1904, 1955, 1961. No P0 or P1 is open.

**Earlier numbers.** REV9-01 … 29 (09.1), REV-0941 … 0955, 0957, 0959 … 0966, 0970 … 0977 and 0979 are closed in their step reports, most of the last round of each without a second review. REV-0956 came with PHASE_06
(notes §26). REV-0958: kept as built (the version of a document does not rise with a draw). **REV-0978 (b) is open** (a piece found after a short wrong-grade count). REV-0970 and REV-0971 are also numbers of PHASE_07: name the phase.

## 10. Path check
A script outside the repo resolved every test name, E2E and vitest title, path, log, commit and quoted count of this file and of `PHASE_REPORT.md` against `f0f48e49`. PENDING: a check log in `step-8/logs/` when the final version is written.
