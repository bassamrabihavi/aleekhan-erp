# PHASE_11 engine notes (11.3)

Preparatory work: PHASE_11 is not formally started. No step status, PASS or Gate is claimed here.
Part A: rules, dynamic fields, form layouts. Part B (monitoring, retry, dead letters, AI gateway) is separate.

## 1. Modules

| Module | Content |
|---|---|
| `rules/expression.py` | checker and interpreter of the expression tree; pure, no database |
| `rules/lifecycle.py` | life of a revision, shared by rules and layouts |
| `rules/effective.py` | which rule applies at a time and place, its result, dependency checks |
| `rules/golden.py` | golden cases |
| `rules/registry.py` | the service operations of the registry |
| `rules/catalogue.py` | read-only list of the rules other modules own |
| `rules/simulation.py`, `rules/adapters.py` | impact on orders and plan |
| `rules/gates.py`, `rules/refusals.py` | gates and refusal codes, also used by fields and layouts |
| `params/form_fields.py` | the five forms and the fields their modules own |
| `params/fields.py` | options, publication, retirement of a dynamic field |
| `params/layouts.py` | layout revisions, effective layout, preview, mandatory fields |
| `params/field_values.py` | values of one record |

No HTTP view exists. A view wraps a write in `run_idempotent`, like in every other module.

## 2. Order of the checks in a write

1. Permission (403), fresh MFA if the permission is flagged (401).
2. Gate (409 `RULE_NOT_APPROVED`).
3. One unit of work: row locks (owner, then revision), version (412), state, authors, content, write, audit, event.

The unit of work takes the audit chain lock first, so two writes never run side by side. The loser of a race
decides on the committed result of the winner.

## 3. Gates

| Operation | Needs |
|---|---|
| create a rule | N11-2 |
| approve, reject, publish a rule | DEC-111 |
| publish a rule, use its result | also the decision the rule names (`decision_id`) |
| roll a rule back | DEC-111 and N11-3 |
| two scopes of one rule fit one record | N11-2 |
| publish or retire a field; approve, reject, publish, roll back a layout; write values | N11-4 |
| write values of a serial | N11-4 and N11-1 |

**Naming an undecided proposal.** `RULE_NOT_APPROVED` carries a `decision_id` of the form `DEC-###`. An N11 item
has no number, and none is invented. The refusal then has no `decision_id` and names the item in `errors[]`:
`{"field": "pending_proposal", "code": "N11-4"}`. `PROPOSAL_DECISION` in `rules/gates.py` maps the item to its
number as soon as the decision log has one.

**Opening a gate** takes two reviewed lines: the number in `PROPOSAL_DECISION`, the decision in
`engine/rules.APPROVED_RULE_DECISIONS`. DEC-111 is answered, but its registry line is not added: it belongs to the
review of this step. As delivered every gate is closed. The planned permissions do not exist either, so every call
ends with `ACCESS_DENIED`.

## 4. Rules

- **Expression.** JSON data, matched against a closed list of 19 operators. At most 32 levels, 500 nodes, 32 inputs.
- **Numbers.** `Decimal` with 60 digits in a private context, |x| < 10^18, no float. ROUND is half up, 0 to 6
  digits. A DECIMAL result is stored with 6 digits.
- **Units.** Labels that must be equal. Nothing is converted.
- **Run time.** A checked rule can fail only with `RULE_DIVISION_BY_ZERO` or `RULE_RESULT_OUT_OF_RANGE`.
- **Authors (DEC-111).** Creator, every editor, submitter and every writer of a golden case. None of them approves
  or publishes, the owner included.
- **Time.** A revision starts at `effective_from`, never before its publication. The revision before it stays in
  effect until then. A result names the revisions it used; the consumer stores them. Nothing is recomputed.
- **No rule in force** is a refusal, never a default.
- **Order of releases.** An older approved revision cannot be published after a later one of the same scope was
  released (`REVISION_OUTDATED`). That also holds after a rollback.
- **Rollback.** A new revision with the old content, in force at once. The version sent is the one of the rule, so a
  publication in between is noticed. `ROLLBACK_NEEDS_REVIEW = True` switches to variant (b) of N11-3: the restored
  revision waits for a second person and starts when it is published.
- **Rule in a rule.** An input with the key of a registry rule is the result of that rule at the same time and place.
  Circles, types and units are checked at submission and again at publication.

## 5. Simulation

`request_simulation` stores the request; `run_simulation(id)` computes it. What calls the second is part B / 11.4.
The run is a read-only REPEATABLE READ transaction. It counts orders or serials whose outcome differs between the
revision and the one in force for the same scope.

| Domain | Answer |
|---|---|
| ORDERS | open lines of unfinished orders: `order_type`, `order_date`, `order_line_due_date`, `order_line_quantity` |
| PLANNING | current commitments: the four above and `committed_date`, `commitment_firmness`, `commitment_status` |
| WAREHOUSE, PRODUCTION, QUALITY, COSTING | `NOT_AVAILABLE` with `NEEDS_PHASE_06`, `07`, `08`, `10` |

Other codes of `NOT_AVAILABLE`: `INPUT_NOT_PROVIDED`, `UNIT_NOT_COMPARABLE`, `SCOPE_NOT_PROVIDED`,
`USED_RULE_NOT_RESOLVED`. A domain the requester may not read is `DENIED`. A changed draft makes the run fail.

## 6. Fields and layouts

- **Narrow only.** A layout can hide a field or make it read-only. Rights come from the module and from the
  security class.
- **Security class.** S0 and S1 follow the value permission. S2 needs a grant whose cap names S2 or higher. S3 is
  not published. Audit rows hold values of S0 and S1 only.
- **Same answer.** Unknown, hidden and read-only fields all give `FIELD_NOT_EDITABLE`.
- **Old records.** A field is demanded only if the layout in force now and the one in force when the record was made
  both demand it.
- **`required_if`.** A BOOLEAN expression over other fields of the layout. Unknown means not demanded. A condition
  that names a field the person cannot see is not shown, but the server still checks it.
- **Mandatory module fields** must be in the layout and editable. The engine enforces dynamic fields only; a layout
  that makes an optional module field mandatory is shown, not enforced, until the module asks for it.
- **Orders** take values only while they are a DRAFT.

## 7. Database

1102 was changed in place: a restored revision whose start lies before its publication starts at the publication.
Without it variant (b) of N11-3 could never be published.
