VERDICT: PASS (advisory; work-ahead, PHASE_09 is not formally started, DEC-036 open, the checklist is not signed)
PHASE/STEP: PHASE_09 / 09.7 Security & Ops   COMMIT: 350c4b9b, base aebcb80e
REVIEWED: 2027-01-02, detached worktree at 350c4b9b, throw-away database. New findings REV-1953 to 1955: 1 x P2, 2 x P3, no P0/P1.

The PASS covers the work of this step. It is not the security acceptance of the phase: the permission matrix (DEC-019), the three signatures and the staging items are open, and the checklist says so.

## WHAT WAS ASKED
**Are the DONE rows proven?** Yes, as far as sampled. All 83 test names in the checklist exist (script). Twelve cited tests were read and check what the row says. Own run on the commit: 12 cited tests from six files passed (13 cases) (rights, `no-store`, receiver, ids of another kind, document matcher, count, gate story, lower grade, proof file, double departure, append-only, content of audit and events). Two limits:
- The cited tests of 09.2 to 09.6 were not all repeated on this commit; the checklist says that.
- The rows of drill and rehearsal come from builders. They prove stock, ledger, states and the second person, but not audit and events; also disclosed (`BACKUP_RESTORE.md` section 12).

**Are the findings rated right?** Yes; no P0/P1 is hidden.
- F-1: P2 is rather high (browsers do not reuse the answer of a write), but acceptable. The same gap in PHASE_01 to 08 has no owner yet (REV-1955).
- F-3 is P2 here and was P3 as REV-1904; the stricter value is fine. F-2 and F-6 (P2) and F-4, F-5, F-7 to F-10 (P3) are right while nobody has a right of this phase. F-2, F-3 and F-6 must be answered before rights are given.

**Are drill and rehearsal safe?** Yes. Both only drop databases with fixed suffixes under a prefix that must start with `test_aleekhan_drill`; only `[a-z0-9_]` is accepted; the check comes before the first DROP and before the cleanup trap; the seed checks the name again. `drill.sh` is stricter than before. They do drop a leftover database of the same name without asking, as intended. `roles_check.sh` does not have this protection (REV-1953).

**Does the change in `drill_verify_phase02.py` hide a real fault?** No. Builders write `SO-1300-…` and `CU-1300-…` directly, without the number counter. The counter takes the current Jalali year, so 1300 (1921) can only come from a broken clock. Probe with the SQL of the file: a builder number is refused by the old text and accepted by the new one; an uncovered number of 1409 is still refused. The drill also still has numbers that the counter issued (7 counters, log 04).

## CHECKS
"Own" = run by the reviewer. "Log" = read, not repeated. "Probe" = a temporary test, deleted afterwards.

- R01 ✔ 18 files: one small method of product code (`api/phase09/common.py`), tests, builders, ops and docs. Nothing in `handoff/`, `control/`, `docs/api/` or the migrations.
- R02 ✔ Nothing decided; section 7 of the checklist lists seven questions.
- R03 ✔ No migration. Log 05: M is refused at 0909 and stays at head; N stops at 0905, its schema equals a fresh 0905 and, after forward, a fresh head; rows kept. 0 FAIL.
- R04 ✔ Log 04: nine PHASE_09 invariants true before and after, same counts. The SQL was read and is not empty: it requires stock rows and an approved count.
- R05 ✔ `test_golden_the_gate_story` (own).
- R06 ✔ Own: `no-store` on all 51 operations, refused, answered and repeated; ids of another kind give 404. Log 30: 71 passed. By reading, error answers outside the view have `no-store` too (`api/problems.py:117`, `:137`).
- R07 n/a No UI change.
- R08 ✔ Own: no right from a migration; the name of the receiver in no table, answer or log record. The log test is real: the formatter writes the letters unescaped (`api/logging.py:67`). Log 03: 487 passed, with DELETE refused on all PHASE_09 tables and UPDATE refused on the ledger. Log 06: secrets with history, licences, pip-audit and npm audit without a finding. No personal data or password found in reports and logs.
- R09 ✔ The shared write helper of other phases was not touched, only reported.
- R10 n/a
- R11 ✔ with REV-1953. Log 02: 1,440 shipments, 11,361 ledger entries, slowest p95 540 ms; the budget of 5,000 ms is a technical default, not an SLA. RPO/RTO, TLS, encrypted backup and the timer are OPEN or PARTIAL, as stated.
- R12 ✔ with REV-1954. Own: 12 cited tests (13 cases) and one probe passed; ruff clean, mypy clean for planning and `api/phase09`. Log 31 was not used as evidence.
- R13 ✔ Notes section 39 and five files in `docs/ops/`.
- R14 n/a Left to the employer. The signature table is empty, as it should be.

## ISSUES
- REV-1953 [P2, older; the line was changed in this step] `ops/db/roles_check.sh:47-48`, `:69`, `:118` — **the script drops any database that `ROLES_DB` names**, with FORCE, at the start and at the end. Only the characters are checked. The new comment says that the builders refuse a name without `test_`; but they run after the DROP.
  Repro (read, not run): `ROLES_DB=<name of a real database>` with the libpq login of that server → the database is gone before the first check. The default is safe.
  Fix: as in the two sister scripts, refuse every name that does not start with `test_aleekhan_roles_check`, before the trap. Test: call with another name → exit 2 and the database still exists.
- REV-1954 [P3] `reports/phase-09/step-7/REPORT.md`, evidence table — the row for log 31 says only "see log", and that log is a failed run. Logs 03 to 06 were made before the commit (`04_drill_report.json`: commit eccad197, 19 changed files), and the report does not say it; only for `ops/` and `tools/` does the tree id in log 06 equal that of the commit. Fix: say that the run of log 31 failed and why, add the repeated run, and name the tree of logs 02 to 06. No code test needed.
- REV-1955 [P3] `backend/platform_core/api/idempotent.py:71` — the answers of the writes of PHASE_01 to 08 have no `Cache-Control: no-store` (finding F-1 for the other phases; confirmed by reading). It is only "proposed for its owner" and has no number elsewhere. Fix: set the header in the shared helper. Test: one write per phase, answered and repeated.

## EMPLOYER ATTENTION
- پیش از دادن دسترسی‌های این فاز سه پاسخ لازم است: دیدن موجودی هنگام شمارش کور (F-2)، اصلاح نتیجه تحویلی که خودِ مدیر ثبت کرده (F-3)، و راه ثبت کالای گمشده‌ای که بعداً پیدا می‌شود (F-6).
- چهار موضوع کم‌فوریت‌تر: سقف ثبت دیرهنگام خروج، متن مجاز در «دلیل»، مدت نگهداری مدرک تحویل، و اعلام برداشت‌های مانده.
- چک‌لیست امنیتی هنوز امضا نشده و تأیید آن فقط در زمان Gate با شماست.
