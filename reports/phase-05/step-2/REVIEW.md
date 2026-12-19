VERDICT: REWORK
PHASE/STEP: PHASE_05 / 05.2 — Database (schema 0046, guards 0047, seed 0048, matrix v5.0 0049)   COMMIT: 8b3beb5 (later commits 0b0ec61 / 3375568 only add orchestrator logs, report sha, status)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-19, advisory while DEC-036 is open
METHOD: read `git show 8b3beb5` (migrations 0046-0049, models, tests, ops, docs); re-ran verification on local PostgreSQL 16
(127.0.0.1:5432, throw-away DBs `test_rev052_a`, `test_rev052_b`, `rev052_roles`); compared 0049 GRANTS / flags cell by cell
against `docs/security/PERMISSION_MATRIX_DRAFT.md` §13 with a script. Logs of this review: /tmp/rev052/ (not committed).

Reviewer re-runs:
- `ruff check . && ruff format --check . && mypy .` (backend) → All checks passed / 404 files formatted / no issues in 404 files, rc=0.
- `pytest test_phase05_schema.py test_phase05_migrations.py --create-db` → 38 passed in 92.8 s, rc=0.
- `pytest test_phase01_schema.py test_phase03_schema.py test_phase01_authz_engine.py test_phase01_step5_backend.py test_phase03_migrations.py --create-db` → 97 passed in 447.6 s.
- `manage.py makemigrations --check --dry-run` → No changes detected.
- `ops/db/roles_check.sh` (ROLES_DB=rev052_roles) → passed=222 failed=0, rc=0 (incl. PHASE_05 section).
- Matrix script: 29/29 permissions, grants and MFA/BA/SoD flags of 0049 equal §13 exactly (0 mismatches).
- Not re-run: `backend/scripts/db_roundtrip.sh` (orchestrator log `10_db_roundtrip.log`); reverse/forward + snapshot equality is independently reproduced by `test_phase05_migrations.py` (3 passed).

CHECKS:
- R01 ✔ Only DB layer for PHASE_05 (4 new modules, migrations 0046-0049, ops grants, ERD, matrix seed under PROVISIONAL DEC-084); no engine/API/UI (`git show --stat 8b3beb5`). Changes to older tests are expectation updates only (matrix version 5.0, owner BA 19→26), no assertion weakened.
- R02 ✘ Guards follow DATA_TABLE INV-05-01..20 / STATE_TRANSITIONS §8 and PROVISIONAL decisions logged (`control/decisions/DECISION_LOG.md:466-469`); but C-179 ("capacity 1 unless slots_approved") is not enforced and the test asserts the opposite (REV-0521).
- R03 ✘ PK/FK (149 FKs, all PROTECT), CHECK, partial UNIQUE (one COMMITTED version, one active run, consumption once per version/line), 6 EXCLUDE constraints, migrate up/down proven (38 passed). Gap: machine slot overlap bypass (REV-0521, P1); race between retire and committed allocation (REV-0522, P2).
- R04 ✔ Forecast consumption Σ ≤ forecast under `FOR UPDATE` row lock (`0047_phase05_db_guards.py:537,561-566`); append-only ledgers + REVOKE UPDATE/DELETE (`ops/db/grants.sql` PHASE_05 section, roles_check 222/0). Audit/outbox written by the 05.3 engine, same convention as accepted 04.2 (event catalogue entries pending, REV-0524).
- R05 n/a Engine is 05.3.
- R06 n/a No API in this step; permission seed checked under R08.
- R07 n/a No UI in this step.
- R08 ✔ App role cannot DELETE 18 tables / UPDATE+DELETE 4 append-only tables, disable triggers, drop the exclusion, or replace guard functions (roles_check 222 passed, 0 failed); v5.0 approvals carry MFA+BA+SoD; no user assigned to new roles (`test_matrix_v50_grants_are_the_section_13_cells_and_no_user_is_assigned` passed); INV-05-14 no SWU/salary/HR column (test passed). Privacy scan of committed files: no password, PII or private path; logs redacted to `~`.
- R09 ✔ PHASE_05 triggers only read commercial / engineering / identity tables (view `planning_demand_v`, guard SELECTs); no write into another module's tables; FKs PROTECT. 0049 touches platform role catalogue via the established owner-only migration bypass (same as 0033/0042).
- R10 n/a No integration in this step.
- R11 ✔ `capacity_solve` job seeded cancellable (DEC-088, test passed); reverse refused while data exists (`PHASE05_ROLLBACK_REFUSED`, test passed).
- R12 ✔ All claimed results reproduced by the reviewer (see re-runs); full suite deferred per DEC-083 (APPROVED).
- R13 ✘ ERD §10, CHANGELOG, roles_check, grants updated; `docs/security/PERMISSION_MATRIX_DRAFT.md:448` still titles §13 "PROPOSED 05.1" although 0049 seeds it (REV-0523, P3).
- R14 n/a Left to the employer at Gate time.

ISSUES:
- REV-0521 [P1] backend/platform_core/migrations/0047_phase05_db_guards.py:870-876 and :984-990 (also backend/platform_core/tests/test_phase05_schema.py:708) — Gate (a) / PLAN-02 bypass: the overlap EXCLUDE is keyed on `slot_no`, but nothing bounds `slot_no` for a MACHINE by its approved parallel slots. C-179 / STATE_TRANSITIONS §8 ("slots used only when slots_approved"; NULL = capacity 1) are therefore not enforced: two overlapping allocations of one single-slot machine are accepted with slot_no 1 and 2 (in a run and in the COMMITTED version). The committed test even asserts this as valid ("another parallel slot") on a machine created by `f.machine()` with `slots_approved` NULL. — repro: `test_gate_a_no_resource_slot_overlap_within_a_run_and_estimates_only_unverified` lines 707-708 insert MACHINE slot 1 and slot 2 at [0,2) on a machine without approved slots and both succeed. — expected fix: in both allocation guards require, for MACHINE, `slot_no <= coalesce(slots_approved, 1)` (read the machine row `FOR SHARE`); refuse lowering `slots_approved` below a slot used by a future COMMITTED allocation (or document that the engine handles it). — regression test required: slot_no 2 refused on a machine with NULL slots_approved (run + committed allocation); accepted after slots are approved = 2 by a different user; slot_no 3 refused; fix the existing test line 708 to approve slots first.
- REV-0522 [P2] backend/platform_core/migrations/0047_phase05_db_guards.py:714-724 vs :984-990 — `MACHINE_IN_COMMITTED_SCHEDULE` is not concurrency-safe: the committed-allocation guard reads `maintenance_machine` without a lock, so a concurrent retire (checks no future allocation) and an apply (checks machine not RETIRED) can both commit under READ COMMITTED, leaving a RETIRED machine in the committed schedule. — repro: two sessions; S1 `BEGIN; UPDATE maintenance_machine SET status='RETIRED' ...` (no allocation yet), S2 inserts a committed allocation for that machine and commits, S1 commits. — expected fix: `SELECT ... FROM maintenance_machine ... FOR SHARE` in both allocation guards (blocks on the retiring row lock, re-check sees RETIRED). — regression test required: a short two-connection test, or a documented lock-order argument in ERD §10.
- REV-0523 [P3] docs/security/PERMISSION_MATRIX_DRAFT.md:448 — §13 still "PROPOSED 05.1"; it should record "DEC-084 (a) PROVISIONAL (DEC-068 default) 2026-12-19, seeded in 05.2 by 0049" as §12 does for 0042. — regression test: none.
- REV-0524 [P3] reports/phase-05/step-2/REPORT.md §7 — PHASE_05 audit/outbox event types not yet in the event catalogue; acceptable for a DB step (precedent 04.2) but must be closed in 05.3 with a golden catalogue update. — regression test: event catalogue golden in 05.3.

Notes (no action): DB does not check consumption period match, frozen-window carry-over, transfer members on the donor line, TOOL/RACK existence, `SHORT_DAY` semantics — declared in REPORT §7, deferred to the 05.3 engine. No dedicated concurrency test for the consumption ledger; the `FOR UPDATE` on the forecast line serialises correctly by inspection.

EMPLOYER ATTENTION:
- ماتریس دسترسی نسخه ۵.۰ (نقش‌های «مدیر برنامه‌ریزی»، «کارشناس نت»، «سرپرست خط») طبق پیش‌فرض DEC-084 به‌صورت موقت (PROVISIONAL) در پایگاه داده ثبت شده است. هیچ کاربری این نقش‌ها را ندارد. برای Gate باید ماتریس را تأیید کنید.
- یک نکته فنی که باید اصلاح شود: سیستم هنوز جلوی تخصیص هم‌زمان یک ماشین تک‌جایگاهی به دو کار را نمی‌گیرد (REV-0521). تا این ایراد اصلاح نشود، این گام PASS نمی‌شود. فعلاً تصمیمی از شما لازم نیست.

---

## Re-review R2 (Rework 1)
VERDICT: PASS
PHASE/STEP: PHASE_05 / 05.2   COMMIT: 91c13f1 (f106f9c only updates status / report files)
REVIEWER: aleekhan-reviewer (independent, fresh context), 2026-12-19, advisory while DEC-036 is open
METHOD: read `git show 91c13f1` (0046 CHECK rename, 0047 `phase05_allocation_resource_check` + machine guard,
models, new race test, schema tests, ERD, matrix doc, roles_check); re-ran verification on local PostgreSQL
(127.0.0.1:5432, throw-away DBs `test_rev052r2_a`, `rev052r2_roles`, `rev052r2_probe`, all dropped). Logs: /tmp/rev052r2/ (not committed).

Reviewer re-runs:
- `ruff check . && ruff format --check . && mypy .` (backend) -> All checks passed / 405 files formatted / no issues in 405 files.
- `ALEEKHAN_ENV=test manage.py makemigrations --check --dry-run` -> No changes detected.
- `pytest test_phase05_schema.py test_phase05_migrations.py test_phase05_db_races.py --create-db` -> 40 passed in 99.3 s.
- `ops/db/roles_check.sh` (ROLES_DB=rev052r2_roles) -> passed=223 failed=0, rc=0 (incl. new probe "replace ... phase05_allocation_resource_check (REV-0521)" denied).
- Extra probe (copy of roles_check in /tmp with 2 added statements, run as the runtime app role, since roles.sql revokes EXECUTE on
  functions from PUBLIC by default): `has_function_privilege(app, phase05_allocation_resource_check, EXECUTE)` = t; a MACHINE call
  reaches the business guard (`ck_t_resource_exists`), i.e. the nested PERFORM from the SECURITY INVOKER trigger works for the app
  role and `FOR SHARE` is permitted (app keeps UPDATE on `maintenance_machine`, `ops/db/grants.sql:8,102-105`).
- Not re-run: `backend/scripts/db_roundtrip.sh` (orchestrator log `logs/rework1/05_db_roundtrip.log`: schema diff EMPTY, ROUNDTRIP OK);
  reverse/forward is independently covered by `test_phase05_migrations.py` (in the 40 passed). Mutation run without `FOR SHARE`
  taken from `logs/rework1/04_mutation_no_for_share.log` (2 failed); the race tests themselves assert the wait via
  `pg_blocking_pids` (`test_phase05_db_races.py:96-110`), so they cannot pass without the row lock.

Previous issues:
- REV-0521 [P1] CLOSED — `0047_phase05_db_guards.py:858-886`: MACHINE allocation requires `slot_no <= coalesce(slots_approved, 1)`
  in both guards (`:916-917`, `:1024-1025`); `:727-735` refuses lowering / clearing `slots_approved` below a future COMMITTED slot;
  CHECK `ck_*_slot_machine_only` (`planning/models.py:815-820`, 0046 `:2834-2837`, `:3416-3419`) keeps PERSON/TOOL/RACK at slot 1.
  Regression tests present and passing (`test_phase05_schema.py:717-730`, `:855-878`, incl. the corrected former line 708, slot 3
  refused, self-approval refused, slots 2->1 / ->NULL refused).
- REV-0522 [P2] CLOSED — machine row read `FOR SHARE` (`0047:872-873`); lock order documented `docs/db/ERD.md` §10.1; two-connection
  tests in both orders pass (`test_phase05_db_races.py`).
- REV-0523 [P3] CLOSED — `docs/security/PERMISSION_MATRIX_DRAFT.md:448-456` records DEC-084 (a) PROVISIONAL, seeded by 0049.
- REV-0524 [P3] OPEN, deferred to 05.3 as allowed (event catalogue golden for PHASE_05 audit/outbox types).

CHECKS:
- R01 ✔ Diff limited to the four REV items (16 files, `git show --stat 91c13f1`); no engine/API/UI.
- R02 ✔ C-179 / STATE_TRANSITIONS §8 now enforced; "tool copy / rack place = one unit" follows C-168 (`docs/discovery/PHASE_05_DISCOVERY.md:128`, tool copies are no-overlap resources like machines) and only makes the DB stricter.
- R03 ✔ Constraints + guards above; migrate up/down proven (40 passed incl. `test_phase05_migrations.py`; roundtrip log rc=0); `makemigrations --check` clean.
- R04 ✔ Unchanged from R1 (consumption ledger `FOR UPDATE`, append-only REVOKEs; roles_check 223/0); new retire / slot-change vs allocation race closed by `FOR SHARE`.
- R05 n/a Engine is 05.3.
- R06 n/a No API.
- R07 n/a No UI.
- R08 ✔ App role cannot replace the new function (roles_check probe PASS) but can execute it (reviewer probe); no new grants.
- R09 ✔ The new function only reads `workforce_member` / `maintenance_machine`; the machine guard only reads planning tables; no cross-module writes.
- R10 n/a No integration.
- R11 ✔ Unchanged (cancellable job, rollback refused with data).
- R12 ✔ All claimed results reproduced (lint/type, makemigrations, 40 tests, roles_check 223/0); full suite deferred per DEC-083.
- R13 ✔ ERD §10 / §10.1, CHANGELOG, matrix doc §13, 0047 docstring item 7 updated.
- R14 n/a Left to the employer at Gate time.

ISSUES (new, none blocking):
- REV-0525 [P3] backend/platform_core/migrations/0047_phase05_db_guards.py:872-873 — every run-allocation insert (solver output,
  `planning_resource_allocation`) now holds a `FOR SHARE` lock on the machine row until the run transaction ends, so a retire /
  slot change waits for a long-running solver write transaction. Correct, but the 05.3 engine should write run allocations in a
  short transaction (or the lock may be limited to committed allocations) — note for 05.3, include a lock-wait timeout test there.
  Regression test: in 05.3.
- REV-0526 [P3] 0046 / 0047 edited in place (constraint `ck_*_person_one_slot` renamed to `ck_*_slot_machine_only`). Acceptable
  only because 0046-0049 are not applied to any shared / production DB (REPORT "Rework 1"); must not be repeated after the
  PHASE_05 migrations reach main or a pilot DB. Regression test: none.

Privacy: rework logs use `~` paths; no password, PII or private path found in committed files of 91c13f1.

EMPLOYER ATTENTION:
- ایراد تخصیص هم‌زمان یک ماشین تک‌جایگاهی به دو کار اصلاح شد: حالا ماشین فقط به تعداد جایگاه‌های موازیِ تأییدشده (پیش‌فرض ۱) هم‌زمان کار می‌گیرد و تأیید جایگاه‌ها باید توسط فرد دیگری غیر از پیشنهاددهنده باشد. تصمیم جدیدی لازم نیست.
- ماتریس دسترسی نسخه ۵.۰ همچنان موقت (PROVISIONAL، DEC-084) است و تأیید رسمی آن در Gate فاز ۵ با شماست.
