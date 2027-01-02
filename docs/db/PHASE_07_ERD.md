# ERD - PHASE_07 production (07.2, work ahead)

Status: work ahead; PHASE_07 is not started, PHASE_06 is not accepted. To be merged into `ERD.md` at integration.
Source: `backend/platform_core/production/models.py` and the four migrations. Specification:
`docs/discovery/PHASE_07_DISCOVERY.md` sections 6 to 8 and 15.

## 1. Migrations

| File | Content | Reverse |
|---|---|---|
| `0700_phase07_schema` | 51 tables, CHECK, UNIQUE, indexes; on `platform_user` (PHASE_01) the kind DISPLAY and `ck_user_display_internal_only` (DEC-121), no row is rewritten | drops the tables; the earlier CHECK comes back |
| `0701_phase07_db_guards` | trigger functions `phase07_*`, triggers, composite foreign keys, conventional names | drops them; names go back |
| `0701` and the serial guard of 0020 | `identity_serial_guard` keeps every rule and gets one more step: ALLOCATED → IN_PRODUCTION, only when an activity exists on a batch of the serial | the exact text of 0020 comes back |
| `0702_phase07_rollback_guard` | the six decided reasons of a line stop (F-3, DEC-119), ACTIVE, `outside_operator_control` true except for `QUALITY_PROBLEM` (DEC-165, employer 2026-12-30); the five reasons of a pause (F-3, employer 2027-01-02), `outside_operator_control` NULL | removes the eleven while nobody touched them; **refused** (`PHASE07_ROLLBACK_REFUSED`) while any of the 51 tables has another row |
| `0703_phase07_matrix_v70` | matrix v7.0 (DEC-112): 44 permissions, 40 of them granted, eleven roles to 7.0; new TECHNICAL role `hall_display` with one right (DEC-121) | removes them; roles back to their version; **refused** (`PHASE07_MATRIX_ROLLBACK_REFUSED`) while an account of a hall screen exists or anybody ever held its role |

**The numbers are temporary.** To renumber: rename the four files, change the one dependency name in each, the first
dependency (now `0064`), `SCHEMA_MIGRATION_HEAD` in `engine/events.py`, the head in `event_catalogue.golden.json`, `BEFORE` in
`devtools/phase07_factories.py` and the `0064` step in `backend/scripts/db_roundtrip.sh`. Tests find the files by the part of the
name after the number.

**Databases that already applied 0700 to 0703** (REV-0971). Until the release these files are edited in place, and renumbering changes
applied names. Such a database is recreated, or taken back *with the old files* to the migration they were built on (0063 until 2027-01-02, 0064 since) before the new ones are used. Today only
scratch and test databases have them; none holds data to keep.

## 2. Diagram (main lines)

```mermaid
erDiagram
    identity_serial ||--o{ production_work_order : "one live order per serial"
    engineering_technical_package ||--o{ production_work_order : "pinned at release, with BOM and OPC"
    production_work_order ||--o{ production_work_order_separate_pair : "never the same piece"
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
    production_fg_receipt |o--o{ production_work_batch : "reversed receipt, its units settled"
    production_work_batch ||--o{ production_bundle : ""
    production_bundle ||--o{ production_bundle_label : "hash only"
    production_work_batch ||--o{ production_batch_transfer : "between lines"
    production_batch_transfer |o--o| production_batch_transfer : "counted again"
    production_shift_instance ||--o{ production_shift_handover : "snapshot"
    production_terminal_device ||--o{ production_offline_event : "as recorded"
    production_offline_event ||--o| production_offline_conflict : ""
    maintenance_order ||--o{ maintenance_spare_part_need : ""
    maintenance_instrument ||--o{ maintenance_calibration_record : ""
    maintenance_calibration_record ||--o{ maintenance_calibration_certificate : "later file"
```

## 3. Tables

| Group | Tables | Change after insert |
|---|---|---|
| Order | `production_work_order`, `production_work_order_separate_pair` | pins, quantity, serial fixed after DRAFT; status along its lifecycle. Pairs: none |
| Ledger | `production_posting`, `production_quantity_ledger`, `..._withdrawal` | none |
| Balance | `production_wip_balance` | by the ledger trigger only |
| Batch | `production_work_batch`, `production_batch_operation`, `production_batch_route_edge`, `production_batch_link` (none) | route rows only while `route_frozen` is false, used operations keep their multiplier |
| Line split | `production_line_split_request`, `..._share`, `..._operation` | decision once; lines none |
| Bundle | `production_bundle`, `production_bundle_label` | void once |
| Work | `production_activity`, `production_activity_participant` | state; end of a stretch once |
| Quality | `production_qc_submission`, `production_qc_disposition_entry`, `production_qc_disposition_reversal` | none |
| Rework, replacement | `production_rework_order`, `..._operation`, `production_replacement_request`, `..._scrap`, `..._allowance` | progress by trigger; decision once |
| Finished goods | `production_fg_receipt` | its reversal, once |
| Line and shift | `production_batch_transfer`, `production_shift_instance`, `..._target_revision`, `..._presence`, `..._handover`, `..._handover_line` | decision once, an accepted count between lines is sent back once and its first figures never change; the snapshot never |
| Master data (empty but the eleven decided reasons) | `production_reason_code`, `production_station`, `production_station_operation`, `production_terminal_device` | status, title |
| Stops, offline | `production_downtime`, `production_offline_event` (none), `production_offline_conflict` | status |
| Maintenance | `maintenance_order`, `maintenance_spare_part_need`, `maintenance_instrument`, `maintenance_calibration_record` (none), `maintenance_calibration_certificate` (none), `maintenance_posting` (none: the permanent key of a command that adds one of these rows, `record_id` without a foreign key, checked by a trigger) | status |

Nothing is ever deleted except lists that are only the current choice (`production_station_operation`,
`production_rework_order_operation` before the rework starts) and unused route steps while the route is open.

`source_id`, `disposition_id`, `qc_release_id` (PHASE_08), `receipt_id` and `reversal_id` (PHASE_08 / 09) are plain UUIDs with a column
comment: their tables do not exist yet.

## 4. How a quantity change is written

One database transaction, in this order: `production_posting` (locks the work order) - new batches, route rows,
`route_frozen` - links - submissions, rework orders, disposition reversals - ledger entries with their withdrawal and
disposition lines - replacement requests - receipts - statuses. An order that is CLOSED is reopened before its batches change.

- A posting takes entries only in the transaction that made it (`xact_id`), and its key counts once.
- **Lock order** (`production/locks.py`): the work orders, then all batches, each by ascending id. An INSERT follows it by itself: the
  posting locks the order, the ledger trigger the batch behind it. An **UPDATE does not**: PostgreSQL holds the updated row before any
  trigger runs. A command without a posting (route decision, line, status of a batch, cancelling) must therefore lock the order
  first, then the batch, then update. Otherwise it can end in `deadlock detected` against a posting; no data is damaged (REV-0968).
- The link of a split or merge comes before its entries or after them; conservation is judged at the link and again behind the last entry.
- Batch and order rules are **deferred constraint triggers**: they judge the end of the transaction, as the engine
  judges the end of an action. A test must use `SET CONSTRAINTS ALL IMMEDIATE`, or commit.
- Units opened for one returned-goods source are added up across work orders under an advisory lock of the source.
- `source_receipt_id` of a batch (RECEIPT_REVERSED) is the `receipt_id` of the mirror row, with a composite foreign key that also holds
  the source batch. The receipt row is not locked: all who write it or lean on it lock its batch first (race tests).

Errors: SQLSTATE 23514 for a broken rule, 23001 for a change of history. Text: `constraint: REASON_OF_THE_ENGINE (detail)`.

## 5. Rules in the database

| Rule | Where |
|---|---|
| which entry moves which bucket (`book.MOVES`) | CHECK `ck_production_quantity_ledger_move` |
| no negative balance; no output without input, per route step (P07-INV-02, WIP-01) | `..._wip_balance_qty_nonneg`, `..._ledger_edge` |
| output not above plan, minus loss, plus approved replacement (INV-03, 15) | `..._ledger_ceiling`, `..._operation_replaced` |
| batches not above the order (INV-04) | `..._work_batch_order_quantity` |
| split and merge keep every unit (INV-06), judged at the link and behind the last entry | `production_batch_link_*` |
| one operation, one line without an approved split (INV-07) | `..._operation_one_line`, `..._line_split_request_quantity`, `..._link_line_split_approved` |
| work stands on the line of its operation; the line stays while work is open | `..._activity_line`, `..._operation_open_work` |
| person-time once per person and activity, inside the activity | `ex_..._participant_time`, `..._activity_time_inside` |
| no output on closed work; no batch cancelled under open work | `..._ledger_activity_open`, `..._cancelled_idle` |
| an applied offline quantity has one posting of its own; the resolver is not the author (INV-14) | `..._offline_event_posted`, `..._offline_posting_*`, `..._offline_conflict_*` |
| decisions not above the submitted units; reversed once and whole (INV-09, 18) | `production_qc_disposition_*` |
| an order that is short closes with a reason, also when goods of a reversed receipt ended as scrap (DEC-146; `phase07_lost_after_receipt`) | `ck_production_work_order_short_reason` |
| receipts and settled units not above the finished and released ones; sent-back units (INV-16, 17) | `production_fg_receipt_*`, `..._work_batch_sent_back`, `..._returned` |
| settled units: a reversed receipt of the source batch, not above it, its release in force and not received again | `..._work_batch_source_receipt`, `..._work_batch_settled_*` |
| scrap on a branch names the place on the others | `..._ledger_withdrawn` |
| a shift is opened on its own calendar day (Asia/Tehran), once per line, day and shift; a WITHDRAWN one does not count (partial unique) | `ck_..._shift_instance_today`, `uq_production_shift_instance` |
| no order is released and no work on a STANDARD batch starts while the serial is CANCELLED (REV-1016) | `phase07_work_order_guard` (`ck_production_work_order_serial`), `phase07_activity_guard` (`ck_production_activity_serial`) |
| an accepted count between lines changes only by being sent back, its first figures never; a new count names one that was sent back, of the same order and lines (DEC-158); at most the count and what earlier ones sent back left there goes back (REV-1216); how much is unused is a rule of the services | `phase07_transfer_guard` |
| a stop recorded after its day (DEC-159) carries its reason for good, lies in the past and over no recorded stop of its line, and a machine stop it names ran in its time (REV-1217), asked again when a stop that still ran gets its end (REV-1941, `trg_production_downtime_late_end`), unless that machine was released before it or its stop cancelled (REV-2102); judged at the commit; who may, and which day has ended, are rules of the services | `phase07_late_downtime` |
| only a finished late stop is voided, once, with who, when and why; its first entry stays (DEC-164) | `phase07_void_guard`, `ck_production_downtime_voided`; `TERMINAL_WHEN` |
| a shift is withdrawn on its day, by who opened it, while no target, presence or handover hangs on it and no handover of the line was decided since (REV-1001) | `phase07_shift_withdraw_guard` |
| the supervisor of a shift changes only while a handover waits for him, with whom, who, when and why, never to who handed over, and nothing else changes with him; this alone still changes a CLOSED shift (DEC-161) | `phase07_supervisor_guard`, `ck_..._shift_instance_replaced`, `..._replaced_by_other`; `TERMINAL_WHEN` |
| one handover per line and shift; decided by the supervisor of the first shift opened on the line for a **later day**, never on the day of the shift itself; same person only with the marker | `uq_..._shift_handover_one`, `..._shift_handover_receiver`, `..._shift_handover_same_person` |
| no maintenance order for a RETIRED machine or a cancelled stop, none ends before it was opened, no part need on an ended one (DEC-124) | `phase07_maintenance_order_guard`, `ck_maintenance_order_closed_after_opened`, `..._spare_part_need_open_only` |
| no calibration ahead of time (Asia/Tehran) or for a RETIRED instrument; the key of a command names the row it added | `phase07_calibration_guard`, `..._calibration_record_open_only`, `phase07_maintenance_posting_guard` |
| a later certificate is a new document of its calibration, brought by the person who attaches it; one, unless the scan rejected it (N7-13b) | `phase07_certificate_guard` (`ck_maintenance_calibration_certificate_once`, `..._own`), locks the instrument |
| a reason names who proposed it or the decision it comes from; only the latter may leave `outside_operator_control` open | `ck_production_reason_code_source` |
| the account of the hall screen (DEC-121), on tables of PHASE_01 and 05: stays a screen; its role is its own and holds one right; no position, no roster member, no task | `ck_user_display_internal_only`, `ck_user_display_fixed`, `ck_role_assignment_display`, `ck_role_permission_display`, `ck_position_assignment_person`, `ck_workforce_member_person`, `ck_work_task_person` |
| pins, lifecycles (`machines.EDGES`), closed and cancelled orders | `*_frozen`, `*_lifecycle`, `*_order_open` |

**Separate pairs** (`production_work_order_separate_pair`): "from these two operations on, the two sides never work on the same physical
piece". Written while the order is DRAFT, in the transaction that releases it, by the person who releases it; once per pair, the smaller
id first. The database asks only that both operations belong to the pinned OPC. It does **not** ask that they are parallel: a `PIECES`
line names an operation and a later one, possibly a gate, where its pieces come together. Whether the pairs are complete is checked by the
engine (`check_release_confirmed`, `require_separate_pieces`), called by the release service and by every batch.

**Two lines (P07-INV-07).** Counted per operation: the live STANDARD batches (not MERGED or CANCELLED, finished ones included) with their
line. One line needs nothing. With more, **one** APPROVED request must name the operation and hold every line, and what is planned on
a line is at most its share. Two approvals do not add up. The shares together are not above the order. Checked at the end of the
transaction, when a line, a planned quantity (split, merge) or a skipped operation changes.
*Replaced scrap does not count against a share:* the share is the planned quantity, and a replaced unit takes the place of a scrapped
one. It has its own approval (DEC-115).

**Work and line.** A start or resume needs an operation with a line; a station, if given, stands on that line. An operation without a line
is refused, not filled in: `assignBatchLine` is a separate, audited command. This also holds for returned goods, which are not
counted for P07-INV-07.

**The line of a used operation (REV-0992).** While an operation holds units its line is never cleared and changes only to a line that an
APPROVED line split of the order names for this operation. Otherwise the place of finished work would be lost and the next batch
could take another line without approval. An operation without a line may still get one.

**Closed work.** An entry may name a CLOSED activity only as a REVERSAL, or in a posting marked `captured_offline` (made before the end, came
in later, or decided from the queue). A service that posts and closes in one transaction posts first.

**Offline.** APPLIED output or scrap names a posting of the same transaction, marked `captured_offline`, that holds the quantity of this
activity; a posting serves one event or one conflict. PAUSE, RESUME and CLOSE name none.

**Unit and section of an operation are inputs.** `units_per_output`, `section_fork`, `section_branch` and the route steps are stored
per batch as the engine gives them. The database checks their form and that the steps agree with the pinned OPC, not how
they follow from the BOM. A corrected derivation needs no schema change.

## 6. Not checked by the database (the service must)

Order quantity against the serial and order line; multiplier against the BOM; a section that the route should have
but does not state; whether the confirmed separate pairs are complete; whether a batch or order status is the one its quantities give (only the lifecycle and closing are checked);
bundle quantities against the batch; the quantity in the payload of an offline event against its posting; overlap of one person in two
activities (`overlap_flag`, a flag for review and never a refusal, P07-C-21); output on PAUSED work; lock order of commands without a posting; a serial cancelled before release; `recorded_by` of an entry against its posting;
rights, line scope and separation of duties beyond the CHECKs "not the same person".

## 7. Personal data (S3)

| Table | Columns | Who may read (07.4) |
|---|---|---|
| `production_activity_participant` | `member_id`, `from_at`, `to_at` | operator his own, supervisor his own line, production manager: the holders of `production.activity.read`; in the figures of `production.performance.read` also management. Nobody else, no totals per person |
| `production_shift_presence` | `member_id`, `present` | supervisor his own line, production manager (`production.shift.manage`): the answer of `recordShiftPresence`. The event names nobody, the audit names the people and never the answer |

These are the raw data behind `production.performance.read` (S3; DEC-120 (c) APPROVED, 2026-12-23: the person, the supervisor of the line,
the production manager and management; no ranking, no export, no link to pay). `production.activity.read` carries no mark, so the people
of an activity are shown only to the holder of the line and to the person himself. **How long both tables are kept is not
decided**; nothing is deleted, and the append-only audit therefore holds no presence. **The read-only database role sees both
tables**: it is for technical staff, not for reports about people.

## 8. Part B: material (PHASE_06 accepted 2026-12-30)

In the same four migrations. The only foreign keys of PHASE_07 to the warehouse are `stock_ledger_entry_id` and `posted_entry_id`, both to
`warehouse_stock_ledger`; that ledger is read and never written.

| Table | Written | Rules in the database (`0701`, `MATERIAL_SQL`) |
|---|---|---|
| `production_material_receipt` | PENDING by the event; counted once, changed only by a correction | one row per ISSUE entry and only for its serial (`ck_production_material_receipt_issue`); who issued does not count (`_other`); ACCEPTED exactly when counted = issued (`_difference`); a counted delivery names a batch (deferred); a count changes only to what its newest correction says (`_corrected`) and never below what was used, asked or sent back (`_lowered`); no delete |
| `production_material_count_correction` | append-only | numbered from 1 without a gap, starts from the count in force (`_before`), applied in its transaction (`_applied`), not by who issued (`_other`), order not closed (`_open`). The rule itself is asked and not approved; the service refuses it |
| `production_material_receipt_batch` | append-only | live batch of the same serial |
| `production_measured_material` | ACTIVE → RETIRED | one ACTIVE row per item; group LEATHER, LINING or UPPER; empty after the migration |
| `production_material_consumption` | append-only, one posting each | item ACTIVE in the list above; delivery counted and named for the batch, its split and merge sources included; WASTE exactly with a `MATERIAL_WASTE` reason; not more than `phase07_material_left`; one mirror per entry |
| `production_material_return_request` | OPEN → POSTED, CANCELLED | not more than is left; POSTED with one RETURN entry of the same serial, lot, form and quantity, each entry once; no delete |

The balance is `phase07_material_pool(serial, lot)`: every ISSUE entry with what was issued, is usable (the smaller of issued and
counted, 0 before the count), used, asked back, answered, and `gone`. A RETURN without a request first takes the part that was
issued before it and never came, `gone` (the same quantity first, then counted short, then not counted); the rest is `lot_back`,
taken from the floor. `phase07_material_left` is the smaller of the balance of the delivery and that of its lot.
`phase07_material_count_status` says WAITS, COUNTED, WENT_BACK or ORDER_CLOSED. `occurred_at` of the ledger orders the entries: the
warehouse sets it itself when it writes.

`phase07_check_order` refuses to close an order with an OPEN return request. That no delivery waits for its count is checked by
the service only (a switch, `MaterialRules.uncounted_stops_closing`).
