VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3g (advisory)
COMMIT: 12ba9c2 (merge of a421e26 into 55604e3). The content of PHASE_06 itself was not reviewed.

No P0, P1 or P2. Two P3. REV-1401, 1402 and 1403 are closed.

CHECKS
- R01 ✔ scope: `warehouse/`, `integration/`, `supply/`, `api/phase06/`, migrations 0001 to 0061, `openapi-draft.yaml`, `control/` and `handoff/` are byte-equal to a421e26 (empty diff).
- R02 ✔ no new business rule. P10-D4 is marked PROVISIONAL in the packet (asked 2026-12-24 17:12 UTC, applied 21:06 UTC) and still needs an answer.
- R03 ✔ R04 ✔ migrations: see below.
- R05 ✔ ruff check, ruff format --check, mypy (592 files), makemigrations --check: clean, own run.
- R06 ✔ rights and guards: see below.
- R07 n/a no UI in this step.
- R08 ✔ with one small break: REV-1431.
- R09 ✔ PHASE_10 changes no file of the PHASE_06 modules.
- R10 ✔ own runs: 324 passed (conflicted files of phases 01 to 05 except the migration tests, schema, both API contracts), 75 passed (PHASE_06 matrix and migrations, PHASE_10 schema), 72 passed (PHASE_05 migrations, PHASE_10 matrix, bases, outdated); `roles_check.sh` 384 passed, 0 failed; own migration comparison; 2 temporary probes, deleted. Not run by me: migration tests of phases 03 and 04, the three drills, the 521 other PHASE_06 tests, frontend, full suite (logs of the report read: all passed).
- R11 ✔ changed tests: no assertion dropped; see "Conflicts".
- R12 ✔ documents of both sides are kept; the lines of PHASE_06 that differ are ones that PHASE_10 had already changed on purpose (read-only role is no backup role).
- R13 ✔ synthetic data only.
- R14 left to the employer.

MIGRATIONS 1001, 1004, 1005
Editing committed migrations is acceptable here: temporary numbers, nothing deployed, and the report says that a database with the old ones must be made new.
Own comparison, with a separate checkout of a421e26 as the reference: (A) new database migrated by the PHASE_06 code to 0061; (B) new database migrated by the merged code to 1006, back to 0061, up again. Compared: the whole schema dump and all roles, versions, grants, permissions with flags, job types, triggers with their state, and the text of every function.
- A = B after going back: equal, schema and catalogue. So the reverse gives exactly the state of 0061, owner on 6.1, `warehouse.opening.post` in the guards.
- B at 1006 before and after the round trip: equal.
- From 0061 to 1006 nothing of PHASE_06 is lost. What changes is seven role versions and the three owner guards. In these the list only grows, by the two pay decisions: 34, equal to `OWNER_BA_ACTIONS`.
- New owner rights are the five of PHASE_10 (metrics, read pay, read and decide requests, last stage). No other technical role gets any.
- Without the two data changes the merge would have been wrong, as the report says (owner back on 6.0; guards without the opening balance). `assert ... count == 3` stops a guard text that does not match.

CONFLICTS AND SILENT BREAKS
- For the 30 files that both sides changed (without the e2e file `fidelity.spec.ts`, which I did not review) I compared the merge with both parents. Lost lines are only versions, counts, heads and comments that had to change. The stricter form of `test_phase06_matrix.py` is kept, also for 1004 and 1005; `test_phase05_schema.py` is rewritten but expects the same for every role.
- Event catalogue: no event of PHASE_06 lost or changed. `job_status`: both blocks and both verdicts.
- Shared changes of PHASE_06 used by PHASE_10: cursor check, JSON parser (REV-1431), gates of the rules. The new command for exact unit factors only proposes; a factor counts after a second person approves it, and an estimate that needs it is then outdated, as intended.

RIGHTS OF THE NEW PHASE_06 TABLES
- `warehouse_input_signal`: no UPDATE, DELETE, TRUNCATE; `warehouse_input_need`: no DELETE; triggers cannot be switched off or dropped by the application role. All in my run of `roles_check.sh`.

REV-1401 TO 1403
- REV-1401 ✔ three queries for any number of future days; the repo test checks 1, 2 and 6 days and that each estimate is compared with its own day.
- REV-1402 ✔ type, category, words of several columns, Persian and Arabic digits. `%`, `\`, quotes, a line break and 50 words do no harm; more than 100 characters are 400.
- Paging by name with a cursor by id ✔ own probe over HTTP: 45 rows, names that differ only in ي/ی, half space, blank, letter case or digits, many equal; pages of 1, 4, 7, 44 and 45 give the same rows in the same order, none twice. With a search too. 13 queries.
- An unknown id as cursor is 400. A rename between two pages can skip or repeat a row; stated in the report, acceptable.
- REV-1403 ✔ the half sentence is in the docstring.

ISSUES
- REV-1431 [P3] backend/platform_core/api/parsers.py:64 (shared, came with the merge) — the new parser repeats a typed field name in its refusal. PHASE_10 promises the opposite (REV-1085, `api/phase10/common.py`: an unknown name is typed text and could hold a value; it is reported as `body`). — Repro: `createPayChangeRequest` with `{"987654321": "\u0000"}`: 400 with `field` = `987654321`; with a normal value the answer says `body`. Only the sender sees it; it is in no log, audit row or idempotency record (checked). — Fix: in the parser name the field only when it looks like one (`FIELD_NAME`), else `body`; agree it with the PHASE_06 thread. — Regression test: this body on a pay write; `test_every_body_is_strict` does not try it.
- REV-1432 [P3] backend/platform_core/migrations/1005_phase10_labour_overhead.py:43 and docs/security/PHASE_10_SECURITY_CHECKLIST.md:47 — two texts are behind. The hint of the owner guard, shown when a grant is refused, lists the decisions only up to PHASE_06 while the comment says 34. Line 3.3 of the checklist, which is to be signed, still names 0057 as the lower end of the rollback; it is 0061 now, with a new drill log in this step. Both are stated in the report. — Fix: extend the hint while the numbers are still temporary; correct 3.3 and its log. — Regression test: the hint text in `test_phase06_matrix.py`.

EMPLOYER ATTENTION
- ادغام با فاز ۶ هیچ دسترسی یا کنترل انبار را کم نکرده است.
- هنوز پاسخ شما لازم است: شیوهٔ پیشنهاد قیمت و حاشیهٔ سود (P10-D4) و انتخاب محصول با نام و شماره برای کارشناس بها (P10-D15) موقت اجرا شده‌اند.
