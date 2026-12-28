VERDICT: PASS (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.4b (HTTP API of inspection, decision, release, holds, returns, blocked goods and lots; matrix 8.1; REV-1360..1364)    COMMIT: acd36b8f (reviewed at 51b02a6d)
REVIEWER: aleekhan-reviewer (independent, no source change), 2026-12-28. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1. One P2 (REV-1370): the report and the notes tell the employer something about the product inspector that is not true. Correct it, or enforce it, **before the eight cells of notes §42 go to the employer**.

## A. NEW ISSUES
- REV-1370 [P2] `backend/platform_core/quality/services/lots.py` `record_lot_measurement`, `record_lot_defect`, `attach_lot_evidence` (reached through `services/both_kinds.py`); report §4, notes §36 and §42, `tests/test_api_phase08_products.py` `test_the_product_inspector_stays_with_products` — the product inspector can write into the inspection of a material lot.
  — the report says "The product inspector cannot touch a lot", the test says he "stays with products". Only starting, submitting, cancelling and deciding ask `qa.material_hold.read`; the test tries the start alone.
  — repro (own probes, HTTP, roles of matrix 8.1): `qa_inspector` starts the inspection of a lot. `qc_inspector` then records a measurement (201), a CRITICAL defect (201) and a file (200); his submit is 403. After his critical defect the material inspector can no longer cancel his own draft (409). In a second probe every value came from `qc_inspector`; the material inspector submitted, the quality manager released, and the lot is RELEASED.
  — why not P1: DEC-143 says that both kinds of inspector inspect and does not forbid the crossing in words; another person still decides; who wrote each value is stored, and he may not decide.
  — expected fix: ask `qa.material_hold.read` in the three commands too. Or, if the crossing is wanted, correct report, notes §36/§42, the text of the contract and the test, and put it to the employer together with the opposite crossing (material inspector on products), which is declared. — regression test required: `qc_inspector` on a measurement, a defect and a file of a lot.
- REV-1371 [P3] report §8, notes §44; `services/dispositions.py` `reverse`, `services/records.py` `correct` — the compulsory file of a reversal and a correction needs a second department, and nothing says so.
  — `reverseQcDisposition` and `correctReleaseRecord` need at least one file. The only role with these rights, `quality_manager`, gets 403 on `POST /documents` (own probe), and so does `qc_inspector`. A `document_controller` has to register and upload the file first, with owner entity `quality_disposition` or `quality_release_record` and the id of the record. That works: he can register it (201), and a reversal with such a file is accepted (200, file made by the factory).
  — the HTTP tests hide it: `file_for(d.manager)` makes a file "uploaded" by the manager, which no role of the product can do.
  — expected fix: name it as a gap with the exact owner entity types, in §44 and in the contract; ask the employer whether quality people may upload evidence themselves. — regression test required: one reversal and one correction with a file that a `document_controller` registered over HTTP.
- REV-1372 [P3] `tests/test_api_phase08_products.py` — rules of the new layer without a test. I weakened 7, two were detected. These five left the file green (17 passed each):
  1. `product_serializers.inspections`: `replaced_critical_defect_ids` always empty. **The most important one**: by REV-1344 the decider confirms the replacement of a critical entry because he sees it here;
  2. `product_reads.submissions(open_only)`: forgets submissions with held pieces only;
  3. `both_kinds.decide_return`: accepts the id of a cancelled inspection;
  4. `both_kinds.submit_inspection`: silently drops `written_result` for products;
  5. `common.merged_page`: gives a cursor to an empty page when the last page is exactly full (harmless).
  — the present behaviour is right in all five by reading. I ran this one file per rule, not the whole suite. — expected fix: tests only. — regression test required: 1 to 4.
- REV-1373 [P3] `migrations/0808_phase08_matrix_v81.py` — provenance.
  — the header sends the reader to notes "section 41"; the cells and reasons are in **section 42**.
  — all 13 permissions are stored with `decision_id = DEC-143`, although DEC-143 settles four of them (notes §42) and the other nine are proposals. Anyone who reads the catalogue sees an employer decision that does not exist. The header and the notes do say it right.
  — expected fix: correct the number; store another source for the proposed ones, or replace it by the decision number once the employer answers. — regression test: the pinned `decision_id` in `test_phase08_matrix.py`.

## B. EARLIER FINDINGS
| Finding | State | Evidence |
|---|---|---|
| REV-1360 | Closed | gross number, one rule in one database function, lock per line, engine and 0805. The former probe is a test; tests of engine, schema and races repeated. Own probe with three releases and two lists that overlap: the decision that would starve the open return is refused, both returns can be decided. The limit with three or more partly overlapping lists is declared |
| REV-1361 | Closed (INTERIM, marked) | `STANDARD_ENDED` in the one release rule; notes §34 agree with the code; tests repeated |
| REV-1362 | Closed | four time cases tested, repeated |
| REV-1363 | Closed | the right is asked before any work; the 403 names it; test repeated |
| REV-1364 | Closed (INTERIM, marked) | `LOT_EMPTY`; keep and reject stay possible; test repeated |
| REV-1365 | Closed by the coordinator | not visible on this branch; taken from the brief |
| Merge condition of 08.3c | Met | a received lot is inspected and released through HTTP by the roles of the product |

## C. CHECKS
- R01 ✔ nothing in `control/` or `handoff/`; edits in tests of other phases are role versions and added permissions only (diff read).
- R02 ✔ proposals and INTERIM rules are named; REV-1370 and REV-1373 on wording. DEC-156 is called PROVISIONAL everywhere I looked.
- R03 ✔ 0808 refuses a role at another version, restores the former matrix on reverse (tests repeated); `makemigrations --check`: no changes; round trip log 09: no difference.
- R04 ✔ each of the 19 new writes adds audit and event, a repetition adds nothing (tests repeated); conservation repeated with 25 seeds; races repeated.
- R05 ✔ no rule in the views; own weakened rules: REV-1372.
- R06 ✔ contract parity, permission, MFA, `If-Match` (412) and `Idempotency-Key` per operation (repeated). Own probes: foreign cursor, impossible date, NUL text, too large number are 400, no 500.
- R07 n/a no UI step.
- R08 ✔ every role against every operation repeated; files only of the own record, 404 otherwise; no note in the events; secret scan 0. REV-1370 is the open edge.
- R09 ✔ the new code writes no table of the warehouse or of Production; the read of submissions writes nothing.
- R10 n/a
- R11 ✔ pages are bounded, the figures of submissions are read per row of the page; rollback text in notes §46. No load test.
- R12 ✔ logs exist; my repeats agree with them.
- R13 ✔ planned contract, discovery and notes follow the code, except REV-1370, 1371 and 1373.
- R14 n/a left to the employer.

## D. RUN BY ME (worktree at 51b02a6d; probes and weakened rules in a separate copy)
| Check | Result |
|---|---|
| New HTTP tests, API contract, planned contract, returns engine | 84 passed (278 s) |
| Matrix 8.0/8.1 with the HTTP grid, PHASE_01 schema | 59 passed (402 s) |
| Migration tests of PHASE_08 | 5 passed (255 s) |
| Lot inspection, product schema, product engine races | 119 passed (261 s) |
| PHASE_08 HTTP flows, PHASE_07 interfaces and matrix, events | 87 passed (331 s) |
| Product engine and its two reviews, compulsory case, lot races, rework | 123 passed (325 s) |
| Conservation (25 seeds), core services, schema, pure tests, PHASE_06 matrix | 155 passed (939 s) |
| Own probes | 6, results above; they print and assert little |
| Own weakened rules | 7: 2 detected, 5 not (REV-1372) |
| ruff, format, mypy (688 files), `makemigrations --check`, secret scan | clean |

Probes and logs: `/tmp/p08/rev4b/`, not in the repository.

## E. NOT RUN
Full suite (DEC-083); migration tests of PHASE_03 to 07, privacy tests, the APIs of PHASE_06 and 07, `roles_check.sh` (435 passed) and the full round trip: only their logs were read. The 27 weakened rules of the implementer were not repeated. No frontend or end-to-end test, no load test, no golden test with factory data, nothing against the code of PHASE_09.

EMPLOYER ATTENTION (برای تصمیم کارفرما، مانع این گام نیست):
۱) هشت دسترسی پیشنهادی (یادداشت‌ها، بخش ۴۲) هنوز تأیید شما را ندارد. تا نقش‌ها را به کسی ندهید، کسی از آن‌ها استفاده نمی‌کند.
۲) بازرس محصول بتواند در بازرسی مواد هم مقدار یا ایراد ثبت کند، و بازرس مواد در بازرسی محصول؟ اکنون هر دو ممکن است. پیشنهاد: هر بازرس فقط در کار خودش.
۳) برای پس‌گرفتن تصمیم یا اصلاح ترخیص، فایل مدرک لازم است؛ اما مدیر کیفیت خودش نمی‌تواند فایل بارگذاری کند و مسئول اسناد باید این کار را بکند. آیا کیفیت هم اجازهٔ بارگذاری مدرک پرونده‌های خودش را داشته باشد؟ پیشنهاد: بله، فقط برای همان پرونده.
۴) آزادکردن مادهٔ بدون استاندارد (DEC-156) هنوز موقت است و تأیید شما را لازم دارد.
