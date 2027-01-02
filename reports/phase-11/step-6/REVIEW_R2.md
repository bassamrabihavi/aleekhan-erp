VERDICT: PASS
(advisory: PHASE_11 is not formally started, so this claims no formal step status)

PHASE/STEP: PHASE_11 / 11.6, second round. COMMIT: d5aa293 (code), e55b490 (log, registry test), HEAD f5f7255. Diff base 7ff3578.
Not judged: the PHASE_06 log and test lines that came in with merge fe530c1.
All runs below are the reviewer's own, in /tmp/wt11 with databases test_rev11*, unless a line says "by reading".

## Round 1 issues
- REV-1191 closed (by reading): `ops/systemd/aleekhan-dxf-extractions.{service,timer}` exist, and a test asks a unit for every runner with a window.
- REV-1192 closed: own case, one stuck question whose budget settlement raises, one healthy stuck question, one question 91 days old. `run_ai_retention` gave failed=1, swept=1, questions=1 and exit code 1. A failing row inside one retention batch still stops that batch (disclosed).
- REV-1193 closed: own case, the backend was terminated during a job. After the next checkpoint another connection saw the lock held, and a sweep with lease zero closed nothing; the run ended SUCCEEDED and the lock was free afterwards. Until that checkpoint the run is unprotected (disclosed in the docs).
- REV-1194 closed (by reading): `rules/simulation.py` `_close` counts only what this call closed.
- `test_phase11_integration.py`: 29 passed.

## DEC-135 (two people): attempts to get round it
- Service: the authors of a restored revision are creator, later editor, golden-case author and whoever put it back. Each was refused approve, reject and publish, the owner included. A restore of a restore keeps all earlier authors and both restorers. A person outside the list could approve and publish.
- Races: 6 rounds of 5 threads (approve, second approve, reject, withdraw, new request). One decision each time, the others VERSION_CONFLICT; the field was RETIRED only with an APPROVED request; event counts were right.
- HTTP: spoofed `requested_by`/`decided_by` 400; asker, author and owner-as-author 403; withdrawal by another person 403; another person reusing the idempotency key 409; no permission 403; PATCH/DELETE 404; missing If-Match or key 428; second person 200, replay 200; publishing by the asker after approval 403.
- Direct SQL with only `grants.sql`: retire alone, insert as APPROVED, no asker, decide as asker or author, change asker/field/authors, DELETE, TRUNCATE, disable trigger, start a restored row past IN_REVIEW, drop its origin, clear authors, jump to PUBLISHED: all refused, layouts and rules. Two limits: REV-1202, and the database cannot know who really acts (SQL can name another person's id).
- Layout starting in future: retiring a field it demands is refused (FIELD_MANDATORY_IN_USE); an optional field is allowed. The gap is REV-1201.

## CHECKS
- R01 ok: the diff stays in 11.6, DEC-135 and the round 1 fixes.
- R02 ok: DEC-135 is PROVISIONAL (DEC-068 default) in `control/decisions/DECISION_LOG.csv:236-237`, `engine/rules.py` and on the pages; the way back is in `docs/engine/PHASE_11_ENGINE.md:349`.
- R03 ok, with REV-1202: `test_phase11_migrations.py`, `test_phase11_schema.py`, `test_phase11_events.py` 117 passed (1104 forward, reverse, refusal with a retirement row present, all-or-nothing); races above.
- R04 ok: one decision per race, replays answer the first result; one audit row and one event per effect. The retirement event carries only id, field_key and status, the reason stays in the audit (own case).
- R05 ok, with REV-1201: chains and future layouts above.
- R06 ok: HTTP cases above (idempotency, If-Match, permission per action). OpenAPI validation: report log only.
- R07 ok, with REV-1203: Playwright RULE-02 (page 47) and LAYOUT-01 (page 42) 2 passed, backend-down 1 passed; `tsc --noEmit` clean; vitest phase11 and phase11b 41 passed. Viewed: page 42 retirement at 1440 and 390, page 47 rollback at 1440.
- R08 ok: refusal on the server and in the database; `ops/db/roles_check.sh` passed=321 failed=0, DELETE on the new table denied. No private data, password or PII seen in the diff; secret scan: report log only (findings=0).
- R09 ok (by reading): changes stay in the owning modules.
- R10 n/a: no import or external integration in this range.
- R11 ok: failing row, lost connection and sweep cases above. Backup and restore not in this range.
- R12 ok with a limit: the runs above were reproduced by the reviewer. Not rerun: ruff, mypy, fidelity, the full backend and E2E suites, assistant tests; for these there are only the report's logs.
- R13 ok: docs match behaviour where compared.
- R14 n/a: left to the employer.

Pages 42 and 47: the text says "قاعده موقت تا پاسخ کارفرما (DEC-135)" (short form "DEC-135، موقت" in the page 47 gate list). The reasons on disabled buttons are true for asker, author, another person's withdrawal, a waiting request and an unpublished field; exception REV-1203.

ISSUES:
- REV-1201 [P2] backend/platform_core/migrations/1102_phase11_db_guards.py:815 — the guard only looks at whether the retired field itself is required. A field that another field's `required_if` reads can be retired, and that other field's duty disappears without warning. The line is older than this round, but DEC-135 now opens retirement — repro (own case): published layout with field a and field b (`required_if` a > 5); with a=6, clearing b gives FIELD_REQUIRED; the retirement of a is asked and approved without a warning; clearing b is now saved. `params/layouts.py:627` documents that a condition over a retired field demands nothing, so the engine does this on purpose, but nobody who approves is told — expected: refuse while a layout in use or starting later reads the field in a condition, in the database and with a clear service message — regression test required: current layout, future layout, and allowed after a layout without the condition took over.
- REV-1202 [P3] backend/platform_core/migrations/1104_phase11_two_people.py:47 — direct SQL can set a request to APPROVED and leave the field PUBLISHED, then add another PENDING request. The service does both in one transaction, so it is not reachable there — expected: a deferred check that an APPROVED request has a RETIRED field at commit, or a line in the docs — regression test required if the check is added.
- REV-1203 [P3] frontend/src/pages/DynamicFields.tsx:192 — if the list of requests fails to load, the disabled retire button still says the requests are "not received yet"; the error is shown lower in the dialog (by reading) — expected: a separate reason for a failed load — regression test: optional.

EMPLOYER ATTENTION:
- تأیید یا تغییر DEC-135 (موقت): بازگرداندن نسخه قبلی قانون یا چیدمان و بازنشسته کردن فیلد دو نفر می‌خواهد و مالک هم استثنا نیست.
- نسخه بازگردانده‌شده را خود درخواست‌دهنده نمی‌تواند پس بگیرد؛ فقط نفر دوم آن را رد می‌کند.
- بازنشستگی فیلد راه برگشت ندارد.
- تقسیم مجوزها هنوز منتظر DEC-134 است.
