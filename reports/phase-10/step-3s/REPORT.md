# PHASE_10 / 10.3s — merge of 4153dad1; a renewal is judged per quantity and against the offer just before it (REV-1622, REV-1623)
1. IDENTITY: merge commit f156434f (54edaa21 + 4153dad1) on the detached HEAD; part 2 is the working tree on it. Synthetic data only. No migration, no permission.
## Part 1, merge
2. No textual conflict. `control/` equals 4153dad1. `with_group_standard` is described as part of contract 0.24.0-draft; the pins stay at 0.24.0-draft.
3. REV-1431 / REV-1621: the three places of the other side answer `UNKNOWN_FIELD` once, on the enclosing known field or `body`. `check_body` now does the same: text that cannot be stored under an unknown top-level name, or such a name itself, is `body` / `UNKNOWN_FIELD` (was `INVALID`);
   under a field of this API it is that field with `INVALID`. An unstorable key inside a known field names that field (was `body`).
   Difference that stays: the parser does not know the operation, so it names a field that exists elsewhere in this API; the other places answer `body` for it. It is never text of the sender.
4. Two PHASE_10 tests expected the unknown name in the answer; they now expect `body`.
5. The two screens reported in 10.3o (release view, firm demand) now count the time of a style group.
## Part 2, renewal
6. RULE: key = customer, style revision and quantity, over all quotes. A renewal has a later last valid day than the offer issued just before it for that key, on an estimate calculated before that issue. Withdrawn and replaced offers count. One is allowed; the next needs an estimate calculated after it was issued.
   Still one function, `_renewal` in `costing/quotes.py`, and one value in `costing/policy.py`.
7. SCENARIOS OF THE REVIEW: three quantities until 10, 20, 30 in three orders: all issued, each has its one renewal afterwards. Five prolongation steps after a far day that was withdrawn, shortened in the same quote, or shortened in another quote: the first is issued, the other four are refused.
8. CONSEQUENCES, for the packet: (a) after an offer was shortened, going back to the old day is a renewal; (b) a renewal with a mistyped early day cannot be corrected to a later one without a fresh estimate; (c) another quantity has its own count (accepted in the packet).
9. PAGES NEED: the hint for `QUOTE_RENEWAL_USED` in `frontend/src/lib/labels10.ts:176` says "not later than the offers issued to this customer for this style". Now it is the last offer for the same customer, style and quantity.
10. CONTRACT: phase10-planned.yaml 10.18.0-draft; runtime.
11. NOT RUN: full suite, frontend, e2e, performance, roles_check, drills, migration round trips (no migration came with the merge). The first run of 02 failed in the two tests of point 4.
12. ROLLBACK: part 2: revert, or set the value to None. Part 1: revert the merge commit.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy, makemigrations --check, comparison of control, handoff, migrations | clean, equal |
| `first_run_02_groups_pages.log` | pytest groups, contract and pay of PHASE_10, first run | **2 failed**, 66 passed |
| `01_parser_flows.log` | pytest parser, flows 01 and 05, integration, utilities (merge) | 107 passed |
| `02_groups_pages.log` | pytest style time groups, contract, pay and access of PHASE_10, parser (merge) | 106 passed |
| `03_contracts.log` | pytest contracts general, 01, 02, 05 (merge) | 533 passed |
| `04_contracts.log` | pytest contracts 03, 04 (merge) | 560 passed |
| `05_renewal.log` | pytest renewal, outdated, races, group time | 83 passed |
| `06_engine.log` | pytest services, reviewer, known and empty, jobs | 122 passed |
| `07_api.log` | pytest contract, API, access, security of PHASE_10 | 40 passed |
| `08_contract_06.log` | pytest contract 06 (merge) | 120 passed |
| `09_flows_02_04.log` | pytest flows 02, 03 (merge) | 57 passed |
| `10_flows_04_auth.log` | pytest flows 04, auth, engine services 04 (merge) | 59 passed |
