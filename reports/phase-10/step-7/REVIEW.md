VERDICT: PASS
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
