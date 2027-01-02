# PHASE_10 / 10.3t — waiting pay changes and cancellations in "decisions waiting for me" (REV-1530), PROVISIONAL (DEC-068 default)
1. IDENTITY: working tree on c13be066, not committed. Synthetic data only. No migration, no permission.
2. BUILT: `GET /me/decision-inbox` has `PAY_CHANGE_DECIDE` and `PAY_CANCELLATION_DECIDE`: entity `pay_change_request`, its id, the PR- number, `requested_at`, `row_version`. `requested_by`, `requested_by_name` and `revision_no` are null. Contract openapi-draft.yaml 0.25.0-draft.
3. ONE JUDGEMENT: `hr.pay._decidable`: what waits at a stage of the caller (the existing `_waiting`, with deputies and without requests about himself), less what he requested or wrote, less what he decided at an earlier stage; for a cancellation less what he asked for. The list reads it, and
   both decisions ask it after the checks that name their reason (`require_decidable`), so a decision can never be wider than the list. The other direction is a test: twelve persons with every open request, in the list exactly when the decision is not refused for who he is.
4. NO MFA, no row in the pay access log, no audit row: no pay is read; the query does not load the encrypted value. Nobody gets 403. At most 100 of a kind; the same number of queries for 2 and for 101 requests.
5. OUR OWN CHOICES: (a) `requested_at` of a change is when it began to wait for this decision (submission or the decision of the stage before); of a cancellation when it was asked for. (b) `row_version` is in the answer, because the contract has it for every item.
   (c) A change of an inactive person, or with a start that can no longer take effect, stays in the list: it can still be rejected.
6. WHAT THE NUMBER AND THE ID TELL: that a pay change waits. The page of pay changes still asks for a fresh MFA.
7. PAGES NEED (10.5l), **before or together with this**: names for the two kinds and the link to the pay change; today `DecisionInbox.tsx` would print the raw code, show an unknown requester and link to the code rules.
8. SHARED PART for the PHASE_06 thread: `api/phase02/inbox_views.py` (one loop), openapi-draft.yaml, `CONTRACT_VERSION`, four contract pins, the pin of `phase06.gating.test.ts`, API_RUNTIME 14.3.
9. FIRST RUN: 3 failed, 14 passed: mistakes of the new tests (a login counted as an audit row; two columns that cannot be changed even for a test). `05_matrix_api` took 10:48, over the limit of 10 minutes. After 01 some long lines of the new test were only wrapped, so it ran again as 07.
   Not run: full suite, other frontend tests, e2e, performance, roles_check, drills.
10. ROLLBACK: revert. No stored data.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy, makemigrations --check | clean |
| `first_run_inbox.log` | pytest new test, first run | **3 failed**, 14 passed |
| `01_inbox.log` | pytest new test, inbox of PHASE_02, HR services and races | 83 passed |
| `02_contracts.log` | pytest contracts general, 01, 02, 05, planned 10 | 546 passed |
| `03_pay_rules.log` | pytest deputies, cancellation, inactive | 61 passed |
| `04_contracts.log` | pytest contracts 03, 04 | 560 passed |
| `05_matrix_api.log` | pytest matrix, contract, access, pay API, security of PHASE_10, privacy 02 | 80 passed |
| `06_contract_flows.log` | pytest contract 06, flows 02 | 159 passed |
| `07_inbox_final.log` | pytest new test, final text | 17 passed |
| `frontend_gating.log` | vitest phase06.gating.test.ts | 9 passed |
