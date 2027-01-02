# PHASE_10 / 10.3q — shared: end of a fresh MFA in the session answer (REV-1552, server half); no typed field name in a refusal (REV-1431)
1. IDENTITY: on 95f4d2c5, a commit of its own for the review by the PHASE_06 thread, which owns these files. Synthetic data only. No migration.
2. REV-1552: `GET /auth/session` has `mfa_fresh_until` (date-time or null), always present there. `authz.policy.mfa_fresh_until` is the one reading of `mfa_step_up_window_minutes`; the gate `require_step_up` asks it too. The moment itself is still fresh, as before.
   - Only this answer carries it. Login, verify, step-up and the session lists do not; in the contract (`SessionInfo`) it is optional for that reason.
   - It says how old the MFA may be, not whether a code is asked at all: with `mfa_step_up_inside_network` = false the gate asks for none inside the network, and the field can be null.
   - Open: the page half. `frontend/src/lib/amounts10.ts` still has its fixed 15 minutes, so the parameter must not be lowered before the page reads the field.
3. REV-1431: `check_body` names the top-level field only if it is a field of a JSON body of this API (any operation), else `body`. The review proposed "if it looks like a field name"; that would still repeat a typed name such as `some_person`, so the list of known fields is used.
   The list comes from the body specs of the views, read at the first refusal. A test holds it against both contracts.
4. THE SAME LEAK ELSEWHERE, REPORTED, NOT CHANGED. All answer 400 `UNKNOWN_FIELD` with the name as it was typed, to its sender:
   - `api/phase01/common.py:448` `_object`, behind `body_of`: every JSON operation of phases 01 to 06. Top level cut to 64 characters, nested names not cut. PHASE_10 masks it (`api/phase10/common.py`), but a masked nested name depends on its pattern.
   - `api/integration_views.py:203` resolveConflict: not cut. Here the refusal is made inside the idempotent handler, so the typed name is also **stored** with the idempotency record (read in the code, not tried). First one to change.
   - `api/phase01/document_views.py:170` upload of a document: names of form fields, cut to 64.
   - Not affected: cursor, page size, query parameters, broken JSON and content type name no typed text. The unknown-field text of `engine/events.py` is about payloads of the system.
   Proposal: one shared function that answers `body` or the known parent path for an unknown name; the contract tests of the phases that expect the name have to change, so it is for the owner of the files.
5. CONTRACT: openapi-draft.yaml 0.24.0-draft, `CONTRACT_VERSION`, four pins of the contract tests, the pin of `phase06.gating.test.ts`.
6. TIMES: three parts took more than 10 minutes (13, 19 and 13) because other threads were testing on the same machine. Not run: full suite, e2e, roles_check, drills, other frontend tests.
   First runs without a stored log: the test of the known fields failed once, because it also read operations that are only planned; the gating test failed once on a second version pin in the same file.
7. ROLLBACK: revert the commit.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy, makemigrations --check | clean |
| `01_auth_parser.log` | pytest auth API and engine, hardening of the parser, contracts of PHASE_10 | 97 passed |
| `02_contract_01_02.log` | pytest contracts general, 01, 02 | 345 passed |
| `03_contract_03_04.log` | pytest contracts 03, 04 | 560 passed |
| `04_contract_05_06.log` | pytest contracts 05, 06 | 308 passed |
| `05_users.log` | pytest BOLA, flows of PHASE_01, integration 04, access and pay API of PHASE_10 | 48 passed |
| `06_authz.log` | pytest authorisation engine, route parity, planned contract, integration access | 5049 passed |
| `frontend_gating.log` | vitest phase06.gating.test.ts | 9 passed |
