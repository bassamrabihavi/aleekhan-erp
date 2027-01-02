VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3q (advisory; work ahead of the formal start) COMMIT: ea29efef (parent 95f4d2c5), read at 444abbe3

The PHASE_06 thread owns the shared files and reviews them too. This review covers security and contract.

CHECKS:
- R01 scope ✔ only `mfa_fresh_until` and the field name of the parser refusal; no migration, permission or control/ change (`git diff --name-only`).
- R02 no invented rule ✔ the window is still the parameter `mfa_step_up_window_minutes` (DEC-051); the boundary is inclusive, as before.
- R03/R04 data ✔ n/a, nothing is stored; `makemigrations --check`: no changes.
- R05 tests ✔ own run: `test_api_phase01_auth.py` + `test_api_hardening_rev0956.py` + 1 own probe = 54 passed. Phase 10 and contract suites were left to the coordinator, as asked.
- R06/R08 permissions ✔ `authz/policy.py` `mfa_fresh_until` is the only reader of the window (grep) and `require_step_up` uses it, so the answer and the gate cannot differ. The field is shown only for the caller's own session, with no-store; it is null without MFA, and the session list does not carry it (test). It adds nothing that helps an attacker: `mfa_verified_at` was already there.
- R07 n/a, server half. `frontend/src/lib/amounts10.ts:15` still uses a fixed 15 minutes (named in the report).
- R09 ownership ✔ shared files, agreed with the PHASE_06 thread according to the coordinator.
- R10 contract ✔ optional and nullable in `SessionInfo` with `additionalProperties: false`; the description says "only in getCurrentSession, always there", and the code does that.
- R11 audit n/a.
- R12 privacy ✔ probe in a new process, parser called first: known field and list in a known field -> the field; unknown name, nested value, top-level list, unstorable key -> `body`. 430 known names, all plain identifiers. An import failure is not cached. Remaining leaks elsewhere: REV-1621.
- R13 static ✔ ruff, ruff format (whole backend), mypy (the 4 changed source files of both steps): clean.
- R14 left to the employer.

ISSUES:
- REV-1621 [P2] backend/platform_core/api/integration_views.py:203 — **existed before this commit.** resolveConflict repeats an unknown key uncut and stores it. The report says "read in the code, not tried"; now confirmed. — repro: POST resolve with an extra key `synthetic typed text 77` -> 400 names it in `errors[].field`, and the row in `platform_idempotency_record` (status COMPLETED, 400, kept 24 h) holds the same text. — expected: `body`, or check the keys before the idempotent handler and mask them. Same masking for `phase01/common.py:448` (nested names are not cut at all) and `phase01/document_views.py:170`. Owner: PHASE_02/PHASE_06 thread. — regression test: unknown key is neither in the answer nor in the stored record.

EMPLOYER ATTENTION: تصمیمی لازم نیست.
