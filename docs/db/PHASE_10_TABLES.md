# PHASE_10 tables (step 10.2, ahead of the formal start)

Status: built 2026-12-22 from `docs/discovery/PHASE_10_DISCOVERY.md` sections 5 to 7. PHASE_10 is NOT ACTIVE.
Kept apart from `ERD.md` while several phases work in parallel; merged there when the migrations get their final
numbers. **Nothing is seeded**: no rate, price, metric, person, role or permission. DEC-021 is answered: (c), labour
rates are computed from real pay; machine and overhead rates are entered. P10-D1 .. D9 are open; DEC-022 is answered for
the owner, the names of the approvers are open.

## 1. Migrations (temporary numbers, app `platform_core`)
| Migration | Content | Reverse |
|---|---|---|
| `1001_phase10_schema` | 20 new tables; every CHECK / UNIQUE / FK / index inside `CreateModel`; depends on `0056` | tables dropped |
| `1002_phase10_db_guards` | exclusion constraints, ciphertext CHECKs, `phase10_*` trigger functions, generic triggers, view `hr_pay_record_period_v`, `fk_` renaming | all removed, names restored |
| `1003_phase10_rollback_guard` | seeds nothing | **refused** (`PHASE10_ROLLBACK_REFUSED`) while any PHASE_10 row exists |

No existing table, trigger or function is changed (tested: the schema at `0056` is equal before and after).
To renumber: rename the files, move the dependency of the first one, then change `SCHEMA_MIGRATION_HEAD`, the event
golden file, the `HEAD` pins of the migration tests and the names in `test_schema.py` / `test_phase10_schema.py`.

## 2. Tables
S2 operational, S3 confidential, S4 pay. "Append-only" = UPDATE and DELETE are refused. No table allows DELETE.

| Table | Content | Class |
|---|---|---|
| `costing_rate_card` | code, kind LABOUR / MACHINE / OVERHEAD with its unit; SKILL class, MACHINE_CLASS or driver; one card per class | S3 |
| `costing_rate_revision` | amount, period, proposer, decider, note; labour rate run (LABOUR only) | S3; **S4** for a small group |
| `costing_material_price_revision` | the same per (material, unit, basis); `valid_until`, supplier | S3 |
| `costing_estimate` | style, BOM and OPC revision, quantity, `as_of`, completeness, hash, total | S3 |
| `costing_estimate_line` | append-only; component, source, quantity, rate or price revision, amount or problem | S3 |
| `costing_quote`, `costing_quote_revision` | customer; estimate, unit price, signed margin, validity, review / issue / close stamps | S3 |
| `hr_skill_assessment` | level 1 to 5 of a PHASE_05 skill validity | S3 |
| `hr_certificate`, `hr_training_record` | dates, optional document, revocation | S3 |
| `hr_pay_change_request` | proposed value (ciphertext), start date, stage | **S4** |
| `hr_pay_change_decision` | append-only; one per stage and one per person | **S4** |
| `hr_pay_record` | append-only; the approved ciphertext and start date | **S4** |
| `hr_pay_access_log` | append-only; reader, member, purpose, time, request | S4 |
| `hr_labour_rate_run`, `hr_labour_rate_run_input` | append-only; SKILL class, pay date, member count, minutes, hash, rule version, small-group flag; the pay record and minutes of each member. No value, no rate | **S4** |
| `analytics_metric`, `analytics_metric_revision` | code; formula, sources, dimensions, decision / publish / retire stamps | S2 |
| `analytics_metric_snapshot`, `analytics_metric_lineage` | append-only; value or state per period and dimension values; source rows | S2/S3 |

Money is `numeric(24,4)` in rial. Every money and pay column name is known to `engine.redaction.is_sensitive_key`
(tested against the live schema). Free text (`reason`, notes, `margin_basis`) may quote a value: never put it into
audit values, events or logs.

## 3. Rules enforced in the database
**Common.** Each column of a mutable table is immutable from the insert, or written only by the statement that enters
a named state, or bookkeeping (`IMMUTABLE`, `STAMPED`, `BOOKKEEPING` in 1002; a test checks that nothing is left
out). A wrong proposal is rejected and proposed again.

**Rates and prices.** Periods are half-open `[effective_from, effective_to)`. `effective_to` is set exactly when the
row is SUPERSEDED. Exclusion constraints cover APPROVED and SUPERSEDED rows. At commit a superseded revision must have
a successor that starts on its end date. Order in one transaction: end the old revision, then approve the new one.

**Estimate.** BOM and OPC revisions are APPROVED or SUPERSEDED ones of the style revision. Lines are written only while
DRAFT. A `BOM_LINE` source is a line of that BOM revision, a `TIME_STANDARD` source is a published standard, both with
their revision number. Labour, machine and overhead use only their own kind of rate; a rate or price is approved and
valid on `as_of`; an expired price gives a problem, not an amount. CALCULATED needs lines; COMPLETE means no problem
line; the total is the sum of the lines. Only a COMPLETE estimate is reviewed.

**Quote.** No margin on an INCOMPLETE estimate. Issue: REVIEWED estimate, validity date not past, issuer other than the
author, one ISSUED per quote. Afterwards only the closing status changes.

**Pay.**
- Values are ciphertext of the `identity.crypto` format; the key reference is stored, never the key.
- A decision row must be for the current stage, by a person who is neither requester nor writer of the request nor an
  earlier decider. Inserting it moves the request; the stage cannot be moved in another way.
- A pay record copies ciphertext, key reference and start date of the APPROVED request of the same member, so the
  approved value is provably the value in force. The engine must therefore use the **request id** in the associated
  data of the encryption. The insert sets the request EFFECTIVE and is refused before the start date.
- A record is append-only and has **no `effective_to`**: closing it would be an update. A new record must start after
  the member's newest one, so periods cannot overlap. `hr_pay_record_period_v` derives the end and shows no value.

**Labour rate runs (DEC-021 (c), INV-10-16).** A LABOUR revision must name a run of the class of its card; MACHINE and
OVERHEAD revisions must not. A run is of a SKILL class and not of a future date. Each input is the pay record of that
member in force on `pay_as_of`, one per member. At commit the number of inputs equals `member_count` and their minutes
add up to `total_minutes`; afterwards the set is closed. `small_group` is true for one member; the size above that is
P10-D8 and not checked. `input_hash` must cover record ids, minutes and rule, never a pay value: the hash of one value
can be found by trying.

**Metrics.** One PUBLISHED revision per metric. A snapshot belongs to a PUBLISHED revision, uses its dimensions and has
a value exactly when its state is OK. Lineage names an existing table that is not `hr_pay*` or `hr_labour_rate*`. The number of lineage rows
is declared with the snapshot, checked at commit, and closed afterwards.

**Locks.** Line insert: estimate `FOR SHARE`. Pay decision: request `FOR UPDATE`. Pay record: member
`FOR NO KEY UPDATE`, then request `FOR UPDATE`. Labour rate input: member `FOR SHARE`. Quote issue: estimate `FOR SHARE`.

## 4. Not enforced here
- Amount = quantity x rate, unit conversion and rounding: engine (10.3).
- That a labour rate equals the result of its run, what counts as pay, the minutes, and which members belong to a group
  (all of them, LEARNER included?): engine, after P10-D9.
- Hiding the rate of a small group: it is stored in clear in `costing_rate_revision` and `costing_estimate_line`
  (P10-D8, API).
- Source rows of `OVERHEAD_DRIVER` and `COMPONENT_POLICY` lines: their tables do not exist yet (policy open).
- Class of a rate against the class of the operation, and the unit of a price against the stock unit: engine.
- Audit and outbox rows, permissions, MFA, "read implies log row": engine and API (10.3, 10.4).
- Privileges of the database roles (`ops/db/grants.sql`): see the step hand-off; the read-only role would get SELECT
  on `hr_pay_*` and `hr_labour_rate_*` with the current script.

Not in 10.2: `costing_material_cost_snapshot`, `costing_actual_snapshot`, `costing_variance` and performance targets
(wait for PHASE_07 / 09).

## 5. Tests
`backend/platform_core/tests/test_phase10_schema.py`; synthetic builders `devtools/phase10_factories.py`.
