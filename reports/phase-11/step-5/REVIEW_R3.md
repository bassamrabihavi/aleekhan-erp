VERDICT: PASS

PHASE/STEP: PHASE_11 / 11.5, third round: REV-1181..1184 and the change to `frontend/scripts/e2e.sh`
COMMIT: f32cc7e (code f0c1a8c; diff base 534c9c1)

Advisory. The phase is not formally started; this file claims no step status and no Gate result.
All four issues are closed. No new issue. No P0 or P1 is open from the reviews of this step.

## 1. Issues of round 2

| Issue | Result | My evidence |
|---|---|---|
| REV-1181 P1 | closed | The sentence «هنوز هیچ فرمی از این چیدمان‌ها و فیلدها استفاده نمی‌کند.» is the line under the title of page 42 and is in the dialogs for publishing and going back (layout) and for publishing and retiring (field), with «این کار فرم‌ها را تغییر نمی‌دهد». The statements I listed are corrected, and «جاری» is gone from the four page files. Seen in the publish dialog of my own browser run; tested in vitest and E2E |
| REV-1182 P2 | closed | I repeated both ways in from round 2, each with prod and with dev, the latter with a well-formed marker: all four refused, with the right reason. The database is judged by the connection Django really uses, before the gates are opened. 11 guard tests passed |
| REV-1183 P3 | closed | A person without a permission, with the assistant ON: «وضعیت دستیار برای شما دیده نمی‌شود», no OFF, no DEC-140, no `/ai/` request (my own E2E run and its screenshot) |
| REV-1184 P3 | closed | The text names DEC-111 for rules and DEC-136 for layouts and fields; the contract names the refusal of the author, the owner included |

## 2. `scripts/e2e.sh`

The script gives its own new database a random comment; nothing else changed. Checked in three runs at the same time, each with its own database and ports:

| Spec | Result |
|---|---|
| `phase01.spec.ts` | 10 passed, and 1 with the backend stopped |
| `phase03.spec.ts` | 8 passed, and 1 with the backend stopped |
| `phase11b.spec.ts` | 4 passed, and 1 with the backend stopped |

During the runs each database carried a different marker. All three runs ended with code 0 and removed their database. The fidelity runner uses the same script and also worked.

The only change to the script in my copies was ports and `--trace off`. The specs of PHASE_02, 04, 05 and 06 were not run.

## 3. Checks

- R01 ✔ only the four issues, their tests and the report; backend code unchanged apart from one new test file.
- R02 ✔ no new business rule. An OFF state without an open decision now says that only the owner switches it on, which is the logged answer.
- R03, R04 ✔ no change to writes, migrations or tables.
- R05 ✔ 38 vitest passed (pages 36, 42, 45, 47); 25 planned-contract tests passed; tsc, eslint, ruff and `bash -n` clean.
- R06 ✔ permissions unchanged; the owner-only and second-person cases ran again in `phase11b.spec.ts`.
- R07 ✔ fidelity, own enforced run: page 42 96.6 / 97.2 / 98.1 / 96.1, page 45 98.0 / 98.6 / 98.8 / 98.6 (1440 / 1180 / 768 / 390), equal to the report. No fidelity spec, weight, exclusion or fit CSS changed.
- R08 ✔ no request without permission.
- R09 ✔ the sentence is one constant (`phase11Shared.tsx`), marked for removal once the forms read layouts.
- R10 ✔ contract: description text only.
- R11 ✔ no password, customer data or raw file in the diff; the marker is random per run and not a secret.
- R12 ✔ section 16 of the report matches what I measured.
- R13 ✔ nothing to roll back but the code.
- R14 n/a, left to the employer.

Not repeated: mypy, build, secret scan, full suite, pages 36 and 47 in the browser, the other 32 fidelity pages. A Gate still needs a fidelity baseline from a clean tree.

## 4. ISSUES

None.

## 5. EMPLOYER ATTENTION

- صفحه ۴۲ حالا خودش می‌گوید که هنوز هیچ فرمی از چیدمان‌ها و فیلدهای آن استفاده نمی‌کند.
- تصمیم‌های باز: DEC-134 (مجوزها)، DEC-135 (بازگشت با یک نفر یا دو نفر)، DEC-138 (یادداشت‌ها) و DEC-140 (تأمین‌کننده).
