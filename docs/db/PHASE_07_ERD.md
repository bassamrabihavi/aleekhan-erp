# ERD - PHASE_07 production (07.2 part A, work ahead)

Status: work ahead; PHASE_07 is not started, PHASE_06 is not accepted. To be merged into `ERD.md` at integration.
Source: `backend/platform_core/production/models.py` and the four migrations. Specification:
`docs/discovery/PHASE_07_DISCOVERY.md` sections 6 to 8 and 15.

## 1. Migrations

| File | Content | Reverse |
|---|---|---|
| `0700_phase07_schema` | 43 tables, CHECK, UNIQUE, indexes | drops the tables |
| `0701_phase07_db_guards` | trigger functions `phase07_*`, triggers, composite foreign keys, conventional names | drops them; names go back |
| `0702_phase07_rollback_guard` | seeds nothing | **refused** (`PHASE07_ROLLBACK_REFUSED`) while any of the 43 tables has a row |
| `0703_phase07_matrix_v70` | matrix v7.0 (DEC-112): 44 permissions, 33 of them granted, eleven roles to 7.0 | removes them; roles back to their version |

**The numbers are temporary.** To renumber: rename the four files, change the one dependency name in each, the first
dependency (now `0057`), `SCHEMA_MIGRATION_HEAD` in `engine/events.py`, the head in `event_catalogue.golden.json`, `BEFORE` in
`devtools/phase07_factories.py` and the `0057` step in `backend/scripts/db_roundtrip.sh`. Tests find the files by the part of the
name after the number.

## 2. Diagram (main lines)

```mermaid
erDiagram
    identity_serial ||--o{ production_work_order : "one live order per serial"
    engineering_technical_package ||--o{ production_work_order : "pinned at release, with BOM and OPC"
    production_work_order ||--o{ production_work_order_kit : "operations confirmed as kits"
    production_work_order ||--o{ production_posting : "every quantity change"
    production_work_order ||--o{ production_work_batch : ""
    production_work_batch ||--o{ production_batch_operation : "frozen copy of the route"
    production_work_batch ||--o{ production_batch_route_edge : "direct steps, withdrawn units"
    production_work_batch ||--o{ production_batch_link : "split, merge, returned goods"
    production_batch_operation ||--o{ production_quantity_ledger : "append-only"
    production_batch_operation ||--o{ production_wip_balance : "sum per bucket"
    production_quantity_ledger ||--o{ production_quantity_ledger_withdrawal : "place on parallel branches"
    production_batch_operation ||--o{ production_activity : ""
    production_activity ||--o{ production_activity_participant : "person-time"
    production_batch_operation ||--o{ production_qc_submission : "at a gate"
    production_qc_submission ||--o{ production_qc_disposition_entry : ""
    production_qc_submission ||--o{ production_qc_disposition_reversal : "once per disposition"
    production_batch_operation ||--o{ production_rework_order : ""
    production_replacement_request ||--o{ production_replacement_request_scrap : "scrap it uses"
    production_work_batch ||--o{ production_fg_receipt : "mirror of finished goods"
    production_work_batch ||--o{ production_bundle : ""
    production_bundle ||--o{ production_bundle_label : "hash only"
    production_work_batch ||--o{ production_batch_transfer : "between lines"
    production_shift_instance ||--o{ production_shift_handover : "snapshot"
    production_terminal_device ||--o{ production_offline_event : "as recorded"
    production_offline_event ||--o| production_offline_conflict : ""
    maintenance_order ||--o{ maintenance_spare_part_need : ""
    maintenance_instrument ||--o{ maintenance_calibration_record : ""
```

## 3. Tables

| Group | Tables | Change after insert |
|---|---|---|
| Order | `production_work_order`, `production_work_order_kit` | pins, quantity, serial fixed after DRAFT; status along its lifecycle. Kits: none |
| Ledger | `production_posting`, `production_quantity_ledger`, `..._withdrawal` | none |
| Balance | `production_wip_balance` | by the ledger trigger only |
| Batch | `production_work_batch`, `production_batch_operation`, `production_batch_route_edge`, `production_batch_link` (none) | route rows only while `route_frozen` is false, used operations keep their multiplier |
| Line split | `production_line_split_request`, `..._share`, `..._operation` | decision once; lines none |
| Bundle | `production_bundle`, `production_bundle_label` | void once |
| Work | `production_activity`, `production_activity_participant` | state; end of a stretch once |
| Quality | `production_qc_submission`, `production_qc_disposition_entry`, `production_qc_disposition_reversal` | none |
| Rework, replacement | `production_rework_order`, `..._operation`, `production_replacement_request`, `..._scrap`, `..._allowance` | progress by trigger; decision once |
| Finished goods | `production_fg_receipt` | its reversal, once |
| Line and shift | `production_batch_transfer`, `production_shift_instance`, `..._target_revision`, `..._presence`, `..._handover`, `..._handover_line` | decision once; the snapshot never |
| Master data (empty) | `production_reason_code`, `production_station`, `production_station_operation`, `production_terminal_device` | status, title |
| Stops, offline | `production_downtime`, `production_offline_event` (none), `production_offline_conflict` | status |
| Maintenance | `maintenance_order`, `maintenance_spare_part_need`, `maintenance_instrument`, `maintenance_calibration_record` (none) | status |

Nothing is ever deleted except lists that are only the current choice (`production_station_operation`,
`production_rework_order_operation` before the rework starts) and unused route steps while the route is open.

`source_id`, `disposition_id`, `qc_release_id` (PHASE_08), `receipt_id` and `reversal_id` (PHASE_08 / 09) are plain UUIDs with a column
comment: their tables do not exist yet.

## 4. How a quantity change is written

One database transaction, in this order: `production_posting` (locks the work order) - new batches, route rows,
`route_frozen` - links - submissions, rework orders, disposition reversals - ledger entries with their withdrawal and
disposition lines - replacement requests - receipts - statuses. An order that is CLOSED is reopened before its batches change.

- A posting takes entries only in the transaction that made it (`xact_id`), and its key counts once.
- The row triggers lock the batch after the order. Two postings of one order therefore never wait for each other in a circle.
- Batch and order rules are **deferred constraint triggers**: they judge the end of the transaction, as the engine
  judges the end of an action. A test must use `SET CONSTRAINTS ALL IMMEDIATE`, or commit.
- Units opened for one returned-goods source are added up across work orders under an advisory lock of the source.

Errors: SQLSTATE 23514 for a broken rule, 23001 for a change of history. Text: `constraint: REASON_OF_THE_ENGINE (detail)`.

## 5. Rules in the database

| Rule | Where |
|---|---|
| which entry moves which bucket (`book.MOVES`) | CHECK `ck_production_quantity_ledger_move` |
| no negative balance; no output without input, per route step (P07-INV-02, WIP-01) | `..._wip_balance_qty_nonneg`, `..._ledger_edge` |
| output not above plan, minus loss, plus approved replacement (INV-03, 15) | `..._ledger_ceiling`, `..._operation_replaced` |
| batches not above the order (INV-04) | `..._work_batch_order_quantity` |
| split and merge keep every unit (INV-06) | `production_batch_link_*` |
| one operation, one line without an approved split (INV-07) | `..._operation_one_line`, `..._link_line_split_approved` |
| decisions not above the submitted units; reversed once and whole (INV-09, 18) | `production_qc_disposition_*` |
| receipts not above the released units; sent-back units (INV-16, 17) | `production_fg_receipt_*`, `..._work_batch_sent_back`, `..._returned` |
| scrap on a branch names the place on the others | `..._ledger_withdrawn` |
| pins, lifecycles (`machines.EDGES`), closed and cancelled orders | `*_frozen`, `*_lifecycle`, `*_order_open` |

**Confirmed kits** (`production_work_order_kit`) are written while the order is DRAFT, in the transaction that releases it, by
the person who releases it (`..._kit_open_only`, `..._kit_content`): operations of the pinned OPC that name no part and are no
quality gate. A route step into more pieces than before needs a confirmed kit in front of it (`..._operation_route`).

**Unit and section of an operation are inputs.** `units_per_output`, `section_fork`, `section_branch` and the route steps are stored
per batch as the engine gives them. The database checks their form and that the steps agree with the pinned OPC, not how
they follow from the BOM. A corrected derivation needs no schema change.

## 6. Not checked by the database (the service must)

Order quantity against the serial and order line; multiplier against the BOM; a section that the route should have
but does not state; whether every kit the engine derives was confirmed (only steps into several pieces are checked); whether a batch or order status is the one its quantities give (only the lifecycle and closing are checked);
bundle quantities against the batch; a serial cancelled before release; `recorded_by` of an entry against its posting;
rights, line scope and separation of duties beyond the CHECKs "not the same person".

## 7. Part B (needs accepted PHASE_06)

`production_material_receipt` (with its batches), `production_material_consumption`, `production_material_return_request`, their
lifecycle, reason kind `MATERIAL_WASTE` in use, and "no open material return" in the closing check.
