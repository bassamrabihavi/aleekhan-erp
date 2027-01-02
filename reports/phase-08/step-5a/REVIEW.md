VERDICT: REWORK (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
- **08.5a (page 24): REWORK.** R07 is not met: texts on the page that a person cannot use, and two places where the page tells less or something else than the server knows. Small corrections, no redesign.
- **08.4f (port to the store, wrong-grade return, DEC-166): PASS.** Only P3 points.

PHASE/STEP: PHASE_08 / 08.5a and 08.4f    COMMIT: f84afcce (with a67990c7), e9623476; diff beea2c7c..39896d35, everything run at 39896d35
REVIEWER: aleekhan-reviewer (independent, no source change), 2027-01-02. Synthetic data only. ALEEKHAN_PRIVATE_DIR not set.

No P0 or P1. The fidelity figures are real: measured again, the spec comes from the mockup and became stricter.
REV-1390 to 1392 are handled in the other tree and are not repeated here.

## A. ISSUES
### 08.5a
- REV-1400 [P2] raw permission names, DEC numbers and machine words in visible texts.
  1. `pages/phase06Shared.tsx:57`, shown in the standard panel: «تازگی Snapshot راهکاران … (warehouse.snapshot.read)». **Every quality inspector and quality manager sees it, at every width** (`screenshots/phase08-materials-*.png`).
  2. `pages/MaterialQaPage.tsx`: «مجوز warehouse.stock.read می‌خواهد» (no right to read lots).
  3. Same file, on the page itself: `(DEC-096)`, `(DEC-143)`, `(موقت، DEC-162)`; in the rules dialog (`RULES`) five numbers.
  4. `phase06Shared.tsx:40`: `(TECHNICAL_DEFAULT)`; `:91`: the reason of a disabled hold button contains `qa.material_hold.release`, also as screen reader text.
  — part of this is older (PHASE_06), but the page is delivered as complete now and DEC-162 and the numbers 153 and 156 are new.
  — expected fix: say it in words («نقش شما اجازه دیدن … را ندارد»); «موقت» stays, its number goes. Check the other pages that use the shared texts. — regression test required: page 24 rendered for inspector, manager and a warehouse reader has no `DEC-\d+` and no `x.y.z` permission name in its text or descriptions.
- REV-1401 [P2] `MaterialQaPage.tsx` `LotQaDialog` / `ReasonDialog`; `components/Form.tsx:83` — a refused rejection or release on the hold page names the wrong reason.
  — the server answers every refusal of Quality with `LOT_INSPECTION_REQUIRED` at `hold` (`warehouse/holds.py:228`) and the true reason only in the English detail. For a lot with a critical defect and no open case the true reason is `NCR_REQUIRED` (`services/lots.py`, `HoldGuard.refusal`).
  — repro (own test on the page, «رد لات», that answer): «hold: این لات بدون بازرسی ثبت‌شده و تصمیم کنترل کیفیت **آزاد نمی‌شود**». He wanted to reject, not to release, a rejection needs no inspection, and nothing mentions the case. `hold` is a machine name.
  — expected fix: pass the field names to this dialog and to the two other `ActionError` without `fields` (lot dialog, case dialog); a sentence of its own for a refused rejection that names the possible causes (open inspection, missing case), or let the server send the true reason. — regression test required: reject with that refusal; the text mentions the case and not `hold`.
- REV-1402 [P2] `MaterialQaPage.tsx` `marked`, `LotQaDialog`; notes §55 — the mark «بدون استاندارد» (DEC-156, APPROVED) is silently missing for everyone who may not read inspections.
  — the page computes the mark from `/quality/inspections`. Matrix 8.1 gives `quality.inspection.read` to owner, QAI, QCI and QM only; `qa.material_hold.read` opens the page also for warehouse officer, warehouse manager, supply, purchase, planning and management viewer (0054:143).
  — repro (own test): a reader with the two warehouse rights sees a released lot as «مجاز», without mark and without a word that it is unknown. The people who hand the material out are the ones who do not see it. The same happens when the list of inspections fails or passes 5000.
  — the notes name only the case of a remnant. The service for it exists: `services/lots.py` `without_standard()`, "the caller shows it beside a lot he may read".
  — expected fix: the lot read carries the field (the proposal of §55), or until then the page says that the mark is not visible for this role. Also use one source for table and dialog: today a remnant has the mark in the table and not in its dialog. — regression test required: a reader without `quality.inspection.read` sees the mark, or the sentence.
- REV-1403 [P2] `MaterialQaPage.tsx` `qa-alerts-count`, `recent`, alert rows — the number of matters to follow is wrong, and the rows do not say which lot.
  1. The count is holds + waiting inspections + 1. The 1 is the fixed sentence about who decides, not a matter. With nothing open it reads «۱ مورد قابل پیگیری» (own test); in `phase08-materials-1180` 10 instead of 9. The `+ 1` is older, the words «قابل پیگیری» are new.
  2. Alert and event of a hold read «قرنطینه ورودی: …» and «قرنطینه ورودی · فعال» without a lot number, several times the same. The mockup names the lot in both («LOT-871 در Hold است»).
  3. If the inspections cannot be read, the count leaves them out and says nothing.
  — expected fix: count only open matters; lot number in both rows; "—" or a sentence when a part is missing. — regression test required: 0 with nothing open; lot number in the row.
- REV-1404 [P3] `pages/lotInspection.tsx` `Decision`, `CaseField` — the page asks for the case only after a critical defect of **this** inspection. The server looks at all inspections since the last release (`_critical_seen`).
  — repro: critical defect, decision «ادامه توقف», then a new clean inspection. The case is shown as optional («بدون پرونده»), or the field is absent when the first case was closed (own test: field `null`, then the refusal `NCR_REQUIRED` in Persian for a field that is not there). The server refuses rightly, so nothing leaks.
  — expected fix: derive `critical` from all inspections of the lot, or show the field after that refusal. — regression test required: clean second inspection after a critical first one.
- REV-1405 [P3] small things on the page.
  1. The sentence under the title is cut off with «…» at 1180 and 390.
  2. At 390 the margin of the fidelity score is thin: 95.3 in the report, **95.2** in my run. Everything except the picture comparison is at 100 %, so the next text change can push it below 95. Measure again after the corrections of this review.
  3. `reports/phase-08/step-5a/fidelity/` and the screenshots carry the build f03f7f93 with a changed tree, not f84afcce. My run on the committed state agrees.
  — regression test required: none.
### 08.4f
- REV-1406 [P3] documents and one text.
  1. `reports/phase-08/step-4f/REPORT.md` lines 20 and 49 say that 0808 still writes DEC-068 and that the number is open. The code writes DEC-166 (tested). Notes §57, last line: "Open: the DEC number", against §42.
  2. `labels08.ts` `BLOCKED_GOODS_QUANTITY_EXCEEDED`: «از تعداد کالای مسدود بیشتر است». It is now also the answer when the rest was shipped or is picked; then the sentence is wrong. Expected: «از تعداد کالای آزاد در انبار بیشتر است» or similar.
  — regression test required: none.

## B. WHAT WAS ASKED ESPECIALLY
| Question | Result |
|---|---|
| Spec taken from the mockup? | Yes. Sheet hash equal. The generator, run again in a copy, gives `page-24.json` byte for byte. No box, weight or threshold changed; `config.ts` untouched. 16 labels added, two made more exact, and two buttons instead of one: stricter. Dots to check badges in the rules panel, and «تخصصی» for «تخصیصی»: both are what the picture shows |
| Fidelity measured again, enforced | **96.2 / 95.7 / 96.2 / 95.2 %** (1440 / 1180 / 768 / 390), no exception |
| Limit of the measurement | The mockup has only one picture (1440). The targets at the other widths are derived by rule, as for the other hand pages; the spec says so |
| G-1 | Headers, cells, KPI and status cards are centred (four widths) |
| Sample data as real | None. Supplier, grade list and customer are said to be missing. Test data is marked |
| Hidden rule in the page | None that lets something pass: standard, case, reason, hold, own work and MFA are refused by the server as well. Two differences in what it says: REV-1401, 1404 |
| Right leaking through the page | None found. Every call is asked again by the server; the viewer starts nothing (browser test repeated) |
| DEC-166, DEC-163, DEC-156 | Confirmed in the register of `origin/claude/project-thread-gezt1z`, lines 607 and 610. DEC-162 is PROVISIONAL there and marked so on the page |
| Store port | Asked under the lock of the release record; not connected: decide on the own count, end refused (fails closed). The effect is declared |
| Wrong-grade return | Service and database refuse the same, each tested alone. The assumption about a notice without a receipt is declared and errs on the side of holding |

## C. CHECKS
- R01 ✔ nothing in `control/` or `handoff/`. The small form for a case is needed by DEC-153 and declared.
- R02 ✔ no new business rule; open points are written in both reports.
- R03 ✔ 0805 and 0808 changed in place, declared; constraint tested; `makemigrations --check` and the round trip read from the logs (0 lines of difference).
- R04 ✔ both questions inside the locked transaction; If-Match and Idempotency-Key are sent (unit tests repeated).
- R05 ✔ golden file has both new reasons.
- R06 ✔ contract follows the code.
- R07 ✘ REV-1400 to 1403. RTL, four widths, empty, loading and error states, keyboard and axe are in order.
- R08 ✔ secret scan: 0 findings; no role gained a right.
- R09 ✔ Quality does not import `dispatch`; the page uses only the API.
- R10 n/a, PHASE_09 is not on this branch; not tested together (declared).
- R11 ✔ databases to be created anew (declared). Limit of 5000 inspections declared, see REV-1402.
- R12 ✔ counts in the reports agree with the logs and with my runs. REV-1405 point 3.
- R13 ✘ (P3) REV-1406.
- R14 n/a left to the employer.

## D. RUN BY ME (at 39896d35)
| Check | Result |
|---|---|
| Store port, product API, returns engine | 59 passed (228 s) |
| PHASE_08 matrix, product schema | 83 passed (349 s) |
| ruff, format (703 files), mypy of `quality`, secret scan | clean |
| tsc, eslint (`src`, `e2e`) | clean |
| Unit tests: page 24, wiring of PHASE_06, labels (6 files) | 74 passed |
| Fidelity page 24, `FIDELITY_ENFORCE=1` | passed, figures in B |
| Browser, real stack: `phase08.spec.ts` and `phase06.spec.ts` | 16 passed, and 1 with the backend stopped |
| Own page tests (REV-1400 to 1404) | 3 run; the refusals were simulated answers of the shape that the server code gives |

A first start of the browser tests was refused because port 8000 was in use; the second one ran completely. My test file, the copy of `node_modules` and the databases are removed. Logs: `/tmp/p08/rev5a/`, not in the repository.

## E. NOT RUN
Full suite (DEC-083). Only the logs were read for: product engine (other files), rework, races, migrations and round trip, `roles_check.sh` (437 passed), the 7 weakened rules, the production build. No end-to-end run of REV-1401 and 1404 against the real server, no other page in the fidelity run, no load test, no golden test with factory data.

## EMPLOYER ATTENTION
- بازرس و مدیر کیفیت اکنون به جای نام ماده یک شناسهٔ کوتاه نامفهوم می‌بینند. آیا اجازهٔ دیدن نام مواد و تازگی موجودی را داشته باشند؟ پیشنهاد: بله، فقط مشاهده.
- قاعدهٔ توقف پس از شمارش اضافه (DEC-162) هنوز موقت است و پاسخ شما را می‌خواهد.
