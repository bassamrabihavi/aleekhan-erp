# PHASE_09 / part A — integration notes (09.2 database: §1 – §9; 09.3 engine: §10 – §14; 09.4 API: §15 – §18)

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
2. `dependencies`: 0900 → the head at that time (now `0811_phase08_matrix_v82`), 0901 → 0900, 0902 → 0901.
   If another branch (PHASE_07, PHASE_08) also adds a migration after 0059, Django reports two leaves until 0900 is re-pointed.
3. `backend/platform_core/tests/phase09_names.py`: `CORE`, `GUARDS`, `ROLLBACK_GUARD` (`BEFORE` follows from the dependency). All tests read these.
4. `backend/platform_core/engine/events.py` `SCHEMA_MIGRATION_HEAD` and `tests/golden/event_catalogue.golden.json`: the new name of 0902,
   or of whatever is the last migration then. `docs/integration/EVENT_CATALOGUE.md` line 10 still names 0059; it is a shared text and was not edited.
5. The head in `test_phase03/04/05/06_migrations.py` and `test_phase06_matrix.py` is `phase09_names.HEAD`. PHASE_08 has its own
   `phase08_names.HEAD` in the same lines: keep the one that is last.
6. `backend/scripts/db_roundtrip.sh` reads the migration before 0900 from its dependency; nothing to change.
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
2. The contract has no operation to correct an ENTERED document. CONFLICT is set by an entry with other content (DEC-148).
   (09.3: see §14.1.)
3. `updateFgLocation` in the contract accepts ACTIVE; the database refuses it for a retired location.
4. `cancel_reason` (document, shipment), `reopen_reason` and `document_matched_by/at` (shipment) are not in the table of §5 or in the
   contract. They are needed to prove the reason and the second person per shipment.

## 10. The engine of 09.3 part A
`backend/platform_core/dispatch/`: `commands.py` (how a command runs), `refusals.py`, `inputs.py`, `services/{locations,documents,shipments,reads}.py`.
Nine commands and seven reads of the contract; `commands.PERMISSION` lists them. **No permission is seeded**, so every call answers 403 in the product.
- A command: permission → audit chain lock → idempotency claim over all arguments → row locks → `If-Match` → rules → audit row and event →
  stored answer, all in one transaction. A refusal writes nothing and keeps its key free.
- `Command.create` and `Command.update` are the only places that write a row, so `updated_by` is always there (REV-0948). A test reads the
  source for it, another one every UPDATE that runs. The lines of a DRAFT are the only rows removed; the header is written first and names the person.
- `Command.lock_all` locks rows of one kind in id order; a step backwards in `LOCK_RANK` is a programming error.
- `DB_RULES` turns the rule names of the 0901 guards into contract reasons. A test fails when a guard gets a new rule name that is neither
  mapped nor named there as unreachable.

## 11. What part B must change in the engine
1. `PART_A_STATES`: open PICKED and later. `reopen_shipment_draft` and `cancel_shipment` free the picks first.
2. `phase09_serial_planned` is the one definition of the planned quantity; the engine calls it. Changing it (§6.2) changes the engine.
   `_check_match` and `_write_lines` compare with the ordered quantity minus that sum.
3. `update_location`: refuse the retirement while the location holds stock.
4. `LOCK_RANK`: batch, QC release, deviation permit and balance come **after** the document line for a departure (INV-09-05) and in the order of
   INV-09-13 for a receipt. Both fit: batch < QC release < permit < balance, all above 40.
5. `reads.py`: fill what `not_available` and `not_checked` name today, then remove the two keys. `eligible` is the constant `False`.
   Use `rules.serial_quantities` and `rules.dispatch_refusals`.
6. `rules.SHIPMENT_MACHINE` has DEC-019 as gate of pick and departure; `Command.step` does not ask for it, because no gated step is open in part A.
7. Nothing to do for "document in use": `cancel_sales_document` counts every shipment state but DRAFT and CANCELLED already.

## 12. What 09.4 (API) must know
- A command returns `Outcome` (id, state, version, warnings, `unchanged`, `replayed`). The body comes from the read view. `enterSalesDocument`: 200 when
  `unchanged`, else 201. `warnings`: `SIMILAR_NUMBER`, `NUMBER_OF_CANCELLED_DOCUMENT`; both kinds of record are in `similar_document_ids`.
- Pass `expected_version=None` when `If-Match` is missing: the engine answers 428. The engine stores the HTTP key under a derived id, so the API layer
  may keep the same key for its own response.
- Lists: put the cursor on `query_*`, then call `*_views` for the page. The orders are `(-created_at, id)`, locations `(code, id)`. The contract allows 200
  items, `limit` here at most 100 as in `api/pagination.py`.
- The views have keys that the contract does not know: `not_available` (shipment line, commitment), `not_checked` (eligibility), and in a commitment
  `planned_qty` and a top-level `ordered_qty` (contract: inside `quantities`). The contract
  requires `quantities`, `dispatchable_qty`, `picks`, `received_qty` … as numbers. **Do not fill them with 0.** Either route these three operations
  only after part B, or add the keys to the fragment and make the fields nullable.
- `row_version` of a document does not rise when a second shipment draws from it: do not answer 304 from it.
- The fragment needs five more reasons that the other modules use as well: `REQUIRED`, `INVALID`, `CODE_ALREADY_EXISTS` (400), `STATE_NOT_ALLOWED` (409),
  `APPROVER_IS_MAKER` (403, who entered the document tries to match it).
- An unknown customer, serial or document line in a body is 404, as in PHASE_02. A serial of another customer in a plan is `INVALID`; in a document or a
  match it is `DOCUMENT_SERIAL_MISMATCH`.
- `updateShipment` with `lines` replaces all lines; they get new ids. The contract cannot clear `planned_date`, so the engine cannot either.

## 13. Texts for the shared registers (09.3)
- `docs/integration/EVENT_CATALOGUE.md`, new section "PHASE_09, part A": `fg.location.created | updated | retired` (id, kind, status);
  `dispatch.sales_document.entered | matched | conflicted | cancelled` and `dispatch.shipment.created | updated | document_matched | reopened | cancelled` (id, customer_id,
  state). None moves stock. DISCOVERY §7.5 names none of the eleven, because it lists only what part B sends; they follow from
  "every write has an audit row and an event" (INV-09-08).
- `docs/engine/ERROR_CODES.md`: the reasons of `dispatch/refusals.py` with the codes of the fragment.
- `CHANGELOG.md`: "09.3 Engine, part A (work-ahead): nine commands and seven reads for locations, sales documents and shipment plans; 12 event types.
  No migration, permission or route."
- Permission matrix at the seed: `fg.location.manage`, `fg.stock.read`, `dispatch.document.enter`, `dispatch.shipment.plan`,
  `dispatch.shipment.match_document`, `dispatch.shipment.read`, planned roles in the fragment. Whoever enters documents must not be the only one who matches.

## 14. Strict readings and open points of 09.3
1. **Other content under a known number** (DEC-148 option (a), APPROVED by the employer, card 2026-12-24 04:38 UTC; applied by default since 2026-12-23 21:00 UTC): refused with 409
   `ERP_DOCUMENT_CONFLICT`, and the first document goes to CONFLICT, also when it is MATCHED. It is not matched any more and the eligibility check
   names it. Way out: take matched shipments back to DRAFT, cancel the document, enter the right content. The audit row keeps the refused content
   (ids and quantities); event `dispatch.sales_document.conflicted`. The engine **returns** this refusal (`Outcome.refusal`), it does not raise it,
   because the state change has to stay. Option (b) = replace the block after `before = doc.state` in `_repeat` by the `refuse` line.
   Known cost: one typing error stops a right document until it is cancelled and entered again.
   **Part B:** a departure must refuse a document in CONFLICT.
2. An identical repeat writes no audit row and no event (contract: "nothing was added"); only its answer is kept for the key.
3. A plan is allowed while the order is on hold or not released: §7.1 asks for no more than the quantity. The eligibility check shows it.
4. Whoever may enter documents may cancel any of them, also one entered by somebody else (contract; the database allows it).
5. A person with both roles can plan and match one shipment. Only the author of the document is excluded.
6. Audit rows have ids and states; those of a shipment also its planned date and lines before and after (line, serial, document line, quantity; REV-0950, REV-0957), those of a location its code and name, because
   the way back to DRAFT and a changed DRAFT remove them from the tables. Events have ids and states only.
7. `shipment_no` is an interim text `SH-<Jalali year>-<10 hex>`; the format was not asked.
8. A location code is stored in capital letters, as in PHASE_06.
9. A number of a sales document that is similar to a **cancelled** one gives no warning, only exactly the same number does.
10. `run`, `canonical` and the locks do the same as `quality/commands.py` of PHASE_08 (not on this branch). One shared helper after the merge.

## 15. The API of 09.4 part A
`backend/platform_core/api/phase09/` (`common.py`, `bodies.py`, `views.py`, `urls.py`), included in `api/urls.py`: the 16 operations of
`dispatch.commands.PERMISSION` on 12 paths. **Every call is 403 in the product**, because no permission is seeded. No migration, no change of a rule.
- A command runs inside the shared `write` (`api/phase03/common.py`): record, audit row, event, the engine's own answer and the HTTP answer commit together.
- The body is the view of the engine. A writer gets it also without the read permission.
- In `docs/api/planned/phase-09.yaml` the 12 paths have `x-aleekhan-status: routed`; the other 30 stay `planned`. Changed schemas:
  `ShipmentLine` and `OpenCommitment` (either all values of part B, or `not_available`; one of the two is required), `OpenCommitment` also `ordered_qty`
  and `planned_qty`, `EligibilityResult` (`not_checked`, `findings` up to 2000, because 200 lines can have several findings each), `SalesDocument`
  (`warnings`), `FgRefusalReason` (five reasons). Answers with one record have an `ETag`.
- `ShipmentLine` is shared with four operations of part B (pick, departure, customer receipt, reconcile). Their operation objects are unchanged.

## 16. What part B and the merge must change in the API
1. When part B fills the values: give the fields, stop sending `not_available`, then remove it and the `oneOf` from the two schemas and make the fields required.
   `OpenCommitment.ordered_qty` is then also in `quantities`.
2. Merge of the fragment into `openapi-draft.yaml`: remove `x-aleekhan-status` and `x-aleekhan-step` of the routed paths; keep them for the planned ones. Then
   delete `phase09_fragment`, `spec_with_phase09` and `phase09_paths` in `tests/openapi_contract.py` and the lines "09.4 part A" in
   `test_route_parity_with_openapi`. `CONTRACT_VERSION` in `api/views.py` and `info.version` go up together.
3. With the permission seed: `test_in_the_product_every_operation_is_403` and the seed of `phase09_world` are replaced by the matrix test, as in PHASE_06.

## 17. Texts for the shared registers (09.4)
- `docs/api/API_RUNTIME.md`: "PHASE_09, part A (work-ahead): 16 operations under `/fg/locations` and `/dispatch/…`; closed (403) until the matrix is seeded.
  `getSalesDocument` is never 304: `drawn_qty` can change while the `ETag` stays."
- `docs/engine/ERROR_CODES.md`: as in §13; new over HTTP is nothing. Codes of the body check (`UNKNOWN_FIELD`, `INVALID_UUID`, `OUT_OF_RANGE` …) are the shared ones.
- `docs/integration/EVENT_CATALOGUE.md`: no new event. New audit action `dispatch.sales_document.repeat` (scope `effect: none`), see §18.2.
- `CHANGELOG.md`: "09.4 API, part A (work-ahead): nine commands and seven reads for locations, sales documents and shipment plans. No migration, no permission."

## 18. Strict readings and open points of 09.4
1. A **missing** `Idempotency-Key` is 428 `IDEMPOTENCY_KEY_REQUIRED`, as in the whole API and in the fragment; a malformed one is 400.
2. An identical repeat of `enterSalesDocument` writes one audit row (`…repeat`, no event) over HTTP. The engine alone writes none (§14.2), but the shared write
   demands that every accepted write is audited.
3. A refusal of the engine is the stored answer of its key for 24 hours (REV-0012), unlike in the engine itself, which keeps the key free. A refusal before it (headers, scope, shape of the body) does not use the key (REV-1915). After a refusal the client sends a new key.
   `If-Match` is not part of the compared content: the same key with another version gives the stored answer.
4. The version of a document does not rise when a further shipment draws from it, so `If-Match` of `cancelSalesDocument` does not notice that. The rule
   `SALES_DOCUMENT_IN_USE` does.
5. `warnings` stands only in the answer of `enterSalesDocument`; a read gives `similar_document_ids`.
6. Text with NUL or a lone surrogate is 400 before the shared write. The other modules do not check this: there a lone surrogate reaches the request hash,
   which cannot encode it. Tried once with `createWarehouseLocation` (PHASE_06): 500. Not changed here; one check in the shared body reader would do for all.
7. What happens to the first document when its number comes again with other content is asked (§14.1). Today: 409, nothing written, the first stays as it is.

## 19. After the review of 09.4 (REV-0955 – 0959)
- Fixed: 0955 (no upper limit for totals in the contract), 0957 (planned date and location name in the audit row), 0959 (letters without ink).
- 0956 is shared code and older than this phase: a NUL in a list cursor and JSON nested very deep give 500. For the PHASE_06 thread, with the lone surrogate.
- 0958 stays for part B: decide whether the version of a sales document rises when `drawn_qty` changes. Until then no 304 for it.
- For 09.5: a 412 is stored under its key too. After a reload the client must send a **new** `Idempotency-Key`.

## 20. Rights for the calls into PHASE_07 (agreed 2026-12-23, their commit 4407f21)
Part B connects `production/ports.py` `FinishedGoodsPort` with `ReceiptRights(receive="fg.receipt.post", reverse="fg.receipt.return")`.
- `apply_fg_receipt` needs `fg.receipt.post` and `production.batch.read`; `reverse_fg_receipt` needs `fg.receipt.return` and `production.batch.read`.
- `closeReturn` calls `apply_fg_receipt` only for a return of origin RECEIPT_ENTRY_ERROR. Then the person needs `fg.receipt.post` as well as
  `dispatch.return.receive`; the warehouse officer is planned for both. Check it before anything is written and answer 403.
- PHASE_07 changed 0700, 0701 and 0703: recreate the test databases after the merge.

## 21. The UI of 09.5 part A (page 27)
- Route `/dispatch/shipments` (and `/dispatch/shipments/{id}`): `pages/DispatchPage.tsx`, `pages/dispatchDialogs.tsx`, `api/phase09.ts`,
  `lib/queries09.ts`, `lib/labels09.ts`, `styles/phase09.css`. Page 26 is part B; the finished-goods locations are a panel below page 27.
- Idempotency: `useCommand9` keeps the key only while the outcome is unknown (no answer, 5xx, unreadable answer, `IDEMPOTENCY_IN_PROGRESS`) and drops it after
  every stored answer, a refusal and a 412 included. The key belongs to method, path and content and outlives the dialog, but not the page.
- What the API names in `not_available` or `not_checked` is listed by name with the reason. The page never says that a shipment may go.
- The page needs `dispatch.shipment.read`. The locations panel needs `fg.stock.read`; every action needs its own permission and is otherwise disabled with a reason.
- Tests: `src/phase09.test.tsx`, `e2e/phase09-reasons.vitest.ts` (texts against the backend source), `e2e/phase09.spec.ts` (real backend).

## 22. What part B must change in the UI
1. `api/phase09.ts` requires `not_available`. Give the fields their types and remove that check in the same change as §16.1, or page 27 reports a contract error.
2. Replace the disabled parts by real ones: four KPIs, the steps «تأیید موجودی», «تحویل فروش», «ارسال», «تأیید مشتری», the five later actions of the dialog, the
   event history. Then remove their texts from `LATER9` and add the states to `REACHABLE_STATES`.
3. Page 26: turn on chip 26 in `ProductionChips` and move the locations panel there.
4. With the permission seed, the first test of `e2e/phase09.spec.ts` (nobody has access) and `seedPermissions9` go; `seedPermissions9` fails on purpose then.

## 23. Texts for the shared registers (09.5)
- `docs/discovery/MOCK_UI_BINDING.md`, page 27: "part A bound (work-ahead): list, plan, sales issue, match, back to draft, cancel, eligibility, locations. KPIs,
  picking, departure, customer receipt, return, closeout: «در دست ساخت». «صدور فاکتور» and «افزودن نمونه» are not built."
- `CHANGELOG.md`: "09.5 UI, part A (work-ahead): page 27 up to «حواله تطبیق شد». Closed for everybody until the PHASE_09 permissions are seeded."

## 24. Strict readings and open points of 09.5 part A
1. The grade of a shipment line is shown as «معلوم نیست», also when the order has a grade: the real grade comes with the picking.
2. The search field looks in the loaded page of the list only and says so; the API has no text search. State, serial and customer are filtered by the server.
3. The own sales issue stays selectable in the match dialog, with a warning. The server refuses it (`APPROVER_IS_MAKER`).
4. `planned_date` can be changed but not cleared, because the API cannot clear it. The form says so.
5. Customer names need `identity.customer.read`. The warehouse officer of the planned roles does not have it and sees a short id. To decide with the matrix.
6. After an answer was lost, planning exactly the same lines again repeats the first plan (same key) and does not make a second one.
7. The same number with other content (DEC-148, §14.1): nothing is entered and the first document is stopped. The page says so.

## 25. After the review of 09.5 part A (REV-0960 – 0966)
- 0960: customer, serials and their owner are checked **before** a known number is judged. Content that could never be entered stops nothing.
- 0961: contract change: a shipment line has `document_state` (state of its document now, null without a link). A matched shipment whose document is
  stopped shows «حواله متوقف است» in the list, step, pre-check and dialog. The alerts put that finding first and count what they leave out.
- 0962: an answer with `Idempotent-Replayed` is shown as "nothing new was written". The key is dropped then, so the next attempt is a real one.
- 0963: when the first document was cancelled during the wait for its lock, the number is searched again.
- 0964: the line number of a document is never suggested. The conflict refusal has its own heading.
- 0965: «لغو» is in sight at 1440. The search takes Persian digits and says what it searches. At 390 the shipment list still scrolls inside its box,
  because the box has the height of the mockup; the heading now gives the number of rows.
- Still open for part B or the permission matrix: the page does not show who stopped a document and what was different (only the audit log has it), and further
  different entries for a stopped document leave no content there.
- Shared, harmless: the `$` in the shared body check lets a newline at the end of `fiscal_year` pass; the engine checks it again.

## 26. Merge of PHASE_07 and PHASE_08 (2026-12-23, their branch `claude/project-thread-30sdj2` at 6190f9e, which holds PHASE_06 at 0604ec9 and PHASE_07 at 29db7d5)
- Order of the migrations now: 0700 – 0703, 0800 – 0806, 0900 – 0902. The three migration tests of PHASE_07 and PHASE_08 that name the last migration read
  `phase09_names.HEAD`; one PHASE_08 test now migrates forward again at its end, because our empty tables above it are reversed first.
- `tests/openapi_contract.py` keeps both ways of a contract ahead of its phase: `work_ahead_*` (PHASE_08) and `phase09_*`. One way is enough after the numbering.
- **Do not build on `quality_release_record` yet.** Its review said REWORK (PHASE_08, 2026-12-23 22:22 UTC). Name and UUID key stay, the guards change.
- What PHASE_08 announced for part B:
  1. A release named by a return, a permit use or a blocked-goods decision can no longer be withdrawn or corrected.
  2. For now a return count above the quantity of its notice is refused. `receiveReturn` has to refuse it first, with its own reason.
  3. One receipt has at most one return of a wrong receipt (we have `RECEIPT_ALREADY_RETURNED`).
  4. Booking a permit at the departure compares it again with the grade that the order requires at that moment.
  5. Our duty under the lock of the release: its state is ACTIVE, and the quantity to receive is within `receivable_quantity` of `release_facts(...)`
     (`quality/services/releases.py`). The sum "received + `closed_for_receipt_quantity` ≤ released" is not enough: returned, blocked and shipped pieces count too.
  6. Only PHASE_09 can refuse two cases: a departure without a permit use when the grade is lower than ordered, and taking back a receipt after its goods
     were shipped.
- Second review of the release tables: REWORK again (PHASE_08, 2026-12-24 04:33 UTC), one new finding, being fixed. 0803 – 0805 were changed in place after
  6190f9e and 0805 will change once more, so the test databases must be created again after the next merge. 0806 stays the last one.
- Known failing test that came with the merge and is not ours: `test_phase06_matrix.py::test_withheld_permissions_are_exactly_…`. DEC-015 is APPROVED since
  2026-12-23, and the test in 0604ec9 still expects it open. PHASE_06 has corrected it on its branch (matrix v6.1, migration 0060); it goes with the next merge of
  that branch.
- Not in the first merge (6190f9e): PHASE_07 at 3167dac (its HTTP API reviewed, PHASE_06 up to 0060 merged, 0700 depends on 0060; test databases must be created again). It comes
  with the next merge, together with the corrected release table of PHASE_08.
- REV-0956 is fixed by PHASE_06 at 7a48187 in the shared code (`api/parsers.py`, `decode_cursor`; PHASE_06, 2026-12-23 23:18 UTC). After the merge that brings
  it, our own `_refuse_unstorable_text` can go, once our API tests for those inputs pass without it (400 `VALIDATION_FAILED`, `INVALID_CURSOR`).
- PHASE_06 at 6161e15 or later (0061 was changed in place there; 2026-12-24): last migration 0061 (matrix v6.2), contract 0.20.0-draft, DEC-148 logged as APPROVED. With the next merge, check every
  place that names 0059 or 0060 as the last PHASE_06 migration.
- **Second merge, 2026-12-24:** PHASE_08 at d1b113c (its third review of the release tables: PASS, advisory), with PHASE_06 up to 0060 (b48baad) and PHASE_07 at
  1382cc0. PHASE_07 and PHASE_08 describe their contract ahead of the start in `WORK_AHEAD` (`tests/openapi_contract.py`); ours keeps its own functions, because
  its `$ref`s need the shared contract. One guard in 0805 will still change (a decision whose booking Production has reversed is refused); names, keys and columns stay.
- Two more duties of part B: book a permit use for every shipped piece of a release that names a permit, also when the order does not need it any more
  (technical choice of PHASE_08); refuse to take back a receipt whose goods wait in a counted return.

- **Third merge, 2026-12-24:** PHASE_08 at 2a8262d (engine of the product part, reviewed: PASS, advisory; new last migration 0807). 0900 depends on 0807 now. Quality is
  connected to `production.ports` at start-up. What we call and what PHASE_08 expects of us: its notes section 31. Only received goods can be blocked now.

## 27. Part B1 of 09.2: the stock side of finished goods, database only (2026-12-24)
**What exists.** Migrations 0903 (six tables), 0904 (16 functions and their triggers), 0905 (rollback guard; seeds nothing). Models `dispatch/stock_models.py`,
builders `devtools/phase09_factories.py` (`receive`, `move`, `counted`, `approve_count`, `seed_fg_stock`), tests `test_phase09_stock_schema.py`,
`test_phase09_stock_races.py`, `test_phase09_migrations.py`. No engine, API, permission or event. In §2 the renumbering now covers 0900 – 0908 (§28).

ERD text:
> ```
> fg_receipt (receipt_no UNIQUE; id = receipt id of Production; -> quality_release_record, identity_serial, production_work_batch,
>     fg_location; never changes, the Rahkaran number is added once)
> fg_receipt_discrepancy -> quality_release_record (one OPEN per release; OPEN -> RESOLVED)
> fg_count (count_no UNIQUE; -> fg_location; OPEN -> SUBMITTED -> APPROVED | REJECTED; since 0911 OPEN -> CANCELLED, §43)
>     1-N fg_count_line -> quality_release_record (UNIQUE per count), -> identity_serial
> fg_stock_ledger (append-only; -> quality_release_record NULL, from / to fg_location, fg_receipt, fg_count_line,
>     dispatch_shipment_line, quality_blocked_goods_disposition)
> fg_stock_balance (UNIQUE quality_release_record + fg_location; written only by the ledger trigger)
> ```

**Order of a receipt, for the engine.** One transaction, READ COMMITTED:
1. Lock work order, batch, then the QC release (`release_facts`). Choose the receipt id.
2. `apply_fg_receipt` with that id. This is the order of the contract in `production/interfaces.py`: it is called before the caller locks stock rows.
3. INSERT `fg_receipt` with the same id. The guard proves Production's row: same release, batch, submission, decision and quantity, not reversed, and written by
   this very transaction (`production_posting.xact_id`). INV-09-13 is therefore proved in the database, not only asked at commit.
4. INSERT the RECEIPT entry; the balance follows by trigger.
5. If `final_count` is true and `phase08_receivable` is still > 0: INSERT the discrepancy, unless one is OPEN.

At commit the database checks the entry, that Production did not take the receipt back meanwhile, and the discrepancy.
Because Production's row is there first, `phase08_receivable` has already subtracted this receipt when our guard runs. The guard therefore uses the parts of
`phase08_record_balance` ("received" contains the receipt, "gone" does not) instead of subtracting it twice; a test pins that both give the same limit. **If PHASE_08
changes `phase08_receivable`, `phase09_receipt_guard` changes with it.** The second limit is our own ledger: `phase09_entered` + quantity ≤ released − closed for receipt.

**Not provable from our side** (both need a trigger on a table of PHASE_07; asked of PHASE_07: a guard, or a check in its reconciliation run):
- a receipt that Production books without a row of ours. Only the engine calls `apply_fg_receipt`;
- a receipt that Production takes back (`reverse_fg_receipt`) without a return of ours. The books then differ. What we can do is refuse the next step (REV-0975): nothing of
  that release is picked or leaves (`ck_dispatch_pick_receipt_stands`), and the receipt is not sent back afterwards (`ck_dispatch_return_reversed_alone`). There is no
  command that repairs it.

**Chosen readings** (each changed by re-creating the named function or CHECK):

| Reading | Where |
|---|---|
| `final_count` is stored on the receipt. Only a final count that is short opens a discrepancy | `fg_receipt.final_count`, `phase09_receipt_complete` |
| Nobody who counted any receipt of the release resolves its discrepancy, not only the person of the last one | `phase09_receipt_discrepancy_guard` |
| The Rahkaran receipt number is recorded once and not corrected. It is not UNIQUE: nobody decided whether one Rahkaran receipt may cover several of ours | `phase09_receipt_guard` |
| The part of a release that is closed for receipt is outside its limit, for receipts and for a surplus | both limits |
| A surplus only puts back what counts of the same release took out before: COUNT_IN − COUNT_OUT never exceeds 0 (technical decision after REV-0971). Production and PHASE_08 do not see a count, so other found pieces are received with a normal receipt; the count is rejected and repeated | `ck_fg_stock_ledger_surplus_restores` |
| A count adjusts goods of a held release too; a withdrawn release gets no posting | `phase09_stock_ledger_guard` |
| Moves are open: any location to an ACTIVE one, out of QUARANTINE only while the release is ACTIVE (contract text of `moveFgStock`) | `phase09_stock_ledger_guard` |
| Only the counter corrects his count line, so every counter stays visible | `phase09_count_line_guard` |
| Who started or submitted a count does not decide it either; this holds for a rejection too | `ck_fg_count_decided_by_other` |
| A count is refused as stale when the stock of one of its lines changed since the submit (as PHASE_06) | `phase09_count_guard` |
| Every count is blind (DEC-131); there was no CANCELLED state until 09.7d (§43), which has one for a count without lines; with lines: submit and reject | `fg_count` |

**For the engine of B1.**
- Lock order: work order, batch, QC release, deviation permit, `fg_location`, balance. A command over several releases locks them all first, in id order.
- Submit of a count: only the state and `submitted_by/at`; the database writes `expected_qty` and `variance_qty`. Approval: the decision, then one COUNT_IN / COUNT_OUT entry
  per line with a difference, recorded by the approver, in the same transaction. Post shortages before surpluses: a piece found in another place must first leave the sum.
- `ck_fg_stock_ledger_surplus_restores` needs a reason of its own: reject the count, receive the pieces, count again.
- A location that is retired while it holds goods: `ck_fg_location_empty_to_retire`; give it a reason in `DB_RULES`.
- Contract gap: `approveFgCount` has no body, but a difference is posted with a reason. The operation needs `reason` (required when there is a difference). Done in the fragment (§29).
- A stock row that no line names is not reported by the database (as PHASE_06). The engine should list it at the submit.

**For B2.**
- `return_id` is not there yet on ledger and balance: add it with the return table; drop the NOT NULL of `fg_stock_balance.qc_release_id`; replace
  `uq_fg_stock_balance_place` (it is the ON CONFLICT target in `phase09_stock_ledger_post`), add "exactly one of release / return", and extend `ck_fg_stock_ledger_kind_shape`.
- Kinds RECEIPT_RETURN, DISPATCH, ISSUE_REWORK, ISSUE_SCRAP, RETURN_IN, RETURN_RELEASED, RETURN_REWORK, RETURN_SCRAP are in the CHECK and refused by
  `phase09_unproven_ledger_kind_closed`. The other two stops: `phase09_unproven_pick_closed` (`picked_qty` is 0) and `phase09_unproven_resolution_closed` (RECEIPT_RETURNED).
- `phase09_entered` counts only RECEIPT, COUNT_IN and COUNT_OUT. B2 adds RETURN_RELEASED and subtracts the part of a returned receipt that was not there.
- `phase09_receipt_discrepancy_guard` sums all receipts of the release: B2 leaves out the returned ones, and opens the discrepancy of a GRADE_ERROR count (INV-09-14), which has no receipt.
- DISPATCH: pick column and `UNIQUE (shipment_line, pick)`.
- The contract has no own kind for goods that leave the storage because of a wrong grade; RECEIPT_RETURN without a receipt is the nearest. The CHECK asks for a receipt now.
- A balance is written only from another trigger (`pg_trigger_depth() >= 2`): the pick must be booked by a trigger too.

**Time limit in a test of PHASE_07.** `test_phase07_migrations.py::test_reverse_leaves_nothing_…` demands a rollback under 90 s. Measured alone on 2026-12-24: 89 s without B1
(e862084), 100 s with it, of which 0903 itself takes 2.7 s. Almost all of it is Django building the states of the earlier phases. The limit was not changed here; the
owner of that test decides. Indexes and constraints belong inside `CreateModel`: as separate operations each one reloads the state on a rollback.

**Open questions.** (1) May one Rahkaran receipt number cover several receipts, and who corrects a wrong one? (2) Settled
(REV-0971): a found surplus beyond earlier shortages is booked as a receipt. (3) Does GOODS_FOUND
need a receipt of the found pieces before the discrepancy is resolved? Today the manager's word is enough.

## 28. Part B2 of 09.2: the delivery side, database only (2026-12-24)
**What exists.** Migrations 0906 (five tables, new columns on the tables of 0903), 0907 (guards), 0908 (rollback guard; seeds nothing; refuses while a delivery row or an ISSUE
entry exists). Models `dispatch/delivery_models.py` and the new columns in `dispatch/stock_models.py`; builders in `devtools/phase09_factories.py` (`shippable`, `in_store`,
`pick`, `depart`, `deliver`, `authorize`, `send_receipt_back`, `send_grade_back`, `count_back`, `reinspect`, `close_return`, `seed_fg_delivery`); tests
`test_phase09_delivery_schema.py`, `test_phase09_delivery_races.py`, `test_phase09_migrations.py`. No engine, API, permission or event.

0907 replaces 15 functions of 0901 / 0904 (list `REPLACED`; the reverse brings the old texts back, a test compares them). The four `phase09_unproven_*_closed` functions keep
their names, but **now hold the proof** of what they refused: a renaming would have needed new triggers. Rename them at the integration if that is wanted.

ERD text:
> ```
> dispatch_shipment_line 1-N dispatch_pick -> quality_release_record, fg_location (one living pick per line, release, place;
>     freed_at when the shipment goes back or is cancelled, never deleted)
> dispatch_shipment 1-N dispatch_delivery_proof -> platform_document_revision NULL (one valid per shipment; superseded_at)
> dispatch_return (return_no UNIQUE; -> identity_serial; exactly one of dispatch_shipment_line, fg_receipt (once), quality_release_record;
>     AUTHORIZED -> RECEIVED_IN_QUARANTINE -> REINSPECTED -> CLOSED | CANCELLED)
>     1-N dispatch_return_outcome (append-only; -> quality_release_record NULL, fg_location NULL)
> dispatch_serial_closeout (append-only; UNIQUE serial + seq; CLOSE, REOPEN in turn)
> fg_stock_ledger + pick_id, return_id, return_outcome_id; fg_stock_balance + return_id (exactly one of release / return)
> fg_receipt_discrepancy + return_id (the shortfall of a wrong grade)
> ```

**Lock order.** Shipment, return, order (shared), all order lines of the shipment, serial (shared), sales document, document line, work order and batch (Production), notice (PHASE_08), QC release, deviation
permit, receipt, discrepancy, location, balance; rows of one kind in id order. A notice or request that the command creates itself comes last (§32). A wrong order ends in a deadlock error, not in a wrong sum. All sums need READ COMMITTED.
The order lines have one way in (REV-0972): `phase09_lock_order_lines(shipment)` locks all lines of the shipment by their own id. Departure, results, returns and the commit check
use it, never a single line. The commit check does it only for shipments that have left. After the departure no command draws on the document any more
(`phase09_shipment_draw` works only for DOCUMENT_MATCHED, DRAFT, CANCELLED), so the document line is never locked before an order line. An engine command locks in the same order.

**Order of each command, for the engine.** One transaction each; "closeout" = compare `phase09_serial_facts` with the last row and INSERT CLOSE or REOPEN when they
differ. The commit refuses a missing one.

| Command | Order |
|---|---|
| Pick | INSERT the picks, then the step PICKED. A pick without the step does not survive the commit |
| Reopen, cancel | Only the step: the database frees the picks and gives the drawn quantity back |
| Departure | Step DISPATCHED (`dispatched_by` = actor) → one DISPATCH entry per pick → PHASE_08's USE per line and release that names a permit → closeout per serial |
| Correction of a delivery (N9-14) | Supersede the old proof (the database keeps the numbers of the lines on it), INSERT the new one with `correction_reason` → cancel REFUSED returns that nobody counted, when the refused number changes → new totals on the lines → REFUSED return for more refused pieces → step, also back (CUSTOMER_RECEIVED → DISPATCHED, RETURN_PENDING → DISPATCHED or CUSTOMER_RECEIVED) → closeout with the cause RESULT_CORRECTED when it closes again. All in one transaction of one person |
| Delivery | Supersede the old proof, INSERT the new one → totals on the lines → REFUSED return for refused pieces → step (CUSTOMER_RECEIVED only when all is accepted and nothing came back, RETURN_PENDING for a refusal or a loss) → closeout |
| Authorise a return | INSERT → shipment to RETURN_PENDING, unless it is already or is RECONCILED → closeout |
| Wrong receipt | `reverse_fg_receipt` first → INSERT the return → RECEIPT_RETURN entries (one per place) → notice of PHASE_08 with exactly this release → an OPEN discrepancy of that counter: RECEIPT_RETURNED |
| Wrong grade | The release is ON_HOLD → INSERT the return over the whole stock → RECEIPT_RETURN entries → notice |
| Count of a return | Step with `counted_qty` → RETURN_IN into QUARANTINE → notice (for the three shipment origins now) and request of PHASE_08 → short wrong grade: discrepancy with `return_id` → closeout. Nothing found: end the notice (COUNT_ZERO), step CLOSED |
| Close of a return | Step REINSPECTED once QC has decided → Production first (`open_returned_goods_rework` for rework and scrap; for a wrong receipt `apply_fg_receipt` with **the id of the outcome** for the good part) → outcomes → step CLOSED → RETURN_* entries → closeout |
| Blocked goods | ISSUE_* entry → PHASE_08's issued quantity |

**Chosen readings** (each changed by re-creating the named function or CHECK):

| Reading | Where |
|---|---|
| No single function of PHASE_08 answers "may this grade ship". Ours joins `phase08_required_grade`, the grade ranks and `phase08_permit_fits`. An order without a known required grade ships nothing. An expired permit stops the departure | `phase09_grade_allowed` |
| A release that names a permit is booked on it for every shipped piece, also when the order does not need it any more | `ck_dispatch_shipment_permit_booked` |
| Results are totals that only grow, except in a correction (N9-14, PROVISIONAL): then they may fall, but not below what a counted or authorised return of the line uses, and not when the lost or refused pieces were replaced by another shipment already | `phase09_correcting`, `ck_dispatch_shipment_line_results_grow`, `…_used_by_return`, `…_replaced` |
| A correction is proved by a valid proof with a reason, written by the same person since the transaction began. It needs an earlier proof. After RECONCILED nothing is corrected. The part of `refused_qty` that the database wrote (counted wrong departures) stays | `phase09_correcting`, `ck_dispatch_delivery_proof_corrects` |
| The old numbers stay readable: the database writes them per line on the proof when it is superseded; nobody else can write or change them | `results_when_superseded` |
| A REFUSED return that nobody counted is cancelled only by a correction; otherwise a wrong refusal could never be taken back | `ck_dispatch_return_refusal_corrected` |
| Goods of a decision that QC ended (PHASE_08, REV-1341) block only what was posted out, and nothing more is posted out on it | `phase09_free_stock`, `ck_fg_stock_ledger_issue_open` |
| Pieces whose departure is reported as a mistake are counted before anything else is said of them | `ck_dispatch_shipment_line_waits_for_count` |
| `refused_qty` holds refusals and counted wrong departures; the database writes the second part, together with `drawn_qty` | `phase09_return_counted` |
| Received, refused and lost pieces need a valid proof; its day lies between the departure and today (Tehran). File: CLEAN, not S1. The name must contain `*` | `phase09_check_shipment`, `phase09_delivery_proof_guard` |
| A loss alone also makes the shipment RETURN_PENDING, because the contract has no other state for it | `phase09_unproven_state_closed` |
| A wrong receipt is judged by quantity (pieces cannot be told apart): enough unpicked goods of the release are here, none waits in a counted return | `phase09_return_guard` |
| The entries of a return never exceed it, in any state and in any later transaction: out of storage ≤ `qty`, into quarantine ≤ `counted_qty`, out of quarantine (three kinds together) ≤ `counted_qty` (REV-0970) | `ck_fg_stock_ledger_within_return` |
| Per shipment line and release never more comes back than left under it, over all decided returns of the line (REV-0973). QC names the release at its decision, so this is judged at REINSPECTED | `ck_dispatch_return_within_release` |
| A departure keeps its real time: not before the match of its document, not in the future. On another day (Tehran) than the entry it needs `late_entry_reason`. Who entered it is `dispatched_by`; when, is `recorded_at` of its ledger entries (REV-0974, REV-0979) | `ck_dispatch_shipment_departure_time`, `ck_dispatch_shipment_late_entry_reasoned` |
| The short count of a wrong grade is a second discrepancy, at most one per return, beside the one of the receipts, at most one OPEN per release. Neither blocks or covers the other (REV-0976) | `uq_fg_receipt_discrepancy_one_open`, `uq_fg_receipt_discrepancy_return`, `phase09_receipt_complete` |
| Who counted a receipt does not send it back; who sends goods of the store back does not count them | `ck_dispatch_return_by_other`, `ck_dispatch_return_counted_by_other` |
| Goods that QC blocked and the store has not issued are not free: they lower what can be picked or sent back | `phase09_free_stock` |
| GOODS_FOUND needs more receipts than at the opening; it is never the answer to a short wrong grade | `phase09_unproven_resolution_closed` |

**What the database cannot prove; the engine must.**
- **Serial status (PHASE_02). Settled in 09.6 (§35), which also makes the commit ask for the closeout of a changed order quantity.** As of 09.2: nothing here writes it. Needed there: IN_PRODUCTION → PARTIALLY_DELIVERED (first departure), → DELIVERED and → CLOSED with CLOSE, CLOSED → PARTIALLY_DELIVERED
  with REOPEN, and the order states of C9-14. `identity_serial_guard` refuses all of them today. A pick asks for IN_PRODUCTION or PARTIALLY_DELIVERED, so **the REOPEN must
  put the status back, or replacement goods cannot leave**. Until then the closeout table is only a history.
- ORDER_QTY_CHANGED: a changed order quantity does not demand its closeout, because that needs a trigger on a table of PHASE_02. At the next command on the serial the commit asks for it.
  This cause and its person are therefore accepted without proof. Every other cause is proved by its row: right state, same person, written since the transaction began
  (`ck_dispatch_serial_closeout_caused`). The limit is a time stamp, not a transaction number: a row of the same person that another transaction wrote while this one was already open counts too.
- The true hour of a departure. Provable is only its day and that it lies between the match and now.
- **QC's decision on a return, before it is refused here.** PHASE_08 checks shipped pieces only under a permit. If QC decides more pieces under a release than left under it, step REINSPECTED
  is refused and the decision of PHASE_08 stands: the return stays in quarantine. The engine gives QC the quantity per release
  with the request (§34); PHASE_08 refuses more at its decision.
- **A second end without a way out (REV-0978).** A wrong grade of 10 pieces is counted 9; the tenth is found later. It cannot be counted in (the return is counted once) and not received (its release is held for the wrong grade). No agreed rule gives a way out,
  so the discrepancy of the return keeps the fact and the piece waits outside the books until somebody decides.
- A second entry for a committed fact was looked for everywhere (REV-0970). RECEIPT, COUNT_*, DISPATCH and outcome entries are unique per receipt, count line, pick and outcome, and the guard compares
  place and quantity with the fact. ISSUE_* is limited by QC's decision under the lock of the release. A second USE of a permit is a table of PHASE_08 and is not seen here.
- `shipment_line_id`, `return_id` and `receipt_id` in tables of PHASE_08 are plain ids. A USE or a notice for a line or return that does not exist is not seen from here.
- `issued_quantity` of PHASE_08 is a copy. When it is written without our ISSUE entry, the pieces stay counted as "not free".
- The rest of a permit is checked by PHASE_08 at the USE, so at the departure, not at the pick.
- Masking the receiver's name: the database sees only the `*`.

**What part A must change in the engine.** `DB_RULES` maps the names of 0901; the names of 0907 are not mapped, so they reach the user as a generic refusal. New since the review, each with its own
reason: `ck_fg_stock_ledger_within_return`, `ck_dispatch_return_within_release`, `ck_dispatch_shipment_departure_time`, `ck_dispatch_serial_closeout_caused`, `ck_dispatch_return_reversed_alone`,
`ck_dispatch_pick_receipt_stands`. Done for all of them in `dispatch/guard_names.py` (§29). `ck_dispatch_shipment_pick_not_provable` does
not occur any more.

**Contract gaps.** `dispatchShipment` needs `late_entry_reason`, `confirmCustomerReceipt` a way to correct (`correction_reason`, new totals); both come with their commands. No ledger kind of its own for goods that leave because of a wrong grade (RECEIPT_RETURN without a receipt is used).

**Time.** See §27 on the 90 s limit of the PHASE_07 rollback test: three more migrations make it slower still.

**Open questions.** (1) Provisional (N9-14): the warehouse manager corrects a result, with a reason; confirm. After RECONCILED too? (2) After a loss: is there an insurance or damage step before RECONCILED? (3) A pick has no expiry: who
frees goods that wait for a shipment that never leaves? (4) Built (REV-0979): a late entry keeps its real time and
needs a reason. How many days late may it be, and may every warehouse officer do it? (5) §27 question 1 stays open; 2 is settled, 3 is answered (a receipt is needed).

## 29. The stock side of the engine: 09.3 part B, first half (2026-12-24)
**What exists.** Services without HTTP: `dispatch/services/receipts.py`, `stock.py`, `counts.py`, `stock_reads.py`, the retirement rule in `locations.py`; `dispatch/partners.py` (all calls into
Production and Quality), `dispatch/production_port.py` (built, **not connected**, see Ports), `dispatch/guard_names.py` (rule names of 0904 / 0907 → reasons). Tests: `test_phase09_stock_engine.py`,
`…_pure.py`, `…_races.py`, world in `phase09_stock_world.py`. Not here: returns, pick, departure, delivery and its correction, closeout, reconcile. `updateFgLocation` refuses LOCATION_NOT_EMPTY.
No permission is seeded: the product answers 403 for all of them. `STOCK_PERMISSION` holds the 19 operations, apart from `PERMISSION`, which says what is routed.

| Command | Order inside the transaction | Events |
|---|---|---|
| `postFgReceipt` | work order, all its batches, release, location locked → Production books with a new receipt id → `fg_receipt` with this id → RECEIPT entry → with `final_count` and a rest: discrepancy, unless one is open | `fg.receipt.confirmed`, `fg.discrepancy.opened` |
| `matchReceiptDocument` | receipt; the number once | `fg.receipt.document_matched` |
| `resolveFgDiscrepancy` | release, discrepancy; moves no stock | `fg.discrepancy.resolved` |
| `moveFgStock` | release, both locations in id order → MOVE entry | `fg.stock.moved` |
| `issueBlockedStock` | work order, batches, release, location → ISSUE_* entry → `quality.blocked.goods_issued` with the **total** of our ledger → Production opens the batch | `fg.stock.issued_blocked` |
| `startFgCount`, `recordFgCountLine`, `submitFgCount` | count; the submit locks all releases in id order, the database writes the expected quantities | `fg.count.started`, `…line_recorded`, `…submitted` |
| `cancelFgCount` (09.7d, §43) | count; its starter, OPEN, no line; nothing posted | `fg.count.cancelled` |
| `approveFgCount`, `rejectFgCount` | count, all releases → decision → one COUNT_IN / COUNT_OUT entry per difference | `fg.count.approved` and, with a difference, one `fg.stock.adjusted`; `fg.count.rejected` |

Events carry ids and states only. Discovery §7.5 names quantity and unit for some of them; that was not built, because no event of this module carries a quantity. A consumer reads the ledger.

**Lock order** (`LOCK_RANK`): count, shipment, order lines, sales document, document line, work order, batches, QC release, receipt, discrepancy, location, balance. The location moved from the first to the last place.
It agrees with §28. The second half puts the return behind the shipment, and serial and permit in their places there.

**Readings.**
- A receipt is limited by the release **and** by the good output of its batch that nobody received (`partners.receivable`).
- A held release is listed as receivable goods with the quantity 0, so the store sees why nothing can be done.
- Nobody who counted any receipt of a release answers its discrepancy; GOODS_FOUND needs the receipt first (`GOODS_NOT_RECEIVED`).
- Every line raises the version of the count, so nobody submits over a line that he has not seen. Goods in the location that no line names are a warning (`STOCK_NOT_COUNTED`) and are listed for the approver (`uncounted_release_ids`); nothing is posted for them.
- Two counts of one location may run at the same time; the second approval is stale when the first changed something.
- Missing pieces that are picked for a shipment stop the approval (`STOCK_NOT_AVAILABLE`): first reopen the shipment.
- Held goods may move between storages and into quarantine, never out of it.
- `dispatchable_qty` of a row uses the rule of the pick without the sales document, which belongs to a shipment. Rows of one release share its free pieces; the summary counts them once.
- A receipt that was sent back is in no figure of the summary. "Today" is the day of Tehran.
- The matching of the Rahkaran number may be done by the counter himself: no rule asks for a second person.

**Ports.** (Connected since §30.) The integration must call `dispatch.production_port.connect()` in `apps.py`, beside Quality. It was tried and works, but two cases of `test_phase08_product_engine_returns.py::test_refused_goods_for_rework_wait_for_the_port_of_phase_09` then fail:
they expect INTERFACE_NOT_CONNECTED and get INVALID (no such customer return). Still refused and nothing written; the owner of that test changes it. Until then `postFgReceipt` answers INTERFACE_NOT_CONNECTED. Our tests connect the port themselves.
`FinishedGoodsPort`: receipts need `fg.receipt.post` / `fg.receipt.return`; `customer_return` answers for a counted return of a shipment line with the counted quantity, and for nothing else. For PHASE_08 §31 ("check your own stock"):
`dispatch.partners.free_in_store(release_id)` = in the store, not picked and in no decision, including departures without a permit. The caller holds the release record. Quality does not call it yet: to connect in `decide_blocked` and before `end_blocked`.

**Contract** (fragment only). `approveFgCount` takes an optional body with `reason`; `FgCount.uncounted_release_ids`; five reasons (discovery §8); `RESULT_CORRECTED` as a cause of the closing history.

**What the API (09.4) needs.** Views have the field names of the contract; `query_*` are made for its cursor. `moveFgStock` and `issueBlockedStock` answer with the transaction id: read `stock_reads.get_posting(caller, operation, id)`. The two decisions on counts and the discrepancy need a fresh MFA.
`counted_by` of a count has at most 50 names in the contract, a count may have 500 lines.

**What the second half needs.**
- `guard_names.DELIVERY` is a proposal; the pure test lists every rule that is still unmapped (`SECOND_HALF`).
- `returnFgReceipt` must refuse while pieces of the receipt are in an open decision on blocked goods (PHASE_08 §31).
- `cmd.goods`, `cmd.post`, `cmd.settle` and `partners` are ready for it.

**Gaps.**
- (Settled, §34.) **Nobody with the planned role can issue blocked goods or hand them over**: Production asks the caller of `goods_issued` for `quality.qc_disposition.decide`. `QualityRights.hand_over` (`quality.blocked_goods.hand_over`) exists, but Production does not use it yet. Until then: ACCESS_DENIED and nothing is written.
- The caller of a receipt also needs `production.batch.read` (both warehouse roles have it).
- `getFgSummary` and `listReceivableReleases` ask functions of PHASE_07 / 08 per release. Measure them with real numbers of releases before the pilot.
- For the shared registers at the merge: the 12 events above in `docs/integration/EVENT_CATALOGUE.md`, one line in `CHANGELOG.md`.

## 30. The delivery side of the engine: 09.3 part B, second half (2026-12-24)
**What exists.** Services without HTTP: `dispatch/services/deliveries.py` (pick, departure, delivery result and its correction, reconcile), `returns.py` (five return origins, count, close, cancel),
`closeout.py` (closing history), `goods.py` (which goods may leave, one rule for commands and reads), `delivery_reads.py`; `reads.py` now answers everything that part A named in `not_available` /
`not_checked`. `partners.py` holds all new calls into Production, Quality and Identity. The port of finished goods is connected in `PlatformCoreConfig.ready()`. One new guard in 0907.
Tests: `test_phase09_delivery_engine.py`, `…_races.py`, world in `phase09_delivery_world.py`. `PART_A_STATES` is gone. No permission is seeded: the product answers 403 for all of them.

The order of the writes is that of §28 for every command. The events carry ids and states only:

| Command | Permission | Events |
|---|---|---|
| `pickShipment` | `dispatch.shipment.pick` | `dispatch.shipment.picked` |
| `dispatchShipment` | `dispatch.shipment.dispatch` | `dispatch.shipment.dispatched`; with the last piece `dispatch.serial.delivered`, `…closed` |
| `confirmCustomerReceipt` | `dispatch.delivery.confirm` | `dispatch.shipment.delivery_recorded`; then `…customer_received` or `…return_pending`, `dispatch.return.authorized` for refused goods, `dispatch.serial.reopened` |
| `correctCustomerReceipt` | `dispatch.delivery.correct` (manager) | `dispatch.shipment.delivery_corrected`, `dispatch.return.cancelled`, and those of the delivery |
| `reconcileShipment` | `dispatch.shipment.reconcile` | `dispatch.shipment.reconciled` |
| `authorizeReturn`, `cancelReturn` | `dispatch.return.authorize` | `dispatch.return.authorized` / `…cancelled` |
| `returnFgReceipt` | `fg.receipt.return` | `dispatch.return.authorized`, `fg.receipt.reversed`, `fg.discrepancy.resolved` |
| `returnWronglyGradedStock` | `fg.receipt.return` | `dispatch.return.authorized` |
| `receiveReturn` | `dispatch.return.receive` | `dispatch.return.received`, `…reinspection_requested`, or `…closed` when nothing was found; `fg.discrepancy.opened` for a short wrong grade |
| `closeReturn` | `dispatch.return.receive`; the good part of a wrong receipt also `fg.receipt.post` | `dispatch.return.closed` |

**The status of the serial and of its order (C9-6, C9-14): built in 09.6, §35.** This part asked PHASE_02 for one function; until then the serial stayed IN_PRODUCTION. `partners.SERIAL_STATUS` is gone;
`partners.serial_delivery(cmd, serial_id, status)` now calls `commercial.fulfilment.set_delivery_status(uow, serial_id, status)`:
- `status` is `PARTIALLY_DELIVERED` or `CLOSED`. It is called at the end of every command that changes the quantities, also when nothing changes, so the function is **idempotent**.
- It runs in our transaction and checks no permission of its own: the command did. The caller holds the order (since 09.6, not only shared), the order line and a shared lock of the serial; the function takes the serial for update itself.
- Edges: `IN_PRODUCTION → PARTIALLY_DELIVERED` (first departure); `IN_PRODUCTION → DELIVERED → CLOSED` and `PARTIALLY_DELIVERED → DELIVERED → CLOSED` (the last piece leaves; DELIVERED is only passed, DEC-020); **`CLOSED → PARTIALLY_DELIVERED`** (re-opened).
- **Why a REOPEN must put the status back:** the pick and the guard `phase09_prove_goods` accept only IN_PRODUCTION and PARTIALLY_DELIVERED, and `SHIPPABLE_ORDER` no fulfilled order. If they stayed closed, the replacement for refused, lost or
  returned goods would be refused as SERIAL_NOT_SHIPPABLE, although the pieces are owed. A command that forgets it is refused at its commit.
- `dispatch_serial_closeout` stays the history of the delivery; the open commitments use it.
- `ORDER_QTY_CHANGED`: the change request that alters the quantity of a partly delivered serial calls `closeout.follow` itself, with the person who applied it.

**PHASE_08.**
- The request names the pieces that left per release: §34. Quality subtracts the other returns of the line since §36.
- `partners.blocked_pieces_gone(disposition_id)` is for `endBlockedGoodsDisposition`: True when no piece of the release of this decision lies in the store any more, also none that is picked. The caller holds the release record.
- `returnFgReceipt` is refused (STOCK_NOT_AVAILABLE) while any decision on blocked goods of the release is open: pieces of a release cannot be told apart.
- Our connected port changes one of their tests (`test_refused_goods_for_rework_wait_for_the_port_of_phase_09`): Production now asks our store and gets "no such return", so the reason is INVALID instead of INTERFACE_NOT_CONNECTED. Nothing is written, as before.

**PHASE_07.** `trg_dispatch_return_follows_reversal` on `production_fg_receipt` (0907, deferred, dropped by the reverse): when the commit comes, a reversed receipt has a `dispatch_return` of origin RECEIPT_ENTRY_ERROR
(`ck_dispatch_return_follows_reversal`). The good part of such a return is booked again under the id of its outcome (REV-0977). That booking is no receipt of ours, so it can never have a return and
can never be reversed; its goods come back only as a wrong grade or from the customer. This closes the gap that REV-0975 and REV-0977 left to `ck_dispatch_pick_receipt_stands`; that guard stays as a second line.
**Every test of PHASE_07 and PHASE_08 that reverses a receipt without our return now fails at the commit**; the exact list is in `reports/phase-09/step-3b/logs/09_partner_tests.log`; `test_phase08_migrations.py` compares the triggers of PHASE_07 tables and must leave out ours. Their owners adapt them (a builder: `phase09_factories.send_receipt_back`; TEST-ONLY past the trigger: `unreceived_alone`).

**Readings.**
- DEC-019 is no gate of the state machine any more. What a departure needs of it is answered (same or higher grade ships, order A+ > A > B > C, a lower one needs a permit). What is open stays closed: an order without a known required grade ships nothing (GRADE_NOT_ELIGIBLE).
- The picks of a line are exactly its quantity. Pick and departure ask the same facts under their locks and name every reason at once.
- `left_at` may not be before the match of the sales document nor in the future. A reason is needed only when the day of Tehran differs; on the same day it is allowed.
- Results are totals per line so far. `refused_qty` in a request is the total that the read shows, so it includes counted pieces of a wrong departure.
- Every delivery answer raises the version of the shipment, so nobody answers over an answer that he has not seen.
- The proof file is CLEAN, not S1, and uploaded by the caller or readable for him. The name of the receiver is stored only masked (first letter of each word and `***`), and only `getShipment` shows it, only to holders of confirm or correct.
- A correction needs an earlier result, is refused after RECONCILED, below what returns use and when a replacement has left. Refused goods that nobody counted are cancelled, and a new return is opened for the new number.
- `cancelReturn` is for accepted goods only. Every other return has to be counted; a count of 0 closes it.
- A smaller count is final; the rest can be authorised again.
- `closeReturn` posts exactly the parts that QC decided. The good part may be split over several storages.
- `getSerialCloseout` of a serial without an order line is 404. A commitment leaves the list when its last closing row is CLOSE for the ordered quantity; a serial that was delivered before this history began is judged by its status.

**Contract** (fragment only). New `correctCustomerReceipt` (`/dispatch/shipments/{id}/correct-customer-receipt`) with `dispatch.delivery.correct`; `late_entry_reason` in `dispatchShipment` and in `Shipment`;
`Shipment.delivery`; `Return.decided_parts` (what the close request has to repeat); `proof_document_revision_id` instead of `proof_document_id`; `not_available` is gone; no operation is blocked by a decision.

**What the API (09.4) needs.** `getReturn.decided_parts` prefills `closeReturn`. The correction needs a fresh MFA. Page 27 reads values that part A never sent; its guard now takes an answer without `not_available` only when the values are in it.

**Gaps.**
- The serial status: closed in 09.6, §35.
- Nobody with the planned role alone could issue blocked goods: settled, §34; the right is seeded since §36.
- A found tenth piece of a short wrong grade has no way back into the books (REV-0978, §28).
- **Pieces recorded as lost and found later have no way back into the books** once the shipment is RECONCILED or a replacement was planned or sent (REV-1902): `authorizeReturn` answers RETURN_EXCEEDS_DELIVERED,
  `correctCustomerReceipt` STATE_NOT_ALLOWED after RECONCILED, and the rule against correcting replaced pieces after a replacement. Question for the employer: N9-16. No rule is built.
- A departure from before the match of its sales document cannot be entered with its true time (REV-1903, N9-15).
- Who holds both warehouse roles can correct a delivery result that he recorded himself (REV-1904, asked with N9-14).
- A pick has no expiry; only reopen or cancel frees it.
- For the shared registers at the merge: the new events above in `docs/integration/EVENT_CATALOGUE.md`, one line in `CHANGELOG.md`, the permission `dispatch.delivery.correct` in the matrix.

**Open questions.** (1) DEC-155: may the warehouse manager correct a result, and really not after RECONCILED? (2) After a loss, is there an insurance or damage step before RECONCILED? (3) How many days late may a departure be entered, and by whom? (4) Who frees a pick that waits for a shipment that never leaves?

## 31. The API over the whole engine: 09.4 part B (2026-12-24)
**What exists.** All 50 operations of `docs/api/planned/phase-09.yaml` have a route (43 paths, all `routed`). New: `api/phase09/stock_views.py` (page 26), `delivery_views.py` (pick to closeout),
34 operations over the services of §29 and §30; `common.py`, `bodies.py`, `urls.py` extended. The permission of an operation is `dispatch.commands.ACTION`. **None is seeded: every call is 403 in the product.** No migration, no engine change.
Tests: `test_api_phase09_contract.py` (every operation at every gate), `…_flows.py`, `…_store_flows.py`, `…_delivery_flows.py`; the requests for all 50 operations stand in `phase09_api.everything`.

**Rules added to those of §15 and §18.**
- An answer with one versioned record has an `ETag`. `moveFgStock` and `issueBlockedStock` (a posting) and `getSerialCloseout` (its version is that of the serial) have none. `returnFgReceipt` takes the version of the **receipt** and answers with the new **return** and its `ETag`.
- No answer is 304. REV-0958 is settled this way and the version of a document still does not rise with a draw: the state of a receipt, the free goods and the uncounted goods change without a new version as well.
- `submitFgCount` and `reconcileShipment` have no body: nothing or `{}`; a field in it is 400. `approveFgCount` takes nothing, `{}` or a reason.
- `left_at` is a UTC time with `Z`, as every time of the API; another offset is 400. The engine alone would take one.
- **The blind count is stricter than the engine.** The engine shows `expected_qty` to every reader after the submit. The API gives it only to a holder of `fg.count.approve` who neither started, counted nor submitted that count, and it stays hidden
  after the decision, because a rejected location is counted again. PHASE_06 does the same with its right to approve. `uncounted_release_ids` stays visible: it names goods, never a quantity.
- The masked name of the receiver is only in `getShipment`, for holders of confirm or correct. The answers of the commands and the lists have null.
- Discrepancies page over one number (open first, then the newest). The cursor of the shared pagination keeps only the first sort value and cannot pass 1000 rows with the same one; a state alone would have stopped there.

**Changes of the fragment.**
1. All paths `routed`. 22 success answers with one record got the `ETag` header.
2. `Shipment.warnings` (optional): only in the answer of `dispatchShipment`, `RAHKARAN_RECEIPT_MISSING`. The engine gave this warning and the contract had no place for it. The warning of `submitFgCount` is not sent: `uncounted_release_ids` says the same and more.
3. `FgCount.counted_by` up to 500 names (was 50): a count has up to 500 lines, each by its own counter.
4. `FgCountLine.expected_qty`: the text says who gets null (above).
5. No upper limit for what adds up (as REV-0955): the quantities of `ReceivableRelease`, `FgStockRow` and `FgDiscrepancy`, `FgReceipt.released_qty`, the two of `FgSummary`, `FgLedgerEntry.qty`, `DispatchReturn.qty` and its `decided_parts`,
   `OpenCommitment.dispatchable_qty`, `SerialCloseout.history.net_shipped_qty`. What a person types keeps 1,000,000.
6. `SerialCloseout.row_version`: the text says that it is that of the serial.

**What 09.5 part B (page 26, rest of page 27) needs.**
- `getReturn.decided_parts` prefills `closeReturn`: repeat every part and add `to_location_id` to the RELEASED ones (null for the others).
- After **every** refusal a new `Idempotency-Key`; after a 412 reload first. A departure that got no answer is sent again with the **same** key and version: it gives the stored answer.
- A second `confirmCustomerReceipt` sends totals so far, not the difference, and needs the version of the last answer.
- The seven operations of the manager can answer 401 `MFA_REQUIRED`: discrepancy, both count decisions, both ways back out of the store, correction, reconcile.
- Show `expected_qty: null` after the submit as "not shown to counters", not as zero.
- `getFgSummary` and `getDispatchSummary` answer a person of one org unit with zeros, not with 404: they are sums over what he may see.
- `api/phase09.ts` still says "part A" in its head; the four finished-goods operations of page 26 and `Shipment.warnings` are not in it yet.

**Gaps.**
- `listFgStock` and `listFgLedger` show the book quantities to every holder of `fg.stock.read`, and the planned counter (warehouse officer) is one. The count itself tells him nothing, but he can look there. To decide with the matrix: hide a location with an open count, or
  live with it as PHASE_06 does.
- `listReceivableReleases` asks one query more per batch on the page (`partners.batch_left`), `listFgCounts` one more per count that waits for a decision. At most 100 each. All other lists use the same number of queries for any page. Both are in the engine.
- `issueBlockedStock` was 403 for the planned role alone: settled, §34.
- A named rule of the database that nobody mapped would show its name in the refusal (`engine/dbrules.py`, shared by all phases). Ours are all mapped; a test keeps it so.

**For the shared registers at the merge.** `docs/api/API_RUNTIME.md`: "PHASE_09 (work-ahead): 50 operations under `/fg` and `/dispatch`; closed (403) until the matrix is seeded; never 304." `CHANGELOG.md`: "09.4 API, part B (work-ahead): the store, the departure, the delivery,
returns and the closeout over HTTP. No migration, no permission." No new event and no new audit action. This replaces the texts of §17; §16.1 is done.

## 32. After the review of 09.3 part B (REV-1901 – 1906) and the agreements with PHASE_08 (2026-12-24)
**DEC-019 (REV-1901).** `pickShipment` and `dispatchShipment` carry `x-aleekhan-blocked-by: DEC-019` again. The block is the missing permission (403), not a 409 of the engine. `test_the_departure_is_given_to_nobody_while_dec019_is_open`
reads `control/PROJECT_STATUS.json` and fails when one of the two permissions is in the permission table or in a product file (seed, matrix) before DEC-019 is APPROVED. When it is approved: seed, take the marker out of the fragment and out of `BLOCKED` in the contract test.

**Lock order (REV-1905).** `receiveReturn` now locks the notice of Quality before the QC release (`LOCK_RANK` 58), as Quality does itself; before, it held the release and the location first. It matters for a wrong receipt and a wrong grade: their notice exists since the goods left the store.
For shipped goods the notice is created by the same command, after the location; nobody else can see that row before the commit, so nobody can wait for it. `test_a_count_takes_the_locks_in_the_order_of_quality` runs into a deadlock with the old order.

**Pieces per release for the re-inspection.** Connected since the merge of §34: PHASE_09 sends the plain numbers, PHASE_08 subtracts. The rule prepared here (subtract ourselves, and let a second return wait) is gone.
`ck_dispatch_return_within_release` (0907) stays as the last line.

**Tests of PHASE_08.** Every reversal of a receipt in their tests now has its return (`phase08_product_world.unreceive`), or goes past our trigger where the test writes straight into the tables (`phase09_factories.unreceived_alone`). `test_phase08_migrations` leaves our trigger out of its comparison.
Two things follow from the real guards: the notice of a wrong receipt names the whole receipt (the count may find less), and the random run through their engine no longer takes a receipt back whose goods are in a decision on blocked goods, because the store refuses that. No assertion was changed.
The tests of PHASE_07 are adapted by their own thread.

## 33. Pages 26 and 27: 09.5 part B (2026-12-24)
**What exists.** Page 26 `/fg/store` (`FinishedGoodsPage.tsx`, `fgDialogs.tsx`): receipts, Rahkaran number, short receipts, stock per place, move, blocked goods out, counts, ledger, locations (moved here from page 27).
Page 27 `/dispatch/shipments` (`DispatchPage.tsx`, `dispatchDialogs.tsx`, `deliveryDialogs.tsx`): pick, departure, customer receipt and correction, reconcile, returns, closeout, open commitments, summary.
The goods of a return are counted on page 27, also when the return began with a receipt on page 26.

**Readings.**
- A departure at another time asks for a reason when its day is not today (Asia/Tehran). The time of the server decides "now".
- The customer receipt takes totals so far; the form starts from the totals that are stored. The parts of `closeReturn` come from `decided_parts` and cannot be changed; only the place of sound goods is chosen.
- `expected_qty: null` is never an empty or zero figure: while the count is OPEN the two columns of the books are not there at all; after the submit the counter sees them with «به شمارنده نشان داده نمی‌شود».
- Figures that did not arrive, and grades and releases that the API does not give, are «—» or «معلوم نیست».
- A figure whose last read failed is «—», also when an older answer is still in memory; what is drawn from an old list, or has not been read for two minutes, has the badge «داده قدیمی» (REV-1921).
- The same `Idempotency-Key` only repeats the unanswered request itself. Once another write to the same path is stored (or may be, on a record with a version) the old key is forgotten (REV-1925). A dialog that stays open says itself that an answer was the stored one.
- The alert about waiting counts asks `listFgCounts` with the new optional `state=SUBMITTED` (§31 had only the whole list). «هشدار بازی نیست» is never said while an answer has a next page (REV-1922).
- «همین حالا» needs the time of the server; without it only a typed time can be sent, and the reason for another day is offered and not demanded (REV-1927).
- The receiver name belongs to one result: a later result or a correction has only the name that is typed again. The form says so and shows the masked one; the server is unchanged (REV-1923).
- `refused_qty` also has the counted pieces of a departure recorded by mistake; the page names their number from the returns and ticks «تأیید مشتری» only with a `delivery` (REV-1928).
- After a 409 or a lost answer the page reads everything of PHASE_09 again. A 412 waits until the user asks for the new version.

**Known limits, all on the side of the API or of open decisions.**
- `pickShipment` and `dispatchShipment` are 403 until DEC-019 (§32). The denied button says so. The Gate story runs in E2E with the TEST-ONLY permissions of `frontend/e2e/phase09-seed.ts`; Quality has no page, so the seed takes its decision.
- No operation lists the decisions on blocked goods, so `issueBlockedStock` needs the id typed by hand. The planned warehouse role alone suffices now (§34).
- Discrepancies, ledger, returns and counts carry `serial_id` without the number; the page asks for it separately. Releases and batches have only an id, shown by its first characters.
- Whoever holds `fg.stock.read` sees the book quantity on page 26, also while counting (§31). The count dialog itself no longer asks `/fg/stock`, and the panel behind it waits (REV-1924). Since §37 the counter has a list without quantities.
- No operation lists goods without a quantity. The counter chooses the serial (server search with `identity.serial.read`, which the planned `warehouse_officer` does not hold; otherwise the serials of the receipts), then the release. The id of a release comes only
  with its receipt, so that answer still has `counted_qty`, `released_qty` and the place of the receipt; for goods that never moved this equals the books. Wanted from the API: serial, grade and release id without any quantity.
- No operation gives the events of one shipment; «مشاهده تاریخچه» shows the serial closeout. Customer names need `identity.customer.read`; a proof of delivery needs `platform.document.read` and a clean scan.

**Fidelity (DEC-061).** `page-26.json` is hand-authored like page 27: only 1440 has a mockup; the boxes of 1180, 768 and 390 are assumptions. «افزودن نمونه», «فاکتور» and «صدور فاکتور» are not built, stay required and cost points. Results: `reports/phase-09/step-5b/fidelity/BASELINE.md`.
On a phone the main table stays a window of 150 px; a button under it says that it scrolls and opens it completely (REV-1931). Page 24 has the same window and was not changed.
**For later pages.** The shared class of both pages is `p3page--ph9`; `p3page--p9` is page 9 (die file).

## 34. Fourth merge: PHASE_08 at 67258190, PHASE_07 at 546f6521 (2026-12-25)
Two merge commits, PHASE_08 first (it holds PHASE_07 at 7c6fbcf0 and PHASE_06 at 887d637). Order of the migrations: … 0060, **0061** (matrix v6.2), 0700 – 0703, 0800 – 0807, 0900 – 0908. One leaf; 0900 still
depended on 0807 (since §36 on 0808). 0700, 0701, 0804, 0805 and 0807 were changed in place, so **every database that has 0700 or later must be created again**. Contract 0.21.0-draft.

**Conflicts and how they were solved.**

| File | Kept |
|---|---|
| `api/parsers.py`, `api/pagination.py`, `settings.py` | PHASE_06 (`AleekhanJSONParser`: lone surrogates, NUL, more than 64 levels; the cursor with a NUL). It does all that ours did. `BoundedJSONParser` and `_refuse_unstorable_text` (`api/phase09/common.py`) are gone; our tests of these inputs stay and pass |
| `test_phase03` – `test_phase07_migrations.py`, `test_phase06_matrix.py` | Theirs, with `phase09_names.HEAD` as the last migration. The rollback test of PHASE_07 goes to its own last migration first, so our tables are no longer in it; its limit is 40 s now |
| `production/ports.py`, `test_phase07_interfaces.py` | PHASE_07, the owner. Both sides had `GoodsDecision.posted` with the same meaning; the test of PHASE_08 for it is dropped, because that of PHASE_07 checks the same and more |
| `ops/db/roles_check.sh` | Both: our tables, and their probes of matrix v6.2 |
| `ActionError.tsx`, `lib/errorLabels.ts` | Both: our `reasons` and `title`, their `fields` and their one lookup `fieldErrorLabel`, which knows `REASON9` now. The general codes of the body checks (OUT_OF_RANGE and six others) have their text in `lib/labels.ts` now, so ours are gone |
| `App.tsx`, `nav.ts`, `main.tsx`, `AppShell.tsx`, `phase06Shared.tsx` | Both. Pages 22, 23, 26, 27 and 28 are links in the chips |
| `e2e/fidelity/*` | Both: 36 pages, 26 and 27 stay last |

**What changed for us.**
1. **`shipped_quantities` is connected** (agreed with PHASE_08, 2026-12-25 01:30 UTC). `partners.ask_reinspection` sends `partners.shipped_with(line)`, pairs of release and whole pieces, for REFUSED, AFTER_ACCEPTANCE and DISPATCH_ENTRY_ERROR, and nothing for the two
   origins without a shipment. It is the plain number that left with the line. It never changes and is the same for every return of the line. Quality subtracts the other returns of the line itself, at its decision. This answers REV-1360: the number is gross.
   Quality refuses more pieces under a release than left with the line (`RETURN_QUANTITY_EXCEEDED`), before anything is written.
   (Settled, §36: at 67258190 their check looked at one return alone; now Quality subtracts the other returns of the line.)
2. **The planned warehouse role alone can issue blocked goods.** Production asks the caller for `quality.blocked_goods.hand_over` (and `production.batch.read`) and no longer for a right to decide; what was decided it reads from Quality. This closes the gap of §29, §30, §31 and §33.
   (Settled, §36: matrix 8.1 seeds it for `warehouse_officer`, `warehouse_manager` and `quality_manager`. The product still answers 403, because our own `fg.stock.*` permissions are not seeded.)
3. `goods_decision` (PHASE_07 624015da): Production takes the row of the outcome and source batch, never opens more than was decided **and** posted out, and the rows together may not exceed `returned_qty`. Nothing to change here: we call only `blocked.goods_issued` with the total of our
   ledger, which writes the posted number before it calls Production; `customer_return` answers with the counted quantity, which is the sum of the parts of QC.
4. The tests of PHASE_07 take a receipt back with our `phase09_factories.unreceived_alone` (`tests/phase07_reversal.py`). Its name and arguments are now used by another phase.

**What the next merge brings.**
- PHASE_08: the subtraction (1). It came with §36.
- PHASE_06 at 95194758: last migration 0063, matrix v6.3, contract 0.22.0-draft. Check the places that name 0061 as the last one and the dependency of 0700.

## 35. The serial and its order show the delivery (09.6, 2026-12-28)
**What exists.** Migration `0909_phase09_delivery_status` (temporary number, depends on 0908, one leaf). `commercial/fulfilment.py` (`set_delivery_status`, `follow_order`), `product_identity/serials.move_delivery_status`,
the port `commercial/ports.py` with its answer in `dispatch/commercial_port.py` (Commercial never imports the store; `PlatformCoreConfig.ready()` connects it).
Tests: `test_phase09_delivery_status.py`, `…_status_races.py`, and new cases in the migration, API and roles checks.

**States.** The quantities of `phase09_serial_facts` are the only truth.

| | State | When |
|---|---|---|
| Serial | PARTIALLY_DELIVERED | something has left, and pieces are owed or a return is open |
| | CLOSED (passes DELIVERED) | the ordered quantity has left and no return is open (INV-09-07) |
| Order | PARTIAL_FULFILLED | anything of a live line has left |
| | FULFILLED | the serial of every live line is CLOSED; a cancelled line does not count |

Both go back when a serial re-opens. A line has no delivery state of its own. No new order version is written. **The system never writes CLOSED on an order** (question 1). A held order keeps its hold; when it is resumed its state is worked out again.

**How the database keeps it.** The guard knows facts and not callers, as 0701 does for the start of the production: a step is accepted only while the quantities say so, whoever writes it, and at the commit a serial or an order whose status does not follow is
refused (`ck_dispatch_serial_status_follows`, `ck_dispatch_order_status_follows`). So no statement can write a wrong state, also not one that knows the function. New functions: `phase09_delivery_status`, `phase09_order_delivery`, `phase09_check_order`, `phase09_delivery_state_follows`;
three deferred triggers `trg_dispatch_*` on `identity_serial`, `commercial_customer_order` and `commercial_customer_order_line`.

**Functions and objects of other phases that 0909 replaces** (built from their newest text; the reverse returns them word for word, and is refused with `PHASE09_ROLLBACK_REFUSED` while a delivery state exists):

| Object | Text before | Change |
|---|---|---|
| `identity_serial_guard` (PHASE_02) | 0701 | the edges above |
| `commercial_order_guard` (PHASE_02) | 0023 | the edges of the order; hold of PARTIAL_FULFILLED; `status_before_hold` of a held order does not change (it could be rewritten before) |
| `commercial_line_guard` (PHASE_02) | 0020 | a PARTIALLY_DELIVERED serial of a PARTIAL_FULFILLED order may be lowered, never below what has left (`ck_commercial_line_quantity_left`); delivery states count as released |
| `commercial_change_request_guard` (PHASE_02) | 0025 | requests on a PARTIAL_FULFILLED order: the kinds after release and QTY_CHANGE |
| `ck_commercial_order_hold_consistent` (PHASE_02) | 0019 | knows PARTIAL_FULFILLED |
| `planning_demand_v` (PHASE_05) | 0047 | below |
| `phase06_separation_guard` (PHASE_06) | 0052 | also a PARTIALLY_DELIVERED serial (C9-7) |
| `phase09_lock_order_lines`, `phase09_lock_shipment_facts`, `phase09_check_serial` | 0907 | the orders are locked before their lines; the checks at the commit |

If a later migration of PHASE_02, 05, 06 or 07 replaces one of them, 0909 has to start from that text: `test_the_replaced_texts_are_the_newest_ones` fails then.

**What changed in the code of other phases.**
- PHASE_02: `HOLDABLE`, `ORDER_MACHINE`, `is_released`, `check_kind_allowed`, `apply_change_request` (asks the quantity again, then tells the delivery). A partly delivered order may be held, get a new due date, and **a partly delivered serial may be lowered to what has left** (DEC-128 (a), DEC-127,
  C9-8). Below that: `QTY_BELOW_SHIPPED` (409; a reason of our contract fragment, answered by our side of the port). Lowered to exactly what has left, the serial and its order close. What is on its way back counts as left until it is counted.
- PHASE_05: the firm demand of a partly delivered order is what is **still owed**, and a line that owes nothing is not in it. So work orders and material separations made after a departure are for the rest. A forecast stays consumed by the whole order line (DEC-089 (a)):
  a delivery never gives its forecast back. `listDemands` shows the real `order_status`.
- PHASE_07: nothing. Its commands and guards refuse only a CANCELLED serial, so work, booking and receipts go on for a PARTIALLY_DELIVERED one (tested).
- Locks: order, order lines, serial. Our commands took the orders only shared; two commands on two lines of one order would then have waited for each other.

**Refused, because nobody has decided it.**
1. Who closes an order, and what CLOSED means after FULFILLED? STATE_TRANSITIONS keeps this step BLOCKED; DEC-020 decides the serial only.
2. More pieces for a partly delivered or a fulfilled order (`RELEASED_KIND_NOT_ALLOWED` / `STATE_NOT_ALLOWED`): a new order, or a change?
3. A lower quantity for a serial of which nothing has left, after the release (as before 09.6), also when another line of the order has left.
4. A FULFILLED order takes no request at all, also no new due date. When goods come back it is PARTIAL_FULFILLED again and does.
5. When a quantity is lowered, what happens to pieces that are already being made, to the open work order and to issued material? Today nothing: they stay, and surplus goods stay in the store.
6. Should a departure or a re-opening ask planning for a new schedule? The new events are not connected to the planning or warehouse needs, because every departure would raise one. A stored run is refused as stale anyway (`INPUT_SNAPSHOT_STALE`).

**For the shared registers at the integration.**
- `docs/integration/EVENT_CATALOGUE.md`: `identity.serial.delivery_status_changed` (id, status; one per step, so two when a serial closes) and `commercial.order.delivery_status_changed` (id, status, version). Audit actions `identity.serial.delivery_status`, `commercial.order.delivery_status`.
- `docs/api/openapi-draft.yaml`: `createChangeRequest` and `applyChangeRequest` can answer our reason `QTY_BELOW_SHIPPED` (409); the descriptions of `SerialStatus` ("PHASE_02 writes ALLOCATED/CANCELLED only") and `CustomerOrderStatus`; `PlanningDemand.quantity` = what is still owed.
- The tracking list of the serial page has a closed list of kinds in the contract; the new steps are not shown there until it gets one.
- `docs/discovery/STATE_TRANSITIONS.md` §5.4, the row of the delivery: "IN_PRODUCTION → PARTIALLY_DELIVERED; IN_PRODUCTION / PARTIALLY_DELIVERED → DELIVERED → CLOSED in one command; CLOSED → PARTIALLY_DELIVERED when pieces are owed or a return is open again (DEC-020; 0909)".
  Its row RELEASED_TO_PLAN of the order: "→ PARTIAL_FULFILLED ↔ FULFILLED, derived from the serials (0909); FULFILLED → CLOSED stays BLOCKED".
- `CHANGELOG.md`: one line. Renumber 0909 with the others (§2); its docstring and `phase09_names.DELIVERY_STATUS` name it. Every database has to run it.

## 36. Fifth merge: PHASE_08 at 51b02a6d (2026-12-30)
One merge commit, exactly that state (08.4b, reviewed: PASS). It brings the HTTP API of Quality (39 operations), matrix 8.1 (`0808_phase08_matrix_v81`) and the subtraction of returns. It brings nothing new of PHASE_06 and PHASE_07.
Order of the migrations: … 0800 – 0808, 0900 – 0909; one leaf; **0900 depends on 0808**. 0804, 0805 and 0807 were changed in place, so **every database that has 0804 or later must be created again**. Contract still 0.21.0-draft.

**Conflicts and how they were solved.**

| File | Kept |
|---|---|
| `engine/events.py`, `event_catalogue.golden.json` | Our last migration (0909); it is the leaf |
| `test_phase03_migrations.py`, `test_phase04_migrations.py`, `test_phase06_matrix.py` | Theirs (`V81`, `MOVED_ON`), with `phase09_names.HEAD` as the last migration |
| `test_phase08_migrations.py` | Theirs; only our comment beside the same line |
| `test_phase08_matrix.py` (no conflict, adapted after the merge) | Their two new tests of 0808 expected it to be the leaf. They go to it first, so our tables on top are not in the comparison, and end at `phase09_names.HEAD` |

The functions that 0904 – 0909 read (`phase08_record_balance`, `phase08_receivable`, `phase08_required_grade`, `phase08_permit_fits`) did not change, and 0808 defines none. 0909 replaces no function of PHASE_08.

**What changed for us.**
1. **Quality subtracts the other returns of the same shipment line**, at our request and at its decision, under a lock of the line. `partners.shipped_with(line)` stays the plain number as first booked: it reads the DISPATCH entries of the ledger, which are never changed. A wrong departure, a corrected
   result and a decided return change nothing in it (`test_the_numbers_of_a_line_stay_as_first_booked`). The notice always names every release of the line, so all lists of a line are equal and the limit for partly overlapping lists (their §31) does not concern us.
2. Quality itself refuses the third piece of a release under which two left (`RETURN_QUANTITY_EXCEEDED`), and the return can still be decided correctly (`test_quality_counts_the_earlier_returns_of_the_line`). Our guard `ck_dispatch_return_within_release` stays behind it:
   `test_more_than_left_after_an_earlier_return_stays_in_quarantine` switches both of their checks off and shows it.
3. **Every reason that Quality can give inside our commands is now one of ours** (`partners.THEIRS`), so it has a Persian text in `labels09.ts` already: `RETURN_QUANTITY_EXCEEDED` → `RETURN_EXCEEDS_DELIVERED` (at `counted_qty`); `RETURN_REQUEST_CONTENT_DIFFERS`, `RETURN_ALREADY_DECIDED`,
   `RELEASE_NOT_ON_HOLD` → `STATE_NOT_ALLOWED`; `SUBJECT_REFERENCE_MISMATCH`, `RELEASE_NOT_OF_RETURN` → `INVALID`. A test reads their source, so a new reason there fails here first.
4. Locks: their lock of the line comes before the releases, and our count holds the releases already. Both sides take the work orders and batches first, so there is no circle (`test_a_count_and_a_decision_on_two_returns_of_one_line`, both orders).
5. `quality.blocked_goods.hand_over` is seeded with exactly the holders that our tests seeded, so that seed is gone. No PHASE_09 permission is seeded by 0808. `phase08_world.seed_permissions` is still needed: its role holds every quality permission, and one person of the tests plays several of them.
6. `Plant.came_back(line=…)` of their tests replaces nothing here: our returns go through our own commands. We use it to play a return that the store does not know.

**Open points for PHASE_08.**
- `endBlockedGoodsDisposition` is routed now but does not ask `partners.blocked_pieces_gone`; their §31 says that it must before the command is served. `decideBlockedGoods` does not ask `partners.free_in_store` either.
- `releaseProductHold` does not look at an open notice of a wrong grade. When the hold is lifted between `returnWronglyGradedStock` and the count, the count is refused (`STATE_NOT_ALLOWED`) until Quality holds the release again (`test_a_wrong_grade_is_counted_while_quality_holds_it`).

**What the next merge brings** (neither is reviewed yet, so neither is here).
- PHASE_08: `0809_phase08_count_raises_released_lot`. 0900 must then depend on it.
- PHASE_07 at 612dd5e9, with PHASE_06 up to 0063: matrix v6.3 and contract 0.22.0-draft. Check the places that name 0061 as the last one, the dependency of 0700 and `PREVIOUS_VERSIONS` of 0803 and 0808.

## 37. After the review of 09.6 (REV-1941 – 1946) and two gaps of the store (2027-01-02)
Nothing is decided here that the employer has not decided; what was missing for a decision is under "Open questions".

| Finding | What changed | Proof |
|---|---|---|
| REV-1941 | `programs.demand_buckets`: a ledger row counts up to the **present ordered quantity** of its line, the rest is `consumed_stale`. Forecast 25, order 10 consumed, 3 gone, lowered to 5: total 22 (was 17). The ledger is not written, and a delivery alone gives nothing back (DEC-089 (a)) | `test_a_lowered_quantity_gives_its_forecast_back`, `test_delivered_pieces_do_not_give_their_forecast_back` |
| REV-1942 | `planning/snapshot.py`, `apply.py`: a serial with frozen operations that is no demand any more comes in with what it still owes. A frozen operation keeps the quantity and the minutes it was planned with, the open ones are planned for the rest; a delivered serial keeps only its frozen operations, has no due date and gets no new commitment | `test_phase09_delivery_planning.py`: plan, apply, departure, run and apply again; also outside the scope, and a held order |
| REV-1943 | A request that is open when the order becomes FULFILLED: reject and withdraw work, **also the withdrawal of an approved one**; approve and apply answer `STATE_NOT_ALLOWED` at `order`, and the database refuses the approval too (`ck_commercial_cr_order_fulfilled`). Page 33 offers only what works and says why | `test_a_request_of_a_fulfilled_order_…`, `test_an_approved_request_of_a_fulfilled_order_…`, `test_planning_rejects_but_does_not_approve_…` |
| REV-1944 | 0909 forward brings older departures along: serials, their orders, and what a held order returns to. Three statements over all rows; a second time they change nothing. A departure whose serial or order is in a state that cannot follow stops the migration (`PHASE09_DELIVERY_STATUS_UNCLEAR`) instead of staying wrong in silence. **No audit row and no event is written for it.** The reverse does not change: it returns the texts and is refused while a delivery state exists | `test_departures_older_than_the_states_are_brought_along`, `test_a_departure_in_an_unexpected_state_stops_the_migration` |
| REV-1945 | The order line says `shipped_qty` = the pieces that have left and are not owed again, for everybody who may read the order and without a dispatch right. Absent while it is 0, so every other answer is exactly the one of PHASE_02. The order page shows "ارسال‌شده / مانده"; the change form offers only the serials that can be lowered and names the lowest quantity | `test_the_order_says_how_many_pieces_have_left`, `phase02.test.tsx` |
| REV-1946 | (a) docstring of `demand_buckets`; (c) labels of the order states (`AlterField` in 0909, nothing in the database). (b) The report schema knows only COMPLETE, PARTIAL and BLOCKED, so `REPORT.json` cannot say IN_REVIEW; PARTIAL is its nearest value until the step is accepted | – |

**Runs made before this version.** `SNAPSHOT_VERSION` is 2 (3 since §38), so the input hash of every older run differs. A stored run stays readable and a queued one is still solved, but applying it is refused with `INPUT_SNAPSHOT_STALE` and writes nothing; a new run goes through (`test_a_run_of_the_old_snapshot_version_is_not_applied`). Runs that are approved and not applied at the update have to be made again once.

**The blind count.** New operation `listFgCountGoods`, `GET /fg/counts/{count_id}/goods`, with `fg.count.manage` like the line itself: serial, grade and release of the goods in the place, **no quantity**. Only while the count is OPEN (409 after it). With `serial_number` it gives every release of that serial that the store ever received, for goods that lie where the books do not have them.
Goods of a return are not in it: they have no release and cannot be counted. The dialog of page 26 uses only this; while it is open the page reads no stock, receipts, ledger, discrepancies or figures. The fragment has 51 operations and 44 paths now.

**`serial_number`** is in discrepancies, ledger entries (also the answers of a move and of an issue), returns and count lines. The pages no longer ask for it one by one.

**Open questions.**
1. **The book quantity in other answers while a place is counted (rest of REV-1924).** The goods list and the dialog are blind, but whoever holds `fg.stock.read` can still open stock, receipts, ledger or the receivable releases in another window. Hiding them is a new rule: the same warehouse officer receives, enters Rahkaran numbers, moves and picks in that place during the count, and DEC-131 says only that the count is blind and that another person approves. Options: (a) leave it, the count is approved by another person anyway; (b) hide the quantities of the counted place from whoever started or counted in the open count, until the submit; (c) like (b), and stop moves and picks there during the count. Recommended: (b). Built: (a) until 09.7, (b) since 09.7b (§42).
2. An approved request of a fulfilled order is withdrawn by its requester. This is the narrowest way out that we found; it is possible only while the order is FULFILLED. Is that right, or should somebody else close it?
3. Frozen operations stay in the plan for good: every new version copies them from the one before, also when they are past and when the serial is delivered or its order closed. Nothing takes them out (corrected by REV-1949; "until they are past" was wrong). When may they leave the plan: when they are past, when the serial is delivered, or never? Built today: never.

**For the shared registers at the integration.**
- `docs/api/openapi-draft.yaml`, `CustomerOrderLine.properties` (not required): `shipped_qty: {type: integer, minimum: 1, readOnly: true, description: Pieces of the serial that have left the factory and are not owed again; the quantity cannot be lowered below it (QTY_BELOW_SHIPPED). Absent while it is 0.}` It stands under `x-aleekhan-fragment.extends` of our fragment until then; that block goes away at the merge. **Until then a strict client of the shared contract would not expect it.**
- The same file, `withdrawChangeRequest`: also from APPROVED while the order is FULFILLED. `decideChangeRequest`, `decidePlanningChangeRequest`, `applyChangeRequest`: `STATE_NOT_ALLOWED` at `order` when every piece has left.
- `docs/discovery/STATE_TRANSITIONS.md`, change request (two tables, rows `withdrawChangeRequest` and `withdraw_change_request`): "APPROVED → WITHDRAWN, by the requester, only while the order is FULFILLED (0909)"; "SUBMITTED → APPROVED is refused on a FULFILLED order".
- `docs/api/API_RUNTIME.md` (§31): 52 operations (since §43).

## 38. After the second review of 09.6 (REV-1947 – 1949) (2027-01-02)
Files of PHASE_05 changed: `planning/programs.py`, `snapshot.py`, `apply.py`, `solver.py`, `read_models.py`, `test_phase05_engine_pure.py` and `test_api_phase05_flows.py`. No migration, no change of the contract.

| Finding | What changed | Proof |
|---|---|---|
| REV-1947 | `programs.valid_consumption`: the consumption of a forecast line is weighed for the whole line, `min(forecast, present ordered quantities of its matching lines that have a ledger row)`, not row by row. Forecast 25, orders of 20 and 10 that took 20 and 5, the first one lowered to 10: total 25 (was 30). 22 of REV-1941 stays 22, a delivery gives nothing back, a cancelled or no longer matching line does not count | `test_rev1947_…` and `test_property_rev1947_…` (200 random cases), `test_two_orders_of_one_forecast_line_cover_it_together` (real orders) |
| REV-1948 | A frozen operation is carried over as the committed version has it: times, resources, quantity, minutes, standard. Neither the released route nor a published standard is asked for. One that the released route does not have comes before the first open operations of the serial. If the open work cannot be planned (no route, standard, line or people), the run says why as before, the serial stays in with its frozen work only (`carried_only`) and gets no commitment; the others are planned. Frozen work before or after the horizon no longer makes the model infeasible | `test_frozen_work_is_carried_over_…[standard, route]` (one serial delivered, one in work), `test_open_work_that_cannot_be_planned_…[standard, package, people]`, `test_frozen_work_stays_in_the_plan_when_it_is_long_past`, two solver tests `test_rev1948_…` |
| REV-1949 | §37, open question 3 says what the code does | `test_frozen_work_stays_in_the_plan_when_it_is_long_past` |

**Consequences.**
- REV-1947 changes one expected number of PHASE_05, `test_program_versions_forecast_consumption_and_aggregate_demand`: forecast 25, three orders of 10 that took 10, 10 and 5, one of the first two cancelled. It expected a total of 30 and now expects 25 (stale 5, not 10). A cancelled order is the same case as one lowered to nothing: the two that stay cover 20 of the 25. The problem `CONSUMPTION_STALE` is still reported.
- `SNAPSHOT_VERSION` is 3: a run that is not applied at the update has to be made again once (as in §37).
- A commitment of a serial is TENTATIVE while the standard of one of its frozen operations is no longer PUBLISHED. DEC-085 (a) and the guard of 0047 ask for it; before, the frozen operation silently took the newer standard.
- A scenario with a scope is still refused (`APPLY_SCOPE_INCOMPLETE`, REV-0532) when a serial **outside** it holds a commitment and only its frozen work can be carried. Way out: take the order line into the scenario, or plan without a scope; its commitment then ends, and the run names the reason.

**Open points.**
1. An order that came when the forecast line was used up has no ledger row, and gets none when another order gives something back: the bucket stays `consumption_pending` and counts it twice until a new program version. As for cancelled orders since 05.6 (REV-0539); a correction needs a reversal in the ledger, which DEC-089 does not decide.
2. After a newer route is released, the operations of the old one and of the new one have nothing in common in the data. A serial whose cutting is frozen in the old route gets **every** operation of the new one planned, a new cutting too. Production keeps the route that its work order pinned. Should planning follow the pinned route for a serial in work?
3. A serial in work whose open operations do not fit into the horizon still makes the whole run INFEASIBLE, because frozen work forces the serial into the plan. Not changed here.
4. Because frozen work never leaves the plan (§37, question 3), a machine that did such work and is retired afterwards would stop every later run: 0047 lets a machine go that has no **future** work, and refuses any new allocation of a retired one. Read in the guards, not tried. The answer to question 3 decides how to solve it.

## 39. Security and operations: 09.7 (2027-01-02)
No migration, no change of the contract, no permission seeded. Checklist with the threat analysis, findings F-1 to F-10 and the open signatures: `docs/security/PHASE_09_SECURITY_CHECKLIST.md`. Logs: `reports/phase-09/step-7/logs/`.

**Code.** `Phase09View.finalize_response` puts `Cache-Control: no-store` on every answer; before, the answers of all writes had none (F-1). The shared write helper `api/idempotent.py` has the same gap for PHASE_01 – 08: for its owner.

**Tests.** `test_phase09_step7_privacy.py`: the receiver in no table, answer or log record except masked in `getShipment`; no right from a migration; unknown ids in bodies, ids of another kind of record; a goods list that does not change with picks and holds; `no-store` on all operations; hostile values in every field, query parameter and write header. `test_perf_phase09.py` (`-m perf`, about 6 minutes, most of it to build the world): 241 serials, 1,440 shipments, 11,361 ledger entries. Every list, summary and departure stays far below the budget and no index was missing. A page of 50 asks as often as one of 5, except for the two lists of §31.

**Drill and rehearsal.** `seed_phase09` in the PHASE_09 builders, `ops/backup/drill_verify_phase09.py`, scenarios M and N of the rollback rehearsal. The drill rows come from the builders: no audit, no event. **When the matrix is seeded:** change the seed to the engine, and replace the check "nobody has a right of this phase" in the verifier and in the privacy test by the matrix.

**Other files of the platform changed**: default database names of `drill.sh` and `roles_check.sh` (now with `test_`, which the builders ask for; a drill prefix without it is refused), `drill_verify_phase02.py` leaves out the made-up year 1300, the perf stage of `tools/ci_local.sh`, five files in `docs/ops/`.

**Open for the employer** (checklist section 7; nothing decided here): the matrix and DEC-019; stock that a counter can read during his count; the correction of one's own delivery result (REV-1904); the limits of a late departure (REV-1903); found pieces (N9-16); personal data in reasons and how long proofs are kept; old picks that nobody is told about.

## 40. Sixth merge: PHASE_08 at beea2c7c (2027-01-02)
Exactly that state (08.4c to 08.4e, reviewed: PASS). It brings `0809_phase08_count_raises_released_lot` and, through PHASE_07 612dd5e9, PHASE_06 up to 0063: matrix v6.3, contract 0.22.0-draft.
Order of the migrations: … 0062, 0063, 0700 – 0703, 0800 – 0809, 0900 – 0909; one leaf; **0900 depends on 0809**. Earlier ones were changed in place, so **every database must be created again**.

| Conflict | Kept |
|---|---|
| `engine/events.py`, `event_catalogue.golden.json` | Our last migration (0909) |
| `test_phase03/04/05/06_migrations.py`, `test_phase06_matrix.py`; `test_phase04_dec011.py` (no conflict, adapted) | Their text with `phase09_names.HEAD` as the last migration |
| `test_phase08_matrix.py` | Theirs; it goes to 0808 itself now, so our step before it is gone |
| `planning/snapshot.py` | Both. DEC-011 items 7 and 8 (an estimate, or a standard flagged for re-study, never makes a commitment FIRM) also hold for the frozen operations of a serial: `_standards_published` |
| `ActionError.tsx` | Both: `says` (a whole sentence of the page, theirs) goes first, then `reasons` and `title` (ours) |
| `errorLabels.ts` | Both: `REASON8` before `REASON9` |

0909 replaces no function that 0062, 0063 or 0809 define. `rollback_rehearsal.sh` went back to 0809 then; since §44 it goes back to 0811.

**Not merged:** PHASE_07 fc901adc (PHASE_06 up to 0064, matrix v6.4, their 0700 – 0703 behind it). Their review of the pages (07.5) asked for rework, and the branch has moved on since. After their PASS: 0700 depends on 0064, all databases again.
**Done in §44.** PHASE_08 after beea2c7c brings `quality/ports.py`: connect `free_in_store` and `blocked_pieces_gone` in `PlatformCoreConfig.ready`; `BLOCKED_GOODS_STILL_IN_STORE` and `GRADED_RETURN_STILL_OPEN` need an entry in our test that reads their refusals. We confirmed that an open notice without a receipt is always a wrong grade.

## 41. Started work that stopped the plan of everybody: REV-1951 and REV-1952 (2027-01-02)
New migration `0910_phase09_frozen_allocations` (temporary number, depends on 0909, one leaf). No table, permission or contract change. Files of PHASE_05 changed: `planning/solver.py`, `apply.py`, `read_models.py`, `test_phase05_engine_pure.py`; two guard functions of 0047 are replaced by 0910.

| Finding | What changed | Proof |
|---|---|---|
| REV-1952 | `solver.py`: whether a serial is in the plan is asked for its **open** work only. Work in progress whose rest does not fit into the horizon is left out as a whole, like a serial that has not started, with the same HARD `CAPACITY_INSUFFICIENT` for the serial; its frozen work stays. It gets no date and no commitment. All others are planned and the plan applies. Apply and both impact views ask `apply.without_open_work(run)`: `carried_only` of the snapshot, or a serial that the run names in its `CAPACITY_INSUFFICIENT` rows | `test_rev1952_…` (now, long past, after the horizon; work and waiting), `test_open_work_that_does_not_fit_…`, `test_a_serial_that_does_not_fit_keeps_its_commitment_…` (REV-0532), `test_transfers_and_fast_track_count_…` |
| REV-1951 | 0910: the guards of the allocations of a run and of a version let a row pass for a machine that is RETIRED, or whose approved slots are fewer now, **only** when it repeats a frozen allocation of the version that the run started from: same serial, operation, machine, slot, start and end, and the run lists the operation as frozen. Every other use is refused with the same message as before | `test_phase09_machine_out_of_use.py`: retired and slots, through run and apply, twice in a row; every deviation refused in both tables; a machine out of use gets no open work |

**0910.** Base: the texts of 0047, which no later migration had replaced (`test_the_replaced_texts_are_the_newest_ones`). The reverse returns them byte for byte and is **never refused**: the guards look at new rows only, stored ones stay valid and readable. After a reverse, new runs fail again, with nothing written, while a machine out of use has frozen work; forward heals it. So the code must not go back below 0910 on a system where such a machine exists. The base version may be superseded when the row is written: the apply supersedes it first, and an outdated run is refused by the apply.

**What does not change.** The snapshot and its hash are the same (`SNAPSHOT_VERSION` stays 3): a run that is approved and not applied stays valid. Transfers count the serial as not scheduled and its frozen work as work of the line. With FastTrack a request on such a serial shows it as unscheduled.

**Other resources.** A person who left: the guard only asks for the entry in the roster, so past work never stopped a run (tested). A closed line: no guard asks for its state (tested).

**Open points.**
1. **The open work of a serial in progress is planned on its line also after the line was closed** (INACTIVE), without a warning (tried). It is no stop of the plan, so it is not changed here. To decide: leave it out with a reason (`NO_ELIGIBLE_LINE`) until a planner acts, or let it go on another line of the same product type. The first one invents no rule and is recommended.
2. Closed by REV-1957, see below.
3. Work of a retired machine still counts in the list of bottlenecks (`run_impact`), without available minutes and so at the top. It goes when past work may leave the plan (§37, question 3). **Nothing here depends on that answer.**
4. Order of the migrations now: … 0900 – 0911 (§43); section 40 and the log evidence in the security checklist name 0909 as the last one. `drill.sh` expects 12 rows.

**After the review of 09.6d (REV-1956, REV-1957).** Files of PHASE_05 changed: `planning/solver.py`, `scenarios.py`, a comment in `snapshot.py`, `test_phase05_engine_pure.py`, `test_api_phase05_flows.py`. No migration; the snapshot and its hash are the same.

| Finding | What changed | Proof |
|---|---|---|
| REV-1956 | Work in progress comes first again, as it did from 05.3 until 09.6d. Before the objective of DEC-088 the solver finds out how many serials with frozen **and** open work fit together; the plan then holds at least that many, whatever it costs the serials that have not started and also when the started ones are late. If all fit, this is exactly the earlier model. If not, the largest number of them is planned and the objective decides which; only then is one left out (REV-1952). Serials with frozen work only do not count | `test_rev1956_a_started_serial_comes_before_new_ones` (both repros), `test_property_rev1956_…` (random cases against the earlier forced model: same plan value, and the best number when it has no plan) |
| REV-1957 | `scenarios._horizon` (new scenario, repair): a horizon that does not start and end on a whole minute is refused, `VALIDATION_FAILED` / `INVALID` at `horizon_from`, `horizon_to` or both | `test_rev1957_a_horizon_is_on_whole_minutes` (API, three cases) |

- **Why a step and not a weight.** One more dominating weight multiplies the objective by the number of started serials, and plans that fit today would be refused with `MODEL_TOO_LARGE`. The step has its own small model (the started serials and the frozen work) and leaves the weights alone.
- **Time and gap.** The first step gets at most half of the time limit, the second one the rest. OPTIMAL is reported only when both are proven; otherwise the run is FEASIBLE / TIME_LIMIT and its gap is at least the one of the first step. In that case a started serial that fits may be left out; the run names it.
- **What "started" and "work in progress" mean in this section** (REV-1960): the serial has at least one **frozen operation in the committed plan**, that is one marked as frozen or planned to start before now. It is **not** read from what the shop floor has recorded. A serial that was begun early, without such an operation, has no precedence; one whose planned start has passed has it although nobody has begun. So since 05.3.
- **For the employer** (asked in the review): serials that have started in this sense before orders that have not. Built: yes, as it always was. Another answer changes one step of the solver.
- **For `docs/api/openapi-draft.yaml`** at the integration, `horizon_from` and `horizon_to` of the scenario and of the repair: "On a whole minute (seconds 0), otherwise VALIDATION_FAILED / INVALID." No new code. The page sends whole minutes.
- **A schedule version whose horizon has seconds** (possible through the API until REV-1957; REV-1959) is planned again from a horizon on a whole minute, also when its machine is out of use. Frozen work keeps its exact times: run and version are written with the start and end of the base version, no longer with its minutes counted from the new horizon. For the search its minutes are rounded outwards, so open work starts after it, and frozen uses of one person or machine that touch inside a minute are one block (`snapshot.frozen_times`, `solver.frozen_uses`). Stored data are not changed. For versions on whole minutes the snapshot, its hash and the plan are the same as before; for one with seconds the hash differs, so a run that was calculated and not applied has to be made again (`INPUT_SNAPSHOT_STALE`). A repair that gives no horizon takes the one of the version and is refused (400 at the field) when that has seconds. Proof: `test_rev1959_…` (retired and not, twice in a row; open work behind frozen work; the block), all failing or impossible on the old code.

**REV-1966:** two frozen uses of one resource are one block only when they share a single minute; a larger overlap is damaged data and the checker still reports it.

## 42. The counter does not read the stock of his place: 09.7b, F-2 (2027-01-02)
Option (b) of §37, question 1. DEC-188, PROVISIONAL by the two-hour rule since 2027-01-02, 12:39 UTC (card of 10:10 UTC still open). No migration, no permission, no change in `dispatch/` or in any rule of a command.

**Rule.** While a count is OPEN, whoever **started it or has a line in it** gets `null` instead of every quantity of that place and of every sum that tells it. The row stays, and `hidden_by_count` names the count. Everybody else, the approver included, sees what he saw before, and after the submit so does the counter (`expected_qty` of a count stays hidden from its makers, as before).

**One place.** `api/phase09/blind.py`. `FG_COUNT_HIDES_STOCK = False` in the Django settings switches it off; `hidden_by_count` is then always null and every answer is the former one (tested).

| Answer | Hidden |
|---|---|
| `listFgStock` | the place: on hand, picked, dispatchable. The same release in **another** place: dispatchable only, because the free pieces of the whole release limit it |
| `listFgReceipts`, `getFgReceipt`, answers of receipt and match | released and counted quantity, of receipts into the place and of every release that lies there |
| `listFgLedger`, answers of a move and of an issue | quantity of entries from or to the place, and the **whole history** of a release that lies there |
| `listReceivableReleases`, `listFgDiscrepancies`, answer of the resolve | all quantities of a release that lies there, also `released_qty`: in the usual case it is the number itself |
| `getFgSummary` | `receivable_qty` and `dispatchable_qty` of the whole store, as soon as one release lies in the place |
| `listOpenCommitments` | `dispatchable_qty` of a serial with goods there |
| shipments (reads and answers of writes) | the quantity of picks from the place. The quantity of the line stays: it is what the customer gets |
| returns (reads and answers of writes) | quantity, counted quantity and outcomes of a **closed** return whose good part went there under its new release, and its ledger entries |
| other counts of the same place | counted and expected quantity. His own open count is not cut |

**Returned goods are shown** (REV-1962, 09.7c): they have no release until QC decides, no count can count them, and a return can be closed by the person who counts its quarantine. This holds for the stock row, the return and its ledger entries. As soon as the good part lies somewhere under a new release it is a countable good like any other and is covered: stock, whole history, receipts, commitments and the return that it came from. Goods of a normal release in the same quarantine are hidden.

No quantity of the store, so unchanged: eligibility (reasons), dispatch summary, locations, sales documents, closeout, goods list of a count. Refusals never had a number.

**Cost.** One query for everybody, at most two more for somebody who is counting, whatever the page size (`test_the_cost_is_bounded`); the perf test stays inside its bounds.

**What the counter loses, and what goes on.**
- The store is not stopped. Receiving, Rahkaran numbers, moves, picks and departures work in the place as before, also for the counter; he only gets no number back and types the quantity without a proposal. Pick, move and receive dialogs work without the limit on the screen; the server still checks it.
- In the summary cards he sees "پنهان" for two figures, for the whole store and not only for the place.
- Nobody can hide anything from somebody else by starting a count: only starting or counting oneself hides. Recording a line is an own act with `fg.count.manage`.
- **An open count does not end by itself**; there is no expiry. Since 09.7d its starter cancels it while it has no line (§43). With a line anyone with `fg.count.manage` submits it, and then it is decided. Until then the numbers stay hidden from who started it or counted in it. Before this step a forgotten count did no harm.

**Open rest, to be closed before permissions are seeded** (REV-1961). `GET /production/batches` and `/production/batches/{id}` (PHASE_07, `production.batch.read`, which both warehouse roles have) give `fg_received_qty` and `receivable_qty` of a batch. While all of a batch lies in one place and nothing has left, that is the book quantity of the place. No page shows it, only the API. The field belongs to PHASE_07; asked there, not changed here.

**Final count in the receive dialog** (REV-1963). While the quantity is hidden and "final count" is ticked, the dialog says without a number that a discrepancy opens if fewer pieces are entered than could be received.

**Open questions.**
1. §37, question 1 itself. Answer (a): set the switch to False. Answer (c), stopping moves and picks, would be a new rule in `dispatch/`.
2. Should a count that was started by mistake have a cancel? Proposed: yes, by its starter while it has no line. **Built so in 09.7d (§43)**; the card of the employer is open.

**Contract** (`docs/api/planned/phase-09.yaml`): nullable quantities and the required field `hidden_by_count` (`HiddenByCount`) in `FgStockRow`, `FgReceipt`, `FgDiscrepancy`, `ReceivableRelease`, `FgLedgerEntry`, `FgCountLine`, `FgSummary`, `OpenCommitment`, `DispatchReturn`; new answer schemas `ShownPick` and `ShownOutcome`, so that the requests keep `ShipmentPick` and `ReturnOutcome` with a number. `decided_parts` is never null. Still 51 operations and 44 paths (52 and 45 since §43). A client has to treat null as "not shown" and never as 0.

**Pages 26 and 27.** "پنهان" in place of the number, and once above the table or in the dialog: "در حال شمارش؛ موجودی تا پایان شمارش پنهان است (شمارش FC-…)". What cannot be closed by the system (paper, a colleague, memory, trial) is in the security checklist, F-2.

## 43. A count that was started by mistake is cancelled: 09.7d (2027-01-02)
Recommended answer to §42, question 2. The card of the employer is open; another answer wins. New migration `0911_phase09_count_cancel` (temporary number, depends on 0910, one leaf). No new permission and nothing seeded.

**Rule.** Who **started** a count cancels it while it is OPEN and has **no line**, with a reason (3 to 500 characters). Last state CANCELLED; nothing is posted and nobody has to agree. With a line, also one that says 0, the cancel is refused and the normal way applies: submit, and another person decides. Nobody else can cancel, also not the warehouse manager.

| Where | What |
|---|---|
| Database (0911) | `cancelled_by`, `cancelled_at`, `cancel_reason`, all three exactly in CANCELLED (`ck_fg_count_cancelled`); by the starter (`ck_fg_count_cancelled_by_starter`), who takes the step himself (`ck_fg_count_step_by_actor`); no line (`ck_fg_count_cancel_without_lines`); edge OPEN → CANCELLED only, last state, and the columns are written by the step only. Replaced from 0903 / 0904: two CHECKs, three trigger lists, `phase09_count_guard` |
| Command | `cancelFgCount`, `fg.count.manage`, key and version as the submit. Audit `fg.count.cancel` with the reason, event `fg.count.cancelled` with ids and state. Another person, another state or a line: `STATE_NOT_ALLOWED` at `count_id`; the page offers the button only where it works, so no new code was needed |
| API | `POST /fg/counts/{count_id}/cancel`, body `FgReasonRequest`. `FgCount` has four new required fields: `started_by`, `cancelled_by`, `cancelled_at`, `cancel_reason`. 52 operations and 45 paths |
| Page 26 | "لغو شمارش" in the dialog, for the starter and without lines; the reason is asked in the same dialog. State "لغو شد"; afterwards the dialog says who, when and why. Alerts ask for SUBMITTED only, so a cancelled count waits for nobody |

**A line and the cancel at the same time.** A line locks its count before it is written (0904), the cancel locks the same row. A cancel that waited for the line sees it and is refused; a line that waited for the cancel finds the count CANCELLED and is refused. Through the API the later one gets `VERSION_CONFLICT` already, because every line raises the version. Tested in both orders, in the database and through the engine.

**After it.** The place is free for a new count (it always was: several counts of one place may be open). The numbers are back for him at once, unless he has another open count there.

**What it does not prevent.** He may look at the stock after a cancel and start again. He could look before he started, too: see "what he read before the count" in F-2. Every start and every cancel is in the audit and in the list.

**Not covered.** A count with a line whose starter is away, and a count without lines whose starter is away: the second one can only be ended by counting something and the normal way. It hides numbers from nobody but him.

**Reverse of 0911.** Refused (`PHASE09_ROLLBACK_REFUSED`) while a cancelled count exists: the earlier tables have no place for who, when and why. Without one it restores every text of 0903 / 0904 word for word; other counts keep their rows. A system that uses the cancel goes back with a backup or with the code only.

**Found on the way.** Two engine tests that compare a view with the contract (`test_reads_have_the_shape_of_the_contract_…`, stock and delivery) had been failing since 09.7b: `hidden_by_count` is added by the API and not by the engine. They were not among the tests run for 09.7b and 09.7c. Only the tests are corrected.

**Not run with 0911:** `drill.sh` and `rollback_rehearsal.sh`; their expected numbers and texts are adapted (12 rows; scenario M goes back over 0911 and 0910).

**For the registers at the integration.** `docs/api/API_RUNTIME.md`: 52 operations. `STATE_TRANSITIONS.md`, count of finished goods: "OPEN → CANCELLED, by its starter, no line, reason (0911)". The permission text of `fg.count.manage` in the matrix: "start, count, submit, and cancel one's own count before the first line".

## 44. Seventh merge, and Quality asks the store: 09.7e (2027-01-02)
PHASE_08 at 56c992fe (merge 53943732): page 25, `0810_phase08_remnants_stop_with_the_lot`, `0811_phase08_matrix_v82`. **0900 depends on 0811**; earlier migrations changed in place, so every database is created again.

**Connected.** `dispatch/quality_port.py` answers `quality.ports.StorePort`, connected once in `PlatformCoreConfig.ready`. Quality still imports nothing of `dispatch`.

| Question | Answer | Asked by |
|---|---|---|
| `free_in_store` | pieces in every place, without picked ones and without those in a decision | `decideBlockedGoods`; fewer than asked: `BLOCKED_GOODS_QUANTITY_EXCEEDED` |
| `blocked_pieces_gone` | True when no piece of the release lies anywhere, also none picked | `endBlockedGoodsDisposition`; otherwise `BLOCKED_GOODS_STILL_IN_STORE` |

**Locks.** The port locks nothing. Quality holds order, batches, release and hold when it asks. Every pick, move, count, issue and departure of ours takes the same release record before its balance (0904, 0907), so none of them can change the answer until Quality commits, and neither side waits for the other in a circle. Tested on two connections with and without the lock of the audit chain.

**What follows from the rules, and a person will meet.**
- Pieces cannot be told apart. A picked piece keeps a decision open, although it is not part of it. The pick is given back (cancel, or back to draft), the piece is issued under the decision, and then the rest ends.
- A pick and a decision never compete directly: a decision needs a hold, and a hold stops the pick. They meet at the hold.
- Missing pieces are taken out by an approved count first; then the decision ends.

**New refusals.** `BLOCKED_GOODS_STILL_IN_STORE` and `GRADED_RETURN_STILL_OPEN` belong to commands of Quality only. No command of pages 26 and 27 can meet them, so they are not in `partners.THEIRS` and have no second text in `labels09.ts`; page 25 has both texts (`labels08.ts`). `test_every_reason_of_quality_inside_our_commands_is_one_of_ours` fails when one of them enters a function that we call. An open notice without a receipt is always a wrong grade: tested through the commands, from our return to the decision of QC.

**Already connected before, now proven:** a deviation permit shows what has left (`dispatched_quantity`) after a departure, and less after a departure that was recorded by mistake.

**Tests of PHASE_08.** None had to change its expectations; those that need a store bring their own double. Only the first comment of `test_phase08_store_port.py`, one sentence in `quality/ports.py` and the E2E QC-05 (`phase08qc.spec.ts`) changed: its seed has a return that the store does not know, so the refusal reads "نامعتبر است" and no longer "not connected". Take these over in PHASE_08 or keep ours at the next merge.

**One test of ours changed.** `test_a_wrong_grade_is_counted_while_quality_holds_it` lifted a hold between our return and the count. That was the gap we reported; 0805 refuses it now. The test expects that and checks our own refusal behind it with the trigger of Quality switched off.

**Open**
1. **Nobody can read the id of a decision on blocked goods.** Page 26 asks for it, page 25 lists the decisions without it. The hint on page 26 says so now. Needed: the id on page 25, or better a list on page 26 (a read that the store may use, so it touches the matrix). Without one of them blocked goods cannot be issued from the pages.
2. The text "نامعتبر است" for a return that the store does not know tells nobody what to do. With real data it does not occur, because QC gets its returns from the store.

`rollback_rehearsal.sh` (scenarios M and N) and `ROLLBACK.md` go back to 0811 now; not run here.
