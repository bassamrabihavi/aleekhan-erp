# PHASE_09 step 09.4 part B — HTTP API of stock, dispatch and returns (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.4 part B (part A: `reports/phase-09/step-4`)
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: a8bbd92a, base 4db8a656 (engine 09.3 part B: PASS advisory)
IMPLEMENTER: aleekhan-implementer subagent (logs 01-06). VERIFICATION: orchestrator (logs 11-13; ruff, format, mypy repeated clean on 734 files).

## Scope
All 50 operations of `docs/api/planned/phase-09.yaml` are routed, 34 of them new: `api/phase09/stock_views.py`, `delivery_views.py`.
No migration, no engine change, no permission seeded: every operation answers 403 in the product. Readings and fragment changes: notes section 31.

## Evidence
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, makemigrations --check, secret scan (implementer) | clean | logs/01 |
| store flows over HTTP | 14 passed | logs/11_verify_store_flows.log |
| delivery flows over HTTP (Gate story, five return origins, correction) | 17 passed | logs/12_verify_delivery_flows.log |
| contract of PHASE_09, part A flows, contracts of the draft and phases 07 to 09, events | 161 passed | logs/13_verify_contract.log |
| engines again (implementer) | 249 passed | logs/05 |
| 14 deliberate faults in the API layer (implementer) | all detected; 3 only after the tests were extended | logs/06 |

Not run: race, schema and migration tests (nothing of them changed), frontend, full suite (DEC-083).

## Gaps
- REV-1901 (DEC-019 markers, and a test that keeps the pick and departure permissions closed) is open and is fixed next.
- A counter who holds `fg.stock.read` can look up the book quantity in the stock list during a blind count, as in PHASE_06.
- `issueBlockedStock` answers 403 for the planned warehouse role alone (notes section 29).
- `listReceivableReleases` asks one query per batch, `listFgCounts` one per submitted count (at most 100 each).
- The serial status of PHASE_02 is not written (09.6).

## After the review (PASS, advisory): REV-1911 to 1915
| REV | Change |
|---|---|
| 1911 | the masked receiver name needs a GLOBAL right to confirm or correct (`services/reads.py`) |
| 1912 | shared `api/parsers.py`: a body nested too deeply is 400 for the whole API |
| 1913 | shared `api/pagination.py`: a cursor with a NUL is 400 |
| 1914 | who has a hand in an open count of a location no longer sees the books in another count of it |
| 1915 | texts: a refusal before the engine does not use the key |

Checked by the orchestrator, not by a second review: logs 21 to 26. In log 21 one new test had a wrong address and failed; it passes in log 24.
Log 26 (shared API tests of other phases, for the parser and the cursor) stopped at its time limit at about 85% without a failure; repeated in parts on e44e358b: 351, 403 and 532 passed, logs 27 to 29.
