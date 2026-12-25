VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status; the report itself says PARTIAL)

PHASE/STEP: PHASE_11 / 11.7 Security & Ops (preparatory). COMMIT: e4d0865, HEAD 85ad7c5. Diff base f5f7255.
All runs are the reviewer's own, in /tmp/wt11, unless a line says "report log only" or "by reading". Faults were put into a copy, never into the repository.

## 1. Do the named tests see a missing control
Every test name in the checklist exists. 18 faults of the reviewer's own, run against selected tests, mostly those the checklist names:

| Fault | Result |
|---|---|
| answer: contact data / price and payroll / customer name not judged (3 faults) | each caught |
| tool: a value holding a customer name leaves; a price field added to the order tool | both caught |
| tool permission of the role not asked; closed tools not withheld | both caught |
| rights not asked again during a question; question not judged again before sending | both caught |
| unknown tool (payroll_lookup, price_list) ignored instead of refused | caught |
| force stop really changes the job | caught |
| safe cancel of a protected job allowed in the program | held by the database in the tests the checklist names; caught by `test_phase01_params_jobs_engine.py::test_protected_jobs_are_never_cancelled` |
| approver may be an author (program) | held by the database |
| rollback puts back the wrong content; publication does not supersede | both caught |
| value above the person's class shown; cached rights shared between people | both caught |
| **value of a field that the layout hides is shown** | **NOT caught: 282 related tests pass (REV-1211)** |

The two new test files on the unchanged code: 13 passed.

## 2. Cached rights (`params/layouts.py:508`, `params/field_values.py:66`)
Safe. The cache is made inside each call and bound to one caller; nothing outlives the answer. Writing asks for the rights again through `shown_to`. A cache shared between people makes 3 tests fail.

## 3. Restore drill
- Repeated: PASS, 42 checks, dump 364 ms, restore 2207 ms. The texts stay closed without the key and with another key of the same name, and open with the kept key. After 91 days one retention run deletes them.
- Verifier tried on a seeded database: it reports a decider who is an author, an unsealed answer, a disabled guard, lost sources and lost field values. It does not report a dropped guard (REV-1213); in the drill the fingerprint compares the triggers, by reading.
- The key is apart (random, only in the environment), but the search for it in the dump is blind in one spelling (REV-1212).
- `roles_check.sh` repeated: passed=332 failed=0. Rollback rehearsal: report log only (105 checks).

## 4. Performance
Repeated: 4 passed. Same volume, and all statement counts are equal to the report. Times are close (effective layout 93 ms against 80, rules list 206 against 199, retention 48 s against 44). The report says that no target exists, that there were no parallel users, and that the "before" figures have no log.

## 5. Open points and npm
- npm audit repeated on the lock file: 11 findings (2 critical, 1 high, 8 moderate); production packages 0. The same as the report, with no gloss. The development server listens on 127.0.0.1 (`frontend/vite.config.ts:12`).
- The server log of PostgreSQL, texts in older backups, unencrypted dumps and missing alarms are stated as open, with an owner. The signature rows are empty and no Gate is claimed.

## CHECKS
- R01 ok: tests, ops scripts, documents and one small fix; no migration, permission key or grant.
- R02 ok: open decisions stay closed; the question about backups is put to the employer with options, nothing is built.
- R03 ok: no migration; restore repeated.
- R04 ok: publish, rollback and retention repeated in the drill and as the least-privilege role.
- R05 ok: rule publish and rollback faults above.
- R06 ok with REV-1211: every role on every operation (test file rerun).
- R07 n/a: no frontend file changed.
- R08 ok with REV-1211, REV-1212: section 1; npm repeated. Secret scan, pip-audit and licences: report log only.
- R09 ok (by reading): the change stays in the owning module.
- R10 n/a: no import or external integration in this range.
- R11 ok: drill, roles and load repeated.
- R12 ok with a limit: not rerun are the full list of 1509 tests, the rollback rehearsal, ruff, mypy and the PostgreSQL log trial; for these there are only the report's logs.
- R13 ok, except the statements named in REV-1211 and REV-1212.
- R14 n/a: left to the employer.

ISSUES:
- REV-1211 [P2] backend/platform_core/params/field_values.py:70 — no test fails when the value of a field that the layout in force hides is shown. The control works by reading, but checklist rows R-13 and 4.4 (docs/security/PHASE_11_SECURITY_CHECKLIST.md:39, :71) say DONE — repro: remove `key not in hidden and`; 282 tests of fields, layouts, flows and 11.7 pass — expected: a test that stores a value, publishes a layout with the field HIDDEN and finds the value in neither the read nor the answer of a change; rows corrected until then — regression test required.
- REV-1212 [P2] ops/backup/drill_phase11.py:320 and backend/platform_core/tests/test_phase11_step7_privacy.py:226 — the search for the data key uses standard base64 only, while the server keeps the key as base64url (`backend/aleekhan/settings.py:285`). A key leaked in its configured spelling is missed whenever it holds `-` or `_`, as most random keys do; the fixed test key does too. So "no data key, in any spelling" (drill check) and "no data key readable" (reports/phase-11/step-7/REPORT.json:96) are not proven. No leak was found — repro: a made-up dump with such a synthetic key gives `"key": 0` for base64url and is refused for standard base64 — expected: search both spellings, then repeat drill and test — regression test required: a positive control per spelling.
- REV-1213 [P3] ops/backup/drill_verify_phase11.py:88 and :93 — `guards_enabled` only asks for more than 40 guards, so one dropped guard passes; the retirement requests of 1104 and the two people of a tool permission are neither seeded nor checked — repro: drop one trigger of `platform_ai_request`, status PASS — expected: exact number or names of the guards; one retirement in the seed; checks for both — regression test: the tampered database.
- REV-1214 [P3] docs/security/PHASE_11_SECURITY_CHECKLIST.md, section 1, protected jobs — the tests named there do not see a missing check of the safe cancel in the program; the database holds it — expected: also name `test_phase01_params_jobs_engine.py::test_protected_jobs_are_never_cancelled` — no new test needed.

EMPLOYER ATTENTION:
- آیا مهلت ۹۰ روزه حذف متن‌ها شامل نسخه‌های پشتیبان هم می‌شود؟ گزینه‌ها در `docs/ops/BACKUP_RESTORE.md` بخش ۱۲ است.
- پیش از داده واقعی، واحد IT باید تنظیم لاگ PostgreSQL و رمزنگاری نسخه پشتیبان را انجام دهد.
- سه خطر را فقط شما می‌توانید داوری کنید: شناخته شدن مشتری بدون نام، نگهداری داده نزد ارائه‌دهنده، و مجاز بودن استفاده از او.
- چک‌لیست امنیتی هنوز امضا نشده است.
