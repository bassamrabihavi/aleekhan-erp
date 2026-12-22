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
