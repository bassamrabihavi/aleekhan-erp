VERDICT: PASS

(Advisory: work-ahead, PHASE_09 is not formally started. Covers part A only; it is not a PASS of the whole step 09.3.)

PHASE/STEP: PHASE_09 / 09.3 part A   COMMIT: acef1fb + f1c1a4c (base 61450f5)   REVIEWED: 2026-12-23, independent reviewer

CHECKS:
- R01 ✔ `git diff --stat 61450f5 f1c1a4c`: only `dispatch/`, `engine/events.py` + golden file, tests, notes, step logs. No migration, route, permission seed, `control/` or `handoff/` change. Receipt, stock, pick, departure, return and closeout are absent and refused (`commands.py` `PART_A_STATES`).
- R02 ✔ Rules follow DISCOVERY §6, §7.1 and the answered N9 items; strict readings are listed in INTEGRATION_NOTES §14. `eligible` is the constant False while DEC-019 is open.
- R03 ✔ No schema change; `makemigrations --check`: "No changes detected" (rerun). Migration up/down not applicable. Lock order: `LOCK_RANK` and `lock_all`; races pass with and without the audit chain lock.
- R04 ✔ with REV-0950: write, audit, outbox and stored answer in one transaction (`commands.py` `run`); a refusal writes nothing. Reruns pass. The audit content is too thin for a match.
- R05 ✔ 3/10 + 7/10 with one document, and FG-02, as far as plans go; pure rules and random step sequences pass. Unresolved decisions block.
- R06 ✔ Permission names equal the fragment; 403 / 404 / 428 / 412 / 422 are tested. Views differ from the contract as disclosed, except REV-0952. No API in this step.
- R07 n/a no UI.
- R08 ✔ `secret_scan`: 0 findings (rerun; history not scanned). No permission seeded, so every call is 403. Events carry ids and states only. SCA not run (no dependency change).
- R09 ✔ Order lines, serials and customers are only read or locked; writes go to `fg_*` / `dispatch_*` and the platform tables.
- R10 n/a no import; a sales document is manual evidence, raw number stored beside the normalised one.
- R11 ✔ Limited: rollback = revert of two commits. 10 lines take 78 (plan) and 84 (match) queries under the global audit lock, about 4 more per line; 200 lines not measured.
- R12 ✔ Rerun by the reviewer: 132, 37 and 116 passed; ruff, format and mypy clean (526 files). The counts equal the report. The mutation log has 52 changes, 4 survivors, then 4 detected; it was not rerun in full. 11 own mutations: 9 detected, 2 survived (REV-0953).
- R13 ✔ with REV-0952: notes §10 – §14 hold the texts for the shared registers.
- R14 n/a left to the employer at the Gate.

ISSUES (no P0 / P1):
- REV-0950 [P2] `dispatch/commands.py` `Command.record`, `dispatch/services/shipments.py` `match_shipment_document` — the audit row of a match has only `state`. Going back to DRAFT clears the links, so afterwards nothing shows which document, line or quantity the person had confirmed. A second match of an already MATCHED document leaves no trace on the document either. Notes §14.6 discloses lost DRAFT quantities, not this. — Repro (run): document already MATCHED, match a second shipment, reopen it: audit rows are `{'state': 'DRAFT'} -> {'state': 'DOCUMENT_MATCHED'}` and back, `document_line_id` is NULL, no event names the document. — Expected: the audit row of match and of reopen / cancel from DOCUMENT_MATCHED holds shipment line id, document line id and qty (ids and numbers only; the event may stay as it is). Consider the same for the lines of a changed plan. Fix before 09.4 opens the commands. — Regression test: required (match, reopen, read the pairs from the audit row).
- REV-0951 [P3] `dispatch/services/locations.py` `create_location` — the length is checked before `.upper()`, which can lengthen the text; the result is an unhandled `DataError` (500), against `inputs.py` "never a 500". — Repro (run): code = 32 × `ß` → "value too long for type character varying(32)". `warehouse/postings.py:428` has the same pattern (by reading, not run). — Expected: check the length after `.upper()`, answer 400 `INVALID`. — Regression test: required.
- REV-0952 [P3] `docs/discovery/PHASE_09_INTEGRATION_NOTES.md` §12 — says the views have two keys unknown to the contract. The commitment view has two more: `planned_qty`, and `ordered_qty` at the top level (contract: inside `quantities`). Also `commands.py:113` and `documents.py:5` point to "integration notes s.9" for a reading that is in §14.1. — Expected: correct the texts, or nest `ordered_qty`. — Regression test: no.
- REV-0953 [P3] `tests/test_phase09_engine_services.py` — two promises have no test: the reason of a document cancellation in its audit row, and the derived idempotency key (`_KEY_NAMESPACE`) that lets the API layer keep the same HTTP key. — Repro (run): drop `reason=why` in the `cmd.record` call of `cancel_sales_document`, or use `key=key` in `run`; all 132 tests still pass. — Expected: one assertion each. — Regression test: this is the test.
- REV-0954 [P3] `dispatch/inputs.py` `text` — text without visible characters is accepted. — Repro (run): cancel reason of three U+200B, location code U+200B U+200B, code `A\nB`, document number U+0001 are all stored. An invisible reason defeats the mandatory reason. — Expected: refuse control characters; require visible characters for codes and reasons. — Regression test: required.

EMPLOYER ATTENTION:
- یک شمارهٔ حواله با محتوای متفاوت رد می‌شود، ولی سند اول همچنان قابل تطبیق می‌ماند و فقط ثبت‌کنندهٔ دوم از اختلاف خبر دارد. آیا سند اول تا بررسی متوقف شود؟ (پیش از 09.4)
- پیش‌فرض تأییدنشده: شمارهٔ سند باطل‌شده با هشدار دوباره قابل ثبت است.
- فعلاً چیزی برای تست کارفرما نیست (بدون صفحه و مسیر API).
