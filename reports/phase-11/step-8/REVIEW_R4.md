VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status and no Gate)

PHASE/STEP: PHASE_11 / 11.8 draft, round 4   COMMIT: `a544b55f` (PHASE_11 parts of `565a7f90..HEAD`: `45951b3d`, `08467f25`, `6f6c5cd2`)

No P0/P1. One P2: the rollback line of the report draft would also undo approved work of another phase. REV-1261..1263 are fixed.

## Own runs (worktree at `a544b55f`, clean)

| Run | Result |
|---|---|
| pytest: rules, key copy, registry, API flows, planned and committed contract, races, monitoring, contract of PHASE_06, schema of PHASE_02 and 05 | 473 passed; the two tests that waited for the log rows are among them |
| pytest: migrations of PHASE_11 and PHASE_03 (head pins, back to 0063 and forward) | 14 passed |
| pytest: DEC-011 (PHASE_04), matrix of PHASE_06 | 33 passed |
| own attack tests on DEC-139 (temporary, removed) | below |
| ruff, format, mypy (617 files), tsc, eslint on `src` and `e2e`, `makemigrations --check` | clean |
| vitest, all | 311 passed |

Not rerun: full backend suite, drill, rollback rehearsal, roles check, Playwright, fidelity (their logs and one screenshot were read).

**Attack on DEC-139** (test permissions; each of retry, replay, discard)

| Attempt | Result |
|---|---|
| as delivered, owner and IT | 403; none of the planned keys is in the catalogue, no grant exists |
| permission without the role; IT discards | 403, nothing changed |
| old MFA | 401. If the permission lacks its MFA flag: **200**, see REV-1272 |
| role expired; also with a key that was already answered | 403 |
| same key with another reason, or for another record | 422; same click twice: one effect, same answer |
| no key / reason too long, control character, extra field | 428 / 400 |
| old version | 412 (retry of a repeated run: 409) |
| protected, running, module job | refused, nothing changed |
| two people at once; replay against discard | one wins, the other is refused |
| replay or discard after a discard | refused |
| person and system repeat the same dead run | one repeat only |
| registry line removed | 409 with DEC-139, nothing changed |

CHECKS:
- R01 ok — the merge and two decisions; no new migration of PHASE_11, no grant.
- R02 ok — DEC-144 APPROVED and DEC-139 PROVISIONAL agree in csv, md, addendum, status file, registry, contract and page. The order of product, line and unit is marked as our reading. The cards themselves are not in the repository.
- R03 ok — a discard keeps the row (status DISCARDED), so the default deletes nothing; it is final, limited to the owner, and follows REV-0133 of 2026-11-10.
- R04 ok — one repeat per run also by the database (`retry_of` unique).
- R05 ok — contract `0.14.0-unmerged`; seven operations stay blocked.
- R06 ok, with REV-1272 — role and permission are both needed.
- R07 ok — page 36 says «پیش‌فرض موقت» at the list and in the retry dialog; page 47 no longer says temporary.
- R08 ok — each success has one audit row with person and reason. A refused attempt leaves none, as for the other operations.
- R09 ok — merge of `ActionError.tsx` and `errorLabels.ts` keeps both sides; registry holds DEC-011 and all PHASE_11 lines; 1101 follows 0063.
- R10 ok — `--first-run` stops before a key would leave the copy (tests in the run above).
- R11 ok, with REV-1271 and REV-1273.
- R12 ok — answers show no content of an event; no secret or personal data in the new files.
- R13 ok — each point of DEC-139 has a test, also the way back and the missing grant.
- R14 n/a — employer, at Gate time.

ISSUES:
- REV-1271 [P2] `reports/phase-11/step-8/PHASE_REPORT_DRAFT.md:266` (also `:109`) — The rollback command is still `migrate platform_core 0061_dec017_matrix_v62`. Since the merge 1101 follows 0063, so this command would also take back 0062 and 0063: the approved DEC-011 (publishing right of the planning manager, columns of the time method). `docs/db/PHASE_11_ERD.md:56` is right. — Repro: read `1101_phase11_schema.py` dependencies. — Fix: `0063_dec011_time_method` in both lines. — Regression test: not required.
- REV-1272 [P3] `backend/platform_core/jobs/retry.py:49`, `ops/dead_letters.py:_move` — The texts promise a fresh MFA, but it depends only on the flag `mfa_step_up` of a permission that does not exist yet. With the flag forgotten all three, also the final discard, work with an old MFA. The role is checked in the code for exactly this kind of mistake, MFA is not. — Repro: set the flag of the test permissions to false, use a session with old MFA: 200. — Fix: demand it in the code too, or a test that the matrix of DEC-134 must give these keys the flag. — Regression test: required.
- REV-1273 [P3] Texts out of date or missing: `PHASE_REPORT_DRAFT.md:22, 175` and `OPEN_ITEMS.md:3` (log rows "not in it yet", two tests "red"; both are settled by the last merge); `docs/ops/JOB_MONITORING.md:112`, `docs/integration/README.md:239-244`, `engine/outbox.py:9, 491-493`, `ops/dead_letters.py:3` (dead letters "from the server console only", no HTTP operation; a pointer to the planned contract of PHASE_11 is enough); `PHASE_11_ENGINE.md` section 14, way back: a repeat that is already queued still runs after the decision is taken back (seen: `picked 1`, SUCCEEDED). — Regression test: not required.

EMPLOYER ATTENTION:
- DEC-139 موقت است و پاسخ شما را ندارد: مالک و IT کار یا رویداد ناموفق را تکرار می‌کنند و فقط مالک رویداد را برای همیشه کنار می‌گذارد. تأیید می‌کنید؟ تا تقسیم اجازه‌ها (DEC-134) هیچ‌کس نمی‌تواند از آن استفاده کند.
- نقش «مدیریت (فقط مشاهده)» از فاز ۱ بخش بالای صفحه سلامت سامانه را می‌بیند. بماند یا فقط مالک و IT ببینند؟
- این بررسی مشورتی است و هیچ گام یا Gate را تأیید نمی‌کند.
