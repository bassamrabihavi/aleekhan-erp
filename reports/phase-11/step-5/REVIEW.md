VERDICT: REWORK

PHASE/STEP: PHASE_11 / 11.5, second round: closure of REV-1171..1177, part B (pages 42 and 45), "an author never publishes a layout"
COMMIT: 534c9c1 (diff base 343d862)

Advisory. The phase is not formally started; this file claims no step status and no Gate result.
One P1 is left and it is a matter of text on page 42 (REV-1181). Page 45, the owner-only controls and the seven old issues hold.

## 1. Issues of round 1

| Issue | Result | My evidence |
|---|---|---|
| REV-1171 P1 | closed | Browser, real stack, own 503 answers. Eight of nine reads failing: «اندازه‌گیری کامل نشد: ۸ از ۹ …»; one failing: «۱ از ۹»; none: success with time. Old cards say «قدیمی», and a visible line gives the time of the last good read. The case "no read succeeded" was not reached by my route; it is covered by the unit test |
| REV-1172 P2 | closed | My own count of fully visible rows equals the hint in all 18 cut lists of pages 36, 42 and 47 at four widths (for example 5/17, 4/17, 3/6, 2/3). Unhealthy parts come first. Scores without limits are disclosed (REPORT section 13) |
| REV-1173 P3 | closed | `author_ids` in the API; RuleDossier.tsx, LayoutHistory.tsx and DynamicFields.tsx use it; unit tests passed |
| REV-1174 P3 | closed | Heading names phase 11. The committed baseline is still from a modified tree, which the report says; the Gate run must be on a clean one |
| REV-1175 P1 | closed | `rules/gates.py`: both operations need DEC-135. Test with the real registry: author and second person are refused and nothing changes. The browser shows it as waiting, not as an error |
| REV-1176 P3 | closed | (b) fixed; the new test over invented ids passed. (a) knowingly left; acceptable because it only refuses too much |
| REV-1177 P3 | closed | docs/db/PHASE_11_ERD.md:55 names 0060 |

## 2. Checks

- R01 ✔ scope: pages 42 and 45, the listed fixes and the publisher rule; no change in `handoff/`.
- R02 ✔ no invented rule: DEC-134, 135, 138, 140 and 141 stay open and are named where they block; no amount is suggested in the ceiling form.
- R03 ✔ writes: version and idempotency key on every new action; a DRAFT is saved with the version at which the edit began.
- R04 ✔ no migration and no new table.
- R05 ✔ 194 passed (fields, rules, review, flows, hardening, contract) and 434 passed (assistant, filter, system ids, static, planned contract). 61 vitest passed. tsc, eslint and fit-CSS check clean; ruff clean on `backend/platform_core`.
- R06 ✔ see section 3.
- R07 ✘ REV-1181. Otherwise good: E2E 11 passed and 1 with the backend stopped, axe included.
- R08 ✔ a person without permission sends no request from pages 42 and 45 and gets 403 from the layout API (E2E).
- R09 ✔ the reads go through the services of `ai`, `params` and `rules`; no foreign table is written.
- R10 ✔ contract 0.8.0-unmerged matches the responses (contract tests); one missing sentence is in REV-1184.
- R11 ✔ no password, customer data or raw file in the diff; seeds are synthetic.
- R12 ✔ with one wrong decision number (REV-1184).
- R13 ✔ rollback described; no schema change.
- R14 n/a, left to the employer.

Not repeated: PHASE_01 E2E, mypy, production build, secret scan, full suite, the 28 other fidelity pages.

## 3. Points asked for

**Page 45, OFF.** No question field, sample question, answer or figure. The page says it is off, that it waits for DEC-140 and that nothing leaves the company. All ask buttons are disabled.

**Owner only.** IT holding every `ai.*` permission sees switch, stop, budget and revoke disabled. Its direct HTTP calls for enable, disable and budget are refused with 403 in both the OFF and the ON state; revoke is refused by the existing test, and the refusal is audited.

**ON state.** In four questions with customer, brand and legal name (also with a half-space), the text shown equals the text the provider got, and no name is in anything sent. A name glued to an order number was refused.

**Page 42.** Creator, editor and submitter cannot approve or publish, the owner included, in the page and in the service. Space on the arrow moves the field, focus stays on it, and the new place is announced.

**Author never publishes.** `check_publisher` (rules/lifecycle.py:169) now applies to every kind, at publication and at a rollback without review. The owner as author is refused with `PUBLISHER_IS_AUTHOR`.

**Test server.** It can be used outside a test environment: REV-1182.

**Fidelity** (own enforced run at 534c9c1; only ports changed in my copy):

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 36 | 97.3 | 97.1 | 98.7 | 98.5 |
| 42 | 96.7 | 97.2 | 98.2 | 96.2 |
| 45 | 98.0 | 98.6 | 98.8 | 98.6 |
| 47 | 98.2 | 96.1 | 96.4 | 96.5 |
| 16 | 95.6 | 95.8 | 95.1 | 96.1 |
| 24 | 95.7 | 95.0 | 95.6 | 95.1 |

The four PHASE_11 rows equal the report. The exclusions of 42 and 45 are demo data only; headings, labels, columns and steps of the mockup are still required. Without height limits page 42 is 93.7 at 390 (figure of the report, not measured by me).

## 4. ISSUES

- REV-1181 [P1] frontend/src/pages/LayoutHistory.tsx:24 (also :25 and the mark «جاری» in the list; DynamicFields.tsx:118; ParametersPage.tsx:129; LayoutDesigner.tsx:107, 258, 312) — page 42 says that publishing changes the forms, which is not true today. The confirmation reads «از تاریخ اثر، فرم برای همه با این چیدمان نشان داده می‌شود», and access is «در سرور اعمال می‌شود». No page of the frontend calls the effective layout or the field values, and no module service reads a layout; REPORT.md section 15 says the same, but the page does not. The approver would believe that a new mandatory field is now demanded — repro: publish a customer layout on page 42, open the customer form: nothing changed; or search `frontend/src` for `form-layouts/effective` and `dynamic-field-values`: no use — expected fix: one visible sentence on page 42 and in the publish dialog that module forms do not use layouts yet, and correct the statements listed; remove them when the forms do — regression test required: the sentence is shown on the page and in the publish dialog.
- REV-1182 [P2] frontend/e2e/phase11_fake_server.py:18-21 — the guard compares `PGDATABASE` with `E2E_DB`, but the settings prefer `DATABASE_URL`, and the script overwrites `ALEEKHAN_ENV` without looking at it. It then opens DEC-138 and DEC-140 and answers with an invented provider on that database — repro (done, stopped before serving): `PGDATABASE=aleekhan_e2e`, `DATABASE_URL` naming another database, `ALEEKHAN_ENV=prod`: accepted, and Django is bound to the other database. The same happens when both names are set to that database. Bound to 127.0.0.1 and started only by the E2E suite, therefore not P1 — expected fix: refuse when `DATABASE_URL` is set or the incoming `ALEEKHAN_ENV` is not dev or test; after `django.setup()` check the database name Django really uses, and require a throw-away marker that `scripts/e2e.sh` creates — regression test required: the refused cases, each with a non-zero exit.
- REV-1183 [P3] frontend/src/pages/AssistantPage.tsx:42 — for a person without an assistant permission the state «خاموش / DEC-140» is a constant in the browser. True as delivered, but false once the owner has switched the assistant on; the field `live` made for this is never shown — repro: test server ON, sign in without `ai.*` — expected fix: say that the state is not visible without permission, or give the state to everybody signed in; at the latest with the opening of DEC-140 — regression test required: such a person while the state is ON.
- REV-1184 [P3] frontend/src/lib/labels11.ts:43 — `PUBLISHER_IS_AUTHOR` now also answers for layouts but names only DEC-111; layouts are DEC-136. The contract (docs/api/planned/phase-11.yaml:2073, `publishFormLayoutRevision`) does not mention the refusal of an author — repro: an author calls publish on his approved layout — expected fix: name both decisions; add one sentence to the contract — regression test: not required.

## 5. EMPLOYER ATTENTION

- صفحه ۴۲ فعلاً فقط چیدمان را تعریف و تأیید می‌کند؛ فرم‌های مشتری، محصول، استایل، سفارش و سریال هنوز از آن استفاده نمی‌کنند.
- دستیار هوشمند خاموش است و فقط مالک می‌تواند آن را روشن کند، سقف هزینه بگذارد یا دسترسی یک ابزار را قطع کند.
- تصمیم‌های باز: DEC-134 (مجوزها)، DEC-135 (بازگشت با یک نفر یا دو نفر)، DEC-138 (یادداشت‌ها) و DEC-140 (تأمین‌کننده).
