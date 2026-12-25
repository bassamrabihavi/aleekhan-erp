# PHASE_09 step 09.5 part B — page 26 and the rest of page 27 (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.5 part B (part A: `reports/phase-09/step-5`)
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: 043be848, base d7453b9b
IMPLEMENTER: aleekhan-implementer subagent (logs 01-08). VERIFICATION: orchestrator (logs 11, 12; four screenshots looked at).

## Scope
- Page 26 `/fg/store`: receipts, matching, stock per place, ready to receive, discrepancies, blind counts, ledger, locations.
- Page 27 `/dispatch/shipments`: pick, departure, customer receipt and correction, reconcile, five return origins, closeout, open commitments.
- No permission is seeded: in the product both pages show the no-access state. The E2E seed is TEST-ONLY.
- Readings: `PHASE_09_INTEGRATION_NOTES.md` section 33.

## Evidence
| Check | Result | Log |
|---|---|---|
| lint, typecheck, vitest (whole frontend) | clean, 250 passed | logs/11_verify_frontend.log |
| build | exit 0, warning: a chunk over 500 kB | logs/04_build.log |
| Playwright `phase09.spec.ts` on the real stack; backend-down pass | 21 passed; 1 passed | logs/12_verify_e2e.log |
| fidelity 26 and 27, enforced at 95% (implementer) | passed | logs/07_fidelity_26_27.log, fidelity/BASELINE.md |

| Fidelity | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| Page 26 | 97.1 | 96.4 | 96.7 | 95.6 |
| Page 27 | 96.3 | 95.6 | 96.0 | 95.2 |

Only 1440 has a mockup; the boxes of the other widths are assumptions, as in part A.
Gate story in the browser: receipt of 10, 3 of 10, 7 of 10 with a lost answer, refusal of 2, quarantine, QC decision (played by the seed, Quality has no page yet), close, reconcile, correction, blind count.

## Known failure outside this step
Page 24 (PHASE_06) measures 94.8 at 1180 on this branch (baseline 95.4), logs/08. Its alerts and rules panels changed; the implementer attributes that to the DEC-143 merges,
not measured without our changes. PHASE_06 is told.

## Not run
The other E2E suites, the full fidelity gate, real phones, Edge, the full suite (DEC-083).

## Gaps
- Pick and departure stay closed until DEC-019 is APPROVED; the button says so.
- No operation lists the decisions on blocked goods, so their id is typed by hand; the planned warehouse role alone gets 403 there.
- Discrepancies, ledger, returns and counts carry no serial number, so the page asks for it separately.
- A counter with `fg.stock.read` can see the book quantity on page 26 while counting.
- The mockup labels «افزودن نمونه», «فاکتور» and «صدور فاکتور» are not built. The mockups are DRAFT, not signed off by the employer.

## After the review (REV-1921 to 1932)
State: base 8a68ba5f + uncommitted follow-ups. Logs 21 to 26. Details: notes section 33. Not reviewed again yet.

| REV | What was done | Test |
|---|---|---|
| 1921 | figures of a failed re-read are «—»; what is drawn from an old list carries «داده قدیمی»; both pages, all panels | vitest: both pages, and age |
| 1922 | optional `state` on `listFgCounts` (view, engine query, fragment); never «هشدار بازی نیست» with a next page | vitest, API test |
| 1923 | both forms show the masked name and say that it goes unless typed again; the same for the proof. Server unchanged | vitest: both forms, E2E |
| 1924 | the count asks for no `/fg/stock`, also not the panel behind it; serial, then release. **Rest open:** the id of a release comes only with its receipt quantities | vitest, E2E |
| 1925 | another stored write to the path ends the old key; the note stands in the dialogs that stay open | vitest 5 / 6 / 5 |
| 1926 | the third alert is named («و ۱ مورد دیگر: …») | vitest |
| 1927 | no «همین حالا» without the time of the server, with reason and retry | vitest |
| 1928 | pieces of a wrong departure are named; the step is ticked only with a `delivery` | vitest |
| 1929 | codes break inside dialogs | E2E: a place with a code of 32 characters |
| 1930 | screenshots wait for the settled layout and were taken again; they carry build 8a68ba5f because nothing is committed | `shots9` |
| 1931 | a button under the table says that it scrolls and opens it; the window stays (boxes unchanged). Page 24 not changed | vitest |
| 1932 | note corrected; the dialog below gets the focus (shared `Dialog`) | vitest, E2E |

| Check | Result | Log |
|---|---|---|
| lint, typecheck | clean | 21 |
| vitest, whole frontend | 264 passed | 22 |
| build, generated CSS | exit 0 (chunk over 500 kB as before) | 23 |
| backend: store flows, planned contract, API contract; ruff, mypy | 48 passed; clean | 24 |
| Playwright `phase09.spec.ts`; backend down | 21 passed; 1 passed | 25 |
| fidelity, enforced at 95% | page 26: 97.1 / 96.4 / 96.7 / 95.6; page 27: 96.3 / 95.6 / 96.0 / 95.4 | 26 |

Not run: E2E suites of the other phases, although the shared `Dialog` changed (only its vitest and those of all pages ran).
