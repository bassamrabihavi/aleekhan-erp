VERDICT: PASS

PHASE/STEP: PHASE_09 / 09.2, part A only (work-ahead) COMMIT: dbc940b (base 5640843; code is identical at 9cd6eec)
SCOPE OF THIS PASS: advisory, for part A only. It is not a phase start, not a PASS of the whole step 09.2 and not a Gate acceptance.
No P0/P1 found. REV-0941 should be fixed before 09.3 or part B builds on this guard.

Reviewer's own runs (own databases `test_rev` and `rev_roles`, both dropped): 118 passed (four PHASE_09 test files, contract test,
`test_schema`, `test_integration_events`); ruff, format, mypy (514 files), `makemigrations --check`, secret scan clean;
`roles_check.sh` 287 passed / 2 failed (both PHASE_06, migration 0058); about 20 SQL attacks on separate connections.

CHECKS:
- R01 ✔ Five tables, guards, rollback guard, tests. `git show --stat` shows no route, permission or seed. PICKED and later states are refused (0901, `phase09_unproven_state_closed`).
- R02 ✔ with REV-0944: the strict readings are listed in REPORT §7. The one looser reading (a cancelled document frees its number) is only in §8 and has no recorded decision.
- R03 ✔ with REV-0941, -0942, -0943: PK/FK/UNIQUE/CHECK/index tests pass; head → 0059 → head restores the schema (re-run); 11 functions and 30 triggers counted. Races held under READ COMMITTED: overdraw, over-plan, duplicate document key, customer change against line insert (both orders), author reduces the quantity during a match.
- R04 ✔ for part A: `drawn_qty` equalled the exact sum after every attack and after stress runs (2 and 4 parallel sessions, match / reopen loops, no deadlock). No stock exists here. Audit and outbox are left to 09.3, as declared.
- R05 ✔ The shipment edges equal `SHIPMENT_MACHINE` (test). DEC-019 stays closed because PICKED is refused. No engine wiring in scope.
- R06 n/a No API. The planned contract test passes.
- R07 n/a No UI.
- R08 ✔ Secret scan 0 findings. The app role cannot delete the three header tables, disable a trigger, replace the stop function, drop the CHECK or truncate (`roles_check.sh` re-run). No price, address or receiver column. The two red checks are PHASE_06 tables and also fail on the base commit (`14_base_commit_same_failures.log`).
- R09 ✔ The triggers write only `dispatch_*` rows; order lines are locked and read, never written.
- R10 n/a No import. A document is evidence only.
- R11 ✔ The reverse is refused while a row exists (test re-run). Backup and load are not in scope.
- R12 ✔ with REV-0945: the PHASE_09 evidence was reproduced. PHASE_05/06 migration tests: 14 passed (`23_orch_…`). `db_roundtrip`: ROUNDTRIP OK (`24_orch_…`). The PHASE_03/04 run on the final code was not finished at review time (`22_orch_…`: 8 of 14 passed, none failed); the earlier runs `07a`, `07b` passed before the partial UNIQUE.
- R13 ✔ Discovery §5 and the integration notes are updated. ERD, CHANGELOG and ops texts are prepared for the merge, as declared.
- R14 n/a Left to the employer at the Gate.

ISSUES:
- REV-0941 [P2] backend/platform_core/migrations/0901_phase09_dispatch_core_guards.py:293 — A second person can delete a line of somebody else's ENTERED document and then match that document. The guard only asks `d.updated_at < transaction_timestamp()`, but `updated_at` is a statement time and may come from ANOTHER transaction that committed after this one began. This breaks "only the author corrects it" (REPORT §3, docstring point 6).
  Repro (done, committed): B runs BEGIN and a SELECT; author A updates his document and commits; B deletes line 2 of it, links line 1, matches. Result: document MATCHED by B with 1 of its 2 lines. Second way: a document INSERTed with `updated_at` = 2099 has no delete protection until its next update (line deleted without any write of the document).
  Why not P1: quantities stay exact, the remaining lines are the author's, and no route exists yet.
  Expected fix: prove that the document was written by its author in THIS transaction (for example a stored transaction id written by a trigger; `xmin` alone fails with savepoints), and do not accept a client `updated_at` on INSERT for this proof.
  Regression test required: yes, both ways, with two connections, plus one author delete inside a savepoint.
- REV-0942 [P3] same file:29 and :315-355 — The plan limit depends on READ COMMITTED and nothing enforces it. Repro: two REPEATABLE READ sessions each insert a line of 6 for a serial of 10; the second waits, then both commit: 12 planned of 10. The match checks the sum again and two such matches of one document line end in a serialization failure, so no overdraw was found. Expected fix: refuse another isolation level in the guards, or state it in the engine rules (integration notes §7). Regression test required: yes, if enforced.
- REV-0943 [P3] backend/platform_core/dispatch/models.py:34 and dispatch/rules.py:236-240 — One paper document can be stored twice (FG-02). Failure case: `ي1` (Arabic yeh) and `ی1` (Persian yeh) give two different keys; the same holds for kaf, although `material/aliases.py` and `api/phase02/common.py` already fold these letters. Also the CHECK refuses only a-z, while the engine uppercases every letter: 1239 BMP characters such as `é` are changed by `DocumentKey` but accepted raw by the database. The plan limit still caps the total. Expected fix: fold ye / kaf in `DocumentKey` and refuse the unfolded forms in the CHECK. Regression test required: yes.
- REV-0944 [P3] backend/platform_core/dispatch/models.py:146 — After a cancellation the same document can come back. Failure case: a document cancelled because Rahkaran cancelled it is sent again by a repeated import; the database takes it as a new ENTERED record that can be matched. INV-09-06 still says a repetition "changes nothing if identical". Expected fix: record the reading in the decision log and in INV-09-06, list it in REPORT §7, and let 09.3 warn when the key exists as CANCELLED. Regression test required: in 09.3.
- REV-0945 [P3] reports/phase-09/step-2/REPORT.md §10 — In dbc940b the logs 22-24 are failed runs (server down, "Connection refused"), and in 9cd6eec they are partial, while the report only says "see log". Expected fix: commit the finished logs and write the counts into §10. If `22_orch_…` ends with a failure, this PASS is void until it is reviewed. Regression test required: no.
- REV-0946 [P3] same file:168-195 and models.py:235, :294 — A shipment, its lines and a location can be created, and a plan quantity changed, with no person (`created_by` / `updated_by` NULL accepted; reproduced). Only transitions and document lines require one. Expected fix: 09.3 always writes the person and tests it, or a CHECK on `created_by`. Regression test required: yes, in 09.3.

EMPLOYER ATTENTION:
- یک پرسش برای بسته تصمیم (فوری نیست): اگر حواله فروش در سیستم «لغو» شود، آیا همان شماره دوباره قابل ثبت باشد؟ اکنون هست (REV-0944). پیشنهاد: بله، با هشدار به کاربر.
- این PASS مشورتی و فقط برای بخش اول گام 09.2 است؛ شروع رسمی فاز ۹ نیست. فعلاً چیزی برای تست شما وجود ندارد.
