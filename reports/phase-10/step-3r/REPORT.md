# PHASE_10 / 10.3r — a valid offer is renewed once on old figures (DEC-176 second question, REV-1084), PROVISIONAL
1. IDENTITY: working tree on ea29efef (10.3q). Synthetic data only. No migration, no permission, matrix unchanged.
2. RULE: an offer is a renewal when it gives a customer, for the same style revision, a later last valid day than every offer issued since its own estimate was calculated. One is allowed, while nothing in the estimate has changed (as before, `ESTIMATE_OUTDATED`).
   The next needs an estimate calculated after that renewal was issued. Otherwise 409 `STATE_TRANSITION_NOT_ALLOWED` with `QUOTE_RENEWAL_USED` on `estimate_id`. Offers on a fresh estimate are no renewals.
3. WHERE: `_renewal` in `costing/quotes.py`, one value `RENEWALS_WITHOUT_FRESH_ESTIMATE = 1` in `costing/policy.py`: None = without limit, 0 = never. Both are tested. No stored offer changes, so a later answer is that one value.
4. OUR OWN CHOICES, for the packet
   a. **A renewal is a longer validity.** A new offer until the same or an earlier day on the same estimate (a corrected price, a second quantity) is none and is not limited. If every further issue counted, the third of three quantities offered
      to one customer on one day would be refused, and so would the second price correction. No way around it was found: each later last day on old figures counts, whatever the price, quantity, estimate or quote.
   b. It holds over all quotes of the customer for the style revision. Another estimate that was calculated before the renewal does not help, also not one calculated between the first offer and its renewal.
   c. Withdrawn offers count, as in the rule for ended offers.
   d. A fresh estimate starts a new round: one offer on it and one renewal.
   e. Draft and review refuse when a last valid day is typed. A draft without one is not judged before the issue, which decides.
   f. Order of refusals: customer, validity that has ended (`QUOTE_EXPIRED`), changes (`ESTIMATE_OUTDATED`), renewal.
   g. How long one renewal may run is not limited: no rule for the longest validity exists (P10-D4).
5. CONCURRENCY: every issue takes the audit chain lock and then reads the committed offers. Tested with two real sessions, in one quote and in two: the second waits and is refused.
   **No database guard, no 1016:** the rule for ended offers over all quotes has none either, a trigger would be a second place for a provisional rule. Somebody who writes past the engine is not stopped by it.
6. DOCUMENTS: phase10-planned.yaml 10.17.0-draft, runtime, discovery 6.3 and refusals, checklist T12. The packet is left to the coordinator.
7. PAGES NEED: a Persian text for `QUOTE_RENEWAL_USED` in `labels10.ts` (not tried in the browser).
8. FIRST RUN: the 16 tests passed but 13 could not clean up their database (wrong test mark). Not run: full suite, frontend, e2e, performance, roles_check (nothing of roles or grants changed).
9. ROLLBACK: revert, or set the value to None.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy, makemigrations --check | clean |
| `first_run_renewal.log` | pytest new test, first run | 16 passed, **13 errors** at clean-up |
| `01_renewal.log` | pytest renewal, outdated, races | 64 passed |
| `02_engine.log` | pytest services, calculation, reviewer, group time, known and empty, jobs | 166 passed |
| `03_api.log` | pytest contract, API, access, pay API, security, matrix | 69 passed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh, DATABASE_URL unset | 32 passed, 0 failed |
