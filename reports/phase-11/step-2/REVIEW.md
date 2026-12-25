VERDICT: PASS

(Round 2, advisory content review. PHASE_11 is not formally started, so this is not a formal step status or Gate result. Round 1 (REWORK) is kept below.)

PHASE/STEP: PHASE_11 / 11.2 Database (preparatory), rework 1
COMMIT: 812c701 (code in f4c6bec; 56640fb only merges the PHASE_06 branch). 908bef2 changes only the sha.

REV-1121 to REV-1128 are closed. No P0 or P1 is left. Two new points remain; REV-1131 should be fixed before 11.3 builds on the author list.

## Round 2

CLOSURE (round 1 probes rerun on 812c701, plus new attempts):
| Issue | Result |
|---|---|
| REV-1121 | closed. The earlier case editor is refused, a change without an editor is refused, and the authors survive a restore. Remainder on INSERT: REV-1131 |
| REV-1122 | closed. Submitter and original author are refused, rules and layouts |
| REV-1123 | closed. Refused: no reservation, zero amount, preset amount, raise while running, lower ceiling, release while running (also as a race) |
| REV-1124 | closed. Refused: other day, backdated day, chosen or moved start. After a change from day to month, yesterday's spending counts |
| REV-1125 | closed. Rollback refused with an earlier editor; after an allowed round trip creator and last editor are still refused |
| REV-1126 | closed. All round 1 values refused. Wording remainder: REV-1132 |
| REV-1127 | closed. Retirement waits for the publication and is then refused |
| REV-1128 | closed. Four points fixed, two documented in ERD §5 |

Load probe: four sessions reserving, starting and settling for 25 s while the gateway was stopped and restarted: no deadlock; ceiling 100 held (97.5 spent, equal to the charged sum); 0 left reserved.

CHECKS:
- R01 ✔ Rework touches PHASE_11 files, the grants block and one PHASE_01 test line (editor now named).
- R02 ✔ Sent fields = the contract list, compared by a test. "A mandatory field in use cannot be retired" is new behaviour; the report says so and links it to N11-4.
- R03 ✔ Round trip rerun: schema diff EMPTY (40859 lines), nothing left at 0057. Rollback with data refused.
- R04 ✔ Six own races and the load probe above.
- R05 ✔ Author rule holds on all update and restore paths; open point REV-1131 (P2).
- R06 n/a No API. R07 n/a No UI.
- R08 ✔ roles_check rerun 309 passed, 0 failed; secret scan 0 findings.
- R09 ✔ No new cross-module write. R10 n/a.
- R11 ✔ Health-sample limit documented in ERD §2 and §5.
- R12 ✔ Reruns below. The regression log shows 23 failures before the fix.
- R13 ✔ ERD and report updated; small wording errors in REV-1132.
- R14 n/a Left to the employer.

RERUNS (own databases, since dropped):
| Check | Result |
|---|---|
| all PHASE_11 tests (122 + 45) | 167 passed, same as the report |
| sample of existing group 1 (schema, params / jobs, events, API flows) | 91 passed |
| existing migrations, PHASE_05 | 5 passed; the other 29 of 34 from the three logs |
| existing group 2 (260) | log only |
| ruff, mypy (509 files), makemigrations --check | clean |

NEW ISSUES:
- REV-1131 [P2] `1102_phase11_db_guards.py:508` and `:656` — A person named as editor at INSERT is not an author. Both triggers take only `created_by` on INSERT. For golden cases the rework introduced this: round 1 code read both columns. — Repro: insert a golden case (or a rule draft) with created_by=A, updated_by=B; submit; B approves and publishes: accepted. ERD §3 says "every named editor". Rated P2 because it needs a create that names two different people. — Expected: add `updated_by` on INSERT when present, for both tables. — Regression test required: yes.
- REV-1132 [P3] Small points, fix or document:
  - `ai/models.py:41`, ERD l.87, report l.67: `model_ref` still accepts `api.example.com:443`, so the patterns do not "stop addresses".
  - `ai/models.py:39`: "shorter than any phone number" is wrong; an 8-digit landline number fits `revision`.
  - `1102:1098`: the start check compares the budget id, not the currency. A row in currency XTS moved to a budget in XXX can start a question, and the ceiling check does not see its 50 spent. ERD §5 mentions a currency change only in general; comparing the currency here is one more condition.
  - `1102:692`: `as_of` accepts `2026-99-99T99:99:99Z`.

EMPLOYER ATTENTION:
- فعلاً تصمیم یا تست تازه‌ای لازم نیست.
- قاعده «نویسنده قانون هرگز خودش آن را تأیید و منتشر نمی‌کند» و سقف هزینه دستیار، در آزمون‌های دوباره درست کار کردند. یک نکته کوچک درباره ثبت نویسنده مانده که باید پیش از گام بعد اصلاح شود (REV-1131).
- رفتار تازه: فیلدی که در فرمِ در حال استفاده اجباری است، تا وقتی فرم تازه‌ای بدون آن منتشر و شروع نشود، بازنشسته نمی‌شود. این موضوع همراه تصمیم N11-4 از شما پرسیده می‌شود.
- این بازبینی مشورتی است؛ فاز ۱۱ هنوز رسماً شروع نشده است.

---

## Round 1 (commit e64ed83)

VERDICT: REWORK

(Advisory content review. PHASE_11 is not formally started, so this is not a formal step status or Gate result.)

PHASE/STEP: PHASE_11 / 11.2 Database (preparatory)
COMMIT: e64ed83 (WIP 92a8e77; merge 01bee7b, conflict resolutions only). cf4898c changes only the sha in REPORT.md / REPORT.json.

The schema, migrations, rollback, grants and test evidence hold up. Two guards that the report presents as working can be passed: the rule-author guard (DEC-111) and the cost ceiling. No service or UI exists, so nothing is exposed today.

CHECKS:
- R01 ✔ Only D2-D5, D8, D10, D11, D15, D17, D17a. Of the PHASE_06 files, only migration-head pins in tests differ from b0874e6; 01bee7b conflict resolution = dependency 0056 -> 0057 and head pins.
- R02 ✔ Seed = one gateway row, OFF (`1103` `seed`); no right, rule, provider, price, period or limit. DEC-110 / DEC-111 read on the fetched PHASE_06 branch (`DECISION_LOG.csv` l.156-157, APPROVED). N11-3 rollback variants both possible, nothing chosen.
- R03 ✘ Structure is good: round trip rerun, schema diff EMPTY (40721 lines), nothing of PHASE_11 left at 0057; rollback refused with data and data kept. Failing: REV-1123, REV-1124, REV-1125.
- R04 ✔ Own races (two connections): two reservations by UPDATE, request start next to a stop, golden edit next to submission, two rollbacks: correct loser or wait each time. Audit and outbox belong to 11.3 (declared in ERD §5).
- R05 ✘ Expression tree, frozen content and cycles resisted probes (self cycle, cycle through a rule defined later, forged author list, late change of start time). Author rule: REV-1121, REV-1122. Engine and golden results are 11.3.
- R06 n/a No API. Enumerations are tested against `phase-11.yaml`.
- R07 n/a No UI.
- R08 ✘ `roles_check.sh` rerun: 309 passed, 0 failed; `secret_scan.py` rerun: 0 findings. Trace columns: REV-1126.
- R09 ✔ AI and rule triggers write only their own tables; no business table refers to an AI table.
- R10 n/a No import or integration.
- R11 ✔ with note: rollback refusal and stop work; health samples, see REV-1128.
- R12 ✔ Reruns by the reviewer below.
- R13 ✔ ERD, discovery and decision inputs updated; the statements listed in the issues need correction.
- R14 n/a Left to the employer at Gate time.

RERUNS (own databases, since dropped):
| Check | Result |
|---|---|
| PHASE_11 tests: schema 103, races + migrations + contract 41 | 144 passed, same as the report |
| test_schema, params / jobs, phase01 schema, events (sample of group 1) | 80 passed |
| existing migrations: PHASE_03 (5), PHASE_05 (5), PHASE_06 (6) | 16 passed; the other 18 of 34 judged from the log |
| ruff check + format, mypy (508 files), makemigrations --check | clean |
| db_roundtrip.sh, roles_check.sh | OK; 309 / 0 |
| existing tests group 2 (260) | log only, not rerun |

ISSUES:
- REV-1121 [P1] `1102_phase11_db_guards.py:554` and `:575` — An author of a golden case can approve and publish the rule (DEC-111). Only `created_by` and the last `updated_by` of a case are read at submission; everyone between is lost, and an edit need not name its editor. — Repro: A drafts the rule and case; B changes `expected` (updated_by=B); C touches the case (updated_by=C); submit. B is not in `author_ids`; B then approves and publishes, both accepted. Also: `update(expected=...)` with updated_by NULL is accepted. — Expected: collect every case editor when the case is written (list on the case, or on its draft revision), and refuse a case change without an editor. — Regression test required: yes, both repros.
- REV-1122 [P2] `1102_phase11_db_guards.py:424` (INSERT branch, about 440-460) — The submitter of a restored revision can decide it. On INSERT with `restored_from` and IN_REVIEW, only `created_by` is added to the authors. Docstring and ERD §3 say no submitter decides. — Repro: restore with created_by=A, submitted_by=B, status IN_REVIEW; B approves and publishes: accepted. For layouts the original author is dropped as well and can approve his own content again; ERD §3 row "Approver differs from author" does not say so. — Expected: add `submitted_by` on INSERT; for layouts carry the authors over for the approval, or state the exception in the ERD. — Regression test required: yes.
- REV-1123 [P1] `1102_phase11_db_guards.py:852` and `:912`, `ai/models.py:354` — A question can start without any reservation, also when the ceiling is reached. `reserved_amount` on the request is never compared with `platform_ai_usage`. The code says the reservation is "the only thing that lets a call start" and cites P11-INV-18; ERD §5 does not list the gap. — Repro: ceiling 10, usage spent 12, request to RUNNING with reserved_amount 0: accepted. Usage reserved 0, request reserved 50: accepted. — Expected: at RUNNING, require a positive reservation, the usage row of the gateway's provider and current budget, and that the reservations of running requests on that row do not exceed its `reserved_amount`; refuse when the ceiling is reached. — Regression test required: yes.
- REV-1124 [P2] `1102_phase11_db_guards.py:878-887` — The ceiling of a period can be passed through the caller's dates. (a) Days after `NEW.day` are not added: Gregorian month, ceiling 10, 10 reserved on the 20th, then 10 on the 1st: accepted, total 20. (b) Jalali month: each day may name itself as period start; five days gave 50. (c) `day` may be any date (1999 accepted). (d) `period_started_on` can be moved later without a check. — Expected: add up the whole period; one checked start per Jalali period (computed, or equal to the start already used); tie a new reservation to the current day; make the start immutable. What cannot be checked goes into ERD §5. — Regression test required: yes, for (a), (b), (d).
- REV-1125 [P2] `1103_phase11_seed_rollback_guard.py:40`, `test_phase11_migrations.py:79` — A rollback silently loses the author list of dynamic-field drafts. — Repro: draft by A, edited by B, then C (3 authors); migrate to 0057 and back; `author_ids` is empty and B can publish the field. The test comment says the editors "are still kept away" but asserts only status DRAFT. — Expected: refuse while a draft has an author other than creator and last editor; make the test prove its comment. — Regression test required: yes.
- REV-1126 [P2] `ai/models.py:37-38`, `1102_phase11_db_guards.py:985`, ERD l.67 — The append-only trace accepts personal data, although report §3 and the ERD say it holds codes, counts and ids only. — Repro: `entity_id='09121234567'`, `revision='Ahmadi'`, `fields_sent=['ahmadi']` (synthetic values) accepted; such a row can never be deleted. `model_ref='https://api.example.com/v1/k@sk-123'` accepted, although report §4 says no address or key has a column. — Expected: `entity_id` as UUID (or a closed form per type), narrower revision, no URL form in `model_ref`; correct the text for what patterns cannot stop. — Regression test required: yes.
- REV-1127 [P2] `1102_phase11_db_guards.py:676` — A layout can be published with a field that is being retired. The definition is read without a lock. — Repro: open transaction publishes the layout (mandatory dynamic field); second connection retires the field and does not wait; both commit: PUBLISHED layout, RETIRED mandatory field that accepts no value. Retiring a field of an already published layout is accepted too. — Expected: `FOR SHARE` on the definitions as in `phase11_value_guard`; for the second case a guard or a line in ERD §5. — Regression test required: yes, the race.
- REV-1128 [P3] Small points, fix or document:
  - `1102:985`: a tool call `machine_downtime` / RETURNED is stored although only six tools are approved (DEC-110) and no tool permission is read; missing in ERD §5.
  - `1102:690`: a draft field can be changed with updated_by NULL and then published by that editor; rules and layouts require the editor.
  - `ai/models.py:231`, `:609`: `key_ref` of a conversation or suggestion can change while the text stays, which would make it unreadable.
  - `1102:597`: `unavailable_reason` and `as_of` of a simulation accept free text.
  - One health sample blocks every rollback, and samples cannot be deleted. State this next to the open retention period.
  - A layout field may be mandatory and READ_ONLY.

EMPLOYER ATTENTION:
- فعلاً تصمیم یا تست تازه‌ای از کارفرما لازم نیست.
- پاسخ شما («نفر دوم یا مالک، هرگز نویسنده») درست ثبت شده، ولی کنترل آن در پایگاه داده هنوز یک راه دور زدن دارد و باید اصلاح شود (REV-1121).
- سقف هزینه دستیار هوشمند هم هنوز قابل عبور است (REV-1123). دستیار خاموش است و چیزی به بیرون فرستاده نمی‌شود.
- این بازبینی مشورتی است؛ فاز ۱۱ هنوز رسماً شروع نشده است.
