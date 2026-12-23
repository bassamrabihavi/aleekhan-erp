VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.2 — integration with PHASE_06 / 07, matrix 8.0, N8-3 and N8-6    COMMIT: 2dc13b2 (parents a807093, 168d950); a807093 (matrix, first review)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-23, detached worktree at 2dc13b2; probes and mutations in a scratch copy; databases `test_rev1`, `test_rev2` (dropped). ALEEKHAN_PRIVATE_DIR not set.

No P0 / P1. Two P2, five P3. **Condition:** REV-1280 and REV-1281 are answered by the employer or fixed before any user gets one of the four roles. Inspections, dispositions, product holds, release records and returns are not built, so this PASS says nothing about the Gate condition "no lot on hold passes".

## Checks
- R01 ✔ No edit of `control/` or `handoff/` of its own (`git diff 168d950 2dc13b2 -- control handoff` is empty). Three frontend files changed, a consequence of the grade move, declared. Grants beyond the brief: declared, see REV-1280.
- R02 ✔ with REV-1280, REV-1281. DEC-143, DEC-145, DEC-147, DEC-015 and the PHASE_06 request read in the decision log of 0604ec9 (l.534, 541, 546, 547, 551). Not built rules (waiting period, substitute, number format) are named as open, none invented.
- R03 ✔ Own round trip head → 0703 → head: 0 lines of difference in schema (46762 / 51082) and in role, permission and grant rows (1013 / 1112). `makemigrations --check`: no changes. The reverse is refused while a new role has an assignment (test passed).
- R04 ✔ Commands lock case then actions; corrective action, evidence and "verifier did not act" are checked in the engine and in trigger `phase08_ncr_guard`. Gap in a test: REV-1285.
- R05 ✔ Gates open: DEC-019-Q6, N8-3, N8-6 only. DEC-145: `pure.least_inspected` returns the full quantity without an approved table; no table shipped. Nothing uses it yet, because inspections are not built.
- R06 ✔ Route parity and PHASE_06 contract grid passed; the product roles were tested over HTTP. Permission scope: REV-1280, REV-1282.
- R07 n/a No UI step. The edited Playwright spec QA-01 was run neither by the implementer nor by me: not evidenced.
- R08 ✔ with REV-1280. No quality approval for the owner; 10 approvals with MFA only for quality and commercial managers; nobody assigned; secret scan 0 findings. S3 documents stay closed (404) for the four roles.
- R09 ✔ `quality_hold_state` now uses the public read of PHASE_06; an active hold wins. Matrix 8.0 changes one existing cell (`qa.material_grade.set`), on request of PHASE_06.
- R10 n/a
- R11 ✘ on this commit, not caused by it: `roles_check.sh` 373 passed, 2 failed. See below.
- R12 ✔ Reproduced, see below.
- R13 ✔ with REV-1284.
- R14 n/a Left to the employer at Gate time.

## The merge
Nothing lost. I compared every file changed by a parent with the result, and read the remerge diff of code, tests and scripts.
- From 168d950 only head names, role versions and comments that 0803 replaces are gone. From a807093 only the four renamed migrations and texts replaced by N8-1 / N8-3 / N8-6.
- Event catalogue: 407 and 362 types give 411, exactly the union; no type of PHASE_07 changed, four descriptions of PHASE_08 changed.
- `grants.sql`, `roles_check.sh`, `db_roundtrip.sh`, `models.py`, `ruff.toml`: both blocks present. No conflict marker left.

## Tests of other phases
No check weakened. Versions and heads follow the new matrix; `test_api_phase06_contract.py` and the GRID in `test_phase08_matrix.py` pin the cells independently of the migration. The four-eyes test on holds became stricter: an inspector gets 403, and one person with both roles is still refused on his own hold.

## Matrix 8.0 on 7.0
Compared in the database, before and after 0803. Outside `quality.*` exactly these cells change: `qa.material_grade.set` from `qa_inspector` to `quality_manager`; `warehouse.stock.read` and `qa.material_hold.read` for `quality_manager`; document read and download (S2) for four roles. `qa.material_hold.release` is held by nobody, its named recipient is `quality_manager`. The 28 permissions of a807093 agree with DEC-143: no role both prepares and decides.

**My judgement of the extra grants**
- `warehouse.stock.read`, `qa.material_hold.read` for the quality manager: justified and narrow. He decides on lot grade and hold; the inspector and most managers already read both.
- Document **read** for commercial and quality manager: needed (approval of a permit on its consent file).
- Document **download** for all four, and S2 without any limit for the two inspectors: too wide without an answer. REV-1280.

## NCR closing (DEC-147): followed
Tested with product roles over HTTP: a preventive action alone is refused, an action that is not done or not checked is refused, the person who did it is refused (403 `VERIFIER_IS_ACTION_OWNER`) also with the manager role, missing evidence is refused, an inspector cannot verify or close. The sampling table is approved by a second person; the author and the submitter are refused.

## Earlier issues
REV-1260 closed (new edge: REV-1283). REV-1261, REV-1262 closed. REV-1263 closed (both approvers open the permit and the file and approve).

## The two failures of roles_check: claim confirmed
Same result here: 373 passed, 2 failed, both about `warehouse_input_need` and `warehouse_input_signal` (migration 0058 of PHASE_06). The REVOKE lines and probe lists of 8e328ce, put into a scratch copy: 378 passed, 0 failed. So the cause is the missing PHASE_06 fix. Merge PHASE_06 at 8e328ce or later before PHASE_08 goes further.

## ISSUES
- REV-1280 [P2] backend/platform_core/migrations/0803_phase08_matrix_v80.py:152 — read and download of **every** document up to S2 for `qa_inspector`, `qc_inspector`, `quality_manager`, `commercial_manager`, not only files linked to a permit or case. S2 includes prices and supplier terms (docs/discovery/DATA_TABLE.md:16); the handoff role matrix gives QA / QC no access to purchasing. The precedent named in the docstring (0036) gave the engineering roles read only, no download. No employer answer exists. — repro: S2 document of type `supplier_contract`, uploaded by somebody else, linked to nothing: each of the four roles sees it in `GET /documents` and gets 200 on its revision; download passes the permission check (503 only because the synthetic file has no content). — expected fix: ask the employer (decision packet, recommended: files linked to the permit or case; or cap S1 and no download for the inspectors), then a matrix change; correct the docstring. — regression test required: an unrelated S2 supplier document is refused for the inspectors, the linked consent file opens.
- REV-1281 [P2] backend/platform_core/quality/services/ncr.py:317, :353 (`verify_ncr`, `close_ncr`); quality/services/capa.py:222 (`check_effectiveness`); trigger `phase08_ncr_guard` — a person with both roles who opened, contained and investigated a case may check the effect, verify and close it. Only the plan approval refuses him. DEC-143 says nobody decides on his own inspection, and REPORT §13 / DISCOVERY §10 say the record rules stop him on his own work. DEC-147 itself is kept. Needs a double assignment, so not reachable with separate people. — repro: user with `qa_inspector` + `quality_manager` opens to investigates; another manager approves the plan; another inspector acts; the first user: effectiveness 200, verify 200, close 200, state CLOSED. — expected fix: refuse the content editors, container and investigator at verification (engine and database), or an employer answer that it is allowed, and correct the documents. — regression test required: yes, this path.
- REV-1282 [P3] backend/platform_core/quality/services/capa.py `create_action`, `update_action` — an action may get an owner who cannot complete it (anybody outside the two inspector roles, also the quality manager). The plan is approved, then nobody can complete the action; only cancelling it helps. The missing right is declared (DISCOVERY §10 cell 9), the missing check is not. — repro: owner `production_manager`: approve 200; complete by owner 403, inspector 404, manager 403. — expected fix: refuse such an owner when planning, or settle cell 9. — regression test required: yes.
- REV-1283 [P3] backend/platform_core/quality/services/standards.py:218-225 (`_run_on`) — a scheduled standard cannot be retired when a standard of the other level starts at its end: the revision before it would run on without end, into that period. Safe (409, nothing written), but the message does not say what to do. — repro: revision 1 open; revision 2 from T1 with planned end T3; a standard per product type from T3; retire revision 2: 409 `SPEC_LEVEL_CONFLICT`. — expected fix: end the earlier revision at the start of the other level, or a clear detail text. — regression test required: yes.
- REV-1284 [P3] reports/phase-08/step-2/REPORT.md §14, REPORT.json (`commit_sha` df5bbc5, "no DEC id yet", DEC-999), `quality/gates.py:36-48`, INTEGRATION_NOTES §19 — the merge is still "uncommitted" and N8-3 / N8-6 are without an id, although DEC-145 and DEC-147 exist. The commit title says the quality manager takes the hold release; it is still withheld. — expected fix: name 2dc13b2, DEC-145, DEC-147. — regression test required: no.
- REV-1285 [P3] backend/platform_core/tests — two rules can be broken without a red test: closing without a file in the engine (`close_ncr`, `required=True`; the API body and the trigger still refuse), and the trigger rule that only an APPROVED revision gets a planned end (migration 0801, `planned_effective_to`). — repro: change each; 71 and 99 tests pass. — expected fix: one engine test and one schema test. — regression test required: those two.
- REV-1286 [P3] backend/platform_core/migrations/0803_phase08_matrix_v80.py:160 (`WITHHELD`) — DEC-015, the reason for withholding the hold release, was APPROVED at 10:32 UTC, before this commit. While nobody can release a hold, a case that names a lot hold can never be closed (`NCR_HOLD_STILL_ACTIVE`; the test asserts it). — expected fix: agree with PHASE_06 which matrix version gives `qa.material_hold.release` to `quality_manager`; no old rule may give it to `qa_inspector`. — regression test required: hold released by the manager, then the case is closed, with product roles only.

## Run by me
| Check | Result |
|---|---|
| ruff check, ruff format (900 files); mypy (576 files); makemigrations --check; secret scan | all pass |
| all tests selected by `phase08` | 245 passed |
| PHASE_06 and 07 matrix, PHASE_06 engine services and API flows, event catalogue, PHASE_05 schema, PHASE_03 privacy | 148 passed |
| PHASE_07 migrations, route parity, PHASE_06 races and contract | 5074 passed |
| PHASE_01 – 05 schema, matrix and migration files | **not finished**: about 265 of 318 passed, no failure, then stopped by me for time |
| round trip 0703 (own script) | 0 lines |
| roles_check.sh as it is / with the 8e328ce lines | 373 + 2 failed / 378 + 0 failed |
| own mutations | 3 of 5 detected (REV-1285) |
| own probes over HTTP and engine | REV-1280 – 1283 |

## Not run
Full suite (DEC-083); PHASE_06 migration test file; all PHASE_07 engine tests; PHASE_01 – 05 contract, engine and flow tests; `db_roundtrip.sh` (log read: ROUNDTRIP OK); round trip to 0057; frontend and Playwright; backup drill; the 25 mutations of the implementer (log read); golden tests from factory files. I did not run the API as the restricted database role.

EMPLOYER ATTENTION:
- بازرس‌ها و مدیر کیفیت و مدیر بازرگانی الان همهٔ اسناد محرمانهٔ کسب‌وکار (از جمله قرارداد و قیمت تأمین‌کننده) را می‌بینند و دانلود می‌کنند. پیشنهاد: فقط فایل‌های همان پرونده یا مجوز. تأیید می‌کنید؟
- اگر یک نفر هم بازرس باشد هم مدیر کیفیت، می‌تواند پرونده‌ای را که خودش باز و ریشه‌یابی کرده ببندد، به شرطی که اقدام را کس دیگری انجام داده باشد. پیشنهاد: ممنوع شود.
- اگر مسئول اقدام بیرون از واحد کیفیت باشد، فعلاً نمی‌تواند انجام کار را ثبت کند. باز است.
