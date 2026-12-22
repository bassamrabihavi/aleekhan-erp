VERDICT: REWORK
PHASE/STEP: PHASE_07 / 07.1 — Discovery & Contract (WORK AHEAD, phase not formally started)    COMMIT: a4894b5..1e48a7d (rework 1 = 3afadde, rework 1b = 1e48a7d)
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 2, 2026-12-22, cloud-vm (no PostgreSQL, ALEEKHAN_PRIVATE_DIR not set). Verdict is advisory while DEC-036 is open.

HISTORY:
- Round 1 (a4894b5): REWORK, one P1 (REV-0901), three P2 (REV-0902…0904), four P3 (REV-0905…0908).
- Round 2 (1e48a7d): REV-0901…0908 closed. The additions of rework 1b bring one new P1 (REV-0909), two P2, three P3.

ROUND 1 ISSUES:
- REV-0901 closed: tool, batch hold and lot hold are fixed blockers in DISCOVERY §8.1, INPUTS §5, packet question 2 and `start_blocker_rule`; the skill override is shown as a departure from the handoff and cannot become active by default; contract test added. The gap for lasts and tools named only by kind is stated (F-14).
- REV-0902 closed: formula with multipliers, ceiling on every operation, scrap in a live replacement cannot be reversed. Small remainder in REV-0912.
- REV-0903 closed: SCRAPPED, HOLD → SCRAPPED, attainable quantity, `short_qty`.
- REV-0904 closed: NOT_DECIDED; earned minutes null until N7-2; test added.
- REV-0905 closed: `closeWorkOrder`, `withdrawLineSplit`. REV-0906 closed: `startReworkActivity` pending N7-5. REV-0907 closed: TC/05 cited. REV-0908 closed: sha filled (new stale line: REV-0914).

CHECKS:
- R01 ✔ `git diff --stat a4894b5..HEAD`: 14 files, all PHASE_07 documents, planned part, its test and this report; nothing in control/, handoff/ or docs/api/openapi-draft.yaml.
- R02 ✔ No invented factory value in the diff; N7-5 default follows TC/03, TC/06, TC10; PHASE_08 / 09 agreements could not be checked here (other threads), three points are openly "to confirm".
- R03 ✔ (design) new tables and keys in §6 (return columns, receipt mirror, reversal unique per disposition). No DDL.
- R04 ✘ Finished-goods limit does not follow the packed quantity (REV-0909); receipts and quality units across split / merge (REV-0910); reversal race (REV-0911).
- R05 ✔ Replacement formula and proof re-derived, no error found. Reviewer simulation: see below.
- R06 ✔ Reviewer run: valid OpenAPI, 101 operations / 92 paths, 134 own schemas, 62 refusal reasons; no HTTP way to open a return batch, set a final gate or reverse a disposition.
- R07 n/a No UI.
- R08 ✔ secret_scan findings=0; `cancelReplacement` needs MFA.
- R09 ✔ Quality and finished goods act through services / events; Production writes no foreign table.
- R10 ✔ (design) receipt events once per receipt id, wrong ones to the failed queue; ordering gap REV-0911.
- R11 n/a No ops change.
- R12 ✔ Re-run: ruff pass, 786 files; mypy 493 files; planned test 25 passed; static contract set 111 passed / 1111 deselected; equal to the report. DB tests not run (no PostgreSQL).
- R13 ✔ Transfer table §17 updated (C-01…30, INV-01…18). Report text: REV-0914.
- R14 n/a Left to the employer at Gate time.

REVIEWER SIMULATION (throw-away, not kept; synthetic graph body ×1, handle ×2 → assembly → final gate → packing; order 10; 6 000 random runs of up to 140 steps with output, scrap, undo, QC decisions and their reversal, rework, replacement, split, merge, receipt, customer return):
- Held in every run: edge rule and ceiling after a merge, packed good ≤ order, planned quantity conserved by split and merge, a return batch never above its opened units.
- Broken with the written rules: finished goods above packed good units (518 runs, REV-0909); finished goods above the batch's QC-released quantity (26 runs, after a split, REV-0910).
- With "receipt ≤ good of the last operation" and "no split or merge of units at the final gate": no break in 6 000 runs.
- Limits: the per-submission receipt limit and asynchronous events were not simulated, they were checked by argument.

ISSUES:
- REV-0909 [P1] docs/discovery/PHASE_07_DISCOVERY.md §7.6 P07-INV-16, §8 (QC_RELEASED → FG_RECEIVED, order CLOSED), §15 Finished goods; contract `finished_goods_rule`, `fg_received_qty` — packing may follow the final gate, but finished goods are limited by the gate's QC_RELEASED, not by what packing finished. — repro: plan 10, gate releases 10, packing spoils 1, replacement of 1 approved, gate releases 11 in total, packed good = 10: every P07 invariant holds and 11 units may be received, one of them scrapped and above the plan. Without the replacement: 9 packed, 10 released, so "received = released" never becomes true, the batch never reaches FG_RECEIVED and `closeWorkOrder` is refused for ever. The batch also counts as QC_RELEASED, and the order as COMPLETED, before packing is done. — expected fix: limit receipts by the good output of the last operation (equal to QC_RELEASED when the gate is last), use the same quantity for FG_RECEIVED, completion and closing, refuse undo of packing below the received quantity, and tell PHASE_09. — regression test required: 07.3 property and state tests with an operation after the final gate, scrap there with and without replacement; contract test on the rule text.
- REV-0910 [P2] docs/discovery/PHASE_07_DISCOVERY.md §7.3 (split / merge), §15; phase-07.yaml `SplitBatchRequest`, `MergeBatchesRequest` — no rule for units that Quality or finished goods already refer to. (a) Split after a receipt: 10 released, 5 received, 8 split out leaves the source with 2 released and 5 received, against P07-INV-16. (b) Merge after a receipt: receipts stay on the MERGED batch, the target can never have "all released units received", so it cannot close; the per-submission limit does stop a double receipt. (c) Merge excludes only undecided units; held units and open rework keep a submission of the old batch, and a later disposition has no defined target. — expected fix: refuse split and merge when units at the final gate, held or in rework, or a receipt, are involved, or define how submission, rework order and receipts move. — regression test required: 07.3 property test with these steps; refusal reason in the contract test.
- REV-0911 [P2] docs/discovery/PHASE_07_DISCOVERY.md §15 `reverse_quality_disposition` — `DISPOSITION_GOODS_RECEIVED` is checked on the receipt mirror, which is filled by an asynchronous event. — repro: PHASE_09 confirms a receipt; before Production consumes the event Quality reverses the release; the mirror is empty, so it is allowed; then the event is refused as above the released quantity. The goods are in the store without a quality release. — expected fix: check the PHASE_09 receipt in the same transaction under a shared lock, or let the receipt call a Production service synchronously; agree it with PHASE_08 / 09. — regression test required: concurrency test receipt against reversal, both orders.
- REV-0912 [P3] docs/api/planned/phase-07.yaml `ReplacementAllowance` against DISCOVERY §7.3 — the schema rounds up per request, the rule rounds up the total K(s). Two approvals of 1 handle give 1 + 1 = 2 strips by the schema and 1 by the rule. — expected fix: say that the request shows its increment to the total. Also say which value counts after a merge (sum of allowances, or recalculated from the merged K). — regression test: two requests on one operation in 07.3.
- REV-0913 [P3] docs/discovery/PHASE_07_DISCOVERY.md §7.3 / §15 — `reverseProductionEntry` is not said to refuse SPLIT_*, MERGE_* and RETURN_IN entries; undoing one of them alone changes units without `planned` or the partner entry. Splitting out the whole planned quantity leaves a source with planned 0, which the attainable rule calls SCRAPPED although nothing was scrapped. — expected fix: name both cases. — regression test: refusal per ledger kind in 07.3.
- REV-0914 [P3] reports/phase-07/step-1/REPORT.md §12 "Not committed yet" (it is 1e48a7d); header and REPORT.json name only a4894b5. — expected fix: update with the next change. — regression test: none.
- Note (not a defect): `is_final_gate`, `returned_qty`, the release-to-disposition link and the missing way to take back a wrong return batch wait for PHASE_08 / 09, as the report says.

EMPLOYER ATTENTION:
- فاز ۷ رسماً شروع نشده است و شروع آن فرمان شما را می‌خواهد. این گام فقط پیش‌کار سندی است.
- سؤال N7-5 اصلاح شد و قابل پرسیدن است: نفر بدون ثبت مهارت کار را شروع نکند (پیشنهاد)، یا سرپرست تا تاریخ معین به نام خودش تأیید کند.
- سؤال N7-4 (برش دوباره) هم قابل پرسیدن است. تصمیم‌های N7-1 تا N7-13 هنوز شماره رسمی ندارند.
- ایراد اصلی این دور (REV-0909) فنی است و تصمیمی از شما نمی‌خواهد.
