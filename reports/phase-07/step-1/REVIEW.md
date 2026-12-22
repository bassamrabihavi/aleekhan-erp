VERDICT: REWORK
PHASE/STEP: PHASE_07 / 07.1 — Discovery & Contract (WORK AHEAD, phase not formally started)    COMMIT: a4894b5
REVIEWER: aleekhan-reviewer (independent, read-only on code), 2026-12-22, cloud-vm (no PostgreSQL, ALEEKHAN_PRIVATE_DIR not set). Verdict is advisory while DEC-036 is open.

CHECKS:
- R01 ✔ `git show --stat a4894b5`: 14 new files only (3 in docs/discovery, docs/api/planned/phase-07.yaml, 1 test, reports/phase-07). No control/, handoff/, openapi-draft.yaml, CONTRACT_VERSION, register, migration, model or screen. "NOT formally started" stated in REPORT l.10, DISCOVERY l.3, INPUTS l.3, packet l.3, contract `info.summary`.
- R02 ✘ No invented factory number, station, reason or person found (13 facts asked, INPUTS §16); shift figures match DECISION_LOG.md l.502-504; DEC-012/092/093 citations match DEC-084_PHASE05_PACKET.md l.109-128. But the P0 start-condition question N7-5 leaves out documented blocking conditions: REV-0901.
- R03 ✔ (design) §6 keys/checks and P07-INV-01…14; append-only ledger, non-negative buckets, permanent unique keys. No DDL. Gaps REV-0902, REV-0903.
- R04 ✔ (design) IdempotencyKey on every mutation and If-Match on actions (contract test; reviewer mutation "drop IdempotencyKey" is caught); Production writes no stock; undo is a REVERSAL entry. Gap REV-0902.
- R05 ✘ Input rule §7.2 and its worked example recomputed: correct. Replacement rule §7.3 is wrong/incomplete (REV-0902); earned minutes readable while N7-2 is open (REV-0904). No golden test, stated honestly (F-9).
- R06 ✔ Reviewer run: part valid 3.1.0, 98 operations / 89 paths, 131 own + 10 shared schemas, 44 permissions, 46 refusal reasons; no collision with the shared contract.
- R07 n/a No UI. Binding of pages 21/22/23/28/48/51 in DISCOVERY §10; mockup sign-off open, missing 21_28 assets confirmed.
- R08 ✔ `tools/secret_scan.py` findings=0; no home path, password or e-mail in the new docs/logs. Session on every operation; public board without personal field (reviewer mutation "member_id on board" is caught).
- R09 ✔ Warehouse, Planning, Engineering, Identity and Quality changes are proposals to their owners (§15, §18), none made.
- R10 n/a No integration code; consumer needs listed (P07-C-11, C-14).
- R11 n/a No ops change; audit-lock load noted (P07-R-05).
- R12 ✔ Re-run: ruff check pass, format 785 files, mypy 493 files, planned test 19 passed, static contract set 105 passed / 1111 deselected; all equal to the report. 5 of 5 reviewer mutations caught. DB tests not run (no PostgreSQL), disclosed; no DB code in this step.
- R13 ✔ Shared registers and CHANGELOG deliberately not touched; transfer table in DISCOVERY §17. To be done at integration.
- R14 n/a Left to the employer at Gate time.

ISSUES:
- REV-0901 [P1] docs/discovery/PHASE_07_DECISION_INPUTS.md §5 l.61-72; PHASE_07_DECISION_PACKET_DRAFT.md question 2; docs/api/planned/phase-07.yaml `refusal_reasons` — N7-5 omits documented start blockers and hides a conflict with the handoff.
  (1) Tool: TC/03 «شرایط خاص» says a missing last/blade/cliche/press, material shortage or QA hold BLOCKS the operation even when the person is ready. No option mentions tools and no refusal reason exists; page 23 shows the tool "read only".
  (2) QA hold: TC13, quoted in the Facts and in DISCOVERY §1, blocks a held batch. Option (a) lists only "order on hold", and only WORK_ORDER_ON_HOLD exists; a held batch, or an accepted lot put on hold after issue, is not covered.
  (3) Skill: option (a) lets a supervisor override a missing skill record. TC/03 (ResourceEligibility) and TC/06 (qualification and safety limits not bypassed) say otherwise; the packet does not tell the employer.
  Why P1: this is a P0 question whose option (a) becomes active after 2 h (DEC-068), so the omission would become the rule. — repro: `grep -n "TOOL\|HOLD" docs/api/planned/phase-07.yaml` gives only bucket/ledger kinds and WORK_ORDER_ON_HOLD. — expected fix: add tool availability and quality hold (batch and lot) to the stop list, both documents and the refusal reasons; record the skill conflict in §3 and state it in plain Persian in the packet, separating "no record" from "expired / not qualified"; if tool readiness cannot be read yet, say so. — regression test required: contract test that the refusal reasons include the tool, batch-hold and lot-hold blockers.
- REV-0902 [P2] docs/discovery/PHASE_07_DISCOVERY.md §7.3 (and `ReplacementRequest` description) — replacement arithmetic.
  (a) No unit conversion: with the document's own example, scrapping 1 assembled bag and adding k = 1 to each first operation allows 1 body and 1 handle, but 2 handles are needed, so the replacement can never be finished. In the opposite case (one strip cut into 2 handles, 1 handle scrapped) k = 1 strip gives 2 handles.
  (b) Reversing a scrap entry already used by an approved replacement is not refused: planned 10, scrap 1, replace 1, reverse the scrap, make the replacement = 11 good, so "good output never exceeds the plan" does not follow from this rule. — expected fix: formula with m(first)/m(scrapped), rounding rule, and refusal of (or compensation for) reversing a scrap in a live replacement, with a refusal reason. — regression test required: property test in 07.3 with multipliers ≠ 1 and scrap reversal; the new refusal reason in the contract test.
- REV-0903 [P2] docs/discovery/PHASE_07_DISCOVERY.md §8 — a batch whose units are all scrapped has no state: QC_PENDING/HOLD lead only to QC_RELEASED, REWORK or HOLD, and a work order completes only when every batch is QC_RELEASED, FG_RECEIVED, MERGED or CANCELLED. Such an order can never complete although SCRAP is a valid disposition. — expected fix: define the terminal outcome for zero live units, and HOLD → scrap. — regression test required: 07.3 state test "all units scrapped".
- REV-0904 [P2] docs/api/planned/phase-07.yaml `LineBoardRow.earned_standard_person_min` (operation `getLineBoard`) — earned minutes are SWU before division by 60 and depend on the credit policy of N7-2, but `getLineBoard` is not pending on N7-2 and `StandardState` has no "not decided" value. Once a standard is published, page 22 shows a credit nobody approved; DISCOVERY §10 says this figure is blocked. — expected fix: null with a NOT_DECIDED state while N7-2 is open (or remove the field). — regression test required: no earned field readable without an N7-2 state.
- REV-0905 [P3] docs/discovery/PHASE_07_DISCOVERY.md §8 / phase-07.yaml — states without a command: line split WITHDRAWN and work order CLOSED; no trigger is documented. — expected fix: add the operation, or name the trigger, or drop the state. — regression test: optional.
- REV-0906 [P3] docs/api/planned/phase-07.yaml `startReworkActivity` — same request body as `startOperation` but neither pending on N7-5 nor said to follow the start conditions (machine down, order on hold). — expected fix: state that the same blockers apply and mark it pending. — regression test: REQUIRED_PENDING entry.
- REV-0907 [P3] docs/discovery/PHASE_07_DECISION_INPUTS.md §9 — says (a) departs from ROLES but omits TC/05 «ماتریس حداقل مجوز», which gives the line supervisor individual figures for his own line. The restrictive default (b) stays right; the employer should see both sources. — expected fix: cite it. — regression test: none.
- REV-0908 [P3] reports/phase-07/step-1/REPORT.json `commit_sha` = "PENDING"; REPORT.md has the sha only in an uncommitted change. — expected fix: fill and commit both. — regression test: none.

EMPLOYER ATTENTION:
- فاز ۷ رسماً شروع نشده است؛ این گام فقط پیش‌کار سندی است و شروع آن فرمان شما را می‌خواهد.
- سؤال «شرط‌های شروع کار» (N7-5) تا اصلاح REV-0901 پرسیده نشود؛ باید نبود قالب/تیغه، توقف کیفی و نداشتن مهارت هم روشن در آن بیاید.
- بقیه تصمیم‌های P0 (N7-1 تا N7-4، N7-6 و N7-7) هنوز باز هستند و هنوز شماره رسمی ندارند. N7-4 بعد از اصلاح REV-0902 پرسیده شود.
