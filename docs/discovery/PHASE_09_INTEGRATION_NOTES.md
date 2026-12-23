# PHASE_09 / 09.2 part A — integration notes

Work-ahead: PHASE_09 is not formally started. Built 2026-12-23 on `cloud-vm` without `ALEEKHAN_PRIVATE_DIR` from
`PHASE_09_DISCOVERY.md` (§5 build order, §6, §7.1). No shared register was edited. The orchestrator pastes the texts below
after the formal start. Evidence: `reports/phase-09/step-2/REPORT.md`.

## 1. What exists
Five tables (`fg_location`, `dispatch_sales_document`, `dispatch_sales_document_line`, `dispatch_shipment`,
`dispatch_shipment_line`), 11 `phase09_*` functions, 30 triggers. No seed, permission, API, audit or outbox event type.

## 2. Renumbering (one pass, at the integration)
1. Rename `0900_phase09_dispatch_core`, `0901_phase09_dispatch_core_guards` and `0902_phase09_dispatch_core_rollback_guard` in
   `backend/platform_core/migrations/` to the next free numbers. Keep the form `NNNN_name`:
   `ck_outbox_event_schema_migration_fmt` refuses an outbox row that names a head in another form.
2. `dependencies`: 0900 → the head at that time (now `0059_phase06_profile_revision_decision_guard`), 0901 → 0900, 0902 → 0901.
   If another branch (PHASE_07, PHASE_08) also adds a migration after 0059, Django reports two leaves until 0900 is re-pointed.
3. `backend/platform_core/tests/phase09_names.py`: `BEFORE`, `CORE`, `GUARDS`, `ROLLBACK_GUARD`. All tests read these.
4. `backend/platform_core/engine/events.py` `SCHEMA_MIGRATION_HEAD` and `tests/golden/event_catalogue.golden.json`: the new name of 0902,
   or of whatever is the last migration then. `docs/integration/EVENT_CATALOGUE.md` line 10 still names 0059; it is a shared text and was not edited.
5. The head in `test_phase03/04/05/06_migrations.py` and `test_phase06_matrix.py` is `phase09_names.HEAD`. PHASE_08 has its own
   `phase08_names.HEAD` in the same lines: keep the one that is last.
6. `backend/scripts/db_roundtrip.sh`: the literal `0059_phase06_…` is the migration before 0900.
7. Docstrings of the three files (remove "TEMPORARY NAME").
8. A database that already has the temporary names: reverse to the migration before 0900, then migrate again.

`phase09_frozen_content` and `phase09_set_on_transition` do the same as the `phase08_*` functions of that name (which are not on this
branch). They can stay side by side.

## 3. Text for `docs/db/ERD.md` (new section)
> ## PHASE_09 tables, part A (step 09.2)
>
> Owning modules `fg_*` and `dispatch_*`. Every FK is PROTECT and leads an index. Quantities are integers in the unit of the order line.
> No new 14-digit column (the serial is an FK). Seeds nothing.
>
> ```
> fg_location (code UNIQUE, STORAGE | QUARANTINE; ACTIVE -> RETIRED)
> dispatch_sales_document (UNIQUE fiscal_year + document_no except CANCELLED, normalised; -> identity_customer; evidence only, never posts stock;
>     ENTERED -> MATCHED | CONFLICT | CANCELLED, MATCHED -> CONFLICT | CANCELLED, CONFLICT -> CANCELLED)
>     1-N dispatch_sales_document_line -> identity_serial (qty, drawn_qty written by the database)
> dispatch_shipment (shipment_no UNIQUE; -> identity_customer; DRAFT <-> DOCUMENT_MATCHED, both -> CANCELLED;
>     PICKED and every later state refused until part B)
>     1-N dispatch_shipment_line -> identity_serial, -> commercial_customer_order_line,
>         -> dispatch_sales_document_line (NULL while DRAFT)
> ```

## 4. Text for `CHANGELOG.md`
> ### 09.2 Database, part A (work-ahead)
> - Added: migrations `<a>` (five tables), `<b>` (11 `phase09_*` functions and their triggers), `<c>` (rollback guard, seeds nothing);
>   models `backend/platform_core/dispatch/models.py`; test factories `devtools/phase09_factories.py`; tests `test_phase09_schema.py`,
>   `test_phase09_db_races.py`, `test_phase09_migrations.py`; PHASE_09 sections of `ops/db/grants.sql`, `ops/db/roles_check.sh`,
>   `backend/scripts/db_roundtrip.sh`.
> - Changed: migration head in `engine/events.py`, the event catalogue golden file and the PHASE_03 – 06 migration tests.
> - Not included: receipt, discrepancy, stock ledger, balance, count, pick, delivery proof, return, closeout, permission seed.

## 5. Text for the ops documents
- `docs/ops/ROLLBACK.md`: "`<c>` refuses its reverse (`PHASE09_ROLLBACK_REFUSED`) while any `fg_location` or `dispatch_*` row exists.
  Without rows the reverse to the previous head is clean."
- `docs/ops/DB_ROLES.md`: "PHASE_09: no DELETE on the four tables of locations, sales documents, their lines and shipments. The lines
  of a DRAFT shipment keep DELETE; the trigger limits it."

## 6. What part B must add
1. **Open the later states.** `phase09_unproven_state_closed` is the only stop. Replace it (`CREATE OR REPLACE`) by the proof: picks = line
   quantity for PICKED; INV-09-04, -05 and -06 again for DISPATCHED; the guards of §7.1 for the states after it. The edges, the terminal
   states and the `dispatched_by/at` CHECK are already there.
2. **Serial quantities.** `phase09_serial_planned` sums every not cancelled line, drafts included. It must subtract refused, lost and
   returned goods, which are owed again (§6.2). Until then "lines ≤ ordered quantity" equals "lines ≤ outstanding", because nothing has left.
3. **Document quantities.** `phase09_document_line_drawn` must subtract the counted quantity of a departure recorded by mistake, and nothing
   for returned, refused or lost goods (§6.3). A table whose rows change this sum must update `drawn_qty` in the same transaction.
4. **Results of a delivery.** `phase09_shipment_line_guard` refuses every change outside DRAFT and every result that is not 0. Part B opens
   `received_qty`, `refused_qty`, `lost_qty` for DISPATCHED, CUSTOMER_RECEIVED and RETURN_PENDING only.
5. **Reopen / cancel from PICKED** frees the picks before the row leaves PICKED.
6. **`fg_location`**: no retirement while its balance is > 0; QUARANTINE is never picked from.
7. **Cancelling a document** is refused while a shipment in any state but DRAFT / CANCELLED names it. That also covers "anything was
   dispatched from it".
8. **PHASE_02**: a change or cancellation of an order line is not refused because a shipment uses it (C9-8). The match checks the order line
   again; the pick and the departure must do so too.

## 7. Rules for the 09.3 engine
- Lock order: shipment → order lines → documents → document lines, each kind in id order. PostgreSQL locks an updated line before its trigger
  runs, so a command that writes lines locks the shipment (or document) first, and all its order lines in id order. A wrong order ends in a
  deadlock error (retry), never in a wrong sum.
- The match is one transaction: set `document_line_id` on every line, then one UPDATE of the shipment with `state`, `document_matched_by`,
  `document_matched_at` and `updated_by` = the same person. The database writes `drawn_qty` and the MATCHED state of the document.
- Way back to DRAFT: `state`, `reopen_reason`, `updated_by`. The database clears the match and the links.
- A sales document line is never removed: its author corrects it, or the document is cancelled and entered again.
- Dispatch commands run in READ COMMITTED (the project default); the database refuses any other level.
- Write the person in every statement (`updated_by`) and test it: an UPDATE that leaves the column out keeps the previous person and passes
  (REV-0948). The database knows nobody else.
- The database checks the form of `document_no`, not that it was made from `document_no_raw`. Always use `DocumentKey.of`.

## 8. Guards that rest on a strict reading
Each is changed by one new migration that re-creates the named function; no data change is needed.

| Reading | Where |
|---|---|
| All not cancelled shipment plans of a serial together stay within the ordered quantity. §7.1 compares only the lines of one shipment | `phase09_shipment_line_guard`, `phase09_shipment_guard` |
| Only the person who entered a document corrects it. Else somebody could change it and then match it | `phase09_sales_document_guard`, `…_line_guard` |
| A document stays MATCHED, and its content frozen, after its last shipment was reopened or cancelled | life cycle list in 0901 |
| CONFLICT blocks every new match and ends only in CANCELLED | life cycle list in 0901 |
| A retired location does not come back (as in PHASE_06) | life cycle list in 0901 |
| A cancelled order line cannot be planned or matched | both shipment guards |
| Cancel and reopen need a reason of at least 3 characters | CHECKs, `phase09_shipment_guard` |

## 9. Open points
1. Solved: a CANCELLED document frees its number (partial UNIQUE), so the right document can be entered after a wrong one.
2. The contract has no operation to correct an ENTERED document, and none that sets or ends CONFLICT.
3. `updateFgLocation` in the contract accepts ACTIVE; the database refuses it for a retired location.
4. `cancel_reason` (document, shipment), `reopen_reason` and `document_matched_by/at` (shipment) are not in the table of §5 or in the
   contract. They are needed to prove the reason and the second person per shipment.
