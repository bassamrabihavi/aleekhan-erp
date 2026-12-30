VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3i (merge of PHASE_06 d09c1d5). COMMIT: 25df333 (parents 5bebc88, d09c1d5). Advisory: work ahead of the formal start.
No P0 or P1. One P2 (REV-1476): not a merge fault, an open question the employer has not been asked.

CHECKS (own runs on own databases, synthetic data)
- R01 ✔ `control/`, `handoff/`, `openapi-draft.yaml` and all migrations below 1001 equal d09c1d5 (tree hashes equal). 1002, 1003, 1004, 1006, 1007 equal 5bebc88; `costing/` and `hr/` are unchanged by the merge.
- R02 ✔ No new rule. The pricing of estimated standards is recorded as today's behaviour, not as a decision. See REV-1476.
- R03 / R04 ✔ Both sides kept. Files changed by one side only equal that side, except the nine the merge had to adapt (1001, 1005, two tests of PHASE_10, the DEC-011 test, `errorLabels.ts`, contract, tables, drill), each read. All conflicts read in the re-merge diff. Test names of both parents are all present; the one missing was removed by d09c1d5 itself.
- R04 ✔ Migrations: a new d09c1d5 database and the merged code taken down to 0063 have the same schema and catalogue. Each step 1004 to 1007 gives the same schema and catalogue on the way down and up. `production_manager` 6.3 -> 10.1 -> 6.3, `planning_manager` 6.3 throughout, `owner_admin` 6.1 -> 10.0 -> 10.1 -> 10.2 and back.
- R05 ✔ ruff, ruff format, mypy (600 files), makemigrations --check: clean (run at 226dda5, whose backend equals ad4cd09).
- R06 / R08 ✔ No permission, guard or audit code changed by the merge.
- R07 n/a No page changed. The new label lookup gives every PHASE_10 reason the same text as before (compared all 34). vitest 370 passed is from the log of the report; there is no node_modules in this worktree, so I did not run it.
- R09 ✔ No module boundary changed.
- R10 ✔ 290 passed: DEC-011, engine and age of estimates, schema of 04, 05, 10, matrix of 06, privacy, events. Migration round trips of phases 03 to 06, `roles_check` 386/0 and drill 32/0: logs of the report, not run again.
- R11 n/a No query changed.
- R12 ✔ with REV-1476. Statements on DEC-011 checked in the code: the allowance is on person minutes and person set-up only, not on machine minutes; a flagged standard is not used.
- R13 ✔ No personal data, pay value or password in the diff and logs.
- R14 n/a Owner acceptance at the Gate.

ISSUES
- REV-1476 [P2] backend/platform_core/costing/estimate_inputs.py:67 (`_operations`) — an estimated standard is priced like a measured one, nothing in the estimate says so, and nobody has been asked. DEC-011 item 7 allows an estimate to be stored "labelled as an estimate". Planning keeps the label (`planning/snapshot.py:470`, warning `TIME_STANDARD_IS_ESTIMATE`); costing drops it. So a COMPLETE estimate, its review and an offer to a customer can rest on minutes that nobody measured, without any of the people involved seeing it. The report calls this "no rule broken"; that leaves out the word "labelled". It is named in the contract and the table document, but not in the decision packet. — Repro: `test_minutes_that_engineering_only_estimated_are_priced_like_measured`. — Expected fix: put the question in the packet with a recommendation (show it on the line and the estimate, still COMPLETE), then build the answer. — Regression test: an estimate with one estimated standard says so to every reader of its lines and to the reviewer.

EMPLOYER ATTENTION
- اگر زمان یک عملیات اندازه‌گیری نشده و فقط «تخمین» مهندسی باشد، بهای محصول با همان حساب می‌شود و جایی گفته نمی‌شود. پیشنهاد: حساب شود، ولی روی برآورد نوشته شود «زمان تخمینی».
