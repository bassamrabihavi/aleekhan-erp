# PHASE_09 security checklist (step 09.7, work ahead of the formal start)

Baseline: `handoff/05_SECURITY/SECURITY_BASELINE_FA.md` (OWASP ASVS 5.0.0 as review reference - **not a claim of
certification**). PHASE_09 scope: finished-goods locations, receipts, discrepancies, the stock ledger and its
balances, moves, blind counts, blocked goods; sales documents, shipments, picks, departures, delivery results,
returns and the closing of a serial (52 operations, `docs/api/planned/phase-09.yaml`; migrations 0900-0911).

**Nobody has a right of this phase.** DEC-019 is open and the permission matrix has no PHASE_09 section, so no
migration seeds a permission and the product answers 403 on all 52 operations. Every test below grants the rights in
its own fixture. What the matrix has to decide is in section 7; rows that depend on it are GATED.

Status values, as in PHASE_06: **DONE** (evidence exists), **PARTIAL** (part done, rest named), **OPEN** (gap),
**CARRIED** (unchanged since `docs/security/PHASE_06_SECURITY_CHECKLIST.md`), **PROVISIONAL** (rests on a DEC-068
default), **REVIEW** (an assessment the auditor confirms or rejects), **GATED** (blocked until a decision), **N/A**.

Paths: `tests/` = `backend/platform_core/tests/`, `logs/` = `reports/phase-09/step-7/logs/`. The tests of 09.2 - 09.6
that are cited here were last run in the reports of those steps; `logs/01_pytest_related.log` has the ones that 09.7 ran
again (the privacy tests, the contract tests and the three API flow files; one privacy test ran into the rate limit
there and passes in `logs/01b_pytest_privacy_rerun.log` and `logs/10_pytest_privacy_final.log`).

## 0. Threat analysis of the PHASE_09 surfaces (STRIDE, delta to `THREAT_MODEL_DELTA_00.6_00.7.md`)

| Surface | Threat | Control in place | Evidence | Residual |
|---|---|---|---|---|
| Sales document entered twice (Tampering) | the same number with other content releases goods a second time | the number is unique in normalised form; the same content again is one record, other content puts the first document in CONFLICT and it can no longer be matched, until it is cancelled (DEC-148) | `tests/test_phase09_engine_services.py::test_fg02_the_same_document_twice_is_one_record`, `::test_other_content_under_the_same_number_stops_the_first_document`, `::test_a_conflict_ends_in_a_cancellation`; `tests/test_phase09_engine_races.py::test_one_number_entered_twice_at_the_same_time`; `tests/test_phase09_delivery_races.py::test_a_departure_waits_for_a_conflict_of_its_document` | whoever may enter documents can stop any document by typing its number with other content: intended, visible in the audit |
| One document for several shipments (Tampering) | more goods than the document names | `drawn_qty` is the sum of the living lines, checked under a lock and by the database | `tests/test_phase09_schema.py::test_fg01_one_document_of_ten_for_shipments_of_three_and_seven`, `::test_lines_never_draw_more_than_the_document_has`; `tests/test_phase09_engine_races.py::test_two_matches_never_overdraw_one_document_line` | - |
| Four eyes (Elevation) | one person enters and matches a document, counts and approves, counts and answers his discrepancy | refused by the engine **and** the database for the person, whatever roles he holds | `tests/test_phase09_engine_services.py::test_the_matcher_did_not_enter_the_document`; `tests/test_phase09_stock_engine.py::test_nobody_who_had_a_hand_in_the_count_decides`, `::test_a_discrepancy_is_answered_by_somebody_who_did_not_count`; `tests/test_api_phase09_store_flows.py::test_a_manager_who_counted_is_a_counter`; `tests/test_phase09_delivery_engine.py::test_the_counter_of_a_receipt_does_not_send_it_back`; drill invariant `documents_discrepancies_and_counts_decided_by_another_person` | the warehouse manager may correct a delivery result that he recorded himself (F-3, REV-1904) |
| Second factor (Spoofing) | a decision with a stolen session | the deciding operations answer 401 `MFA_REQUIRED` without a fresh step-up | `tests/test_api_phase09_contract.py::test_the_deciding_operations_need_a_fresh_second_factor`; `tests/test_phase09_stock_engine.py::test_the_deciding_commands_ask_for_a_fresh_second_factor` | which permissions carry the flag is a proposal until the matrix |
| Blind count (Information disclosure) | the counter learns the book quantity and copies it | the count hides it while it is open; the list of goods has no quantity; picked and held goods look like all others | `tests/test_api_phase09_store_flows.py::test_a_count_never_tells_its_counters_what_the_books_say`, `::test_the_counter_gets_the_goods_of_the_place_and_no_quantity`, `::test_an_open_count_hides_what_an_older_count_of_the_place_knew`; **09.7** `tests/test_phase09_step7_privacy.py::test_picked_and_held_goods_look_like_all_others_to_the_counter` | **09.7b**: no quantity of the place, and no sum that tells it, in any answer **of PHASE_09** to whoever started the open count or counted in it: `tests/test_phase09_step7b_blind.py` (every read, the writes, after the submit, other people). Rest: see F-2 |
| Name of the receiver (personal data) | the full name is stored, logged or shown | masked before anything is written (first letter and `***` per word), shown only in `getShipment` | `tests/test_phase09_delivery_engine.py::test_the_receiver_is_stored_masked_and_named_nowhere_else`; `tests/test_api_phase09_delivery_flows.py::test_the_name_of_the_receiver_is_shown_masked_in_one_place`; **09.7** `tests/test_phase09_step7_privacy.py::test_the_receiver_is_nowhere_but_masked_in_his_proof` (every table, every answer, every log record; also after a refusal at each gate and a crash); drill invariant `the_receiver_is_stored_masked_only` | the stored answer of the write keeps a SHA-256 of the whole request, never the text. A reason is free text and can hold a name (F-4) |
| Proof file (Tampering, Disclosure) | a file that is infected, or of somebody else, hangs on a delivery | only a CLEAN revision kept as S2 or higher that the person uploaded himself or may read; the answer names an id, the download asks the right of PHASE_01 | `tests/test_phase09_delivery_engine.py::test_the_file_is_clean_and_ones_own` | - |
| Goods without QC release, or of a lower grade (Gate) | goods on hold, rejected or of a lower grade leave | asked at the pick and again at the departure under the locks, and by the database: ACTIVE release, grade as ordered or a valid permit, no quarantine | `tests/test_phase09_delivery_engine.py::test_a_lower_grade_leaves_only_under_its_permit`, `::test_an_ended_permit_stops_pick_and_departure`; `tests/test_phase09_delivery_engine_races.py::test_a_hold_of_quality_stops_the_departure_that_waits`, `::test_a_hold_of_quality_stops_the_pick_that_waits`; `tests/test_phase09_delivery_schema.py::test_a_fact_that_is_gone_stops_the_pick_and_the_departure` | the grade rule is DEC-019 (GATED) |
| Double departure, repeated message (Tampering) | goods leave the books twice | one posting per pick (unique), idempotency key, `If-Match`, row locks in one order | `tests/test_phase09_delivery_engine_races.py::test_a_shipment_leaves_once`, `::test_one_departure_message_sent_twice_posts_once`, `::test_the_same_pieces_are_picked_once`; `tests/test_api_phase09_delivery_flows.py::test_two_departures_at_once`; drill invariant `a_departure_posts_every_pick_once` | - |
| More gone than ordered | partial shipments add up to more than the order | the sum of the serial is checked by engine and database | `tests/test_phase09_engine_races.py::test_two_plans_never_exceed_the_order`; `tests/test_api_phase09_delivery_flows.py::test_gate_three_then_seven_of_ten`; `tests/test_phase09_delivery_status.py::test_the_database_keeps_what_has_left`; drill invariant `never_more_gone_than_ordered_and_no_document_overdrawn` | - |
| Late departure (Repudiation) | a departure is entered with a wrong time to hide something | real time with offset, a reason when it is another day, never before the match; the recording person and time stay | `tests/test_phase09_delivery_engine.py::test_a_departure_keeps_its_real_time`, `::test_the_time_of_a_departure_has_an_offset`; `tests/test_phase09_delivery_schema.py::test_a_departure_entered_late_keeps_its_real_time_and_says_why`; `tests/test_api_phase09_delivery_flows.py::test_a_late_departure_says_why` | no limit in days; the match is the earliest time (F-5) |
| Returns | goods come back into free stock without inspection, or twice | quarantine, decision of QC, closing repeats that decision; no more than has left | `tests/test_api_phase09_delivery_flows.py::test_every_origin_goes_through_quarantine_and_quality`; `tests/test_phase09_delivery_engine_races.py::test_two_returns_never_exceed_what_was_accepted`, `::test_goods_of_a_return_are_counted_once`, `::test_a_return_is_closed_once`; drill invariant `return_balances_equal_the_ledger` | lost pieces that are found later have no way in (F-6) |
| Stock ledger (Tampering, Repudiation) | a balance without an entry, a changed or deleted entry, negative stock | append-only ledger, balances only by trigger, no UPDATE / DELETE for the application role | `tests/test_phase09_delivery_schema.py::test_rows_are_never_deleted_and_history_never_changes`; `tests/test_phase09_delivery_races.py::test_two_picks_never_take_the_same_piece`; `logs/03_roles_check.log`; drill invariants `release_balances_equal_the_ledger`, `no_negative_stock_and_picked_equals_the_living_picks` | the two invariants are proved by drill, not by a job in production (F-9) |
| Admin is not approval (DEC-003) | the admin ships or approves because he is admin | no role has a right now; the contract plans no operation for an admin role by itself | `tests/test_api_phase09_contract.py::test_in_the_product_every_operation_is_403`, `::test_an_operation_is_open_to_its_planned_roles_only`; `tests/test_api_contract_planned_phase09.py::test_planned_roles_keep_commercial_and_warehouse_apart`; **09.7** `tests/test_phase09_step7_privacy.py::test_no_migration_of_this_phase_gives_a_right` | GATED: to be proved again on the seeded matrix |
| Flooding (Denial of service) | many requests, or a slow list | rate limit per person on every operation; pages of at most 100; the number of queries does not grow with the page, except for two lists | `tests/test_api_phase09_contract.py::test_every_operation_is_rate_limited`; **09.7** `tests/test_perf_phase09.py::test_perf_phase09_reads_and_departure` (`logs/02_perf_phase09.log`, `logs/02_perf_phase09.json`) | the summary of page 26 grows with the releases in the store (F-7) |
| Errors that leak | an error shows SQL, a table name, a path or the input | every refusal has a code and a reason; a crash answers one text and is logged by type and place only | `tests/test_api_phase09_delivery_flows.py::test_a_refusal_has_its_reason_and_no_internal_name`; `tests/test_api_phase09_store_flows.py::test_a_refusal_has_its_reason_and_no_internal_name`; `tests/test_api_phase09_flows.py::test_the_log_has_no_content`; **09.7** `tests/test_phase09_step7_privacy.py::test_hostile_values_in_every_field_are_refused`, `::test_hostile_query_parameters_are_refused`, `::test_hostile_write_headers_are_refused` | - |
| Answers in a cache | a shared computer or a proxy keeps customer and goods | `Cache-Control: no-store` on every answer. **Defect found and fixed in 09.7 (F-1)**: the answers of all writes did not have it | **09.7** `tests/test_phase09_step7_privacy.py::test_no_answer_is_kept_by_a_browser_or_a_proxy` (all 51 operations: refused, answered, repeated) | - |

## 1. Identity, authorization, approvals

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Deny by default: in the product every operation is 403 | DONE | `tests/test_api_phase09_contract.py::test_in_the_product_every_operation_is_403`; `tests/test_phase09_schema.py::test_nothing_is_seeded_and_no_dispatch_permission_exists`; `tests/test_phase09_step7_privacy.py::test_no_migration_of_this_phase_gives_a_right`; drill invariant `nobody_has_a_right_of_this_phase` |
| 1.2 | Every operation is routed with its permission, and no other method | DONE | `tests/test_api_phase09_contract.py::test_every_operation_is_routed_or_named_with_a_reason`, `::test_other_methods_are_405` |
| 1.3 | Permission matrix approved and equal to the seed; every seeded role x every operation | GATED (DEC-019, matrix) | to be written with the matrix |
| 1.4 | Second factor on deciding operations | DONE for the planned flags / GATED for the matrix | section 0 "Second factor" |
| 1.5 | Four eyes | DONE, except F-3 | section 0 "Four eyes" |
| 1.6 | Admin is not approval (DEC-003) | GATED | section 0 |
| 1.7 | Record scope (BOLA / IDOR): outside the scope, unknown, or an id of another kind: 404; never 500 | DONE | `tests/test_api_phase09_contract.py::test_outside_the_scope_a_record_is_404_and_a_list_empty`, `::test_an_unknown_record_is_404`; `tests/test_phase09_step7_privacy.py::test_an_unknown_id_in_a_body_is_refused`, `::test_the_id_of_another_kind_of_record_is_404` |
| 1.8 | Session and CSRF token | DONE | `tests/test_api_phase09_contract.py::test_session_and_csrf_token_are_required` |
| 1.9 | Emergency (break-glass) access | OPEN (CARRIED, DEC-054 A) | PHASE_06 checklist 1.10 |

## 2. Personal data, confidentiality, redaction

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1 | Name of the receiver masked everywhere | DONE | section 0 |
| 2.2 | Events and audit carry ids, states and numbers of pieces only | DONE | `tests/test_phase09_engine_pure.py::test_events_say_nothing_but_ids_and_states`; `tests/test_phase09_delivery_engine.py::test_events_and_audit_name_ids_and_states_only`; `tests/test_phase09_engine_services.py::test_audit_and_events_carry_no_content` |
| 2.3 | No price, no contact data | DONE | `tests/test_api_contract_planned_phase09.py::test_no_money_or_contact_field_and_quantities_are_whole` |
| 2.4 | No quantity in the goods list of a count, nor in any other answer of PHASE_09 to its counters while it is open | DONE in PHASE_09 (09.7b, 09.7c; the answer of the employer is open). **OPEN before permissions are seeded:** `fg_received_qty` in the production answers of PHASE_07 (REV-1961, see F-2) | section 0 "Blind count"; `reports/phase-09/step-7b/logs/01_pytest_blind_contract_privacy.log` (its one failure was an old assertion without the new field; passes in `03_pytest_rerun_of_failed.log`) |
| 2.5 | `no-store` on every answer | DONE | section 0 "Answers in a cache" |
| 2.6 | Free-text reasons without personal data | OPEN (F-4) | no technical control; an instruction to the people is needed |
| 2.7 | How long proofs (photo, signature) are kept | OPEN (F-8) | no retention rule exists |
| 2.8 | No real factory data in the repository | DONE | builders labelled synthetic, numbers start with `SYN` (`devtools/phase09_factories.py`); `logs/06_security_scan.log` |
| 2.9 | HTTPS / TLS, CSP, encrypted backups | OPEN / PARTIAL (CARRIED) | staging server (DEC-042, DEC-045 A) |

## 3. Data integrity

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1 | Balance = ledger, never negative, picked = living picks | DONE | section 0 "Stock ledger" |
| 3.2 | 3 of 10, then 7 of 10; the serial closes only when everything was delivered | DONE | `tests/test_phase09_delivery_engine.py::test_golden_the_gate_story`; `tests/test_api_phase09_delivery_flows.py::test_gate_three_then_seven_of_ten`; `tests/test_phase09_delivery_status.py::test_three_of_ten_then_seven_of_ten` |
| 3.3 | Idempotency key and version on every write | DONE | `tests/test_api_phase09_contract.py::test_key_and_version_are_asked_before_the_body`; `tests/test_api_phase09_flows.py::test_the_same_key_gives_the_same_answer_once`, `::test_a_stale_version_is_412` |
| 3.4 | Record, audit and event in one transaction | DONE | `tests/test_phase09_engine_services.py::test_a_command_inside_an_outer_transaction_rolls_back_with_it`; `tests/test_phase09_delivery_engine.py::test_a_departure_takes_the_goods_out_and_says_so_once` |
| 3.5 | Isolation and locks: no lost update, no deadlock in the agreed order | DONE | `tests/test_phase09_engine_races.py::test_several_lines_in_opposite_order_never_deadlock`; `tests/test_phase09_delivery_races.py::test_two_shipments_with_crossed_lines_do_not_deadlock`, `::test_sums_are_refused_outside_read_committed` |
| 3.6 | Goods from before the system (opening stock) | N/A | DEC-109 (b): the system starts with new production; older goods are shipped outside it |

## 4. Application / supply chain

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | SQL injection / XSS / CSRF | DONE | bound parameters and the ORM, ruff `S` (`logs/07_ruff_mypy.log`); hostile values in every field (section 0); React escaping |
| 4.2 | Dependency scan: runtime lock, whole environment, npm | DONE | `logs/06_security_scan.log` (pip-audit and npm audit reached their sources: no known vulnerability) |
| 4.3 | Licences | DONE / REVIEW (CARRIED) | `logs/06_security_scan.log`; psycopg LGPL-3.0 as before. PHASE_09 adds no dependency |
| 4.4 | Secret scan, tree with new files and history | DONE | `logs/06_security_scan.log` |
| 4.5 | Artifact signing, container scan | OPEN / N/A (CARRIED) | release pipeline |

## 5. Operations

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | Least privilege of the application role on all PHASE_09 tables and functions, and the whole path as that role | DONE | `logs/03_roles_check.log`; `docs/ops/DB_ROLES.md` |
| 5.2 | Backup and restore with PHASE_09 rows | DONE (local, synthetic) | `logs/04_backup_drill.log`; `ops/backup/drill_verify_phase09.py`; `docs/ops/BACKUP_RESTORE.md` section 12 |
| 5.3 | Rollback of 0900-0909 on databases with data: refused by design, consistent, forward again | DONE | `logs/05_rollback_rehearsal.log` scenarios M and N; `tests/test_phase09_migrations.py`; `docs/ops/ROLLBACK.md` section 3g |
| 5.4 | Monitoring | DONE (documented) / OPEN (timer on staging, CARRIED; F-9) | `docs/ops/JOB_MONITORING.md` "09.7 additions" |
| 5.5 | Performance (technical default, no SLA) | DONE (evidence) | `logs/02_perf_phase09.log`, `logs/02_perf_phase09.json`. No index was missing, so no migration was added |
| 5.6 | RPO / RTO on staging | PARTIAL (CARRIED, DEC-004) | only the small synthetic drill is measured |

## 6. Findings of 09.7

| # | Severity | Finding | State |
|---|---|---|---|
| F-1 | P2 | The answers of all PHASE_09 writes had no `Cache-Control: no-store` | fixed in `api/phase09/common.py`. The shared write helper of PHASE_01 - 08 (`api/idempotent.py`) has the same gap: proposed for its owner, not changed here |
| F-2 | P2 | A counter with `fg.stock.read` can read the book quantity during his count | closed in 09.7b with the recommended option (b): hidden from the starter and the counters until the submit (`api/phase09/blind.py`, notes section 42). One switch, `FG_COUNT_HIDES_STOCK`, gives the former behaviour. Returned goods, which no count can count, are shown (REV-1962). Since 09.7d (migration 0911, notes section 43; recommended option, the answer of the employer is open) the starter ends a count that he started by mistake himself, while it has no line and with a reason; nobody else can, nothing is posted, and it stays readable: `tests/test_phase09_stock_schema.py::test_a_count_without_lines_is_cancelled_by_its_starter_only`, `tests/test_phase09_stock_races.py::test_a_first_line_and_the_cancel_of_its_count_wait_for_each_other`, `tests/test_phase09_step7b_blind.py::test_a_cancelled_count_hides_nothing_any_more`. **Open rest, before permissions are seeded (REV-1961):** `fg_received_qty` and `receivable_qty` in `GET /production/batches` and `/production/batches/{id}` tell both warehouse roles what was received from a batch; if it lies in one place and nothing has left, that is the number. Owner: PHASE_07, asked there. **What stays open and cannot be closed by the system:** paper and lists printed before; the screen or the word of a colleague; what he read before the count, also in a place he counts a second time or after he cancelled an empty count of it; a person who means to count is known only after his first line; what other pages tell about the same goods (the released quantity on the pages of QC, ordered quantities, the quantity of a shipment line whose goods were picked there, the refused quantity of a line whose good part was put there again, and for a return after acceptance the received quantity of the line less the delivered quantity of the serial, REV-1965); moving or picking by trial, because the refusal says that less lies there, without a number; the stored answer of his own earlier write, if he repeats it with the same key |
| F-3 | P2 | A person with both warehouse roles can correct his own delivery result (REV-1904) | decision |
| F-4 | P3 | Reasons are free text, shown to every reader and kept in the history for good | decision |
| F-5 | P3 | A late departure has no limit in days, and cannot be older than the match (REV-1903) | decision |
| F-6 | P2 | Lost pieces that are found later have no way into the books (N9-16) | decision |
| F-7 | P3 | `getFgSummary` asks several functions for each release in the store and grows with their number; `listReceivableReleases` and `listFgCounts` ask once more per batch / waiting count. Far below the budget at the measured volume | measure with real numbers before the pilot |
| F-8 | P3 | No rule says how long delivery proofs are kept | decision |
| F-9 | P3 | Nothing in production compares balance and ledger on a schedule; triggers keep them equal and the drill proves it. Picks have no expiry, and nobody is told about old picks, conflicts or returns | proposal, see `JOB_MONITORING.md` |
| F-10 | P3 | `roles_check.sh` and `drill.sh` had default database names that the builders of PHASE_08 / 09 refuse (they need `test_`) | fixed: new defaults |

## 7. What the employer decides (not decided here)

1. DEC-019 and the permission matrix of PHASE_09: nothing can be used before.
2. F-2: may a counter read the stock while he counts? Built since 09.7b: no (integration notes section 37, question 1, option (b), and section 42)
3. F-3: may the manager correct a result that he recorded himself? (N9-14, REV-1904)
4. F-5: is the limit "not before the match" accepted, and how many days late may an entry be? (N9-15)
5. F-6: the way of found pieces (N9-16; the card was not sent yet)
6. F-4 and F-8: what may stand in a reason, and how long proofs are kept.
7. F-9: after how many days does a pick that did not leave have to be reported or given back?

No P0 / P1 was found by the implementer; the reviewer decides.

## 8. Gate evidence pack (SECURITY_BASELINE 5)

RBAC / ABAC: 1.1-1.8 | PII / redaction: 2.1-2.8 | threat analysis: section 0 | secret scan: 4.4 | SCA / licences: 4.2, 4.3 |
integrity: 3.1-3.6 | DB roles: 5.1 | backup / rollback: 5.2, 5.3 | monitoring: 5.4 | perf: 5.5 | logs: `logs/`.

## Sign-off (each row is filled only from the signer's own statement at the Gate; the orchestrator records it)

| Role | Name | Decision (accept / reject / accept with conditions) | Date | Signature |
|---|---|---|---|---|
| Employer (کارفرما) | | | | |
| Security reviewer / auditor | | | | |
| IT (operations) | | | | |
