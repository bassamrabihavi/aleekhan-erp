VERDICT: PASS
PHASE/STEP: PHASE_06 / 06.8 (Report & Review), review round 2, after rework 1 (REV-1100, REV-1101, REV-1102)
COMMIT: baed6a4 (reports); code candidate 887d637; reviewed head d2fde6a (IN_REVIEW commit, adds only control/ + reports/)
REVIEWER: aleekhan-reviewer (independent, fresh context), cloud-vm, 2026-12-24; ALEEKHAN_PRIVATE_DIR not set

Reviewer re-runs on a clean detached worktree of d2fde6a (`git worktree add --detach /tmp/rev068r2wt d2fde6a`,
`PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres`, `bash tools/ci_local.sh <out> <stage>`):
- `git rev-parse 887d637:<dir>` == `d2fde6a:<dir>` for backend, frontend, docs, tools (d9cec76…, 20a630f…, da9b394…, dc63a75…):
  the code is identical. Only control/ changed after 887d637 (DEC-155/156 PROVISIONAL). Round 1 showed that a control/
  delta can break tests, so the unit stage was re-run on d2fde6a itself.

| Stage | Result (reviewer run) | Evidence |
|---|---|---|
| lint | PASS | /tmp/rev068r2fe/01_lint.log |
| type | PASS | /tmp/rev068r2fe/02_type.log |
| unit | PASS: 3486 passed, 8 skipped (private golden / clamd), 26 deselected, 1:22:02, worktree 0/0 at d2fde6a | /tmp/rev068r2ci/04_unit.log, summary.md |
| contract | PASS: OpenAPI 3.1.0 valid, 0.21.0-draft, 471 paths / 576 ops; 20 passed | /tmp/rev068r2ct/06_contract.log |
| frontend (Node 24.22.3) | PASS: npm ci, lint, typecheck, vitest 19 files / 229 tests, build | /tmp/rev068r2fe2/08_frontend.log |
| migration, authz, e2e, perf, security, ops, artifacts, fidelity | not re-run by the reviewer. The rework does not touch migrations, models, permissions, or runtime code paths (see R03/R06). I read the implementer's ci_final logs: summary.tsv 13/13 PASS, unit started 16:01:28Z after the 887d637 commit at 16:00:51Z, artifacts "commit 887d637…, modified tracked files: 0", e2e 68 + 1 passed, fidelity_final_887 rc=0 with a clean tree | reports/phase-06/step-8/logs/ci_final/*, fidelity_final_887/* |

CHECKS:
- R01 ✔ Rework scope is REV-1100..1102 only. Backend non-test diff f09b305..887d637 = docstrings / comments + `CONTRACT_VERSION` 0.20.0→0.21.0-draft (git diff, reviewer). Frontend = labels / CLOSED5 reason text + new guard test. REV-1101 (PHASE_05 page-3 carry-over from 38cac85) is now listed with origin and test in REPORT.md:44-52.
- R02 ✔ The new wording matches the register. DECISION_LOG.md:579-580 says DEC-034 "(holidays/overtime part)" is approved and "DEC-014 FastTrack limit and freeze period … still OPEN". DECISION_LOG.csv:276 says "overtime not counted until its rule is given". The docstrings mark DEC-013/084/085/086/089 APPROVED, and the CSV shows APPROVED for each (reviewer grep). The WHAT_IF-only FastTrack text matches fasttrack.py:6,44.
- R03 ✔ No migration or model change in the rework. makemigrations --check is clean (logs/rw1_makemigrations_check.log; unit run green on d2fde6a).
- R04 ✔ No serial / stock / ledger code changed. The round-1 R04 evidence (gaps.py allocate_receipt locks) still applies.
- R05 ✔ The approved decisions now carry `x-aleekhan-decided-by`. `grep x-aleekhan-provisional-by` in openapi-draft.yaml gives only convention / changelog prose (lines 206, 261, 311, 329, 358, 362) and no marker key. `approveFastTrackRequest` still answers 409 RULE_NOT_APPROVED for the open DEC-014 part (test_api_phase05_flows.py:1074-1075). The status JSON and the CSV agree for DEC-013/014/015/016/017/034/084-091/094-098/101/106 (all APPROVED) and DEC-144/155/156 (PROVISIONAL) (reviewer script).
- R06 ✔ No permission, matrix or route change (diff). The REV-1100 contract test that failed in round 1 is green in the reviewer's unit run (test_api_phase05_contract.py inside 3486 passed).
- R07 ✔ UI change is text only. CalendarsPage.tsx no longer says «DEC-034 موقت». Page 31 / SchedulePage / CLOSED5 name «بخش باز DEC-014». Reviewer vitest 229 passed, including decisions.approved.test.ts. Implementer fidelity on 887d637: 30 pages × 4 widths, all ≥ 95, rc=0 (fidelity_final_887/BASELINE.md, header "Working tree: clean"); not re-run by the reviewer.
- R08 ✔ Reviewer grep of `git diff f09b305 d2fde6a` added lines for home paths, passwords, e-mails and phone patterns finds only fidelity IoU floats. Security stage on 887d637: findings 0 (ci_final/11_security.log, read).
- R09 ✔ No module boundary change (diff is docs / labels / tests).
- R10 ✔ No import / hashing / raw-cell change in the rework.
- R11 ✔ (read, not re-run) ci_final/12_ops.log: roles 292/0, backup drill PASS, rollback rehearsal PASS on 887d637.
- R12 ✔ The CI evidence now names one commit. ci_final on 887d637 is 13/13 (summary.tsv; /tmp/ciJ1 and /tmp/ciJ2 summary.md "Commit 887d6371…, 0 modified tracked file(s)"). The reviewer reproduced lint / type / unit / contract / frontend on d2fde6a with the same code trees. The regression guards exist and were mutation-checked: test_api_contract.py:235 (whole document, register-driven), :249 (text), frontend/src/decisions.approved.test.ts; logs/rw1_regression_mutation.log, rw1_vitest_mutation.log. REV-1102 is resolved.
- R13 ✔ REPORT.md §7, GATE_PACKET_FA.md:4,9 and the header now state the true status. The open parts (DEC-014 limit / freeze, DEC-088 values, DEC-034 overtime) are named as open. DEC-144/155/156 are listed as PROVISIONAL defaults from other phases. REPORT.json passes `json.tool` (reviewer).
- R14 n/a Left to the employer at Gate time. DEC-152 moves the employer's hands-on UAT to the pilot. REPORT.md §6 correctly says Claude's e2e is not employer UAT.

ISSUES:
- REV-1100 [P1] RESOLVED. Markers moved to decided-by (0.21.0-draft). Cross-document guard tests added. Unit green on d2fde6a (reviewer run).
- REV-1101 [P3] RESOLVED. Listed in REPORT.md:44-52 with origin 6c0582fa / REV-1058 and its vitest.
- REV-1102 [P3] RESOLVED. Full CI on one sha (887d637). Reviewer re-ran the code-relevant stages on the head d2fde6a.
- REV-1110 [P3] backend/platform_core/tests/test_api_contract.py:241 — `assert markers == []` is a hard snapshot. A future legitimate PROVISIONAL default (DEC-068) put into the contract will fail this test even though the register check above it passes. Repro: add any `x-aleekhan-provisional-by: [DEC-155]` marker. Expected fix (non-blocking): drop or scope the hard-coded emptiness assertion when the next provisional marker is introduced. Regression test: the existing register-driven `bad == []` check is enough.
- REV-1111 [P3] control/PROJECT_STATUS.json vs control/decisions/DECISION_LOG.csv — DEC-023 is OPEN in the status file but PARTIAL in the CSV (last row). Not introduced by this step and not used by PHASE_06. The new tests read the CSV as the register, so the two sources should be reconciled through status.py. No code test is required. Fix it in the next control update.

EMPLOYER ATTENTION:
- اصلاح فنی انجام شد: پنج تصمیمی که تأیید کرده بودید (DEC-014، 034، 087، 090، 091) دیگر در قرارداد API و صفحه‌ها «موقت» نوشته نمی‌شوند. همه آزمون‌ها روی نسخه نهایی سبز است. تصمیم تازه‌ای لازم نیست.
- بخش‌هایی که هنوز باز است و جواب شما را می‌خواهد: سقف و دوره فریز مسیر سریع (DEC-014). تا وقتی تعیین نشود، تأیید مسیر سریع بسته می‌ماند. مقدار پارامترهای DEC-088 و قاعده اضافه‌کاری (DEC-034) هم هنوز باز است.
- مالک (شما) تأییدکنندهٔ «مانده افتتاحیه» است (استثنای DEC-056). هنگام پذیرش Gate این را آگاهانه تأیید کنید (DEC-003).
- پذیرش Gate فاز ۶ فقط با خود شماست و پیش‌فرض ۲ ساعته شامل آن نمی‌شود. آزمون دستی طبق DEC-152 به پایلوت منتقل شده است.
