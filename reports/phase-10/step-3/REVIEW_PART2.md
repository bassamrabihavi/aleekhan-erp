VERDICT: PASS (advisory: ahead of the formal start, DEC-036 open; REV-1061..1071 closed, two new P3)
PHASE/STEP: PHASE_10 / 10.3 part 2, round 2 (R2) COMMIT: fb0162f (compared with fb1a6f6), worktree /tmp/wt102; reviewed 2026-12-23. Round 1 (REWORK) is kept below.

CHECKS (R2):
- R01 ✔ The diff holds the fixes, tests, own docs, the part 1 review and logs. No `control/`, `handoff/` or migration change.
- R02 ✔ The lists of dimensions and sources are empty (P10-D5, P10-D7), so every metric definition is refused by name. The maximum age of a source is named as open and no number is invented.
- R03 ✔ No migration; reviewer run `makemigrations --check`: no changes.
- R04 ✔ Race and replay tests re-run and pass.
- R05 ✔ State, zero, order of sources and lineage as described; `estimates._operations` gives the calculation the same answer for 2 and for any larger number.
- R06 ✔ `computed_at` is required in the contract and present in the answer. `run_command` without `seal` hashes the same form as before.
- R07 n/a no UI.
- R08 ✔ No way left to find a pay value through stored hashes. Remaining gap in the trace: REV-1102. No secret in the diff; synthetic data only.
- R09 ✔ The new read of `IdempotencyRecord` in `p10engine.py` is read only and limited to the caller's own record.
- R10 ✔ Watermarks order the snapshots. R11 ✔ The sweep goes on after a failure and reports it.
- R12 ✔ Reviewer runs on a clean export: 147 passed in 153.79 s (four part-2 files, costing services, contract, identity); ruff, format, mypy (541 files) clean. Logs r2_06, r2_07 and r2_08 read, not repeated as a whole; full suite not run.
- R13 ✔ Tables document and decision packet (P10-D11, D12) updated. There is still no REPORT for part 2.
- R14 n/a employer, at Gate time.

ROUND 1 ISSUES (each with a probe of the reviewer, five tests, removed afterwards; test databases dropped):
- REV-1061 closed. The same body with the value 300 gave no hash equal to the victim's for: another requester with a new key, another requester with the victim's key, the victim with a second key, and another requester after a key change. A person without the permission leaves no record at all.
  - Refused stage decision: the record holds a 403 problem and no typed text; its hash is bound to person and key.
  - DENIED rows: only code, reasons and member id. The value typed as reason is not in them; five odd member ids (null, number, 5000 digits, list, decimal text) are refused normally.
  - Stolen key together with the login of its owner: REV-1102.
- REV-1062 closed. Five person-like names and the shipped (empty) list are refused.
- REV-1063 closed. Tomorrow is refused for a level, a certificate and the end of a training; today is accepted.
- REV-1064 closed. A request for the own pay leaves one DENIED row.
- REV-1065 closed. The middle one of three members fails in the database: two records, `PaySweepIncomplete`, log line with id and error type only.
- REV-1066 closed. `valid_to` = today is refused, as scheduling reads it.
- REV-1067 closed. Coverage 0 of 10 is UNAVAILABLE; an older source, also mixed with a newer one, stores nothing; a future watermark is an error. Ageing is named as an open rule and `computed_at` is shown.
- REV-1068 closed. Both reads and the list are refused inside an outer transaction; a plain read writes its log row.
- REV-1069 closed. A retry after a key change is replayed. With the old key removed it gets 422, as documented.
- REV-1070 closed. The refusal leaves a DENIED row.
- REV-1071 closed. Three of the six tables were tried again and are refused as not listed.

NEW ISSUES:
- REV-1101 [P3] backend/platform_core/analytics/metrics.py:384 — `analytics/policy.py` says that taking a name off a list also closes what was made with it when it is read, but `get_lineage` does not check the lists. Repro: store a snapshot, give its source a permission in `SOURCE_READ`, empty `SOURCES`: `query_metric` is refused, `get_lineage` still shows the row with its contribution 9. Both constants are empty today, so nothing is visible. Fix: call `_listed` for the revision of the snapshot. Regression test: extend `test_a_name_taken_off_the_list_closes_what_was_made_with_it` with the lineage.
- REV-1102 [P3] backend/platform_core/hr/pay.py:108 — guessing with the login of the requester and a known idempotency key leaves no trace. With the same key, a wrong value answers `IDEMPOTENCY_KEY_REUSED` and the right one replays the stored answer. Repro: 100, 200, 300 give refused, refused, replayed; 0 audit rows and 0 access-log rows. It needs the session of the person who typed the value (creating asks for no fresh MFA) and the key, which a database reader can see, within 24 hours. The answer itself belongs to idempotency; the missing trace does not. Fix: audit `IDEMPOTENCY_KEY_REUSED` on pay writes, and set a rate limit in 10.4. Regression test: a second value with the same key leaves one DENIED row without a value.

Note, no issue number: an unknown body field is still a `TypeError`; the schema check of 10.4 must come first.

EMPLOYER ATTENTION:
- دو پرسش P10-D11 (لغو تغییر حقوقِ تأییدشده پیش از تاریخ شروع) و P10-D12 (تغییر حقوق فرد غیرفعال) در بستهٔ تصمیم ثبت شده‌اند و هنوز پرسیده نشده‌اند.
- هنگام انتخاب نخستین شاخص‌ها باید مشخص شود دادهٔ منبع از چه سنی به بعد دیگر معتبر نشان داده نشود.

---

# Round 1 (commit c7d41ea)

VERDICT: REWORK (advisory: ahead of the formal start, DEC-036 open; one P1, two P2)
PHASE/STEP: PHASE_10 / 10.3 part 2 (HR, pay and metrics engine, service layer) COMMIT: c7d41ea (base b20c55f), worktree /tmp/wt102; reviewed 2026-12-23

CHECKS:
- R01 ✔ `git show --stat c7d41ea`: hr, analytics, p10engine, keyed_digest, 15 event types, tests, own docs and logs. No `control/`, `handoff/`, migration or API change.
- R02 ✘ Closed and named: minutes and labour rate (`COSTING_METHOD_NOT_APPROVED`), skill scale (`hr/policy.py`), small group (`costing/policy.py`), approver names (one permission per stage), roles (no permission seeded), first metrics (none seeded). Not closed: individual figures, REV-1062.
- R03 ✔ No migration in this part; reviewer run `makemigrations --check`: no changes. Up/down not repeated, the schema is that of 10.2.
- R04 ✔ Write, audit and event in one unit of work. The race tests (one decision per stage, equal start dates, two sweeps, double send, two levels, two publications, two snapshot jobs) were re-run and pass.
- R05 ✘ Stage order, four different persons, exact sum of the lineage and restricted sources hold. Failing: REV-1063, 1066, 1067.
- R06 ✔ Permissions equal the contract (existing test re-run). Three stage permissions and `completeTrainingRecord` are missing in the contract and named for 10.4.
- R07 n/a no UI.
- R08 ✘ REV-1061. No value found in errors, audit, events, stored answers, lists, logs or metrics; ciphertext has a random nonce and fixed length. Error reports with frame variables (DEBUG off; 7 forced write failures, 2 read failures) showed no value in a product frame. No secret in the diff; synthetic data only.
- R09 ✔ Writes only `hr_*`, `analytics_*`, audit, outbox and idempotency rows; the roster is read only.
- R10 ✔ for the engine: watermarks and states are stored; ageing is REV-1067. Import is n/a.
- R11 ✘ one bad row stops the pay sweep: REV-1065. Jobs are not scheduled yet (10.6).
- R12 ✔ Reviewer runs on a clean export of the commit: 103 passed in 109.07 s (four part-2 files, events, contract, identity); ruff, format, mypy (540 files) clean. Logs p2_06, p2_07 and p2_08 read, not repeated as a whole; full suite not run.
- R13 ✔ Tables and events documents updated; limits stated. No REPORT for part 2 yet (known).
- R14 n/a employer, at Gate time.

Own probes: 10 tests in a scratch copy, removed afterwards; test databases dropped.
Reachability today: no PHASE_10 permission exists and no pay row exists on a real database. All P1 and P2 must be closed before 10.4.

ISSUES:
- REV-1061 [P1] backend/platform_core/hr/vault.py:58 (used at hr/commands.py:90 and costing/p10engine.py:77) — the keyed fingerprint can be used to find a pay value by guessing, which is the attack it was made to stop. It depends only on the body, not on the person or the idempotency key, and the server computes it for anybody: `run_idempotent` stores the hash BEFORE the permission check.
  Repro: an HR user creates a request with value 300. A user with NO permission sends `createPayChangeRequest` with the same member, date and reason and the values 100, 200, 300, 400. Each answer is 403, but the stored `request_hash` for 300 equals that of the victim. Result: value found, 0 rows in `hr_pay_access_log`.
  Needed: any login, plus SELECT on `platform_idempotency_record` and `hr_pay_change_request` (member, date and reason are plain there) while the victim's record exists (24 h, or until purged). A database administrator, or the read-only role of `ops/db/grants.sql:137`, has this, and DEC-022 bars exactly that person. The only trace is DENIED audit rows without the reason.
  Fix: put the actor id and the idempotency key into the keyed data, so equal bodies of two sends never compare equal; preferably also check the permission before the record is written.
  Regression test: the same body from two persons, and from one person with two keys, gives different `request_hash`; a real retry with the same key still replays.
- REV-1062 [P2] backend/platform_core/analytics/pure.py:37 — "no figure per person" (P10-D5, open) is a list of forbidden words, so it fails open. Repro: `propose_metric` accepts the dimensions `staff`, `staff_no`, `badge_no`, `full_name`, `national_code`, `sewer`, `supervisor`, `nafar`, `skill_validity_id`; after approval a figure per person can be stored and is shown to every holder of `analytics.metric.read`. Only the approver's attention stands in between.
  Fix: an allow-list of dimensions known not to name a person (empty, or extended in a reviewed commit), with `METRIC_PERSON_NOT_APPROVED` or a similar reason for all others.
  Regression test: the nine names above and an unknown name are refused; a listed one passes.
- REV-1063 [P2] backend/platform_core/hr/skills.py:152 — a level with a future `assessed_on` blocks the skill for good. Repro (test scale): approve level 5 with `assessed_on` 2099-01-01, then decide level 2 of 2020-01-01: refused, "a later assessment is already approved". No operation ends an approved level, so one typing error needs a repair in the database. A certificate issued in 2099 (VALID) and a training PASSED with an end in 2099 are accepted too.
  Fix: refuse `assessed_on` after today (Tehran), at proposal and at approval; the same for `issued_on` and for `ended_on` of a finished training.
  Regression test: today is accepted, tomorrow refused, for each of the three.
- REV-1064 [P3] backend/platform_core/hr/pay.py:89, commands.py:65 — refused pay writes are not all audited although the text says "a refusal is audited". Repro: a person requests a change of the own pay: 403 `OWN_RECORD`, 0 DENIED rows; the same handler skips every `SelfApprovalForbidden` (own request, second stage). Fix: add `SelfApprovalForbidden` to the audited refusals. Regression test: own pay, own request and second stage each leave one DENIED row.
- REV-1065 [P3] backend/platform_core/hr/pay.py:322 — the first failing member ends the sweep, and the next run starts with the same member. Repro: three due members, the insert of the first fails: 0 records. The start dates of all others are missed silently. Fix: isolate each member, go on, report the failures at the end without values. Regression test: one failing of three gives two records and a reported failure.
- REV-1066 [P3] backend/platform_core/hr/skills.py:83 — `_usable` looks only at the status. Repro: an APPROVED validity with `valid_to` 2019-06-01 (not yet marked EXPIRED) still gets a new level proposed and approved. Fix: compare `valid_to` with today. Regression test: ended yesterday is refused, open-ended passes.
- REV-1067 [P3] backend/platform_core/analytics/pure.py:88, metrics.py:295, :325 — three ways to an OK that says too much: (a) `evidence` with coverage 0 of 10 gives OK and "0", although nothing is known; (b) a slower job that read OLDER sources (watermark two days earlier) stores last and is then shown as the newest; (c) the state is fixed when stored, so if the job stops the last value stays OK without limit (INV-10-12), and a watermark in 2099 is accepted.
  Fix: (a) no zero when coverage is 0 of n; (b) refuse or ignore a computation whose watermarks are older than the stored one; (c) judge the age at query time or name it as an open rule for 10.6, and refuse future watermarks. Regression test: one for each.
- REV-1068 [P3] backend/platform_core/hr/pay.py:383, :411 — a pay read inside an outer transaction returns the value although its log can still disappear. Repro: `get_pay_request` inside `transaction.atomic()` that then fails: value returned, 0 access-log rows, 0 audit rows; the DENIED row of a refused read disappears the same way. `ATOMIC_REQUESTS` is off, so no present path does this. Fix: refuse an outer transaction as `run_idempotent` does. Regression test: the call inside `atomic()` raises before anything is decrypted.
- REV-1069 [P3] backend/platform_core/hr/vault.py:58 — after a change of the current data key, an honest retry (same key, same body) gets 422 `IDEMPOTENCY_KEY_REUSED` instead of its stored answer (reproduced). Nothing is executed twice. Fix: compare under the key named in the old fingerprint, or document it with the rotation steps. Regression test: retry across a rotation, or the documented answer.
- REV-1070 [P3] backend/platform_core/hr/pay.py:131 — a person with only `hr.payroll_request.create` can find the start date of anybody's newest pay by trying dates (2020-05-05 refused, 2020-05-06 accepted). No value, but a pay fact without `hr.payroll.read` and without a trace. Fix: audit this refusal, or document it as accepted. Regression test: the refusal leaves an audit row.
- REV-1071 [P3] backend/platform_core/analytics/pure.py:35 — `costing_material_price_revision` (S3), `hr_skill_assessment`, `hr_certificate`, `hr_training_record`, `platform_audit_event` and `platform_idempotency_record` are accepted as sources. A metric of prices would show its value to readers without `costing.material_price.read`. Pay, rates, estimates and quotes are refused correctly. Fix: allow-list of sources, or a source permission checked in `query_metric` too. Regression test: these six are refused, or hidden from a reader without the source permission.

Notes, no issue number:
- NUL characters and lone surrogates in `reason` are server errors, as in REV-1048 (`p10common.text`): one fix covers both parts. Unknown or missing body fields are a `TypeError`; the schema check of 10.4 must come first.
- A roster entry without a linked user cannot be compared with the caller; it is named in the code. The approver should see "no linked user" in 10.4. Submitting does not repeat the check of the own record (a link made after the draft); deciding does.
- With readable lineage, one hidden row can be computed as value minus visible rows. Consider this before `SOURCE_READ` gets entries.

EMPLOYER ATTENTION:
- درخواست تغییر حقوقی که تأیید نهایی شده ولی تاریخ شروعش نرسیده، الان قابل لغو نیست و اصلاح آن فقط با تاریخ شروع دیرتر ممکن است. آیا امکان لغو لازم است؟ پیشنهاد ممیز: بله، با ثبت دلیل و تأیید مدیریت.
- برای فرد غیرفعال هم می‌توان تغییر حقوق ثبت و تأیید کرد. پیشنهاد ممیز: فقط با هشدار مجاز باشد (تسویه یا اصلاح گذشته).
- نام تأییدکنندگان سه مرحله، مقیاس مهارت، مبنای دقیقه، حداقل تعداد گروه و نمایش عملکرد فردی هنوز باز است.
