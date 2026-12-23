VERDICT: REWORK

(Advisory. PHASE_11 is not formally started, so this is no formal step status and no Gate result.)

PHASE/STEP: PHASE_11 / 11.5 UI, part A (pages 36 and 47)
COMMIT: dc909ca (diff 85bff40..dc909ca), read and run at 343d862

One P1: the self-test of page 36 reports success when nothing was measured (REV-1171). One P2 for the next step: the fidelity numbers are correct, but they depend on height limits that hide most of the list of system parts, and the report does not say so (REV-1172).

CHECKS:
- R01 ✔ Two pages, one read operation, one field. No migration, permission key or grant.
- R02 ✔ No rule value invented. A family without a rule is empty; no sample value of the mockup is shown.
- R03 n/a No model or migration in part A.
- R04 ✔ Every write goes through existing services, with idempotency key and `If-Match` (`api/phase11.ts`, `send11`).
- R05 ✔ Golden results are computed by the engine (`rules/golden.py`); a refused publication changed nothing (E2E RULE-01).
- R06 ✔ `GET …/golden-cases` needs `platform.rule.read`; contract, HTTP and flow tests pass.
- R07 ✘ REV-1171, REV-1172. Otherwise good: RTL, four sizes, loading / error / empty / stale, keyboard, axe.
- R08 ✔ No request to the rules API without the permission; the server answers 403. No private text in the diff or logs seen.
- R09 ✔ Module rules are read-only; master data are links only.
- R10 n/a
- R11 ✔ Force stop always disabled (DEC-024). Simulations have no timer (declared).
- R12 ✔ Reruns below. PHASE_01 E2E, mypy, eslint, build and the other 30 fidelity pages not repeated.
- R13 ✔ with REV-1172 and REV-1174.
- R14 n/a Left to the employer at Gate time.

EMPLOYER RULES:
- **Fidelity at least 95 %.** Reproduced on the merged tree. Weights, thresholds and tolerances are unchanged. The excluded parts are demo rows and catalogue captions, as on earlier pages. The mockup specs were checked against the mockup in the same run. The second viewer only keeps the menu of the other pages unchanged.

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 36, as delivered | 97.5 | 97.3 | 98.7 | 98.7 |
| 47, as delivered | 98.5 | 98.7 | 98.8 | 96.3 |
| 36, without the height limits of the fit CSS | 88.5 | 87.8 | 89.3 | 91.1 |
| 47, without the height limits of the fit CSS | 95.7 | 96.1 | 94.1 | 93.8 |

- **Nobody approves his own rule.** Held. The creator's buttons are disabled. Somebody who edited and submitted the draft sees an active button, and the server refuses him (REV-1173).
- **Waiting actions say so.** Rollback (DEC-135), retry and replay (DEC-139) and publication (own decision) answer as a waiting status with the number, not as an error.

RERUNS (own copy, ports 8471 / 5471; databases dropped):
| Group | Result |
|---|---|
| fidelity 36, 47 with `FIDELITY_ENFORCE=1` | passed, table above |
| `e2e/phase11.spec.ts` and the backend-down test | 7 and 1 passed |
| own browser probe (self-test, visible rows, second editor, rejection, scopes) | REV-1171 to 1173; rejection works |
| `phase11.test.tsx` and fidelity unit tests | 41 passed |
| type check, fit CSS `--check` | clean |
| backend group listed in step-4/REVIEW_R3.md | 475 passed |

Scopes unit, line, product and style: the form opens and says when the list cannot be read. Saving with such a scope was not tried, because the synthetic author may not read the lists.

ISSUES:
- REV-1171 [P1] `frontend/src/pages/OpsPage.tsx:102`, `:106`; `frontend/src/pages/OpsRuntime.tsx:29` — The self-test says «اندازه‌گیری تازه انجام شد.» also when every read failed: `invalidateQueries` resolves on errors. The KPI cards keep the old figures without a stale mark. The message is only for screen readers, so a sighted person gets no result at all. — Repro: open page 36, let `/api/v1/admin/**` answer 503, press «اجرای خودآزمایی»: status "new measurement done", KPI still «۷ از ۱۷», 0 stale marks in the cards. — Fix: report success only if the reads succeeded, otherwise say that the measurement failed; show the result visibly; mark old KPI values. — Test: self-test with 503, with a partial failure, and with success.
- REV-1172 [P2, before part B copies the method] `frontend/e2e/fidelity/tools/p11_fit_css.py:21` (`CAP`), `:35`; `frontend/src/styles/phase11-fit.css`; `reports/phase-11/step-5/REPORT.md` section 4 — The height limits hide most of the content in inner scroll boxes, with no count or hint. Parts of page 36: 5, 6, 4 and 4 of 17 visible at 1440 / 1180 / 768 / 390. The hidden ones include 8 or 9 that are not «سالم»; at 768 and 390 also «کارهای نگهداری = نیازمند بررسی». Page 47 at 768: 1 to 2 rules visible, and 3 of 5 master data rows. Everything can be reached by scrolling, and earlier pages use the same method, but the header says "never clipped" and the report does not mention that both pages are below 95 % without the limits. — Fix: list parts that are not healthy first, show "n of m" next to a cut list, give the rules table a useful minimum height at 768, correct the header, and state the dependency in the report. — Test: with 17 parts, every part that is DOWN or DEGRADED is visible without scrolling, or the count is shown.
- REV-1173 [P3] `frontend/src/pages/RuleDossier.tsx:113` — Only the creator counts as author. Repro: a second person changes a golden case and submits; his approve button is active and there is no note. The server refuses (`SELF_APPROVAL_FORBIDDEN`), so the rule holds, but the report says the author's buttons are disabled. — Fix: let the API say whether the caller may decide, or correct the report. — Test: editor and submitter who is not the creator.
- REV-1174 [P3] `frontend/e2e/fidelity/score.ts:447` — `MEASURED_PHASES` ends at 06, so the baseline of pages 36 and 47 is headed "PHASE_02 … 06" (the committed one says "PHASE_02/03/04"). The committed baseline was measured on ea65dde with modified files. — Fix: add 11 and measure again on the clean commit after the rework. — Test: heading test.

EMPLOYER ATTENTION:
- هنوز هیچ‌کس نمی‌تواند صفحه ۴۷ را باز کند؛ تقسیم مجوزها منتظر تصمیم شما (DEC-134) است.
- برای رسیدن به شباهت ۹۵٪ با طرح، فهرست‌های بلند داخل کادر خودشان اسکرول می‌شوند. اگر همه ردیف‌ها یک‌جا دیده شوند، شباهت صفحه ۳۶ حدود ۸۸٪ و صفحه ۴۷ حدود ۹۴٪ می‌شود.
