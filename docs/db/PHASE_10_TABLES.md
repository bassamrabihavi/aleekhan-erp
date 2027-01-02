# PHASE_10 tables (step 10.2, ahead of the formal start)

Status: built 2026-12-22 from `docs/discovery/PHASE_10_DISCOVERY.md` sections 5 to 7. PHASE_10 is NOT ACTIVE.
Kept apart from `ERD.md` while several phases work in parallel; merged there when the migrations get their final
numbers. **No data is seeded**: no rate, price, metric or person. Permissions and roles are seeded by 1004 (P10-D1 (a),
approved by the employer 2026-12-24: [PHASE_10_PERMISSION_MATRIX.md](../security/PHASE_10_PERMISSION_MATRIX.md)). DEC-021 is answered: (c), labour
rates are computed from real pay; machine and overhead rates are entered, overhead per minute of labour. P10-D9 is answered:
pay is the full cost to the employer for one whole Jalali year, divided by the attendance minutes of that year. P10-D8 is approved (2026-12-24), P10-D2 .. D7 are open; DEC-022 is
answered: the owner and HR see pay; production manager, HR manager and owner decide the stages of a pay change.

## 1. Migrations (temporary numbers, app `platform_core`)
| Migration | Content | Reverse |
|---|---|---|
| `1001_phase10_schema` | 20 new tables; every CHECK / UNIQUE / FK / index inside `CreateModel`; depends on `0064` | tables dropped |
| `1002_phase10_db_guards` | exclusion constraints, ciphertext CHECKs, `phase10_*` trigger functions, generic triggers, view `hr_pay_record_period_v`, `fk_` renaming | all removed, names restored |
| `1003_phase10_rollback_guard` | seeds nothing | **refused** (`PHASE10_ROLLBACK_REFUSED`) while any PHASE_10 row exists |
| `1004_phase10_matrix_v100` | permission matrix v10.0: 29 permissions, 4 new roles, 40 grants; no person; no schema change | **refused** (`PHASE10_MATRIX_ROLLBACK_REFUSED`) while a person holds a new role |
| `1005_phase10_labour_overhead` | `hr_labour_rate_run.reveals_pay` with its CHECK; one overhead card per driver; an overhead line may say `RATE_MISSING` without a source, a priced one names the card and number of its rate (trigger); matrix v10.1: `hr.labour_rate.run` for `hr_officer`, the pay stages of `production_manager` and `owner_admin` | **refused** (`PHASE10_LABOUR_ROLLBACK_REFUSED`) while a labour rate run, or an overhead line that is priced or has `RATE_MISSING`, exists |
| `1006_phase10_jobs` | seeds three job types (`pay_effect_sweep`, `certificate_expiry_sweep`, `quote_expiry_sweep`); no schema change | the types go with their job runs; audit rows stay |
| `1007_phase10_owner_review` | matrix v10.2: `costing.estimate.review`, `costing.estimate.read`, `costing.margin.read` and `costing.breakdown.read` for `owner_admin` (P10-D16); no schema change | the four grants are removed, the owner is back on 10.1; reviews stay |
| `1008_phase10_pay_role_approval` | a role that reads individual pay needs a second approval (P10-D17): function `phase10_role_needs_second_approval`, asked by `platform_role_assignment_guard`; trigger `trg_role_permission_pay_read` on `platform_role_permission`. **Refused** forward (`PHASE10_PAY_ROLE_NOT_APPROVED`) while such a role was assigned without approval | the guard of 0014 is back, trigger and function go; waiting assignments keep waiting |
| `1009_phase10_inactive_member_pay` | no pay change of an inactive person (P10-D12): function `phase10_pay_member_active` with three triggers (new request, DRAFT -> PERFORMANCE_REVIEW, decision APPROVE); the member row is locked. No existing row is changed or refused | triggers and function go; no data is lost |
| `1010_phase10_pay_deputies` | matrix v10.3: two permissions `hr.payroll_*.deputise`, two roles `pay_deputy_*`, nobody assigned (P10-D18); functions `phase10_holders_of`, `phase10_role_is_pay_deputy`; trigger on `hr_pay_change_decision` (nobody about himself; a deputy only about a holder of the stage); trigger `trg_approval_request_pay_deputy` on `platform_approval_request` (no DEC-055 for these roles) | **refused** (`PHASE10_DEPUTY_ROLLBACK_REFUSED`) while an assignment to one of the two roles exists, also an ended one |
| `1011_phase10_estimated_time` | nullable `estimated_time` on `costing_estimate` and `costing_estimate_line` (DEC-011 item 7), written by two triggers from the basis of the standard; rows of before keep NULL | columns, CHECK and triggers go **with the labels**: after going up again these estimates say "not recorded"; estimates stay |
| `1012_phase10_pay_cancellation` | table `hr_pay_change_cancellation`; end state CANCELLED of `hr_pay_change_request`: its CHECK, its two state triggers of 1002 with the new edge, and triggers for the way into CANCELLED and for an undecided cancellation (P10-D11). No row is changed, no permission added | **refused** (`PHASE10_CANCELLATION_ROLLBACK_REFUSED`) while a cancellation exists: as APPROVED the change would take effect. Otherwise table, state and triggers go, those of 1002 are back |
| `1013_phase10_hr_deputy` | matrix v10.4: permission `hr.payroll_hr.deputise`, role `pay_deputy_hr`, nobody assigned (P10-D20); `phase10_role_is_pay_deputy` and `phase10_pay_decision_deputy` of 1010 know the HR stage too. No table, no row changed | **refused** (`PHASE10_DEPUTY_ROLLBACK_REFUSED`) while an assignment to this role exists, also an ended one, or while a role outside the matrix, also a draft, holds one of the three rights `hr.payroll_*.deputise`. Otherwise role and permission go and the two functions are those of 1010 |
| `1014_phase10_group_time` | the time of another style through an approved style time group (DEC-011 item 6, DEC-167): nullable `opc_operation` and `style_time_group` on `costing_estimate_line` with a CHECK, two partial unique constraints instead of one; the two guards of 1002 read the new columns. No row changed | **refused** (`PHASE10_GROUP_TIME_ROLLBACK_REFUSED`) while a line names a group. Otherwise the columns go **with what they say**, and the guards are those of 1002 |
| `1015_phase10_deputy_apart` | a deputy for pay holds no approval stage (REV-1566): function `phase10_pay_deputy_clash`, trigger `trg_role_assignment_pay_deputy` on `platform_role_assignment`. **Refused** forward (`PHASE10_DEPUTY_HOLDS_STAGE`, names the roles) while somebody is both. No row changed | trigger and functions go, nothing is lost. **Refused** (`PHASE10_DEPUTY_ROLLBACK_REFUSED`) while a role outside the matrix holds a deputy right |

**Going back below 1007 belongs together with going back to the code before 10.3h.** With 1007 undone and the newer code running, the owner has no review right and Finance
is refused, so nobody can review an estimate with a hidden rate; nothing is lost, it waits.

No existing table is changed; two existing tables get a trigger (`platform_role_permission` 1008, `platform_approval_request` 1010). The only changed functions are the guard of role assignments (1008) and the three guards that list the business approvals of
the owner (`platform_role_permission_guard`, `platform_role_kind_guard`, `platform_permission_ba_guard`: two more entries, 1005);
tested: the schema at `0064` is equal before and after.
To renumber: rename the files, move the dependency of the first one, set `PREVIOUS_VERSIONS` of 1004 and 1005 to the matrix
before them and the guard bodies in 1005 to those of the last migration that changed them (now 0060), then change `SCHEMA_MIGRATION_HEAD`, the event
golden file, the `HEAD` pins of the migration tests and the names in `test_schema.py` / `test_phase10_schema.py`.

## 2. Tables
S2 operational, S3 confidential, S4 pay. "Append-only" = UPDATE and DELETE are refused. No table allows DELETE.

| Table | Content | Class |
|---|---|---|
| `costing_rate_card` | code, kind LABOUR / MACHINE / OVERHEAD with its unit; SKILL class, MACHINE_CLASS or driver; one card per class, one per driver (`LABOUR_MINUTE`, the only approved one: engine) | S3 |
| `costing_rate_revision` | amount, period, proposer, decider, note; labour rate run (LABOUR only) | S3; **S4** when its run has `small_group` or `reveals_pay` |
| `costing_material_price_revision` | the same per (material, unit, basis); `valid_until`, supplier | S3 |
| `costing_estimate` | style, BOM and OPC revision, quantity, `as_of`, completeness, hash, total | S3 |
| `costing_estimate_line` | append-only; component, source, quantity, rate or price revision, amount or problem | S3 |
| `costing_quote`, `costing_quote_revision` | customer; estimate, unit price, signed margin, validity, review / issue / close stamps | S3 |
| `hr_skill_assessment` | level 1 to 5 of a PHASE_05 skill validity | S3 |
| `hr_certificate`, `hr_training_record` | dates, optional document, revocation | S3 |
| `hr_pay_change_request` | proposed value (ciphertext), start date, stage | **S4** |
| `hr_pay_change_decision` | append-only; one per stage and one per person | **S4** |
| `hr_pay_change_cancellation` | who asked to cancel an approved change, why, who decided, note; REQUESTED, APPROVED, REJECTED or LAPSED, at most one open per change | **S4** |
| `hr_pay_record` | append-only; the approved ciphertext and start date | **S4** |
| `hr_pay_access_log` | append-only; reader, member, purpose, time, request | S4 |
| `hr_labour_rate_run`, `hr_labour_rate_run_input` | append-only; SKILL class, pay date, member count, minutes, hash, rule version, small-group flag, `reveals_pay`; the pay record and minutes of each member. No value, no rate | **S4** |
| `analytics_metric`, `analytics_metric_revision` | code; formula, sources, dimensions, decision / publish / retire stamps | S2 |
| `analytics_metric_snapshot`, `analytics_metric_lineage` | append-only; value or state per period and dimension values; source rows | S2/S3 |

Money is `numeric(24,4)` in rial. Every money and pay column name is known to `engine.redaction.is_sensitive_key`
(tested against the live schema). Free text (`reason`, notes, `margin_basis`) may quote a value: never put it into
audit values, events or logs.

## 3. Rules enforced in the database
**Common.** Each column of a mutable table is immutable from the insert, or written only by the statement that enters
a named state, or bookkeeping (`IMMUTABLE`, `STAMPED`, `BOOKKEEPING` in 1002; a test checks that nothing is left
out). A wrong proposal is rejected and proposed again. The decider is neither the proposer nor the writer of the row
(`created_by`).

**Clock.** Every `*_at` column is written by the database when the row is inserted or enters its state; a value of the
caller is ignored (`phase10_insert_clock`, `phase10_entry_clock`). Issue and expiry of a quote and expiry of a
certificate compare with the current date in Tehran. Consequence: old decisions cannot be imported with their old time.

**Numbers.** No `numeric` column takes NaN or infinity (`NUMERIC` in 1002; a test compares it with the live schema).

**Rates and prices.** Periods are half-open `[effective_from, effective_to)`. `effective_to` is set exactly when the
row is SUPERSEDED. Exclusion constraints cover APPROVED and SUPERSEDED rows. At commit a superseded revision must have
a successor that starts on its end date. Order in one transaction: end the old revision, then approve the new one.
A revision does not end on a day before today when an estimate line uses it for an `as_of` on or after that day.

**Estimate.** BOM and OPC revisions are APPROVED or SUPERSEDED ones of the style revision. Lines are written only while
DRAFT. A `BOM_LINE` source is a line of that BOM revision, a `TIME_STANDARD` source is a published standard of the style
revision and of an operation of the OPC revision of the estimate, both with their revision number; or (1014) a published standard of
another style, when the line names an APPROVED style time group that holds both styles and its own operation has the same operation
code. One line per component and operation; for a line without an operation, per component and source. Labour, machine and overhead use only their own kind of rate; a rate or price is approved and
valid on `as_of`; an expired price gives a problem, not an amount. CALCULATED needs lines, and
- every BOM line has a `MATERIAL` line (priced or with a problem); of an `alternative_set_label` at least one line has;
- every operation has a `LABOUR` line through its time standard (`SETUP`: or `SETUP_LABOUR`; a machine operation with
  `min_persons` = 0: or `MACHINE`); of an `alternative_group` at least one. `WAIT` and optional operations are not
  demanded. A missing standard has no source to name, so the lines that report one are only counted.

COMPLETE means no problem line; the total is the sum of the lines. Only a COMPLETE estimate is reviewed, not by its author.

**Quote.** No margin on an INCOMPLETE estimate. Issue: REVIEWED estimate, validity date not past, reviewer and issuer other
than the author, one ISSUED per quote. Afterwards only the closing status changes.

**Pay.**
- Values are ciphertext of the `identity.crypto` format; the key reference is stored, never the key. It starts with a
  letter and has only letters, digits, `_` and `-` (narrower than `ALEEKHAN_DATA_KEYS`, which allows a leading digit).
- **Fixed length (rule for the encryption code of 10.3).** AES-GCM keeps the length of the plaintext, so an unpadded
  value would show its number of digits. The plaintext is always 32 ASCII bytes: the value in rial with exactly four
  decimals and a point, filled with `0` on the left, for example `000000000000000000000000001.0000`. The stored value is
  therefore always 64 bytes (4 + 12 + 32 + 16), enforced by CHECK. A value outside `numeric(24,4)`, or below zero, is
  refused before encryption.
- **Key rotation.** Rows are append-only and are never encrypted again: a new key is used for new rows and every old key
  stays in `ALEEKHAN_DATA_KEYS` as long as rows name it. Losing a key loses the values. Nothing is built for this.
- A decision row must be for the current stage, by a person who is neither requester nor writer of the request nor an
  earlier decider. Inserting it moves the request; the stage cannot be moved in another way.
- A pay record copies ciphertext, key reference and start date of the APPROVED request of the same member, so the
  approved value is provably the value in force. The engine must therefore use the **request id** in the associated
  data of the encryption. The insert sets the request EFFECTIVE and is refused before the start date.
- A record is append-only and has **no `effective_to`**: closing it would be an update. A new record must start after
  the member's newest one, so periods cannot overlap. `hr_pay_record_period_v` derives the end and shows no value.
- **Cancelling** (1012): asking and deciding need the change APPROVED and its start date later than today in Tehran, by the clock of the database after the row
  of the change is locked. A pay record locks the same row and is written on the start date or later, so a change is never both CANCELLED and in effect. An APPROVED
  cancellation moves the change to CANCELLED, and nothing else does. Not decided by who asked for it, who asked for or wrote the change, or the person
  concerned; a deputy only about a holder of the management stage. Undecided when the change takes effect: LAPSED. Reason and note are texts of pay (S4).

**Labour rate runs (DEC-021 (c), INV-10-16).** A LABOUR revision must name a run of the class of its card; MACHINE and
OVERHEAD revisions must not. A run is of a SKILL class and not of a future date. Each input is the pay record of that
member in force on `pay_as_of`, one per member. At commit the number of inputs equals `member_count` and their minutes
add up to `total_minutes`; afterwards the set is closed. `small_group` is true for one member; the size above that is
P10-D8 and not checked. `reveals_pay` (1005) = the rate is hidden from everybody without `hr.payroll.read`; true for every
small group (CHECK). The engine decides it once, against the runs that are visible at that moment, and like the row it never
changes. Rows from before 1005 have true. `total_minutes` and `minutes` are attendance minutes of the whole Jalali year that
contains `pay_as_of`, because a pay value is for one whole Jalali year. `input_hash` must cover record ids, minutes and rule, never a pay value: the hash of one value
can be found by trying.

**Metrics.** One PUBLISHED revision per metric. A snapshot belongs to a PUBLISHED revision, uses its dimensions and has
a value exactly when its state is OK. An OK snapshot has at least one lineage row. A lineage
row names an existing row of an ordinary table with a uuid `id` that the revision lists in `required_sources`. Not
allowed there: `hr_pay*`, `hr_labour_rate*` and, until P10-D8 has a rule, `costing_rate_revision`, `costing_estimate*`
and `costing_quote*`. The number of lineage rows is declared with the snapshot, checked at commit, closed afterwards.

**Locks.** Line insert: estimate, then rate or price revision `FOR SHARE` (so ending a revision waits for it). Pay decision: request `FOR UPDATE`. Pay record: member
`FOR NO KEY UPDATE`, then request `FOR UPDATE`. Labour rate input: member `FOR SHARE`. Quote issue: estimate `FOR SHARE`.

## 4. Not enforced here
- Amount = quantity x rate, unit conversion and rounding: engine (10.3).
- For an estimate of before 1011: whether its minutes were measured (`estimated_time` is NULL).
- `equivalence_scope` of a time standard is not read. Whether a time of another style may be used beyond group and operation code (same
  machine, tool, method, persons, part shape, output unit, and exactly one source): engine, `engineering/time_groups.py` (DEC-011 items 6 and 8).
- Coverage of an estimate beyond section 3: which alternative is used and that only one is, optional operations, waiting
  time, the machine and set-up lines of an operation that already has its labour line, several skill classes in one
  operation (one line per component and source): 10.3. That there is an overhead line, and
  that its minutes are those of the `LABOUR` and `SETUP_LABOUR` lines: engine.
- An approved BOM revision without any line: the guard has nothing to look for; the engine names it `BOM_INCOMPLETE`
  (REV-1032, tested).
- An end date of today or later that an estimate with a later `as_of` already uses.
- `margin_amount_rial` = unit price minus unit cost: engine.
- That the estimate of an offer is still up to date and its customer active: engine, at draft, review and issue (10.3d,
  `costing/outdated.py`).
- `TOOLING`, `PACKAGING` and `FIXED_ORDER` lines take a rate or price of any kind. The engine writes none under the rule
  `p10-standard-cost-4`: these and waiting are in the overhead rate (approved 2026-12-24). That is not a column; it follows from
  `rule_version` (`costing/policy.py`).
- That a value behind `AKE1` is really encrypted, padded and bound to its request, and that the key reference names a
  configured key: the CHECK sees only prefix and length.
- Author unknown: with `created_by` NULL the "not the writer" rules pass, and `updated_by` is not compared. The engine
  always sets `created_by` and `proposed_by` to the acting person.
- Business dates (`as_of`, `effective_from`, `assessed_on`, `issued_on`, `started_on`) are entered, not checked
  against the clock by the database. The engine refuses a future day for the estimate of a quote, `assessed_on`,
  `issued_on` and the end of a training. A pay record and a labour rate run are never of a future date.
- A metric that is truly zero because no source row exists cannot be OK (no lineage row to name). Decided in 10.3
  (`analytics/pure.py`): the calculation names a row it read as evidence, which becomes lineage with the contribution 0;
  without evidence the snapshot is UNAVAILABLE, never zero.
- That the contributions of a lineage add up to the value: engine; it stores the sum and takes no value from a caller.
- The person who gave the last approval is the `created_by` of the pay record, also when the sweep writes it (10.3).
- A reason for submitting or withdrawing a pay request and for publishing or retiring a metric: no column takes one, so the
  contract does not ask for it any more and a sent text is refused (10.4).
- Waiting time of an estimate of an older rule is stored as an `OVERHEAD` line with the unit `waiting-minute`; the API names it `WAITING` (10.4).
- The operation of an estimate line of before 1014: read through its time standard; for a line WITHOUT a usable standard it is not known.
- The request hash of the idempotency record: for pay operations it is made from a keyed fingerprint that includes the
  person and the idempotency key, because a pay value could be found by trying from a plain hash or by sending guesses
  (`hr/vault.py`). Key rotation: keep the old key configured (stored pay needs it anyway); without it a retry of a request
  from before the change is answered with 422, and nothing is executed twice.
- The order of metric snapshots by the time of their sources, and dimensions and sources outside the lists of
  `analytics/policy.py` (both empty while P10-D5 and P10-D7 are open): engine. The database refuses only pay, rate, estimate
  and quote tables. A maximum age of a source is an open rule.
- That a labour rate equals the result of its run, the minutes, which members belong to a group (all active ones with the
  skill on the day, LEARNER included) and whether `reveals_pay` is right: engine (`hr/labour_runs.py`, `hr/disclosure.py`).
  It is worked out before the write lock and stored only if group, pay records, minutes and visible runs are still the same.
  A run needs an APPROVED calendar for **every day of the Jalali year**. When a new calendar revision overlaps an approved one, the
  old one becomes SUPERSEDED as a whole and counts for no day any more. So a revision that starts in the middle of the year leaves
  the first part of the year without a calendar and every run of that year is refused, with the first missing date, until
  a revision that covers it is approved. The same holds for a past year whose calendar was replaced.
- Technical limits of an estimate, so that no result overflows and no refusal depends on a rate or price (engine,
  `costing/pure.check_limits`): at most 10^7 products, whole numbers only; a rate or price of at most 10^9 rial; at most
  10^9 - 1 units of material (in the unit of the price in force) and minutes together. A stored amount above
  the limit counts as absent.
- Start day of a time standard against `as_of`, its revalidation flag and its output unit: engine, named problems
  `TIME_STANDARD_MISSING` and `UOM_CONVERSION_MISSING`. A standard that is already superseded is not used for an earlier
  `as_of`.
- Hiding the rate of a small group (P10-D8: fewer than 3 members) or of a run with `reveals_pay`: it is stored in clear in
  `costing_rate_revision` and `costing_estimate_line` and hidden by the engine (`costing/access.py`).
- Source rows of `COMPONENT_POLICY` lines: their table does not exist yet (policy open). A priced overhead line names the rate
  card as its source (1005).
- Class of a rate against the class of the operation, and the unit of a price against the stock unit: engine.
- Audit and outbox rows, permissions, MFA, "read implies log row": engine and API (10.3, 10.4).
- Privileges of the database roles (`ops/db/grants.sql`): since 10.7 the read-only role has no SELECT on `hr_pay_*`,
  `hr_labour_rate_*`, `costing_rate_revision`, `costing_estimate`, `costing_estimate_line` and `costing_quote_revision`. The application role
  has no DELETE on any table of the phase and no UPDATE on the append-only ones, besides the triggers of 1002.

Not in 10.2: `costing_material_cost_snapshot`, `costing_actual_snapshot`, `costing_variance` and performance targets
(wait for PHASE_07 / 09).

## 5. Tests
`backend/platform_core/tests/test_phase10_schema.py`; synthetic builders `devtools/phase10_factories.py`.
