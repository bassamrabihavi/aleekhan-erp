VERDICT: PASS (R2, advisory: ahead of the formal start, DEC-036 open; no P0 / P1 / P2 left, five new P3)
PHASE/STEP: PHASE_10 / 10.4 (API, matrix v10.0, merge of PHASE_06) COMMIT: c8088d9 (f588414, 9362034, c8088d9 after 1ca34d2), read in /tmp/wt102 and run on a clean export; reviewed 2026-12-23. Round 1 (REWORK) is kept below.

CHECKS (R2, only what changed):
- R01 ✔ PHASE_10 commits touch no `control/` or `handoff/` file; those changes come from PHASE_06 through the merge and equal c0fb9f4.
- R02 ✔ Matrix v10.0 is marked PROVISIONAL, eight own choices and four reasons for withheld permissions are named. Wording: REV-1201.
- R03 ✔ 1004 down and up restores catalogue, grants and schema (test re-run, own probe). Reviewer run `makemigrations --check`: no changes. Weak points of the reverse: REV-1202, 1203.
- R04 ✔ An honest retry is replayed after every later step of the request, see below.
- R05 n/a no change of a calculation. R06 ✔ route parity and contract tests re-run; MFA flags equal the contract.
- R07 n/a no UI. R08 ✔ pay is reached only through `hr_officer`, `hr_manager`, `owner_admin`; `tools/secret_scan.py`: 0 findings.
- R09 ✔ no new write to a table of another module. R10, R11 n/a.
- R12 ✔ Reviewer runs: 134 passed in 252.77 s (matrix v10.0 and v6.0, known-and-empty, access, pay, HR services, events, main contract); ruff, format, mypy (556 files) clean. Read, not re-run: mx_07a..d (older migration files; run BEFORE the merge and before 0057), mx_10, mx_11, r1_05..08, 14_*. Full suite not run.
- R13 ✘ minor: REV-1205. R14 n/a employer, at Gate time.

R1 ISSUES (own probes over HTTP):
- REV-1121 closed. A person without a record, and one with a draft only: 200, `records: []`, one access-log row, one audit row each. Two records: the first ends where the second starts.
- REV-1122 closed. Rate card, training and pay request: a replay is given with the GLOBAL role; after the role is limited to one unit the old and a new key both give 404.
- REV-1123 closed. For a person who does not know the request, a hidden one and a random id give the same body for three versions, no idempotency row and one DENIED row each. A missing `If-Match` or a wrong body gives the same answer for both.
- The new order opens no leak and breaks no honest retry: create, submit and all three stage decisions are replayed with their first answer also after the request took effect; a rejection too. A replay with an old MFA gives 401, the same key with another body 422. A decision sent too early is not stored, so its key stays usable.
- Consequence, not an error: an approver who sends after a colleague has decided gets 404 instead of 412, because the request has left the list. 10.5 needs a clear text for it.
- REV-1124, 1125: recorded for the owner of the shared code, not repeated. REV-1126 closed.

MATRIX (first review):
- Pay: 34 roles, no pair without the three pay roles reaches an `hr.*` permission. One person with ALL 31 other roles (Finance, `it_ops`, production, ...): 403 on all seven pay operations, no cost fields on an estimate with a small-group rate, and that rate is hidden with its reason.
- Administrator: `owner_admin` is the main administrator AND sees pay. This follows from DEC-022 as applied and is said openly in the document. `it_ops` and `security_auditor` see nothing and cannot assign a role.
- Maker-checker: one person with both roles of each pair is refused as `APPROVER_IS_MAKER` for rate, material price, estimate, skill and the HR stage of pay; offers by the re-run role test.
- Withheld: six permissions, no holder; a pay request stops at its first stage for everybody (test re-run).
- No person is assigned. Existing holders keep their assignments; a commercial manager and an owner from before the migration had the new cells right after it. The six old versions come back on reverse.
- Reverse is refused while one of the new roles has an assignment (each role tested).
- The table of the document equals the database (test re-run, read).

MERGE: conflicts were only the pin of the newest migration (events, golden file, five test files); each keeps 1004. 1001 now follows 0057. Warehouse code, PHASE_06 API and migrations 00* are identical to c0fb9f4.

NEW ISSUES:
- REV-1201 [P3] docs/security/PHASE_10_PERMISSION_MATRIX.md, "From a decision or the packet" — "DEC-022: HR and the owner see individual pay; Finance does not" is written as the decision. The packet says that the employer's words can also mean "Finance and the owner" and that the narrower reading was applied. Fix: say so here and list it with the points to confirm. No regression test (text).
- REV-1202 [P3] backend/platform_core/migrations/1004_phase10_matrix_v100.py:208 (`unseed`) — the refusal tells the operator to revoke the roles, but a revoked assignment still blocks. Repro: assign `hr_officer`, revoke, migrate to 1003: refused with the same text. The refusal itself is right (history must stay); after the first assignment this migration can never be reversed in the normal way. 0054 has the same text. Fix: change the text and the document: once a role was used, correct with a new matrix version. Regression test: revoked assignment, text without the wrong advice.
- REV-1203 [P3] same function, :216 — the reverse deletes the PHASE_10 permissions from ALL roles, also from one made by an administrator, without a word, and forward does not give them back. Repro: draft role with `costing.rate.read`; down and up: the role is empty. Such a role cannot be activated today. 0054 does the same. Fix: refuse, or name it as a limit. Regression test: foreign role with one of the 29 permissions.
- REV-1204 [P3] backend/platform_core/identity/roles.py:311 with matrix v10.0 — `hr_officer` opens everybody's pay, but its assignment is active at once, without a second approval; `hr_manager` and `finance_manager` wait for one, because they hold an approval permission. Only `owner_admin` can assign, and it is audited. Fix: name it in the document and ask the employer, or require the second approval for a role with `hr.payroll.read`. Regression test: with the decision.
- REV-1205 [P3] reports/phase-10/step-4/REPORT.md — still says commit 5d62f62, "MIGRATIONS: none", "roles are not seeded" and 403 for every operation, and names none of the logs mx_, 14_, r1_. The title of c8088d9 says that the minutes basis of the labour rate is answered; that commit records no answer, and the packet (P10-D9), the matrix document, the contract and `rates.py` still say it is open. Fix: update the report; record the answer with its time and source, or correct the claim. No regression test.

Deadlines: REV-1201 and 1204 before a person gets an HR role; REV-1202 and 1203 with the renumbering of 1004; REV-1205 before the hand-over of this step.

EMPLOYER ATTENTION:
- نقش‌ها طبق پیش‌فرض موقت P10-D1 ساخته شده‌اند و هنوز کسی نقش جدید ندارد. هشت انتخاب ما در سند ماتریس نیاز به تأیید شما دارد.
- لطفاً تأیید کنید: مالک حقوق افراد را ببیند، ولی مالی نبیند. جملهٔ شما دو معنا داشت و معنای محدودتر اجرا شده است. هر کسی که نقش owner_admin بگیرد نیز حقوق همه را می‌بیند.
- آیا دادن نقش «کارشناس منابع انسانی» (که حقوق همه را می‌بیند) به تأیید نفر دوم نیاز دارد؟
- تا نام تأییدکنندگان مرحلهٔ عملکرد و مدیریت مشخص نشود، هیچ تغییر حقوقی از مرحلهٔ اول جلوتر نمی‌رود.

---

# Round 1 (commit 5d62f62)

VERDICT: REWORK (advisory: ahead of the formal start, DEC-036 open; one P1, no P0, no leak of a value found)
PHASE/STEP: PHASE_10 / 10.4 (API) COMMIT: 5d62f62 (base 2ca90d3), read in the worktree /tmp/wt102 at 1ca34d2 and run on a clean export of it; also 72074e5 (fixes after 10.3); reviewed 2026-12-23

CHECKS:
- R01 ✔ `git show --stat 5d62f62`: `api/phase10/`, small service changes, shared throttling / settings / urls, own docs, tests, logs. No `control/`, `handoff/` or `openapi-draft.yaml` change. UI, jobs and role seeding are not included, as told.
- R02 ✔ P10-D1 and P10-D8 are marked PROVISIONAL (DEC-068 default) in the packet. The two pay limits (30/min) are named as technical defaults. The labour rate run stays refused.
- R03 ✔ No migration; reviewer run `makemigrations --check`: no changes.
- R04 ✔ Four parallel sends with one key and three pay values: one 201, one 409 in progress, two 422; two DENIED rows, one request.
- R05 ✔ Engine changes are view fields, page ends and dropped reasons. Pure and metrics engine tests re-run.
- R06 ✘ REV-1121. Otherwise every answer is checked against the contract by the test helper; 43 operations, permission, 428 / 400 / 412, replay and strict bodies re-run and pass. Smaller: REV-1122, 1123.
- R07 n/a no UI.
- R08 ✘ only the unlogged answer of REV-1121. No value leaked, see below. Reviewer run `tools/secret_scan.py`: 0 findings. Synthetic data only.
- R09 ✔ Views write only through `commands.run` of their module; DENIED rows through `hr.pay`.
- R10 n/a. R11 ✔ limits are per person: one person at the limit, or an anonymous address at its limit, did not stop another person.
- R12 ✔ Reviewer runs: 133 passed in 187.58 s (three API files, contract, planned contract, settings, pure engine, metrics engine); 4821 passed in 104.32 s (contract and route parity of all phases); ruff, format, mypy (552 files) clean. Read and not re-run: logs 07, 08, 10. Full suite not run.
- R13 ✘ minor: REV-1126. R14 n/a employer, at Gate time.

FIXES OF 72074e5:
- REV-1082 closed. Conversion with factor 1000000 that the price does not need: largest accepted quantity is 10000000 for the prices 0, 1 and 10^9.
- REV-1084 closed as a documentation issue: the second question is in P10-D10; the behaviour is unchanged on purpose.
- REV-1085 closed. Unknown, reserved and missing fields: 400 with the field name; an unknown name that is not like a field is reported as `body`.
- REV-1101 closed. `get_lineage` and `query_metric` are refused after a name leaves the list (tests re-run, code read).
- REV-1102 closed. Two wrong values with a known key: two DENIED rows without a value; the limit stops the rest. The right value is still replayed without a row, but the wrong ones before it are recorded.

PROBES (own tests in a scratch export, removed; test databases dropped):
- Leak: a caller without margin, breakdown and pay permission ran create, read, list, review, quote, issue and rate list in two worlds that differ only in the labour rate or only in a price (1 and 987654321.1234). Statuses, bodies, headers, ETag and the largest accepted quantity were the same apart from random ids and numbers. A third pair, for the machine rate, was compared without removing the random numbers: neither figure appeared. No figure or margin basis was in another table. `input_hash` covers no amount (code read).
- Pay: the leak test over answers, headers, logs, idempotency, audit, events, cache keys and crash reports was re-run and read; it is sound. Cursors hold only an id or a row number; lists give no count.
- Timing: judged from the order of the checks, NOT measured. No check compares a hidden amount.
- MFA: getMemberPay, getPayChangeRequest and the list with an old MFA give 401; for getMemberPay also with broken JSON. Permission and MFA of all 43: test re-run and read.
- Methods HEAD, OPTIONS, PUT, PATCH, DELETE: permission first, then 405; always `no-store`; OPTIONS shows only a name.
- Limits: 33 refused writes gave 30 times 403 with 30 DENIED rows, then 429 without a row. The person gets no answer with 429, so nothing is learnt without a trace. Documented.
- Someone else's draft: right version, wrong version and unknown id all give the same 404.
- Route-parity exception: narrow. An added `/costing/zzz`, `/foo/zzz` or the planned `/hr/performance-summary` each makes the test fail.

ISSUES:
- REV-1121 [P1] backend/platform_core/hr/pay.py:444, :455 (`ends = ... + [None]`, `zip(strict=True)`) — `getMemberPay` answers 500 for every person without a pay record. At the start that is everybody.
  Repro: `member = f5.member()`; a holder of `hr.payroll.read` with fresh MFA sends `POST /hr/members/{id}/pay/view` with a purpose: 500 `INTERNAL_ERROR` (ValueError). The same for a person whose change request is still a draft. A person with one record: 200.
  Second effect: the transaction is rolled back, so there are 0 access-log and 0 audit rows, while 500 against 200 tells the caller that this person has no pay record (INV-10-08: no answer without the row). The error is from 10.3; no test covers it.
  Fix: no end date when there are no rows; answer 200 with `records: []` and one log row, as the contract allows.
  Regression test: person without a record, and with a draft only: 200, empty list, one access-log row, one audit row; engine and HTTP.
- REV-1122 [P3] backend/platform_core/api/phase10/common.py:189 (`write`), costing/p10engine.py:123 — a replay is not checked against the record scope. Repro: `createCostRateCard` with a GLOBAL role, then the same role only for one unit: the same key gives 201 with the stored body, a new key gives 404. The contract says 404 everywhere outside GLOBAL. Pay is correct (404). Only the person's own answer of the last 24 hours, without a cost. Fix: `view.in_scope()` in `write`, inside the audited part for pay, or `authorize` before `run_idempotent`. Regression test: replay after the scope became narrow, one operation per module.
- REV-1123 [P3] backend/platform_core/hr/pay.py:287-292 — `decidePayChangeRequest` checks version and stage before the permission of the stage. Repro: holder of `hr.payroll_request.decide` and `.read` without a stage permission; the list hides the request (0 items), but with its id the answers are 412 (wrong version), 409 (draft) and 403 with "unknown action hr.payroll_performance.decide" (names the stage). No value; the random id must be known; 409 and 412 leave no row. Fix: 404 with a DENIED row when the caller could not see the request in the list, before the version check; the detail does not name the action. Regression test: draft, stale and right version give the same answer.
- REV-1124 [P3, shared, older than this step] backend/platform_core/api/pagination.py:46 — the suspicion is CONFIRMED for two lists. `page_size` of 4301 digits: 500 on `GET /workflow/tasks` and `GET /planning/demands`. The other lists reached with it answer 400 but name the field `cursor`; for `/audits`, `/engineering/bom-attributes` and `/planning/operation-schedule` the probe was stopped earlier by another check, and four `/supply` lists answered 404. PHASE_10 is correct. A web server with a shorter limit for the request line stops it before. Fix: check the length before `int()` here and drop the copy in `phase10/common.page_size`. Regression test: 4301 digits on every list with `page_size`: 400 on `page_size`.
- REV-1125 [P3, shared, older than this step] JSON parsing of the API (repro in `api/phase10/common.py:113`) — a body of 200000 opening brackets is a RecursionError and gives 500, on `createPayChangeRequest`, and also on `/workflow/tasks`, `/identity/customers` and `/auth/login` (no login needed). No value in answer or log; a refused person still gets 403 and a row. Fix: a shared parser that turns it into 400. Regression test: deep list and deep object give 400.
- REV-1126 [P3] reports/phase-10/step-4/REPORT.md section 5 and REPORT.json — two results are exchanged: log 12_orch_engine shows 108 passed and 12_orch_contract 55 passed, the report says 55 and 108. Fix: correct the text. No regression test.

For PASS: REV-1121 with its test. REV-1122 and 1123 before the roles go live. REV-1124 and 1125 belong to the owner of the shared code.

EMPLOYER ATTENTION:
- تصمیم تازه‌ای لازم نیست. پرسش‌های باز پیشین (P10-D8 و P10-D10) همچنان منتظر پاسخ شما هستند.
