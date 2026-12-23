VERDICT: PASS

PHASE/STEP: PHASE_09 / 09.2, part A only (work-ahead) COMMIT: 3147ab4 (round 2, diff against 9cd6eec)
SCOPE OF THIS PASS: advisory, for part A only. It is not a phase start, not a PASS of the whole step 09.2 and not a Gate acceptance.
CONDITION: three runs were not finished at review time: PHASE_04 migration tests (`23_…`, 8 of 9 passed, none failed), `db_roundtrip` (`24_…`)
and the mutation check (`11_mutation.log` still holds the run before the rework: 36 mutations). If one of them ends with a failure or a surviving
mutation, this PASS is void until that is reviewed.
No P0/P1/P2 is open. REV-0947 must be closed before part B opens the later shipment states.

# Round 2

Reviewer's own runs (own databases, dropped): 121 passed (PHASE_09 tests, contract test, `test_schema`, `test_integration_events`); ruff, format,
mypy (514 files), `makemigrations --check` clean; `roles_check.sh` 288 passed / 2 failed (both PHASE_06, migration 0058); about 20 new SQL attacks.

| Issue | Result | Evidence |
|---|---|---|
| REV-0941 | CLOSED | The old attack is refused (`append-only`), the app role has no DELETE right. B also cannot move, edit or upsert a line of A. The bypass by omission is REV-0948 |
| REV-0942 | PARTLY | Plan and transition refused in REPEATABLE READ and SERIALIZABLE. The document guard was left out: REV-0947 |
| REV-0943 | CLOSED | All Unicode code points compared: `DocumentKey` and the CHECK agree on every one. Arabic and Persian yeh / kaf give one key |
| REV-0944 | CLOSED | Written into INV-09-06 as "our default". Its last clause is wrong: REV-0949 |
| REV-0945 | OPEN until the condition above is met | `22_…` 5 passed, `27_…` 14 passed, `20_…` 99 passed, `21_…` 30 passed; `23_…`, `24_…`, `11_…` pending; REPORT §11 still has @..@ marks |
| REV-0946 | CLOSED | Rows without a creator and changes with `updated_by` NULL are refused on all tables |

CHECKS:
- R01 ✔ Only the six issues were reworked; no route, permission or seed added (`git diff --stat 9cd6eec 3147ab4`).
- R02 ✔ The rule for a cancelled number is marked as a default, not as a decision.
- R03 ✔ with REV-0947: reverse and forward restore the schema (`test_phase09_migrations.py`, re-run); models and migrations agree.
- R04 ✔ Under READ COMMITTED a used document cannot be cancelled and `drawn_qty` stays exact.
- R05 ✔ Shipment edges equal `SHIPMENT_MACHINE`; PICKED and later stay refused.
- R06 n/a No API.
- R07 n/a No UI.
- R08 ✔ `roles_check.sh` re-run: DELETE denied on four tables; secret scan 0 findings (`26_orch_static.log`).
- R09 ✔ Writes only to `dispatch_*` rows.
- R10 n/a No import.
- R11 ✔ The reverse is refused while a row exists (test re-run).
- R12 ✔ on the condition above.
- R13 ✔ Discovery, integration notes and grants text follow the rework; see REV-0949.
- R14 n/a Left to the employer at the Gate.

ISSUES:
- REV-0947 [P3] backend/platform_core/migrations/0901_phase09_dispatch_core_guards.py:248 (`phase09_sales_document_guard`) and :286 (line guard) — The isolation rule is missing on sales documents, so a document in use can be cancelled.
  Repro (done, committed, REPEATABLE READ and SERIALIZABLE): the document is MATCHED and unused; session 1 takes its snapshot; session 2 matches shipment b with it (the document row is only locked, not changed, so there is no serialization error); session 1 cancels the document. Result: document CANCELLED, shipment DOCUMENT_MATCHED, drawn 3, and the same number was entered again. In the same way a document gets another customer than the serial of its line.
  Why P3: the project uses READ COMMITTED everywhere, and there the attack is refused. After part B it would free the number of a document whose goods have left.
  Expected fix: call `phase09_require_read_committed()` in both document guards. Regression test required: yes, cancel and customer change in both levels.
- REV-0948 [P3] same file:190 (`phase09_actor_named`) — "Every UPDATE names its person" is not what is proved: an UPDATE that leaves out `updated_by` keeps the last person and passes (reproduced on `fg_location`). By the same mechanism an omission on an ENTERED document last written by its author counts as the author's edit. The database cannot see the difference with this column alone. Expected fix: correct the sentence in the docstring and REPORT §10; 09.3 writes `updated_by` in every statement. Regression test required: yes, in 09.3.
- REV-0949 [P3] docs/discovery/PHASE_09_DISCOVERY.md INV-09-06 — "it never was used for a live shipment" is not true: a document matched to a shipment that was then cancelled can also be cancelled (`test_document_is_not_cancelled_while_a_live_shipment_uses_it`). Expected fix: "no live shipment uses it". Regression test required: no.

EMPLOYER ATTENTION:
- یک پرسش برای بسته تصمیم (فوری نیست): اگر حواله فروش در سیستم «لغو» شود، آیا همان شماره دوباره قابل ثبت باشد؟ پیش‌فرض فعلی: بله، با هشدار به کاربر.
- این PASS مشورتی و فقط برای بخش اول گام 09.2 است؛ شروع رسمی فاز ۹ نیست. فعلاً چیزی برای تست شما وجود ندارد.

# Round 1 (dbc940b): PASS, short
118 tests passed. Found: REV-0941 [P2] a second person could delete a line of another author's document and match the rest; REV-0942 [P3] over-plan
under REPEATABLE READ; REV-0943 [P3] Arabic / Persian letters gave two keys; REV-0944 [P3] a cancelled document can come back, not recorded;
REV-0945 [P3] failed and partial logs; REV-0946 [P3] rows without a person. Races under READ COMMITTED, stress runs and the second-person
rule of the match held. Full text: `git show 3147ab4:reports/phase-09/step-2/REVIEW.md`.
