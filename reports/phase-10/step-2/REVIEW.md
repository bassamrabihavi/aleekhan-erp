VERDICT: PASS (R2, advisory: ahead of the formal start, DEC-036 open; no P0 / P1 / P2 left)
PHASE/STEP: PHASE_10 / 10.2 COMMIT: 63f1f9e (diff 7d25e0e..63f1f9e, read and run in the worktree /tmp/wt102); reviewed 2026-12-22

CHECKS R2 (R01-R14 as in R1 below; only what changed):
- R01 ✔ `git diff --stat`: only the PHASE_10 modules, 1001 / 1002, factories, PHASE_10 tests and docs, logs.
- R03 ✔ `pytest test_phase10_schema.py test_api_contract_planned_phase10.py`: 64 passed in 102.74 s, including 0056 <-> 1003 with an empty schema diff. `makemigrations --check`: no changes.
- R12 ✔ ruff, format and mypy (505 files) re-run clean. Logs r1_05 / 06 / 07 read, not re-run: 156, 164 and 15 passed. Migration sets 06a / 06b not run again after the change (the report says so); the from-zero round trip still covers only the 18-table version.
- R13 ✔ TABLES.md sections 3 and 4 match what the probes showed, except REV-1031 / 1032.

R1 ISSUES, attacks repeated with own SQL / ORM:
- REV-1021 CLOSED: backdated `issued_at` refused; all time stamps come from the database, also NULL or rewritten ones.
- REV-1022 CLOSED: repeated BOM line, omitted BOM line and uncovered operation refused. What stays open is listed in section 4.
- REV-1023 CLOSED: time standard of another style or OPC revision refused.
- REV-1024 CLOSED: NaN refused in the raw SQL cases of R1; 12 `_finite` CHECKs match the live numeric columns (tested).
- REV-1025 CLOSED: empty lineage of an OK value, index names, undeclared source, missing row, rate / estimate / quote tables refused.
- REV-1026 CLOSED: values of 7 and 9 digits both give 64 bytes; padding and key rotation are written rules.
- REV-1027 CLOSED: row writer or author refused for rate, estimate and quote by own probe; price, skill and metric by the re-run test. NULL author and `updated_by` stay open and are listed for 10.3.
- REV-1028 CLOSED: past end date under an existing estimate refused, also in the race (the line now waits, then is refused). Future end dates are listed.
- REV-1029 CLOSED: gaps listed; `key_ref` has a pattern.
- REV-1030 PARTLY: docs and docstrings corrected, REPORT.md section 7 not (REV-1031).

NEW HOLES / OVER-STRICT GUARDS LOOKED FOR: the clock triggers keep a 24-digit amount and the pay ciphertext exact (decrypts after insert). A proper successor and an end date after `as_of` are still accepted. Refused on purpose and documented: several skill classes in one operation, standards of an older OPC revision, a true zero metric without source rows. PostgreSQL tables without a uuid `id` cannot be a lineage source; today these are five lookup tables, `integration_source_cell` and platform tables such as the outbox.

ISSUES:
- REV-1031 [P3] reports/phase-10/step-2/REPORT.md section 7 and 11 — section 11 says REV-1030 is fixed, but section 7 still gives "owner sees pay, Finance does not" as the employer's answer; it is the narrower reading of an ambiguous sentence. Fix: say so. No regression test (text).
- REV-1032 [P3] 1002 `phase10_estimate_guard` — an approved BOM revision without any line gives a COMPLETE estimate with no material cost; not in TABLES section 4. Repro: `_timed_inputs()`, one LABOUR line, calculate. Fix: refuse COMPLETE for an empty BOM or list it as a 10.3 duty. Regression test in 10.3.

EMPLOYER ATTENTION: همان سه مورد گزارش R1 در پایین (معنای پاسخ DEC-022، حداقل تعداد گروه در P10-D8، مبنای دقیقه و نام تأییدکنندگان) تا زمانی که پاسخ داده نشده‌اند.

---
# R1 (commit df02e27)

VERDICT: PASS (advisory: ahead of the formal start, DEC-036 open; six P2 to settle before 10.3 uses the tables)
PHASE/STEP: PHASE_10 / 10.2 COMMIT: df02e27 (base c01d6e9, includes acdce34); reviewed 2026-12-22

CHECKS:
- R01 ✔ `git diff --stat c01d6e9 df02e27`: three new modules, 1001-1003, tests, own docs; no `control/`, `handoff/`, `openapi-draft.yaml` or shared register. Left-out parts are named in REPORT section 2.
- R02 ✔ Nothing seeded (1003 `forward` is empty; tables empty after migrate is tested). DEC-021 (c) and P10-D9 (a) are cited. Reading of DEC-022: REV-1030.
- R03 ✔ Reviewer re-run: `pytest test_phase10_schema.py test_api_contract_planned_phase10.py` = 54 passed in 106.85 s, including 0056 <-> 1003 with an empty schema diff, refused rollback, FK indexes and 5 race tests. `makemigrations --check`: no changes. Gaps: REV-1021 to 1026.
- R04 ✔ (DB part) Append-only tables refuse UPDATE and DELETE; decision and stage, record and EFFECTIVE move in one statement. Audit and outbox rows are 10.3 / 10.4 (TABLES section 4).
- R05 n/a engine is 10.3.
- R06 ✔ (contract only) contract tests pass; 43 operations; API is 10.4.
- R07 n/a no UI.
- R08 ✔ Pay columns are bytea only; synthetic data only; no secret in the diff. Read-only role gets SELECT on pay tables (`ops/db/grants.sql`, last block): disclosed, must be closed before any real pay row. See REV-1025, 1026, 1029.
- R09 ✔ No existing table, trigger or function changed (tested); foreign tables are only read or row-locked.
- R10 n/a. R11 ✔ rollback refused while rows exist (tested).
- R12 ✔ Lint, format, mypy (505 files) re-run clean. Logs 06a / 06b read, not re-run: 68 and 79 passed, exit 0. Reviewer also ran 10 table-scanning files that are not in the logs (privacy / PII 01-05, schema 02-04, 05 ops, 01 identity): 219 passed. The from-zero round trip covers only the 18-table version, as the report says; not repeated.
- R13 ✔ TABLES.md, discovery and packet updated; stale lines: REV-1030.
- R14 n/a employer, at Gate time.

GUARDS PROBED WITH OWN SQL / ORM, all refused: pay stage jumps and backward steps, insert at APPROVED, EFFECTIVE without a record, requester or row writer decides, other ciphertext in a record; every change of an issued quote; wrong total; period gap, end without successor; labour rate without run or with a run of another class; machine rate with a run; late run input. All reviewer databases were dropped.

ISSUES (no P0 / P1; nothing can reach these tables before 10.3; 1001-1003 are not deployed, so 1002 can be edited in place):
- REV-1021 [P2] backend/platform_core/migrations/1002_phase10_db_guards.py:529 — the "validity date not past" guard compares with `issued_at`, which the caller supplies. Repro: issue with `valid_until=2020-01-02`, `issued_at=2020-01-01` is accepted in 2026. Fix: compare with `statement_timestamp()` as the EXPIRED branch does, and refuse a past or future `issued_at`. Regression test: backdated issue refused.
- REV-1022 [P2] 1002:430 — COMPLETE only means "the lines present have no problem". Accepted: one of two BOM lines priced; the same BOM line twice (total doubled to 42); no labour line. Conflicts with INV-10-06 and is not listed in TABLES section 4. Fix: refuse a repeated (estimate, component, source_kind, source_id); on CALCULATED check that every BOM line of the revision has a line. State labour / machine coverage as a 10.3 duty. Regression tests: omitted and repeated line.
- REV-1023 [P2] 1002:465 — a published time standard of another style is accepted and the estimate becomes COMPLETE (FIN-01, INV-10-03); BOM lines are bound to the estimate, time standards are not. Fix: require the style revision of the estimate or an approved `equivalence_scope` (DEC-011), or list the gap in section 4 with a 10.3 test. Regression test: foreign standard refused.
- REV-1024 [P2] costing/common.py:22 and money CHECKs — `NaN` passes `>= 0`. Repro (raw SQL): line and total `NaN`, estimate reaches REVIEWED; a rate of `NaN` is stored. The ORM refuses it. Fix: `<> 'NaN'` CHECK on money, quantity, minutes, value and contribution. Regression test: raw insert refused.
- REV-1025 [P2] 1002:795-816 — lineage. (a) A snapshot with a value and `lineage_count = 0` is accepted (INV-10-14, Gate a). (b) `to_regclass` accepts an index: `uq_hr_pay_record_start` passes as a source. (c) `source_id` need not exist and `source_type` need not be in `required_sources`. (d) `costing_rate_revision` and `costing_estimate_line` are allowed, so a small-group rate can be copied in clear to `contribution` / `value`, outside the two places TABLES section 4 names. Fix: tables only (`relkind`), source declared in the revision, rule for an empty lineage; add (d) and row existence to section 4 and P10-D8. Regression test for each.
- REV-1026 [P2] 1002:306 and docs/db/PHASE_10_TABLES.md section 3 "Pay" — AES-GCM keeps the length: values of 7 and 9 digits give 39 and 41 bytes, so anyone with SELECT learns the number of digits. Records are append-only and cannot be padded or re-encrypted later. Fix: fixed-length plaintext as a written 10.3 rule plus an exact length CHECK; decide key rotation (old keys kept) before the first record. Regression test: equal length for different values.
- REV-1027 [P3] costing/models.py:142, hr/models.py:79, analytics/models.py:114 — decider is compared with `proposed_by` only; the row writer (`created_by`) can decide, unlike pay (1002:598). For pay, a NULL `created_by` or a submitter seen only in `updated_by` passes. Author may also review an own estimate or quote (the design forbids only issuing). Fix: engine sets `proposed_by` / `created_by` to the actor; settle the reviewer rule in 10.3. Regression test in 10.3.
- REV-1028 [P3] 1002 estimate line guard — a price or rate can be superseded with an end date before the `as_of` of an existing estimate, or while a line is being inserted; the old line then names a revision not valid on its date. Fix: state whether backdated supersession is allowed; test the chosen rule in 10.3.
- REV-1029 [P3] 1002 and TABLES section 4 — not listed as unchecked: `margin = price - unit cost` (margin 999 on price 5 accepted); TOOLING / PACKAGING / FIXED_ORDER lines take any rate; the format CHECK cannot tell plaintext behind `AKE1` from ciphertext; `*_key_ref` is free text. Fix: list them; give `key_ref` a pattern.
- REV-1030 [P3] REPORT.md section 7, TABLES.md header, module docstrings of costing/hr/1002 — the report gives "Finance does not see pay" as the answer; the packet says the words also allow "Finance and the owner". P10-D9 is still shown as open although answered (a) (only the minutes are open). Fix: correct the wording.

EMPLOYER ATTENTION:
- جمله «مالک بغیر از مالی هم بتواند ببیند» دو معنا دارد: «مالک علاوه بر مالی» یا «مالک، ولی نه مالی». فعلاً معنای محدودتر اعمال شده و مالی حقوق افراد را نمی‌بیند. لطفاً یکی را صریح تأیید کنید.
- P10-D8: نرخ دستمزد گروه‌های کوچک عملاً حقوق افراد را نشان می‌دهد. حداقل تعداد افراد گروه را تعیین کنید (پیشنهاد: کمتر از ۳ نفر پنهان شود).
- هنوز باز است: مبنای دقیقه در نرخ دستمزد، و نام تأییدکنندگان تغییر حقوق.
