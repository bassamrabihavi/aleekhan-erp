VERDICT: PASS
PHASE/STEP: PHASE_04 / 04.5 — UI     COMMIT: 664b273 (pages 3085eb0 + E2E fixes 664b273)
REVIEWER: aleekhan-reviewer (independent, fresh context, read-only) | 2026-12-17 | machine cloud-vm (ALEEKHAN_PRIVATE_DIR not set; no golden test needs raw files in this step)
METHOD: clean worktree `git worktree add /tmp/rv045 664b273` (removed afterwards); DEC-083 = related tests only (frontend checks + full Playwright suite incl. phase04); own DB `rv045_e2e` (dropped by the script). Ports 8000/5173 checked free (/proc/net/tcp) before E2E.

## Reproduced by the reviewer (on exactly 664b273, frontend AND backend)
- `npm run lint` exit 0; `npm run typecheck` exit 0; `npx vitest run` exit 0 — **140 passed (140)**, 12 files; `vite build` exit 0 (chunk-size warning only).
- `bash scripts/e2e.sh` (real Django + PostgreSQL + Vite, Chromium 158.0.8127.88, node 24): **46 passed, 1 failed**; backend-down 1 passed; 0 HTTP 500 in the server log.
  - All 7 `e2e/phase04.spec.ts` tests passed (BOM-01/02, OPC-01, TIME-01/02, release p17 + sheet p5/6, materials, denied roles, keyboard).
  - The 1 failure (`system-status.spec.ts:51` Vazirmatn font loaded) is a reviewer-environment artefact: my worktree symlinked `node_modules` to the main checkout and Vite refused the font ("outside of Vite serving allow list", e2e log line 68). Not touched by this step; the committed run (real node_modules) passed it.
- Committed log `logs/e2e_run/09_e2e.log`: 47 passed + 1 backend-down passed (verified lines 4337/4371).

## CHECKS
- R01 ✔ scope = pages 5, 6, 15, 16 (+ time study / materials sub-views of §9 binding) and page 17 release now that PHASE_04 exists; PHASE_03 edits limited to chips 15/16 enabled (Phase03.tsx EngineeringChips), shared template extracted to `pages/engTemplate.tsx`, page 17 BOM/OPC rows read from PHASE_04 (ToolsPage.tsx header comment). No pages of PHASE_05+ built (chips 18–20 stay disabled; production line shown «نامشخص (فاز ۵)»).
- R02 ✔ no invented rules: closed actions follow APPROVED DEC-010/011/031 (DECISION_LOG.md 2026-12-17 10:56): BomPage.tsx:607 RULE waste disabled (DEC-031), TimeStudyPage.tsx:31 standard approve/publish closed (DEC-011), OpcPage.tsx:378 templates closed (DEC-010); release DEC-075, operator identity absent (DEC-080). No mockup numbers shown; unknowns render «نامشخص», never 0 (phase04Shared.tsx:43–45 `Durations`, NO_APPROVED_STANDARD).
- R03 n/a frontend only (no migration in 3085eb0/664b273).
- R04 n/a no stock/serial writes; UI mutations carry If-Match row_version + idempotency key via `send4` (e.g. MaterialsPage.tsx:183, TimeStudyPage.tsx:507).
- R05 n/a no client-side engine; aggregate/validation/evaluation are server reads (BomPage.tsx:641–651, TimeStudyPage.tsx:413).
- R06 ✔ (UI side) all 25 PERM4 codes (api/phase04.ts:610–635) exist in backend code (grep count ≥4 each); every action gated by `can(...)` (BomPage.tsx:42/94/169, OpcPage.tsx:42/167, MaterialsPage.tsx:178/261, ProductionSheetPage.tsx:34/97); SoD: maker sees hint instead of approve (BomPage.tsx:179, OpcPage.tsx:173); E2E "denied roles … the server refuses both" passed.
- R07 ✔ RTL, 4 widths × 10 views = 40 screenshots; `shots4` asserts no horizontal page overflow (phase04-helpers.ts:152–154); axe in each phase04 test; loading/error/empty/stale/forbidden states covered in vitest (phase04.test.tsx:214–226 stale after failed refresh); keyboard test (Escape in dialog, scrollable region focusable) passed; Dialog orphan-focus fix with unit test (components/Dialog.test.tsx). Viewed: p15 BOM draft 1440, p5 PRD 390, time study 390, OPC 768 — layout frame matches the signed-off mockup (KPI cards, QA gate, tree/graph, table, tasks, process path; contact_engineering.jpg).
- R08 ✔ no secrets/PII in committed logs (grep password/secret/PGPASSWORD/home paths: only test names and parameter paths); synthetic seed data only («داده ساختگی»); env banner on every screen; denial enforced server-side (E2E).
- R09 ✔ frontend reads PHASE_03/PHASE_04 APIs only; page 17 shows pinned revisions read from the package API, no cross-module writes.
- R10 n/a no integration in this step (04.6). Legacy BOM import apply shown closed (DEC-031).
- R11 n/a (bundle 925 kB warning recorded in REPORT §4; perf is 04.7).
- R12 ✔ E2E on real backend reproduced by the reviewer on the exact commit (see above); vitest/lint/type reproduced.
- R13 n/a for a UI step (docs/trace map due in 04.8); REPORT lists open items honestly.
- R14 n/a — left to the employer at Gate time.

## ISSUES
- REV-0451 [P2] reports/phase-04/step-5/logs/e2e_run/summary.md:3–9 — the committed E2E evidence was run in another worktree at af48e0c with uncommitted changes: frontend tree = 664b273 (98c6d90…), but backend tree ff05524… = 3085eb0/af48e0c, i.e. before cd53bc0 (migration fold). Screenshot footers show build `af48e0c0c295`. — repro: `git rev-parse 664b273:backend` = b6d3eb2… ≠ ff05524…. — Mitigated: reviewer re-ran the suite on 664b273 (backend included), phase04 7/7 green. — expected fix: in the 04.8 / Gate run, produce E2E + screenshots from a clean checkout of the gated commit (summary "0/0 = exactly the commit"). — regression test: none beyond the Gate full-CI run (DEC-083).
- REV-0452 [P2] pages 5/6/15/16 — DEC-061 fidelity (≥95% at 1440/1180/768/390 vs signed-off mockups, docs/ui/MOCKUP_SIGNOFF.md rows 16–19) not measured; REPORT §4 admits no fidelity specs. Frame is visibly present, so not a step blocker, but it is a Gate precondition (PHASE_03 precedent: step-5/fidelity/BASELINE.md). — expected fix: add `e2e/fidelity/specs` for 5, 6, 15, 16 and record scores before the PHASE_04 Gate packet. — regression test: fidelity harness run (npm run fidelity) ≥95% or employer-approved exception.
- REV-0453 [P3] OpcPage.tsx (ops table, 768 screenshot phase04-page16-opc-draft-768-tablet.png) — each operation row ~150 px tall with a large empty area and the row-actions column off-screen in the scroll region at 768; usable but wasteful. — expected fix: tighten the row-actions cell / column widths at tablet. — regression: screenshot at 768.
- REV-0454 [P3] BomPage.tsx:67, OpcPage.tsx:67, TimeStudyPage.tsx:120 — `version ?? 0` fallback would send If-Match 0 if both reads are missing; server refuses (no data risk). — expected fix: disable mutating actions until a version is known. — regression: vitest for disabled action while loading.
- REV-0455 [P3] main JS bundle 925 kB (build warning) — code-split engineering routes in 04.7 perf work.
- Note (not a product issue): full-page screenshots paint the fixed top bar / bottom nav mid-page (capture artefact of fullPage), e.g. time-study 390.

## EMPLOYER ATTENTION
- صفحات ۵، ۶، ۱۵، ۱۶ ساخته و با سرور واقعی تست شد؛ ولی درصد شباهت به طرح مصوب (قانون ۹۵٪، DEC-061) هنوز اندازه‌گیری نشده و باید پیش از Gate فاز ۴ انجام شود.
- تأیید و انتشار استاندارد زمان، تأیید قاعده پرت و الگوی عمومی عملیات طبق تصمیم‌های مصوب شما (DEC-010/011/031) عمداً بسته‌اند و دلیلشان روی صفحه نوشته شده است.
- برای UAT: ساخت BOM و OPC، ثبت زمان‌سنجی و صدور برگه تولید با کاربران آزمایشی؛ تأیید نهایی (R14) با شما در زمان Gate است.
