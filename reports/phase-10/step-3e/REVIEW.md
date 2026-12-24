VERDICT: PASS
PHASE/STEP: PHASE_10 / 10.3e (advisory, ahead of the formal start)
COMMIT: ee9929b (diff base 91351c5, backend/ and docs/)

No P0 or P1. One P2 and three P3 are open. REV-1321, 1323, 1324, 1325 and 1336 are resolved in the code; the old description of 1336 remains in two documents (REV-1357).

CHECKS
- R01 ✔ scope: backend, docs and report of this step. No migration, no control/ change. Shared code: idempotency.py, errors.py, throttling.py, settings (judged below).
- R02 ✔ rules: P10-D14 is in the packet (card 2026-12-24 07:21 UTC). The three technical limits (one run, 20 s, 6 a minute) are marked technical. One wording is too narrow: REV-1358.
- R03 ✔ integrity: a refused run stores no run, audit row or event (test `not_stored`).
- R04 ✔ races: see "Hiding rule" and "Advisory lock".
- R05 ✔ static: ruff check, ruff format --check, mypy (571 files), makemigrations --check: clean, own run.
- R06 ✔ permissions: no role gets a new permission. `hr.skill.read` is held by HR officer and manager only, `costing.rate.propose` by the cost officer only (1004 and the matrix test). The four roster and OPC lists stay 403 for them.
- R07 n/a, no UI in this step; open UI work: REV-1356.
- R08 ✔ secrecy: see "Refusals" and "New reads".
- R09 ✔ ownership: HR and costing only read roster and resource classes.
- R10 ✔ tests, own runs: 164 passed (HR races, outdated, idempotency, labour, disclosure) + 98 passed (matrix, both contracts, access, empty lists, engine races, step-7 security) + 4 temporary probes passed, deleted afterwards. A fifth probe failed on my own set-up (it tried to change an immutable date) and is no finding. Not run: full suite, performance test, frontend.
- R11 ✔ changed tests: pinned numbers of operations grew by the three reads; a too short search text ("4711", hit by a random id) became "Name 4711". Not weakened.
- R12 ✘ (P3) contract 10.8.0-draft agrees with the code; three documents are behind: REV-1357.
- R13 ✔ privacy: synthetic data only.
- R14 left to the employer at the Gate.

HIDING RULE: AS STRICT AS BEFORE
- The rule itself (disclosure.py) changed only by the clock calls. The set of visible runs has the same filter as before.
- Read again under the audit chain lock: skill class and its kind, group, due pay changes, newest pay record per person, minutes, visible runs. Any difference refuses the run.
- Not read again: the pay values and the members of the visible runs. Both rows are immutable, and their ids are compared. The threshold is a constant in the code. The permission is checked at the start only, at most some seconds earlier.
- Changes while the first part reads (it has no single snapshot) are caught too, because the second reading must equal the first.
- Writers of roster, skills, assignments, calendars and pay go through `unit_of_work`, so nothing changes between the second reading and the storing.
- Own probe: 7 overlapping groups of 9 people, preparing and storing in random order: 24 runs stored (12 hidden), 6 refused. For every stored run the verdict equals the one worked out again with exactly the runs that were visible when it was stored.

ENGINE (`prepare`, `transient`)
- Without `prepare` the path of every other caller is the same as before. `transient` is False by default, set only through `refuse_as`, and True only for the three new refusals.
- `prepare` runs after the claim, outside a transaction, not for a replay; its refusal is kept or released like one of the handler. The lease is 5 minutes, far above 20 s. If it were lost, `complete` fails and the write rolls back.
- The permission is still checked before the idempotency record.

ADVISORY LOCK
- Bound to the transaction. Own probes: taken during the calculation, free after an error, free after the connection was ended by force.

REFUSALS AND LIMITS
- The three refusals carry no field, person, class or kind of change. They depend on time and on ids of rows, not on an amount. A new pay record with the same value refuses as well. Only the HR officer can start a run, and he may read pay.
- The frame of the prepared run holds the rate for a moment; its field is not printed (`repr=False`), so an error report does not show it (tried).

NEW READS
- `GET /hr/members`: id, name, active, approved skills (id of the skill row and of the group). No line, crew, account, shift, level (trained or learner) or proposed / rejected skill.
- Judgement on "approved skills": acceptable. The two roles manage skill levels, need the id of the skill row for that, and the card is about names and skill groups. But it says who belongs to which group, which is more than two lists of names, so the employer should be told (REV-1358).
- `GET /hr/skill-groups`, `GET /costing/skill-groups`: id, code, name, active; machine classes are left out. The cost officer gets no person.

OUTDATED ESTIMATES
- `input_hash` is compared with the date of the estimate, so another day is no change. Own probe: 6 kinds of worlds (waiting, no labour, long decimals, missing unit, missing set-up time), 4 dates, 3 quantities, judged today, tomorrow and in 400 days: 216 checks, no false alarm.
- The hash covers no amount. The calculation of the hash was only moved, so stored estimates keep theirs.

ISSUES
- REV-1356 [P2] frontend/src — the new reads and refusals reach no user yet, and the report does not list this as open work. The HR pages and pick lists still depend on `resource.workforce.read` and `engineering.opc.read` (docs/ui/PHASE_10_UI.md:122-124), which HR does not hold, and there is no Persian text for `LABOUR_RUN_BUSY`, `LABOUR_DATA_CHANGED`, `LABOUR_RUN_TIME_LIMIT`. So the answer of the employer (P10-D14) has no effect for HR on the screen. — Repro: search the names in frontend/src: nothing. — Fix: use the three reads and add the texts before the Gate; list it. — Regression test: UI test with the HR officer (names and groups shown) and of one refusal.
- REV-1357 [P3] docs/ops/PHASE_10_JOBS.md:63, docs/security/PHASE_10_SECURITY_CHECKLIST.md:27 (T15) — both still say that a run holds the lock for its whole calculation, stops every other write and has only the ordinary limit of 600 a minute. The checklist is to be signed, so it must describe the present state. PHASE_10_UI.md:122-124 and 146 belong to REV-1356. — Fix: correct both; add the three refusals and `ALEEKHAN_RATE_LABOUR_RUN` to the runbook. — Test: none.
- REV-1358 [P3] docs/discovery/PHASE_10_DECISION_PACKET_DRAFT.md:78 and docs/security/PHASE_10_PERMISSION_MATRIX.md:97 — "Three small reads give the names only". `GET /hr/members` also shows who has which approved skill, people who are not active any more, and skills that start later (`hr/skills.py`, `list_members` filters only the end). — Fix: say so in the packet as our own choice and tell the employer; show a later start or leave such skills out. — Regression test: an approved skill that starts tomorrow.
- REV-1359 [P3] backend/platform_core/hr/refusals.py:55 — `LABOUR_DATA_PENDING` says "try again later" but is not in `TRANSIENT`: the same request with the same key gets the stored refusal for 24 hours, also after the job has applied the change. It was so before; now it is the only such refusal of a run that is kept, and it can also come from the second reading. The screen starts a new key after a definite refusal, so only other clients are affected. — Repro: from the code (`is_replayable_client_error`), not run. — Fix: add it to `TRANSIENT`, or say in API_RUNTIME that a new key is needed. — Regression test: pending, job runs, same key succeeds.

EMPLOYER ATTENTION
- منابع انسانی حالا علاوه بر نام کارکنان و گروه‌های مهارت، می‌بیند هر نفر چه مهارت تأییدشده‌ای دارد. اگر این را نمی‌خواهید، بگویید تا برداشته شود.
- کارشناس بها فقط نام گروه‌های مهارت را می‌بیند، نه نام افراد را.
- این دسترسی هنوز روی صفحه‌ها نیامده است و پیش از تأیید فاز باید اضافه شود.
