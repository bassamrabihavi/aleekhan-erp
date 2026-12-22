VERDICT: PASS
PHASE/STEP: PHASE_07 / 07.1 — Discovery & Contract (WORK AHEAD, phase not formally started)    COMMIT: 42cdc72 (rework 2; full range a4894b5..42cdc72)
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 3, 2026-12-22, cloud-vm (no PostgreSQL, ALEEKHAN_PRIVATE_DIR not set).
MEANING: the documents and the planned contract are good enough to build on. It does not start PHASE_07, approve a decision or open a Gate. No P0/P1 is open. One P2 (REV-0915) and five P3 are open; REV-0915 must be settled before the quantity engine of 07.3 is written.

HISTORY:
- Round 1 (a4894b5): REWORK. One P1 (REV-0901), three P2 (REV-0902…0904), four P3 (REV-0905…0908). All closed in 3afadde.
- Round 2 (1e48a7d): REWORK. One P1 (REV-0909), two P2 (REV-0910, 0911), three P3 (REV-0912…0914). All closed in 42cdc72.
- Correction: rounds 1 and 2 called the verdict "advisory while DEC-036 is open". That was wrong: DEC-036 is APPROVED since 2026-11-03 (`control/decisions/DECISION_LOG.csv` l.9, PROJECT_STATUS.json). The verdicts themselves do not change.

ROUND 2 ISSUES:
- REV-0909 closed: finished = min(released at the final gate, good output of the last operation) is used for receipts, FG_RECEIVED, completion and closing (§8, P07-INV-16); undo or scrap below the received quantity gives GOODS_ALREADY_RECEIVED. A special case remains: REV-0915.
- REV-0910 closed: split and merge refuse units at the final gate, on hold, undecided or in rework, and any net receipt (§7.3.1).
- REV-0911 closed: receipts are booked synchronously in PHASE_09's transaction under the same batch lock as `reverse_quality_disposition` (§15).
- REV-0912 closed: one allowance per operation from cumulative totals; a request shows its increment; computed again after a merge.
- REV-0913 closed: reversible kinds listed (§7.3.2), ENTRY_NOT_REVERSIBLE, SPLIT_TAKES_WHOLE_BATCH.
- REV-0914 closed: commits named in REPORT.md and REPORT.json.

CHECKS:
- R01 ✔ `git diff --stat 1e48a7d..HEAD`: PHASE_07 documents, planned part, its test, this report, and one new file in control/decisions/ written by the orchestrator (its role). handoff/, PROJECT_STATUS.json, the shared openapi-draft.yaml and CONTRACT_VERSION untouched.
- R02 ✔ No invented factory value. N7-1 is labelled PROVISIONAL everywhere, "a later employer answer wins". See DECISION RECORD.
- R03 ✔ (design) `production_fg_receipt` with unique receipt and reversal ids, limits per batch and submission by trigger; source_kind / source_id bound to the batch kind. No DDL.
- R04 ✔ (design) one lock and one transaction for receipt, reversal and posting. Lock wording for returned goods and two-batch operations: REV-0916.
- R05 ✔ Replacement rounding re-derived independently: see QUANTITY RULES. Limit in REV-0915.
- R06 ✔ Valid part, 101 operations / 92 paths, 74 refusal reasons; the new services have no HTTP operation.
- R07 n/a No UI.
- R08 ✔ secret_scan findings=0; no personal data in the new files.
- R09 ✔ PHASE_08 / 09 act only through services; Production writes no foreign table.
- R10 ✔ (design) events are for other readers only; receipts no longer depend on event order.
- R11 n/a No ops change.
- R12 ✔ Re-run: ruff pass, 786 files; mypy 493 files; planned test 26 passed; static contract set 112 passed / 1111 deselected; equal to the report. DB tests not run (no PostgreSQL), disclosed.
- R13 ✔ Transfer table §17 present. Report text: REV-0919.
- R14 n/a Left to the employer at Gate time.

QUANTITY RULES (reviewer):
- Stepwise allowance: with everything replaced, the intake an operation needs is `scrap(o) + max over successors ⌈need(s) × m(o) / m(s)⌉`, starting from plan at the last operation. Writing `need(s) = plan × m(s) + allowance(s)`, the plan part leaves the rounding exactly, so `need(o) = plan × m(o) + allowance(o)`. The rule gives exactly what is needed.
- Own check, 20 000 random routes with multipliers 1–4 and random scrap: plan reached in all; lowering any one non-zero allowance by 1 made it unreachable in all.
- The implementer's model was read and re-run with 200 runs per graph: 0 broken, plan reached and order closable in all. It covers split, merge, rework, reversal, receipts and goods sent back; not concurrency, line splits or offline (stated there).
- RECEIPT_GOODS_SENT_BACK is right: net receipts after a reversal must still cover the units already sent back; the model breaks P07-INV-17 without it.

DECISION RECORD (control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md, N7-1):
- Agrees with DEC-068: asked 17:23, recorded 19:31 UTC = 2 h 08 min; the packet with the recommendation was committed before (a4894b5, 16:57); option (a) is the recommended one, is marked safe as PROVISIONAL, is reversible (nothing seeded) and is not on the never-defaulted list. It is named in REPORT.md §7 and says a Gate needs APPROVED. The rights in §9 did not change after the card.
- Deviates in one point: REV-0917.
- Not evidenced: that the card was sent at 17:23 and stayed unanswered. The repository holds only the orchestrator's own entry.

ISSUES:
- REV-0915 [P2] docs/discovery/PHASE_07_DISCOVERY.md §7.2 ("two operations on the same part may each use its full output"), §7.3 (max over successors), §8 (finished = smallest of several last operations) — the figures are right when parallel operations work on different parts, not when they work on the same physical unit. — repro: gate → pack and gate → tag on the same 10 bags; bag A is spoiled at pack, bag B at tag. The rules say finished = min(9, 9) = 9, but only 8 bags are whole, so 9 may be received. With both replaced, max gives 1 new bag where 2 are needed. The same holds for two parallel operations on one part before an assembly. The model has this graph but counts numbers, not units, so it cannot see it. Not P1: it needs parallel work on one unit, and PHASE_09 counts physically. — expected fix: before 07.3, either refuse such routes at work-order release (same part on parallel branches), or treat scrap on one branch as scrap of the unit on all of them (sum instead of max, joint scrap in finished and attainable). — regression test required: unit-level property test with parallel operations on one part, with and without replacement.
- REV-0916 [P3] docs/discovery/PHASE_07_DISCOVERY.md §15 `open_returned_goods_rework`, §7.3.1 — not stated that the service locks the source batch; otherwise it can pass `reverse_fg_receipt` or a second call and break P07-INV-17. Merge and other two-batch steps need a fixed lock order (by id). — expected fix: state both. — regression test required: concurrency test in 07.3, opening against receipt reversal, and two openings.
- REV-0917 [P3] control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md — CLAUDE.md requires a DEC-068 default in `DECISION_LOG.md/.csv`. The reason for a separate file (shared ids in parallel phases) is sound and written down, but whoever reads only the log or `status.py brief` does not see that N7-1 is applied. — expected fix: a line in DECISION_LOG that points to this file, or register the ids now; keep it in every report until then. — regression test: none.
- REV-0918 [P3] docs/discovery/PHASE_07_DISCOVERY.md §7.3.2 — a CLOSED work order refuses a disposition reversal (WORK_ORDER_CLOSED), but nothing says so for `reverseProductionEntry`, output, scrap or a replacement request; undoing scrap there would raise the attainable quantity of an order whose shortage was accepted. — expected fix: extend the refusal to all postings on STANDARD batches of a CLOSED order. — regression test required: 07.3 state test.
- REV-0919 [P3] stale text: REPORT.md §2 and REPORT.json say control/ was not touched; REPORT.md §10 lists N7-1 as still to be asked; the packet header says nothing was asked yet while the next lines say N7-1 was. — expected fix: correct with the next change. — regression test: none.
- REV-0920 [P3] docs/api/planned/phase-07.yaml `CalibrationState` — "latest by calibrated_on" gives no answer for a PASS and a FAIL on the same day. — expected fix: a tie rule (FAIL wins, or the later record). — regression test required: 07.3 test for the same date.

CARRY FORWARD: REV-0915 to the start of 07.3 design, before engine code. REV-0916, 0918 and 0920 to 07.3. REV-0917 and 0919 with the next commit. Three points still wait for PHASE_08 / 09: name of the release read service, taking back a wrong returned-goods batch, product hold after release.

EMPLOYER ATTENTION:
- فاز ۷ رسماً شروع نشده است و شروع آن فرمان شما را می‌خواهد. قبول این گام فقط یعنی سندها آماده‌اند.
- دسترسی‌ها (N7-1): چون طبق ثبت هماهنگ‌کننده در دو ساعت جوابی نیامد، گزینه «الف» موقت اعمال شده است. هر وقت جواب بدهید، جواب شما جای آن را می‌گیرد؛ برای پذیرش فاز، تأیید خود شما لازم است.
- تصمیم‌های N7-2 تا N7-7 (P0) هنوز باز هستند و باید یکی‌یکی از شما پرسیده شوند.
