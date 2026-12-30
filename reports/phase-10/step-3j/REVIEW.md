VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3j (P10-D17 (a), PROVISIONAL). COMMIT: ad4cd09 (parent 25df333). Advisory: work ahead of the formal start.
No P0 or P1. The rule does what it says for the HR officer. But the owner alone can still open pay in two ways that rest on DEC-055 (REV-1477, P2): the employer should decide this before a person gets such a role.

CHECKS (own runs on own databases, synthetic data)
- R01 ✔ Only P10-D17: `identity/roles.py`, 1008, test helpers, documents, checks. No change below 1008; `openapi-draft.yaml` and `control/` untouched.
- R02 ✔ Option (a) with its times, marked PROVISIONAL; own choices in the packet, items 1 to 4.
- R03 ✔ Races: a permission added while an assignment waits: the assignment sees it and is refused as ACTIVE. Approve, reject and revoke at once: one decision, no error, the assignment ends REVOKED.
- R04 ✔ 1008 down equals a new 25df333, up equals a new head (schema and catalogue). Head differs from 1007 by two functions, one trigger and the one replaced query in the assignment guard; no grant, permission or version.
- R05 ✔ ruff, ruff format, mypy (600 files), makemigrations --check: clean.
- R06 ✔ with REV-1477. Refused, by probe:
  - Role editing: a custom role with the permission cannot be activated; `hr_officer` and `employee` cannot be edited; a DRAFT role cannot be assigned.
  - Existing roles: all four roles with an `hr.payroll*` permission need the approval.
  - Requests: own assignment waits; approval without fresh MFA, after withdrawal, or with the approval of an earlier assignment; reviving a revoked assignment. The end date of a request cannot be moved.
  - DEC-055 for `hr_officer`: refused (test of the step).
- R07 n/a No page in this step; see REV-1479.
- R08 ✔ Grant and activation are audited; nothing of the existing audit changed.
- R09 ✔ `identity` asks the database function and imports nothing of `hr`. One definition for engine and guard.
- R10 ✔ 119 passed (new file, DEC-055, DEC-056, flows of PHASE_01, matrix, jobs) and 148 passed (roles, approvals, pay, access, contract, security); 3 own probe tests and an SQL script. Migration round trips of 03 to 06, `roles_check` 390/0 and drill 32/0: logs of the report, not run again.
- R11 ✔ One small query per assignment.
- R12 ✔ with REV-1477 and REV-1479.
- R13 ✔ The refusal of 1008 names roles, not people. No personal data in the diff and logs.
- R14 n/a Owner acceptance at the Gate.

As the application role with SQL (privileges of `ops/db/grants.sql`): refused are `hr_officer` as ACTIVE or as console bootstrap, changing the role or person of an assignment, moving the permission to another role, setting a role back to DRAFT, switching off triggers and changing the catalogue. Two ways work: REV-1478.

ISSUES
- REV-1477 [P2] backend/platform_core/workflow/approvals.py:297 (`bootstrap_self_approve`) — the owner alone can still give somebody the right to read all pay. (1) `hr_manager`: he approves the first holder himself; known and in the packet. (2) **Not in the packet or the report:** he makes a second account the first `workflow_approver`, approves that himself by DEC-055, and this account approves `hr_officer`. Repro (probe): both end ACTIVE and the person passes the check for `hr.payroll.read`. Each role allows it once, and it is audited. Packet item 3 names the `workflow_approver` as the second person without saying that the owner may appoint him alone. — Expected fix: put both ways in the open question of item 4, with a recommendation: no self-approval for roles that read pay, and an approver appointed by self-approval does not decide on such a role when the same owner assigned it. Until the answer, name both in the security checklist (T2). — Regression test: both ways refused if the employer agrees.
- REV-1478 [P3] backend/platform_core/migrations/1008_phase10_pay_role_approval.py:75 — the database does not hold two things the text relies on. With SQL as the application role: (1) a SECOND `owner_admin` as `CONSOLE_BOOTSTRAP` becomes ACTIVE without approval while an owner exists, and the check of 1008 exempts it; the document says "the first owner"; (2) a self-written APPROVED request, "decided" by a person without any right, makes `hr_officer` ACTIVE. Both are older than this step, and whoever has this access also has the process (T9). — Expected fix: allow console bootstrap only while no owner is live, and let the guard ask whether the decider holds the right to decide; or state the limit in the matrix document. — Regression test: both lines in `phase10_role_checks.sh`.
- REV-1479 [P3] frontend/src/pages/SecurityPage.tsx:639 — for `hr_officer` the page gives no warning before, and afterwards says the role "has a business approval", which is false. Known in the report; without a number it could be forgotten. `createRoleAssignment` in `openapi-draft.yaml` too, at the merge. — Expected fix: a text for roles that read pay, from the answer of the server. — Regression test: page test with `hr_officer`.
- REV-1480 [P3] backend/platform_core/migrations/0014_dec056_owner_approval_rights.py (`platform_role_permission_guard`, same read in the later bodies up to 1005) — older than PHASE_10, for its owner: the guard reads `platform_permission` FOR SHARE, which needs a right that `ops/db/grants.sql` takes from the application role. Repro: as this role, add any permission to a DRAFT role: "permission denied for table platform_permission". So editing the permissions of a DRAFT role should fail on a server with separate database roles; the tests run as superuser and do not see it. It fails closed, so it opens nothing. — Expected fix: PHASE_01 owner decides; read without the lock, since the application cannot change that table. — Regression test: this insert in `ops/db/roles_check.sh` as an allowed case.

EMPLOYER ATTENTION
- نقش «کارشناس منابع انسانی» حالا فقط با تأیید نفر دوم فعال می‌شود. این قاعده موقت است و تأیید شما را می‌خواهد.
- مالک هنوز می‌تواند تنهایی دسترسی به حقوق را باز کند: یا نخستین مدیر منابع انسانی را خودش تأیید کند، یا نخستین «تأییدکننده» را خودش تعیین کند تا او تأیید کند. پیشنهاد: برای نقش‌هایی که حقوق را می‌بینند این استثنا برداشته شود.
- پیش از دادن این نقش باید شخص دومی، جز مالک، حق تأیید داشته باشد.
