VERDICT: PASS (R2; advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.1 — Discovery & Contract    COMMIT: 67339e5 (report sha e046faa; reviewed before: 25fd8dd)
REVIEWER: aleekhan-reviewer (independent, read-only), R2, 2026-12-22, detached worktree at e046faa (ALEEKHAN_PRIVATE_DIR not set)

The P1 is fixed and no P0 / P1 remains. Two new P2 (REV-1208, REV-1209) are faults in the permit design. Both refuse too much, never too little, so nothing wrong can ship. Settle them before the 08.2 permit table and triggers are written.

R1 ISSUES:
- REV-1201 [P1] FIXED. One match rule for release, pick and dispatch (DISCOVERY §4.2a, P08-INV-12, `permit_match_rule`): kind GRADE_DIFFERENCE, exactly the accepted grade, the order's required grade, serial, unit, revision, window; a missing fact refuses. Grades are compulsory for a grade permit and forbidden for other kinds; a revision is compulsory for every permit; CHECKs in §5. I removed 7 of the 10 conditions one at a time and the create-schema conditions: every edit fails a test. The implementer's script covers the other 3.
- REV-1202 [P2] FIXED (as part of proposal N8-6). A failed action is answered by an action that names it; an APPROVED action can be cancelled by a second person; P08-INV-26 needs at least one EFFECTIVE action. I walked these paths and found no dead end: fail then answer, fail twice then answer, answer cancelled, only action cancelled. A test pins them; setting `minimum_effective` to 0 fails it.
- REV-1203 [P3] FIXED. Nine inspection operations are WAITS_PHASE_06; 62 / 11 / 17 / 7 and 52 without an open gate, confirmed by my run.
- REV-1204 [P3] FIXED. `getSamplePlanRevision` and `updateSamplePlanRevision` exist, the latter with If-Match and Idempotency-Key.
- REV-1205 [P3] FIXED. `git show 7c98ab2` (origin/claude/project-thread-gezt1z) logs DEC-019 Q1 (16:46 UTC) and Q2 (17:30 UTC). The remote branch of this phase contains that commit too.
- REV-1206 [P3] FIXED. "AGREED" now cites a place in the other text; the rest says "agreed in messages, not yet in their text". Checked against 1e48a7d and 4c0d715: `is_final_gate`, reversal, FAILED, INV-09-11, -12, -13 are there. PHASE_09 has since written the re-inspection request and `fg.stock.issued_blocked` into its text (d4eea7c).
- REV-1207 [P3] FIXED. Both scripts are in `logs/`, read the other drafts from git at fixed commits, and ran here with the reported results.

CHECKS:
- R01 ✔ `git diff --stat 25fd8dd HEAD`: only the PHASE_08 documents, contract, test file, report and logs. No migration, model, view, UI or status change.
- R02 ✔ The four product grades and their order come from the employer's card of 17:30 UTC (in the decision log, 7c98ab2). The material list stays OPEN and `approveQualityGrade` refuses it; removing that gate or swapping the order fails a test. No criterion, defect code, sample size or tolerance was added. Q3 is marked asked and not applied.
- R03 ✔ Design only. CHECKs for permit grades and revision, partial UNIQUE for superseding actions, `disposition_id` link on release records (§5). Open points: REV-1208, REV-1209.
- R04 ✔ (design) Lock order batch → QC release → balance (P08-INV-27) matches PHASE_09 INV-09-13; for PHASE_07 it is honestly marked as not yet in its text.
- R05 ✔ 7 operations blocked by DEC-019, 1 conditionally, 18 waiting for an N8 proposal, each pinned by a test. Golden fixtures wait for Q3 and N8-3.
- R06 ✔ OpenAPI 3.1.0 valid; 97 operations / 78 paths / 59 writes, 41 permissions (16 MFA); trial merge valid with 667 operations; no collision with the PHASE_07 / 09 / 11 drafts. The three new operations carry permission, and the two writes If-Match and Idempotency-Key.
- R07 n/a No UI.
- R08 ✔ `python3 tools/secret_scan.py`: findings=0, PASS. Cancelling an approved action needs MFA and a person who is neither owner nor planner.
- R09 ✔ No warehouse table or production ledger write; returned and blocked goods go through the PHASE_07 service.
- R10 n/a No integration code.
- R11 n/a No operational change.
- R12 ✔ Reproduced: ruff pass, format 493 files; mypy 493 files, no issue; new test file 29 passed; static contract set 115 passed, 1111 deselected; the implementer's 12 mutations and my own 11 are all caught. Database tests, migration round trip and Playwright not run: nothing of that kind changed.
- R13 ✔ Counts and labels agree across discovery, inputs, packet and contract. One leftover in the report: REV-1210.
- R14 n/a Left to the employer at Gate time.

NEW ISSUES:
- REV-1208 [P2] docs/discovery/PHASE_08_DISCOVERY.md:357 (§6.8) against §4.2a and P08-C-35 — the match rule needs state APPROVED, and EXHAUSTED is an end state. When a dispatch uses the whole permit it becomes EXHAUSTED; `reverseDispatch` gives the quantity back, but nothing returns the permit to APPROVED, so the same goods cannot be sent again. — repro: permit for 10, dispatch 10, reverse the dispatch, dispatch again: open quantity 10, state EXHAUSTED, refused. — expected fix: add EXHAUSTED → APPROVED on give-back while the permit is neither expired nor revoked, or derive "exhausted" from the open quantity instead of storing it. — regression test required: this path in 08.3; now a contract assertion on the permit transitions.
- REV-1209 [P2] docs/discovery/PHASE_08_DISCOVERY.md:202 (§4.2a, last condition) against P08-INV-20 (l.306) — at release the open quantity is "quantity − used + given back − already released", so goods that were released and then dispatched are subtracted twice. P08-INV-20 subtracts them once. — repro: permit for 20, release 10, dispatch 10, release 10 more: §4.2a gives 20 − 10 − 10 = 0 and refuses; P08-INV-20 gives 10 + 10 ≤ 20 and allows. — expected fix: one formula. At release: quantity − Σ non-withdrawn releases that rely on the permit; at dispatch: quantity − used + given back. Also say how a release is assigned when several permits match. — regression test required: the example above in the 08.3 rule table.
- REV-1210 [P3] reports/phase-08/step-1/REPORT.md:7 — the rework sha still reads "PENDING", while REPORT.json has 67339e5. — repro: `grep PENDING reports/phase-08/step-1/REPORT.md`. — expected fix: write 67339e5. — regression test required: none.
- REV-1211 [P3] phase-08.yaml `decideBlockedGoods`; DISCOVERY P08-C-40 — the refusal for REWORK was removed and the conflict is called CLOSED, although the PHASE_07 text (1e48a7d) still has only `open_customer_return_rework`. The label says so and the operation waits for PHASE_07 and PHASE_09, so nothing can run today. — repro: `git show 1e48a7d:docs/discovery/PHASE_07_DISCOVERY.md`, l.590. — expected fix: before building it, confirm the service is in the reviewed PHASE_07 text; otherwise restore the refusal. — regression test required: contract test against the real service in 08.6.

Open P0 decisions (DEC-019 Q3–Q7 and the material list, N8-1, N8-2, N8-3, N8-5) block use and the Gate, not this document step. This PASS is neither a phase start nor a Gate acceptance.

EMPLOYER ATTENTION:
- معیار هر گرید چطور دسته‌بندی شود؟ این سؤال پرسیده شده و منتظر پاسخ شماست. خود معیارها را فقط کارخانه می‌دهد.
- فهرست گرید مواد، فهرست عیب‌ها و تعداد بازرسی هنوز لازم است.
- باید مشخص شود چند نفر در کیفیت کار می‌کنند و وقتی مدیر کیفیت خودش بازرسی کرده، چه کسی تصمیم می‌گیرد.
- طرح صفحه‌های ۲۴، ۲۵ و ۵۰ هنوز تأیید نشده است.
- فعلاً چیزی برای تست شما آماده نیست.

---

# R1 (commit 25fd8dd), kept unchanged

VERDICT: REWORK (advisory: work-ahead, PHASE_08 not formally started, DEC-036 open)
PHASE/STEP: PHASE_08 / 08.1 — Discovery & Contract    COMMIT: 25fd8dd (report sha 2dc4f0d; base 0277598)
REVIEWER: aleekhan-reviewer (independent, read-only), R1, 2026-12-22, cloud-vm (ALEEKHAN_PRIVATE_DIR not set)

One P1 (REV-1201) must be fixed. It is a small text / schema / test correction. The rest of the step is well evidenced.

CHECKS:
- R01 ✔ `git diff --name-status 0277598 25fd8dd`: 15 files, all added; three discovery documents, one planned contract, one static test file, report and logs. No migration, model, service, view, UI or status change. "NOT formally started" is on every document and pinned by a test.
- R02 ✔ No grade criterion, defect code, sample size, AQL figure or tolerance found; no `default` / `example` in new schemas (my mutation `rank default=1` makes a test fail). DEC-019 Q1 is labelled decided and matches the employer's card answer in the session record («همگرید یا بالاتر آزاد»). Q2–Q7 and N8-1…9 are labelled open or proposal. Q1 is not in the decision log yet: REV-1205.
- R03 ✘ Design only, no DDL. Tables, uniqueness, locks and triggers are in DISCOVERY §5. The NCR / CAPA state machine planned for 08.2 has a dead end: REV-1202.
- R04 ✔ (design) Every write carries `IdempotencyKey`; audit and outbox in one transaction (P08-INV-15); hold and dispatch share the release-record row lock (§4.2, P08-INV-19); disposition balance P08-INV-06.
- R05 ✘ Open rules are gated: 8 operations blocked by DEC-019, 17 waiting for an N8 proposal, each with 409 RULE_NOT_APPROVED (test `test_blocked_and_pending_sets`). The decided rule Q1 is written without a grade match for the permit: REV-1201.
- R06 ✔ Reviewer run of the validation: OpenAPI 3.1.0 valid, 94 operations / 76 paths / 57 writes, 41 permissions (16 MFA); trial merge valid with 664 operations; no collision with the main contract or the PHASE_07 / 09 / 11 drafts.
- R07 n/a No UI. Binding of pages 24 / 25 / 50 is in DISCOVERY §8; missing mockups and sign-off are stated openly.
- R08 ✔ `python3 tools/secret_scan.py`: findings=0, PASS (reviewer run). No home path, e-mail, telephone or password value in the diff. All operations need the session and a permission nobody holds; no money or contact field (my mutation `unit_price` is caught).
- R09 ✔ PHASE_08 writes no `warehouse_*` table and no production ledger entry; it calls the owner's services (§4). Checked against `WH/holds.py` and `WH/pure.py:203 lot_refusal`. PHASE_09 text 6f34746 confirms INV-09-11 and INV-09-12. The PHASE_07 agreement is only reported, not in 3afadde; the report says so.
- R10 n/a No integration code.
- R11 n/a No operational change.
- R12 ✔ Reproduced with /tmp/p08/venv: `ruff check` pass; `ruff format --check` 493 files; `mypy .` 493 files, no issue; new test file 23 passed; static contract set 109 passed, 1111 deselected; REPORT.json valid against the handoff schema. Five of my six effective mutations are caught; the sixth is REV-1201. Database tests, migration round trip and Playwright not run: nothing of that kind changed.
- R13 ✔ Discovery, decision inputs, packet draft and contract agree on counts and labels. Shared registers are deliberately not edited; the fold-in list is DISCOVERY §14.
- R14 n/a Left to the employer at Gate time.

ISSUES:
- REV-1201 [P1] docs/discovery/PHASE_08_DISCOVERY.md:165 (§4.2 rule 3), P08-INV-12, P08-INV-20; docs/api/planned/phase-08.yaml `DeviationPermitCreateRequest`, `DeviationPermit`, `getGradeAllowance` — a lower grade is allowed "up to the open quantity of valid permits" of the serial. Nowhere is it said that the permit must be of kind GRADE_DIFFERENCE and name the actual grade. As written, a permit for grade B also ships grade C, and a permit for an appearance change unlocks a lower grade. This is the rule of QC-01 (P0), it is marked "build now", and shipping cannot be undone. The revision limit, which P08-INV-12 calls DECIDED, is optional too. — repro: `DeviationPermitCreateRequest` with kind GRADE_DIFFERENCE and no `accepted_grade_id`, `required_grade_id`, `spec_revision_id` or `technical_package_id` validates; `grep accepted_grade docs/discovery/PHASE_08*` finds nothing; removing `accepted_grade_id` from all permit schemas leaves 23 tests passing. — expected fix: (1) state that a permit covers a grade only if its kind is GRADE_DIFFERENCE, its `accepted_grade_id` is the actual grade and its required grade is still the serial's mapped required grade (whether it may also cover grades between the two is part of Q6, default no); use the same wording for release, pick and dispatch; (2) make both grades compulsory for GRADE_DIFFERENCE and at least one revision reference compulsory for every permit; (3) add the CHECK to §5. — regression test required: schema cases for a grade permit without grades and a permit without a revision; pinned rule text; rule-table cases "permit for another grade" and "permit of another kind" in Gate trace §13 for 08.3.
- REV-1202 [P2] docs/discovery/PHASE_08_DISCOVERY.md:305-310 (§6.6, §6.7); phase-08.yaml `NcrVerifyRequest`, `verifyNcr` — VERIFIED needs every action not CANCELLED to be EFFECTIVE, but NOT_EFFECTIVE is terminal and only a PLANNED action can be cancelled. After one failed check the case returns to INVESTIGATED and a new action is planned, yet it can never be verified or closed. An APPROVED action that is no longer possible blocks the case in the same way. — repro: walk OPEN … ACTION_APPROVED, action 1 NOT_EFFECTIVE, INVESTIGATED, action 2 EFFECTIVE, `verifyNcr`: action 1 still fails the guard. — expected fix: let a NOT_EFFECTIVE action be answered by a named replacement action that must be EFFECTIVE, and define an audited exit for an APPROVED action; keep the failed check visible. Must be fixed before the 08.2 transition triggers. — regression test required: state-machine test of this path in 08.3; now a contract assertion on the wording or field.
- REV-1203 [P3] phase-08.yaml `x-aleekhan-build-order`; REPORT §5 log "independent without open rule gate 58" — nine operations on `/quality/inspections` (list, get, measurements ×2, defects ×2, attach-evidence, submit, cancel) are marked INDEPENDENT, but their table is in `phase08_incoming_inspection`, which waits for PHASE_06 (§5, §11). §11 names the exception; the marker does not. — repro: compare the markers with the §11 row for 08.4. — expected fix: mark them WAITS_PHASE_06 and correct 68 / 58, or state the exception beside the figures. — regression test required: update the build-order sets.
- REV-1204 [P3] phase-08.yaml `/quality/sample-plan-revisions/…` — a DRAFT sampling revision has no single read and no PATCH, unlike a standard revision, so a typing error needs a new revision, although `submit` requires `If-Match`. — repro: list the paths. — expected fix: add GET and PATCH, or record why not. — regression test required: operation counts.
- REV-1205 [P3] control/decisions/DECISION_LOG.md, .csv (orchestrator, not the implementer) — the employer's DEC-019 Q1 answer of 16:46 UTC and the asked time of Q2 are not in the log on this branch. PHASE_09 keeps its gate until they are. — repro: `grep DEC-019 control/decisions/DECISION_LOG.*` finds only the DEC-058 Q7 note. — expected fix: record both. — regression test required: none.
- REV-1206 [P3] docs/discovery/PHASE_08_DISCOVERY.md P08-C-32, §4.2, §4.4 — the return re-inspection request is marked AGREED by both threads, but the cited PHASE_09 text (6f34746, §4) still lists it as "Still to agree with PHASE_08". — repro: `git show 6f34746:docs/discovery/PHASE_09_DISCOVERY.md`, l.87. — expected fix: cite the later PHASE_09 commit, or say "reported, not yet in its text" as done for PHASE_07. — regression test required: none.
- REV-1207 [P3] reports/phase-08/step-1/logs/openapi-validate.txt — the script `/tmp/p08/val.py` and the other phases' drafts are outside the repository, so the log cannot be reproduced after this machine is gone. I could still run it here with the same result. — expected fix: put the commands or the script in the log. — regression test required: none.

Open P0 decisions (DEC-019 Q2–Q7, N8-1, N8-2, N8-3, N8-5) block use and the Gate, not this document step. P08-C-40 (rework of goods from the finished-goods store) is stated openly and refused until solved.

EMPLOYER ATTENTION:
- گریدهای محصول و ترتیب آن‌ها هنوز تأیید نشده است (سؤال پرسیده شده). تا تأیید نشود، هیچ محصولی آزاد نمی‌شود. پیش از اولین ارسال واقعی باید قطعی شود.
- معیار هر گرید، فهرست عیب‌ها و تعداد بازرسی را فقط کارخانه می‌تواند بدهد.
- باید مشخص شود چند نفر در کیفیت کار می‌کنند و وقتی مدیر کیفیت خودش بازرسی کرده، چه کسی تصمیم می‌گیرد.
- طرح صفحه‌های ۲۴، ۲۵ و ۵۰ هنوز تأیید نشده است.
- فعلاً چیزی برای تست شما آماده نیست.
