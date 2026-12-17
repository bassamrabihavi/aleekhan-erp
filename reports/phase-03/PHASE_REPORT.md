# PHASE REPORT — PHASE_03 Engineering Tools & DXF

```
PROJECT: Aleekhan
PHASE: PHASE_03 (تیغه، کلیشه، مقر، لیویس و بسته فنی)
COMMIT SHA: 519913dade91d223465fa0425df6dcb2ff02d565 (candidate; tag phase-03-rc1 on the Gate packet commit, after the merge to main)
BRANCH/PR: claude/project-thread-gezt1z (PR 1, not yet merged to main; main is at e9479bd)
STATUS: COMPLETE — GATE PENDING (employer), with Gate preconditions open (section 7)
TIME OF REPORT (UTC): 2026-12-16
IMPLEMENTER: Claude Code (aleekhan-implementer); verification and reports by the orchestrator on work-windows (03.1–03.6 up to e9479bd) and cloud-vm (03.6 from f7921a4, 03.7, 03.8)
SOURCE BASELINE: handoff v1.0; PHASE_02 accepted; private engineering sources (counts only, docs/discovery/PHASE_03_SOURCE_FACTS.md); DECISION_LOG up to 2026-12-16
```

## 1. Purpose & acceptance IDs
PHASE_03 builds the engineering tool records:
- DXF files, read-only parsing of red ACI 1 geometry into die candidates (never a code);
- the die bank, die revisions and the 14-digit die code (reserve → confirm by a second approver, only under an ACTIVE rule revision proven by a golden run on the tracker);
- the legacy die tracker and cliche book, imported server-side without destructive overwrite;
- cliches with the conflict block (same code, different data → DISPUTED + one conflict);
- jigs, skiving plans, technical packages (up to APPROVED; release locked until PHASE_04);
- fabrication requests through six stages and a minimal toolroom (receipt, location, move, inspection).

Acceptance: ENG-01..ENG-05 are DONE (`TRACE_MAP.md` §5). Pages 7–14 and 17 are built (§6). The Gate criterion "golden DXF extracted expected rows" is **PARTIAL** (see §7 and `TRACE_MAP.md` §4 G1).

## 2. Actual changes (whole phase)
- **DB:** migrations 0030–0038, all reversible (some reverses are refused by design once business rows exist — §8).
  - 33 new tables in `engineering_*`, `supply_*`, `toolroom_*` and `commercial_cliche_artwork_approval`.
  - DB guards: state edges, frozen content after DRAFT, append-only evidence, die-code `^[0-9]{14}$` equal to its segments, one CURRENT_APPROVED DXF per (style revision, purpose), ACTIVE-only cliche uniqueness, receipts within the requested quantity, attempt chain for DXF retries.
  - Matrix v3.0 (0033) → v3.1 (0036) → v3.2 (0038).
- **Engine:** `backend/platform_core/engineering/` (DXF parse, candidates, die codes, tracker rules, cliches, changes, packages, fabrication, imports, projection, DXF jobs) and `toolroom/services.py`; 82 new event types.
- **API:** contract 0.10.0-draft; 112 PHASE_03 operations (count from `test_phase03_step7_privacy.py`, CHANGELOG 03.6/03.7).
  - Every write: permission → MFA step-up → SoD; If-Match/ETag; Idempotency-Key; audit + outbox in one unit of work; problem+json with a stable reason code.
  - Cursor pagination, request id, rate limit.
- **UI:** pages 7, 8, 9, 10, 11, 12, 13, 14, 17; Persian RTL; 1440/1180/768/390; keyboard; axe AA; later-phase data labelled «در دست ساخت».
- **Integration:** server-side die tracker and cliche imports (dry run, apply with retries, idempotent re-import, conflict items, never an overwrite); outbox dispatcher and tool-location projection consumer; DXF extraction job runner; last-import freshness on pages 8/11.
- **Ops/Security:** security checklist; 20 roles × 112 operations permission test; PII test; perf; DXF queue monitoring; backup drill and rollback rehearsal E/F with PHASE_03 data; `roles_check.sh` PHASE_03 section; two least-privilege lock fixes (`jobs/service.py` in 03.7, `workflow/instances.py` in 03.8).
- **Infra:** CI installs with `-c requirements.lock`; Django 5.2.18 → 5.2.20 (9 CVEs); GitHub CI timeout 45 → 120 min.

Details per step are in `step-1..8/REPORT.md`; the commits are in `CHANGELOG.md` (PHASE_03 section, 03.8 lists the step commits). Source diff of the phase: `git diff ddeea3a 519913d -- backend frontend` = 141 files, +59608 / −158 lines.

## 3. Data integrity
- **No code from the parser.** A DXF run publishes candidates and warnings with the source SHA-256 only; a die gets a code only through reserve (engineering_approver) → confirm by another engineering_approver after the Rahkaran item exists.
- **Die code:** 14 ASCII digits stored as text; issued only under an ACTIVE rule revision whose golden run read an APPLIED tracker batch with the same SHA-256 as the rule source, every formula row matched, nothing skipped, activated by a user other than its creator. No prefix/type value is in Git.
- **Golden (private, counts only):** DEC-008 replay 1049/1049 checkable formula codes reproduced, 0 mismatch (`step-3/logs/orchestrator/pytest_golden_phase03.log`; re-run 3 passed in 03.4 and 03.5). The **server-side** path (import → golden run from the batch → activation, 03.6) has **not** run on the private sources yet (REV-0361).
- **No destructive overwrite:** tracker/cliche re-import of the same hash is a no-op; a newer tracker never overwrites registry codes; a different reading becomes a conflict item; legacy non-conforming codes keep their reason and are never corrected.
- **Cliche conflict block (DEC-009):** private cliche book: 12 codes on several rows → 12 conflicts (golden log above). A DISPUTED cliche cannot enter a package or a fabrication request (UI disabled, server refuses).
- **Concurrency:** race tests for receipts within quantity, one code per reuse key, contiguous promise/movement sequences (`test_phase03_engine_races.py`).

## 4. Security evidence
- **Permissions:** 20 roles × 112 PHASE_03 operations equal the migrated matrix (v3.0 + 3.1 + 3.2); fresh MFA on 26 operations for every holder role (43 cases) (`test_phase03_step7_privacy.py`, 03.7 unit stage).
- **PII/redaction:** encrypted synthetic tracker, cliche book, DXF runs and an HTTP retry; then every table, log and console output scanned: no password, private path, person or notes column (`test_phase03_step7_pii.py`).
- **No real data in Git.** Private engineering sources were read only on work-windows; reports hold counts and hashes only. Synthetic data is labelled «محیط آزمایشی — داده ساختگی», die prefix 9999, codes `SYN…`.
- **Scans (03.7, e0db294):** secret scan of the full history (303 commits): 0; pip-audit runtime: 0; npm audit: 0 (`step-7/logs/11_security.log`). On 519913d: `PASS (secret scan 308 commits: 0 findings; pip-audit runtime 0; npm audit 0)`.
- **DB roles:** `roles_check.sh` 129/129 on e0db294 (`step-7/logs/12_ops.log`); with the REV-0371 probe 130/130 after the fix, 129/130 before (`step-8/logs/rc371_roles_check.json`, `rc371b_roles_check.json`).
- **Checklist:** `docs/security/PHASE_03_SECURITY_CHECKLIST.md`, 38 numbered items plus the threat table; evidence paths fixed in 03.8 (REV-0372). Sign-off rows are blank for the Gate.

## 5. Test evidence
Per step (every number from the cited log):

| Step | Evidence | Result | Log |
|---|---|---|---|
| 03.1 | full backend pytest | 3205 passed, 2 skipped | `step-1/logs/pytest_full_not_perf.log` |
| 03.1 | E2E / fidelity (PHASE_02 pages) | 32 + 1 passed; all ≥ 95% | `step-1/logs/e2e_full.log`, `fidelity_enforce.log` |
| 03.2 | full backend pytest (orchestrator) | 3236 passed, 2 skipped | `step-2/logs/orchestrator/pytest_tail.log` |
| 03.2 | migration round trip to 0029 | ROUNDTRIP OK, diff empty | `step-2/logs/orchestrator/roundtrip.log` |
| 03.3 | full backend pytest (orchestrator) | 3318 passed, 5 skipped | `step-3/logs/orchestrator/pytest_full.log` |
| 03.3 | private golden (DXF, cliche, DEC-008 replay) | 3 passed; 1049/1049 | `step-3/logs/orchestrator/pytest_golden_phase03.log` |
| 03.4 | full backend pytest (orchestrator) | 4601 passed, 5 skipped | `step-4/logs/orchestrator/pytest_full.log` |
| 03.4 | private golden re-run | 3 passed | `step-4/logs/orchestrator/pytest_golden_phase03.log` |
| 03.5 | full backend pytest on 40db586 | 4607 passed, 5 skipped | `step-5/logs/orchestrator/pytest_full.log` |
| 03.5 | E2E / vitest / fidelity | 40 + 1 passed; 116/116; 55/56 page-widths ≥ 95% (08@390 = 90.0, DEC-061 exception) | `step-5/logs/orchestrator/e2e.log`, `frontend_checks.log`, `fidelity.log` |
| 03.6 | `tools/ci_local.sh` 13 stages on 86bce2e | 13/13 PASS; unit 2308 passed, 7 skipped; authz 2461; contract 18; E2E 40 + 1 | `step-6/logs/summary.md` |
| 03.7 | `tools/ci_local.sh` 13 stages on e0db294 | 13/13 PASS; unit 2340 passed, 7 skipped; authz 2461; contract 18; E2E 40 + 1; roles 129/129; rehearsal 0 failures | `step-7/logs/summary.md` |
| 03.8 | roles_check with REV-0371 probe | before 129/130 (workflow probe FAIL), after 130/130 | `step-8/logs/rc371b_roles_check.json`, `rc371_roles_check.json` |
| 03.8 | `tools/ci_local.sh` 13 stages on 5cf5daa (code = 519913d) | `13/13 stages PASS` | `step-8/logs/ci/summary.md` |

The skipped tests are the private golden tests (no `ALEEKHAN_PRIVATE_DIR` on cloud-vm), the clamd scanner test and the PHASE_02 Planning golden file. They are never faked; REV-0361 owes the private run on Aio-Prog.

**Environment deviation (03.6–03.8 on cloud-vm):** PostgreSQL 16 (CI: 17) and a substitute Chromium 158 build mapped in place of Playwright's pinned build 1248 (the Playwright CDN is blocked there). The GitHub CI run on PG 17 is still to be linked (REV-0363).

The mapping is in `TRACE_MAP.md`.

## 6. Demo / UI snapshots
- Screenshots of all PHASE_03 pages at 1440/1180/768/390 from the real-backend E2E: `reports/phase-03/step-7/screenshots/` (44 PHASE_03 files: pages 7, 8 (two sets), 9, 10, 11, 12, 13, 14, 17, and the employee "forbidden" set). On 519913d: `reports/phase-03/step-8/screenshots/` `reports/phase-03/step-8/screenshots/ (179 files, all phases' E2E pages)`.
- Fidelity shots and scores: `reports/phase-03/step-5/fidelity/` (BASELINE.md, shots/).
- The employer's hands-on UAT is described in `reports/phase-03/UAT_HOWTO_FA.md` (proposed T-005; added with `status.py test-add` after the 03.8 PASS).

## 7. Issues / decisions
- **Gate preconditions (open):**
  - REV-0361: private golden evidence through the server-side importers (`test_phase03_golden_import.py` + `test_phase03_golden_harness.py`, 0 skipped) on Aio-Prog, log committed. Command in `GATE_PACKET_FA.md` §4.
  - REV-0363: GitHub CI on PostgreSQL 17 green and linked.
  - REV-0364: PR 1 merged into `main`; Aio-Prog's possible unpushed work after `e9479bd` reconciled before the tag (no force-push).
- **PROVISIONAL (DEC-068 default), employer to confirm or change:** DEC-069 (a), DEC-070 (a), DEC-071 (b), DEC-072 (a), DEC-073 (a).
- **Open employer questions:** does the DXF retry need fresh MFA (recommendation: no, audited only); REV-0322 (see §7 note below).
- **Gate criterion G1 partial:** the private DXF golden test checks determinism, units and counts on 3 files (candidates 4 / 92 / 24); no engineering-approved list of expected candidates per file exists. Expected rows are asserted only on synthetic drawings. Engineering confirmation of the counts (or an approved expected list) is needed to call G1 DONE.
- **UIP-005 (page 08 at 390 px):** accepted DEC-061 exception at 90.0% (measured on 40db586). re-measured on 5cf5daa (Linux Chromium): page 08 @390 still 90.0% (UIP-005, DEC-061 exception); pages 10 and 12 @390 = 94.8% (structure sub-score only; were 95.9%/95.4% on Edge at 40db586; code unchanged) — Gate precondition REV-0382: official re-measure in Edge on Aio-Prog or employer exception. Evidence `step-8/fidelity/BASELINE.md`.
- **Note REV-0322:** DECISION_LOG has an employer answer of 2026-12-08 (DEC-062 amendment: the owner keeps no cliche-approval / package-release cell). The 03.3 and 03.7 reviews and the checklist §7 still list it as open. The employer confirms at the Gate that it is closed.
- **API docs page:** `docs/api/API_RUNTIME.md` says the admin runs the DEC-071 rule operations "from the API docs page", but no such page is served (no route found). Rule activation in production needs an HTTP client with session, CSRF and MFA step-up, or the DEC-071 (a) page.
- **Still open decisions (not blocking, refused explicitly):** DEC-065 (skiving F label → thickness), DEC-066 (watched folder), DEC-067 ("at risk").
- **Carried to staging/production:** OS-level sandbox for the DXF parse (worker of ADR-001), scheduler, break-glass, TLS/CSP/encrypted backups, artifact signing, RPO/RTO.
- **Pilot data prerequisite (DEC-008):** engineering supplies the full product type → T table before any production die code.

## 8. Rollback
- **Before production data:** `python manage.py migrate platform_core 0029_dec059_cr_open_expiry` (round trip proven in 03.2–03.7), then revert the PHASE_03 commits.
- **Refusals by design (no silent delete):** reversing 0038 is refused once a second DXF attempt exists (rehearsal E, `test_rev0362_*`); 0037 is refused once an ACTIVE rule or a linked extraction job exists (rehearsal F); 0035 is refused once a re-issue row exists. The way back with PHASE_03 data is restore from backup (`docs/ops/ROLLBACK.md` §3c, `docs/ops/BACKUP_RESTORE.md` §8).
- **03.8 fixes only:** `git revert 519913d` (no migration).

## 9. Review request
The 03.8 review covers this report, `TRACE_MAP.md`, `UAT_HOWTO_FA.md`, the Gate packet and commit 519913d. Gate decision: employer (never defaulted, DEC-068).

## 10. Next step (proposal only)
After the Gate preconditions and Gate acceptance: PHASE_04, as the employer starts it.
