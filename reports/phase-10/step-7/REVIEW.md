VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.7, third review R3 (advisory: work ahead of the formal start) COMMIT: 88250c6 (parent 7a083de), checked at 9625a13

No P0, P1 or P2 is open. REV-1341 to 1344 are fixed. Three new P3. This verdict accepts none of the risks marked ACCEPT?.

EARLIER ISSUES:
- REV-1341 ✔ fixed. With a real login of the backup role: `pg_authid`, UPDATE, `nextval`, `setval`, `lo_create`, `lo_creat`, `lo_import`, temporary table, `pg_read_file`, COPY TO PROGRAM, SET ROLE owner and a call of a platform function are all refused by a missing right, the writes also with `transaction_read_only = off`.
- REV-1342 ✔ fixed. `phase10_role_checks.sh:116-142` and `phase10_drill.sh:55-64`.
- REV-1343 ✔ fixed. T8 names the superuser's power over pay and triggers and the holder of the backup role.
- REV-1344 ✔ fixed. 0 of our 168 functions are executable by PUBLIC or by the read-only role. The 188 left belong to `btree_gist`.

BACKUP ROLE: the dump with this role and a superuser's dump of the same database give the same SQL, 48,507 lines, 0 differences. That includes a table with identity and serial, a view and a sequence that the owner made after `backup_role.sql` ran. A table made by a role other than the owner makes the dump fail with "permission denied", so nothing is left out silently.

FUNCTION RIGHTS (`roles.sql`, `grants.sql`):
- Fresh database (new scripts) and existing database (scripts of 7a083de, migrated, then only the new `grants.sql`): identical rights on all 356 functions. App: all 166 without owner rights, none of the 2 with owner rights.
- Those 2 (`platform_org_unit_history_writer`, `platform_position_history_writer`) are only trigger functions. A trigger needs no right of the caller, and the role checks prove it: the app inserts an org unit and its history row appears.
- The three views: app reads all; read-only role reads two and is refused on `hr_pay_record_period_v`, as intended.
- Existing database without the two documented statements: a later function is still open to PUBLIC until `grants.sql` runs. With them the defaults are right. The documentation says this.
- `grants.sql` runs again without error as owner and as superuser.
- Nothing of an earlier phase was found to miss a function.

NEGATIVE CHECKS: the conditions can fail. PUBLIC given one function: count 1. App given an owner-rights function: count 1. Backup role given UPDATE on one column of `hr_pay_record`: true. All rolled back.

CHECKS:
- R01 ✔ only database scripts, their checks, documents, report and logs of this step; control/ untouched
- R02 ✔ no business rule
- R03 ✔ dump complete, see BACKUP ROLE; drill 32 passed, 0 failed (own run, 5 min 57 s)
- R04 ✔ no migration or posting code changed
- R05 ✔ own runs: `roles_check.sh` 371 passed, 0 failed; pytest `test_phase10_step7_security.py` and `test_phase05_step7_ops.py` 12 passed. Not run by me: full suite, `drill.sh`, `rollback_rehearsal.sh`, lint and types (no Python changed); the report names the first three as not run
- R06/R08 ✔ see FUNCTION RIGHTS; no role gained a right except the backup role's SELECT
- R07 n/a, no UI
- R09 ✔ shared `ops/db` files changed for a stated reason; earlier role checks still pass
- R10 to R13 ✔ as in R2, not touched by this commit. The two failed first runs are reported with their logs; synthetic data only
- R14 left to the employer at the Gate

ISSUES:
- REV-1345 [P3] ops/db/grants.sql:41-47 — the loop takes every row of `pg_proc` but writes `ON FUNCTION`. Repro: `CREATE PROCEDURE zz_p()` as owner, run `grants.sql`: "zz_p() is not a function", exit 3, and the script stops there; the rights after that line are not set again. There is no procedure today, and it fails loudly. Expected: `ON ROUTINE`. Regression test: a later procedure in `phase10_role_checks.sh`, then `grants.sql` again.
- REV-1346 [P3] ops/db/backup_role.sql — an existing role keeps its earlier memberships. Repro: a role with `pg_read_all_data` (what the version of 7a083de gave); the new script ends with 0, the membership stays and the role still reads `pg_authid`. No server exists yet. Expected: revoke `pg_read_all_data` in the script, or stop with a message when the role is a member of anything. Regression test: this case in the role checks.
- REV-1347 [P3] docs/ops/DB_ROLES.md:30, docs/ops/BACKUP_RESTORE.md:49-50 — neither names `-v owner`; only the header of the script and the two check scripts do. Without it the script stops with a bare syntax error after part of the grants. With the name of another role as owner it would set the defaults for the wrong role (read from the code, not run). Expected: the full command in both documents. No test needed.

EMPLOYER ATTENTION:
- شش ریسک علامت‌خورده با «ACCEPT?» در چک‌لیست امنیت (T2، T3، T4، T6، T8، T11) هنوز منتظر پذیرش صریح شماست؛ این بازبینی هیچ‌کدام را از طرف شما نپذیرفته است.
- نام کسی که نقش پشتیبان‌گیری را در اختیار دارد باید مشخص شود، چون نسخه پشتیبان همه داده‌ها را دارد.

---
# R2 (second review, commit 948905a)

VERDICT R2: PASS
PHASE/STEP: PHASE_10 / 10.7, second review R2 (advisory: work ahead of the formal start) COMMIT: 948905a (parent ee9929b), checked at 60d4716

No P0, P1 or P2 is open. Four new P3. The checklist is prepared, not signed: the six risks marked ACCEPT? wait for the employer, and this verdict accepts none of them.

EARLIER ISSUES:
- REV-1336 ✔ fixed in ee9929b, judged in step-3e/REVIEW.md. T15 and the runbook describe the present state.
- REV-1337 ✔ fixed. T2 and T3 say the truth, compared with the code. T2: owner, HR officer and HR manager hold `hr.payroll.read`; 30 views a minute. T3: `identity/users.py` and `identity/mfa.py` let the owner alone reset password and MFA of others, with fresh MFA, a reason, the end of their sessions and an audit row under the names given. Both are ACCEPT? and in section 4.
- REV-1338 ✔ fixed. The read-only role is refused on `platform_idempotency_record`; the search for a labour rate in all tables it may read has a positive control.
- REV-1339 ✔ fixed, see DRILL.
- REV-1340 ✔ fixed. A dump with the read-only role is tried and refused; there is a role for backups, see BACKUP ROLE.
- REV-1287 ✔ fixed in `PHASE_10_EVENTS.md`.
- REV-1357 ✔ fixed. REV-1358 ✔ fixed in the documents (packet and matrix say that HR sees approved skills, also of inactive people; the matrix also names skills that start later); no code change, which the finding allowed as "say so".
- REV-1359 ✔ fixed. Own probe through the command layer: the same key is refused twice with `LABOUR_DATA_PENDING` (record `FAILED_RETRYABLE`), the job applies the change, the same key then makes one run, and a fourth call replays it. The committed test checks only the flag, not this sequence; enough, because the shared mechanism has its own tests.

BACKUP ROLE (tried with a real login as this role on a migrated database, not only `SET ROLE`):
- Reads every table, view and sequence; `pg_dump` works. INSERT, UPDATE, DELETE, TRUNCATE, TRIGGER on no relation, also no single column; no sequence can be moved. Refused: table, schema or temporary table, changing a trigger, exclusive lock, server files, programs, becoming another role, making itself superuser or giving itself away.
- No function with the rights of its owner can be called, so there is no way round. No password in the file, created without login.
- Two things are wider than the text says: REV-1341.

DRILL (own run: 29 passed, 0 failed, 5 min 42 s):
- Rows and schema of source and restored database are compared separately; a failing `pg_dump` cannot pass (pipefail, and one guard function must be in the text). The search for pay reads the dump to its end, must find 11 known texts, and is shown to fail on a damaged dump and on a planted hex value.
- Can the normalising hide a real difference? No. It changes 440 lines, all of them constraints or index conditions, none in a function, and only where the cast from varchar to text stands. List values, operators, names and column types stay. Own mutations on a copy, each seen by the comparison: a list value changed, a constraint removed, the list written with another type, a guard function replaced, a trigger disabled, one right granted. An array it does not understand stays as it is, so it would alarm and not hide.
- Rollback part unchanged and passed.

CHECKLIST AND THE EMPLOYER'S GENERAL APPROVAL: ✔ kept apart. The head says that his approval of 2026-12-24 08:23 UTC decides rules and is not an acceptance of these risks. Only 2.3, T4 ("the rule itself") and T12 use it. T2, T3, T4, T6, T8 and T11 are still ACCEPT?, and the sign-off table is empty. Packet and matrix claim no accepted risk either.

CHECKS:
- R01 ✔ only the findings, the backup role and the dump scan; `roles.sql` changed in a comment. R02 ✔ P10-D2 is recorded with card and time. R03 ✔ no migration. R04, R05, R09, R10 ✔ unchanged. R07 n/a here.
- R06 ✔ own run of `roles_check.sh`: 348 passed, 0 failed.
- R08 ✔ no secret and no value in scripts, logs or output. R11 ✔ restore guide names the owner and connect rights that a dump does not carry (the drill prints it: PUBLIC may connect).
- R12 ✔ own runs: labour, security, HR races, matrix 80 passed; one probe passed and removed; ruff, format, mypy (hr) clean. Not run: full suite, frontend, `drill.sh` and `rollback_rehearsal.sh` of all phases.
- R13 ✔ apart from the P3 below. R14 n/a: left to the employer.

ISSUES:
- REV-1341 [P3] ops/db/backup_role.sql:1, 9-11, docs/ops/DB_ROLES.md — `pg_read_all_data` belongs to the whole cluster, and the text speaks of one database. (a) The role also reads `pg_authid`, so the password hashes of all database roles, the superuser included, and every other database that lets PUBLIC connect (tried: `postgres`). DB_ROLES says "reads everything, pay only encrypted" and does not name this. (b) "Writes nothing" is not quite true: it can create large objects (tried: `lo_create`), which cannot change our data but fill the disk; the read-only role has `default_transaction_read_only`, this one has not. (c) "Run ONCE per database" stops at the second database, because the role exists already. — Expected: name (a), or give SELECT on schema public and default privileges instead of `pg_read_all_data`; set `default_transaction_read_only = on` for the role; for a further database only the GRANT CONNECT line. — Regression test: REV-1342.
- REV-1342 [P3] ops/db/roles_check.sh, ops/backup/phase10_drill.sh:107 — that the backup role cannot write is claimed in the file, in DB_ROLES and in the report, but no script checks it; the drill only takes a dump with it. My own checks above are not repeatable by the project. — Expected: in `phase10_role_checks.sh` or the drill: no write privilege on any relation, UPDATE of pay and CREATE TABLE refused. — Regression test: these checks.
- REV-1343 [P3] docs/security/PHASE_10_SECURITY_CHECKLIST.md, T8 — it says only that the server or database administrator can **read** all pay. With the keys and superuser rights he can also change it past the three stages and switch off the triggers that protect the log. The person who accepts T8 should know. The holder of the backup role belongs in this row too. — Expected: two sentences. — No test.
- REV-1344 [P3] ops/db/roles.sql:46-47, ops/db/grants.sql:41 — older than this step (PHASE_00), found on the way: "default privileges revoke EXECUTE" is not so. In a database made with `roles.sql` and migrated by the owner role, every role may execute all 356 functions of schema public, because a REVOKE inside `IN SCHEMA` does not take back the general right of PUBLIC. Harmless today: no callable function has the rights of its owner. — Repro: `has_function_privilege` for the backup role: 356 of 356. — Expected: `ALTER DEFAULT PRIVILEGES FOR ROLE owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC` without `IN SCHEMA`, after checking which functions app and read-only role need; or correct the comment. To be done with the shared scripts, not necessarily here. — Regression test: a role check that no function with owner rights is executable by PUBLIC.

EMPLOYER ATTENTION:
- شش خطر چک‌لیست (T2، T3، T4، T6، T8، T11) هنوز پذیرفته نشده‌اند. تأیید کلی شما درباره تصمیم‌ها به معنی پذیرش این خطرها نیست؛ باید یکی‌یکی «می‌پذیرم» یا «نمی‌پذیرم» بگویید.
- مهم‌ترین: هر کس حساب مالک سیستم را در دست بگیرد، می‌تواند به‌تنهایی حقوق را تغییر دهد.
- یک نفر غیر از مالک باید برای بررسی منظم گزارش «چه کسی حقوق را دید» و بازنشانی رمزها تعیین شود.

---

# R1 (first review, commit b13b285)

VERDICT R1: PASS
PHASE/STEP: PHASE_10 / 10.7, part without PHASE_07 and 09 (advisory: work ahead of the formal start) COMMIT: b13b285 and the read-only-role part of a5f5efa, checked at 1b502d4

No P0 or P1. Two P2: REV-1336 (lock of a labour rate run) before rates are calculated from real pay, REV-1337 (threat list) before anybody signs the
checklist. The checklist is prepared, not signed; this verdict is no signature.

CHECKS:
- R01 ✔ rights, drill, performance, checklist. No migration, no change of product code. Changes of shared scripts are additions (below).
- R02 ✔ limits are marked technical; retention, key storage, access-log review stay open and are listed as such.
- R03 ✔ Own run of `phase10_drill.sh` at 1b502d4: 27 passed, 0 failed (6 min 18 s). Rollback without rows gives the schema of a new 0057, with rows it is refused by 1005, 1004 and 1003, and `migrate` leads back.
- R04 ✔ `grants.sql` is complete: all 20 tables of the phase lose DELETE, the 9 append-only ones UPDATE; `roles_check.sh` compares with the triggers of the database, so a later table cannot be forgotten. The view on pay is closed to the read-only role too.
- R05 n/a no change of the calculation.
- R06 ✔ own run of `roles_check.sh`: 345 passed, 0 failed.
- R07 n/a.
- R08 ✘ (P2) threat list: REV-1337. (P3) stored answers: REV-1338. No secret in the scripts, no value in the outputs; dump and seed file with the synthetic values are deleted.
- R09 ✔ R10 n/a.
- R11 ✘ (P2) REV-1336. Restore works; the missing role settings after a restore are found and written into the restore guide.
- R12 ✔ The rights break nothing: I ran the PHASE_10 tests of the services, metrics, jobs, outdated estimates and labour runs with **every unit of work under a role that has exactly the rights of `grants.sql`** (1,264 units, 192 tests, all passed). That covers rejecting, superseding, revoking, withdrawing and metrics, which the seed of the drill does not. Security, monitoring and labour perf tests 46 passed; ruff, format, mypy clean. Not run by me: `drill.sh` and `rollback_rehearsal.sh` of all phases, `ci_local.sh` as a whole, round trip, scans (report logs read).
- R13 ✔ runbook, roles, restore guide, tables updated; corrections in REV-1339 and REV-1340.
- R14 n/a: section "Sign-off" is empty, as it must be.

LOCK OF A LABOUR RATE RUN: acceptable for now, not for real use without a bound. Own measurement, 300 people: 0.5 s with groups of 30, 3.8 and 3.9 s with groups
of 60; another write waited 0.45, 3.8 and 3.9 s. The comparison alone, in memory: groups of 90 after 5 years 5.9 s, groups of 150 after 3 years 5.0 s, 600 people in
groups of 120 after 3 years 10.0 s. So it stays far below 30 s in this factory, and a few runs a month are harmless. What is missing is a limit: see REV-1336.

SHARED SCRIPTS: `roles_check.sh` sources one file, its earlier checks and their number are unchanged and pass; `db_roundtrip.sh` looks for one more family of functions;
`ci_local.sh` runs one more perf file and the drill, after the existing ones. In `grants.sql` the part of the read-only role is now one transaction: good, a repeated run
opens nothing for a moment. A failure there leaves the old rights in place.

ISSUES:
- REV-1336 [P2] backend/platform_core/hr/labour_runs.py:191, api/phase10/hr_views.py:89 — a labour rate run decrypts and compares inside the audit chain lock, so all writes of the platform wait. The time grows with people, group size and years, nothing ends it, and only the ordinary limit of 600 requests a minute applies: at 4 s each, 15 requests a minute from one HR account keep the lock occupied all the time. The limit of pay writes (30 a minute) would not be enough. The performance test accepts 20 s. — Repro: perf test above; own numbers above. — Expected before use with real pay: either calculate before the lock, then take it, check that the group, its pay records, minutes and the visible runs are still the same, and store or start again; or, as a smaller step, an own limit of a few runs a minute per system, one run at a time with an immediate refusal of the second, and a time limit after which the run is refused. — Regression test required: another write does not wait for the calculation (or: the second run is refused at once and a run over the time limit stores nothing), and two runs at the same time still see each other.
- REV-1337 [P2] docs/security/PHASE_10_SECURITY_CHECKLIST.md, T2 and T3 — the person who signs is not told two things. (a) T2 names only the owner's account. The accounts of `hr_officer` and `hr_manager` hold `hr.payroll.read` as well: one stolen HR account reads the pay of 300 people in about 10 minutes (30 views a minute). (b) T3 calls three different people a control. `owner_admin` alone may reset password and MFA of others (`PERMISSION_MATRIX_DRAFT.md`:140-141; only the grant of an approving role needs a second person), so whoever holds that account can act as production manager and HR manager and change pay alone. The remaining risk speaks only of "care with accounts" and is not marked ACCEPT?. — Expected: name the HR accounts in T2; say (b) plainly in T3, mark it ACCEPT? and add it to section 4 no. 1; name what would show it (audit rows of resets, a second reader of the log). — No test.
- REV-1338 [P3] ops/db/grants.sql:153, checklist T6 and T7 — the read-only role cannot read `costing_rate_revision`, `costing_estimate` and `costing_quote_revision`, but the same figures are in `platform_idempotency_record.response_body` for up to 24 hours. T6 mentions only ids there. No pay value is in it, and with the roles of today no hidden rate, because nobody holds both the right to propose a rate and the right to read pay. — Repro: `proposeCostRateRevision` over HTTP, then read the stored row: `amount_rial` is in the body. — Expected: withdraw SELECT on `platform_idempotency_record` from the read-only role (it is no reporting table), or name it in T7. — Regression test: one line in `roles_check.sh`.
- REV-1339 [P3] ops/backup/phase10_drill.sh:44, 89, 100 — the drill says a little more than it checks. (a) "all rows, triggers and functions are equal": functions, views, constraints and indexes are not compared, only rows and triggers; the schema before and after the restore is not compared at all. (b) "an entered pay value is not in the dump" also passes when `pg_restore` fails, because its exit code is lost in the pipe, and a value inside a binary column would appear as hex. Here the claim is still true: the later restore of the same dump works and all values are ciphertext that needs the right key. (c) After the restore the read-only role is tried only on pay and labour runs, not on the four costing tables that T7 names. — Expected: compare `schema` of source and restored database, `set -o pipefail` plus a value that must be found, and the four tables in `no_pay_for`. — Regression test: the checks themselves.
- REV-1340 [P3] docs/ops/DB_ROLES.md:13 — the read-only role is still described as the role for "backup verification". Since it has no SELECT on 11 relations, a `pg_dump` with it stops with an error (concluded from the rights, not tried). No script uses it that way. — Expected: say which role takes the backup, and that the read-only role cannot. — No test.

EMPLOYER ATTENTION:
- چک‌لیست امنیت فقط آماده است؛ امضا و پذیرش خطرهای «ACCEPT?» با خود شماست. پیش از امضا، دو بند باید کامل شود (REV-1337).
- حساب مالک سیستم می‌تواند رمز و ورود دومرحله‌ای دیگران را بازنشانی کند؛ پس کسی که این حساب را در دست بگیرد، می‌تواند به‌تنهایی حقوق را تغییر دهد. آیا این خطر را می‌پذیرید؟
- چه کسی گزارش «چه کسی حقوق چه کسی را دید» را مرتب بررسی کند؟
- مدت نگهداری حقوق و گزارش مشاهده تعیین نشده است.
