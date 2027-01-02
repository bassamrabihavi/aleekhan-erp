VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)
PHASE/STEP: PHASE_11 / 11.8, rounds r10 (DEC-138, DEC-024) and r11 (notes kept as written, REV-1285, REV-1286)
COMMIT: ac4f8275 (3ab6eafe..ac4f8275; work commits 7dd18a10 and e58ba500). The content of the PHASE_06 branch is out of scope.

## Answers to the five questions

1. **DEC-138 (a): the code does what the recorded card says.** A note is stored and nothing else is written. The page list is closed (32 pages). An unknown page and a closed page give the same 400.
   No address is accepted. The link is made at display, only for a page the reader may open then; the web page uses the address of its own menu. Three other people, the owner too, get 404 on
   another person's note and question, and an empty list. Our own readings are named as such, except one (REV-1289).
2. **The unfiltered note does not leak in any way I tried.** It is not in a message to the provider, the log at DEBUG level, an audit row, an event, a stored idempotent answer or an error answer.
   - The program has no export of these texts, and only `ai/proposals.py` opens notes. I injected a fault that sends notes to the provider and hides the table name; the run-time test and the source test both failed, as they should.
   - In the database the text is sealed with a key of a month, never a server key. The text is deleted with its question.
   - **One weakness:** the key is the one of the month in which the note is written, so an old backup can be opened longer than the runbook says (REV-1287).
   - The reason for putting a note aside is a normal audit reason and is stored in plain text, as before. It is not the text of the note.
3. **DEC-024 (a): refused for good.** Every job answers `JOB_PROTECTED` or `JOB_FORCE_CANCEL_NOT_AVAILABLE`, without `decision_id`; each attempt is audited. The limits of `capacity-solves` (45 min, 4 GB) and
   `outbox-dispatcher` (10 min) are unchanged and listed as an open question in OPEN_ITEMS part a, the packet and the security checklist. The change in `ops/systemd` is comments only.
4. **REV-1285 and REV-1286 are closed.** The status lines are corrected and both regression tests exist and pass.
5. **Contract 0.18.0-unmerged, documents and pages 36 and 45 match the program.** Shared files that still call DEC-024 open are listed in OPEN_ITEMS part b, 8, for the integration.

## Own runs (ac4f8275, PostgreSQL 16, one database at a time)

| Run | Result |
|---|---|
| Notes, stale texts, assistant (8 files), keys, rules, monitoring, contract, HTTP flows, hardening, events, privacy, drill, schema (23 files) | 1433 passed |
| Own temporary test: foreign notes, eight refused bodies, a reused key, log, audit, event, stored answer, key of a late note (removed) | 2 passed |
| Fault: notes added to the question that is sent (reverted) | the 2 matching tests fail, 28 pass |
| `ops/db/roles_check.sh` | 345 passed, 0 failed |
| ruff check, ruff format, mypy (616 files), `makemigrations --check` | clean |
| vitest `phase11`, `phase11b`, `notePages`; `tsc --noEmit`; eslint of four changed files | 70 passed; clean |

Not rerun, read from the logs only: Playwright, page fidelity, the backup drill (`r10-drill.log`, exit 0, before the change of r11), the 5478 set, the migration tests and the rollback rehearsal (no migration changed since).

CHECKS:
- R01 ✔ `git diff 3ab6eafe ac4f8275`: PHASE_11 code, contract, tests, evidence; the rest is the merge. No change in `handoff/`.
- R02 ✔ `engine/rules.py:146-152`, `docs/engine/PHASE_11_ENGINE.md` section 15; DECISION_LOG.csv lines 329 and 331. One reading is not marked: REV-1289.
- R03 ✔ no migration; `makemigrations --check` finds nothing. Number outside the list in an old row: shown without a link (`test_the_link_follows_the_rights_of_the_moment`).
- R04 ✔ same idempotency key with another text: 422; nothing stored twice, the stored hash is keyed.
- R05 ✔ own runs above, all green.
- R06 ✔ right to the page asked at creation and at every display; `roles_check.sh` 345/0.
- R07 ✔ own vitest 70 passed; browser run from `r10-playwright.log` and `r11-playwright.log` (first run failed through a race in the test itself, said openly, second run passed).
- R08 ✔ other people get 404 or an empty list (own test).
- R09 ✔ no new write or read of another module; the page list holds permissions by name only.
- R10 ✔ `docs/api/planned/phase-11.yaml` 0.18.0-unmerged; contract tests pass.
- R11 ✔ merge 7c93ecd9 has no combined change; head and dependencies unchanged.
- R12 ✔ runbook section 3g is now held by a test. Claim about old backups: REV-1287.
- R13 ✔ note text in no log, audit row or event (own test); `r11-secret_scan.log` 0 findings; synthetic data only.
- R14 n/a (employer)

ISSUES:
- REV-1287 [P3] `backend/platform_core/ai/proposals.py:51`, `docs/ops/BACKUP_RESTORE.md:256-259` — A note is sealed with the key of the month in which it is written, but it is deleted with its question. So a late note stays readable in an old backup much longer than "up to 31 days" after its deletion. This was so before, but a note can now hold a customer's name or a phone number. — Repro: question on 2 January, note 89 days later: the note is deleted on 2 April, its key goes on 30 July, 118 days later. — Fix: seal the note with the key of its question (`r.key_ref`), which exists as long as the question has its text; or correct the runbook and OPEN_ITEMS line 141. — Regression test: a note written in a later month has the `key_ref` of its question.
- REV-1288 [P3] `backend/platform_core/engine/rules.py:152`, `backend/platform_core/ai/texts.py:5-6` — Two wrong statements. The DEC-138 line cites `REVIEW_R5.md`, which did not look at DEC-138 (this review does). The module text of `texts.py` says that the texts already hold placeholders instead of customer names when they arrive; since r11 that is false for notes. — Repro: read both. — Fix: cite this review; name the exception. — Regression test: not required.
- REV-1289 [P3] `docs/engine/PHASE_11_ENGINE.md` section 15, `reports/phase-11/step-8/OPEN_ITEMS.md` part a — "Notes are kept unfiltered" was not on the card, but it is missing from the lists "Our reading, not on the card". Its effect is described, yet nobody is told to ask: a person who loses the right to see customers can still read the names he wrote down, and the old refusal of passwords and payroll words no longer applies. — Repro: read both lists. — Fix: add it to both lists, as a point to tell the employer together with DEC-140. — Regression test: not required.

EMPLOYER ATTENTION:
- یادداشت دستیار همان‌طور که شخص می‌نویسد نگه داشته می‌شود و به سرویس بیرونی فرستاده نمی‌شود. پس ممکن است نام مشتری یا مبلغ در آن باشد و نویسنده تا پاک شدن متن آن را ببیند، حتی اگر دسترسی‌اش گرفته شود. این روی کارت نبود و برداشت ماست.
- هنوز باز است: سرویس محاسبه ظرفیت (۴۵ دقیقه و ۴ گیگابایت) و سرویس ارسال رویدادها (۱۰ دقیقه) سقف دارند و با رسیدن به آن بدون نقطه امن متوقف می‌شوند. این سقف‌ها بماند؟
