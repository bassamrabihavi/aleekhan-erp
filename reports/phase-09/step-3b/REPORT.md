# PHASE_09 step 09.3 part B — engine of stock, dispatch and returns (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.3 part B (part A: `reports/phase-09/step-3`)
STATUS: PARTIAL (work-ahead: PHASE_09 is not formally started; advisory verdict and findings REV-1901 to 1906 in `REVIEW.md`)
COMMIT SHA: dc310d4e (first half ab140dd4, second half dc310d4e), base ab524e8e
IMPLEMENTER: aleekhan-implementer subagents. VERIFICATION: orchestrator, logs 01-05 on ab140dd4, logs 13-17 on dc310d4e.

## Scope
- First half: receipt, discrepancy, stock, moves, blind counts, issue of blocked goods, reads (`services/{receipts,stock,counts,stock_reads}.py`).
- Second half: pick, departure, delivery result and its correction, reconcile, returns of five origins, closing and re-opening of a serial, reads
  (`services/{deliveries,returns,closeout,goods,delivery_reads}.py`); the finished-goods port is connected in `PlatformCoreConfig.ready`.
- 0907 gained one guard: a reversal of a receipt by Production needs our return at commit (asked for by PHASE_07).
- Not built: HTTP (09.4), UI (09.5). No permission is seeded, so nothing is reachable by a user.
- Contract and readings: `PHASE_09_DISCOVERY.md` sections 4 to 8, `PHASE_09_INTEGRATION_NOTES.md` sections 28 to 30.

## Gate cases on this level
3 of 10 then 7 of 10, a repeated sales document, a repeated departure message, a QA hold at the pick and at the departure:
`test_phase09_delivery_engine.py`; races: `test_phase09_delivery_engine_races.py`.

## Evidence
| Check | Result | Log |
|---|---|---|
| static checks, first and second half | clean | logs/01_static.log, logs/16_verify_static.log |
| first half: stock engine; delivery schema and races; part A, schemas, events, contract; migrations | 102, 109, 359 and 7 passed | logs/02 to 05 |
| delivery engine, stock engine, part A services | 249 passed | logs/13_verify_engines.log |
| all PHASE_09 race tests | 151 passed | logs/14_verify_races.log |
| schemas, pure rules, API, contracts, events, PHASE_08 returns engine | 431 passed, 2 errors (both named below) | logs/15_verify_schema_api.log |
| PHASE_09 migrations | 7 passed | logs/17_verify_migrations.log |
| roles_check.sh (implementer) | 461 passed, 0 failed | logs/10_roles_check.log |
| mutation of the engine (implementer) | 59 changes; 7 survived the first run, 6 of them are killed by new tests, the seventh was a duplicate check and was removed | logs/08_mutation.log |
| frontend guard of page 27 (implementer) | `phase09.test.tsx` 20 passed, tsc clean; no log kept | — |

## Known failures
- **The new guard breaks 109 test cases of PHASE_07 (107 failed, 2 errors) and 20 of PHASE_08 (14 failed and 5 errors in log 09, 1 failed in log 11;
  the 2 further failures in log 09 came from the connected port, not from the guard)** that take a receipt back without a return (logs/09_partner_tests.log, logs/11).
  Without the trigger the same files pass (implementer). Both threads have the list and adapt their own tests. The two errors in log 15 are of this list.
- `test_phase07_migrations.py` was not run: it fails on its time limit of 90 s, PHASE_07 changes it.
- The full suite was not run (DEC-083: related tests per step).

## Gaps
- **The serial status is not written.** PHASE_02 has no function for the delivery states; `partners.SERIAL_STATUS` is None. Until then
  `dispatch_serial_closeout` is the truth. Re-opening and replacement were tested only with a stand-in for that function (C9-6, C9-14; planned for 09.6).
- **DEC-019 is still OPEN.** The state machine no longer refuses pick and departure as a whole. The engine asks the answered parts (Q1, Q2, Q6) and
  refuses goods without a known required grade. `dispatch.shipment.pick` and `.dispatch` go to nobody before DEC-019 is APPROVED (N9-4).
- The re-inspection request does not carry the shipped quantity per release until PHASE_08 has the parameter; until then such a return can wait in quarantine.
- Issue of blocked goods needs two rights that no planned role has together (notes section 29).
- A piece found after a short wrong-grade count has no way back into the books (REV-0978).

## Provisional (DEC-068), cards still open
- DEC-155: the warehouse manager corrects a delivered quantity, with a reason.
- DEC-157 (N9-15): a late departure is recorded with its real time and a reason.
