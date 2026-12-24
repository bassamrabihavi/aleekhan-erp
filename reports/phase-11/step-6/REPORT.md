# PHASE_11 step 11.6 — Integration, the part without PHASE_06/07 (preparatory)

```
PROJECT: Aleekhan
PHASE: PHASE_11 (NOT formally started; preparatory work)
STEP: 11.6 Integration: timers, dead runs, monitoring, events, retention
COMMIT SHA: 7ff3578 (base 54d0ec9)
BRANCH/PR: claude/project-thread-wcrwyw
STATUS: PARTIAL = the five gaps of the brief are closed and tested; what needs PHASE_06/07 or an open decision is not built. No step status, PASS or Gate is claimed.
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
```

## 1. Summary

- The runners of PHASE_11 have timer templates. Nothing is installed or enabled.
- A run whose process died is found and ended. A slow run that is alive is never touched. Dead housekeeping runs are repeated,
  at most 3 runs in a row; simulations and questions are not.
- `job_status`, `outbox_status` and page 36 show missing runners, stuck queues and a cost stop of the assistant.
- All event types of the phase are checked in one flow. Two effects had no event; they have one now.
- The 90-day deletion has its own hourly runner and is watched by its result.
- **No migration, no permission key, no grant, no outbound call. The assistant stays OFF.**

How it works: `docs/engine/PHASE_11_ENGINE.md` section 11. Operation: `docs/ops/JOB_MONITORING.md`, "11.6 additions".

## 2. The gaps

| Gap | What changed |
|---|---|
| 1 Timers | Units for `run_rule_simulations`, `run_ai_requests`, `run_housekeeping --queued` (every minute), `run_ai_retention` (hourly) and `run_housekeeping --all` (daily; it had no unit either). No time or memory limit, because that would stop a running job by force. With the assistant OFF `run_ai_requests` sends nothing and needs no provider or key |
| 2 Dead runs | `ops/liveness.py`: a runner holds a PostgreSQL session lock while it works; it disappears with the process. Dead = 30 minutes without a sign **and** no lock, checked again under the row lock. `jobs/recovery.py`: `FAILED / RUN_STALE`, repeat after 5, then 10 minutes, within 24 hours, not if a later run exists. A question is never sent again; the most it could cost is booked once |
| 3 Monitoring | New blocks `runners`, `queues`, `assistant` in `job_status`; `assistant` in `outbox_status`; exit 1 with `--fail-on warn` as before. Health: cost stop is `DOWN` with `AI_GATEWAY_COST_STOP`; a stop by the owner is no alarm. New subsystem `ai_text_retention`. Four new labels on page 36 |
| 4 Events | Added: an event for each question refused by a stop, and for questions and conversations closed by the retention. All types are version 1, in the catalogue and in the golden file (unchanged). **The phase has no consumer**; delivering everything again and in reverse order changes nothing. A test fails when a consumer is added |
| 5 Retention | `run_ai_retention`: one transaction per batch, goes on after a crash, also runs while the assistant is stopped. `AI_TEXTS_OVERDUE` when a text is 3 hours over its time |

## 3. Tests

| Group | Result | Log |
|---|---|---|
| Integration: killed and slow processes, races, retention, units | 24 passed | `pytest-integration.txt` |
| Monitoring and events | 42 passed | `pytest-monitoring-events.txt` |
| Races of PHASE_11, jobs, outbox, consumers | 130 passed | `pytest-races.txt` |
| Assistant | 1023 passed | `pytest-assistant.txt` |
| Rules, fields, schema, migrations of PHASE_11 | 263 passed | `pytest-rules-fields.txt` |
| PHASE_11 HTTP and planned contract | 110 passed | `pytest-api-phase11.txt` |
| Operations and integration of phases 02 to 06 | 213 passed | `pytest-other-phases-ops.txt` |
| Frontend unit tests, type check, eslint of `src/lib` | 249 passed, clean | `vitest.txt`, `typecheck.txt`, `eslint.txt` |
| Least-privilege roles, `job_status` as the app role | 320 passed | `roles-check.txt` |
| Nine deliberate faults | all caught in the end, see below | `deliberate-faults.txt` |
| ruff, mypy, Django check, missing migrations, secret scan, OpenAPI, report schema, units | clean | logs of the same name |

- The crash tests start a real process, kill it with `kill -9` and let another connection find the run. The slow tests hold a live process
  past its lease. The races use 3 to 4 connections.
- One fault (a conversation archived without an event) was **not** caught in the first round. The event test was extended; the
  second round catches it, and also a question that the retention cancels without an event. Its file ran again; the other groups ran before that change
  to one test file.
- `systemd-analyze` ran on copies with `/bin/true` in place of the interpreter, which is not installed here.
- Skipped: full CI (DEC-083), Playwright (only four label texts changed), tests with private sources, migrations up/down (none changed).
  `makemigrations --check` has no development database to compare with.

## 4. Not done

- **Forms of the modules do not read layouts.** What each form needs is in the engine notes, section 11.
- Nothing that needs PHASE_06 or PHASE_07 results.
- **No message to the owner** about a cost stop. It is visible only to somebody who looks at the monitoring.
- No timer runs `job_status` and `outbox_status`, and nothing turns their exit code into an alarm.
- `run_dxf_extractions` (PHASE_03) has no unit.
- The older units `capacity-solves` and `outbox-dispatcher` have time limits, the first also memory and CPU limits. They can end a
  running job by force, although DEC-024 is open.
- The drawing, solver and BOM runners judge a dead run by its start time only, so a slow one can be closed. They belong to other modules.
- The PHASE_11 runners were not run as the least-privilege database role; `roles_check.sh` covers only `job_status` of this step.
- A run that hangs but is alive is shown, and nothing ends it (DEC-024).
- `docs/integration/EVENT_CATALOGUE.md` has no rows of PHASE_11 (shared; merge at the formal start).

## 5. Risks

- **Backups keep the texts longer than 90 days.** The planned dumps stay up to 12 months. The texts are encrypted; after a restore the
  hourly pass deletes them again.
- A new server warns (`RUNNER_NEVER_SEEN`) until every timer has run once. That is intended.
- The locks need direct database connections. A pooler that shares sessions would break them; none is used.
- After `kill -9` PostgreSQL may keep the lock until the last statement ends. The run then counts as alive a little longer.
- Lease, waiting times, number of repeats and schedules are technical defaults; IT confirms them.
- A conversation title lives as long as the newest question of its conversation.

## 6. Questions for the employer

1. How is the owner told that the system stopped the assistant?
2. DEC-024: may a running job be ended by force, and may the limits of the older units do it?
3. Do the 90 days (DEC-137) also bind the backups?
4. The system repeats a housekeeping run whose process died. DEC-139 is about a repeat by a person and stays closed. Is that right?
   If not: `MAX_ATTEMPTS = 1`.
5. Still open for later steps: DEC-134, 135, 138 to 142, 144.

## 7. Rollback

Revert the commit. There is no migration and no data. The units are installed nowhere.

## 8. Addition: two people for going back and retiring (DEC-135), PENDING_COMMIT_SHA

**PROVISIONAL (DEC-068 default). The employer has not answered**; his answer wins. Sections 1 to 7 describe commit 7ff3578 and
are not changed. There is a migration now: 1104.

| Part | What changed |
|---|---|
| Rules and layouts | Going back makes a revision that waits for approval; the one in force stays. Neither who put it back nor an author of the restored content approves, rejects or publishes it, the owner included |
| Retiring a field | A request, then approve or reject by another person, or taken back by who asked. The field stays in use until the approval |
| Database | Migration `1104_phase11_two_people`: table for the requests, and both rules held by triggers. Its reverse is refused while PHASE_11 data exists |
| Gate and contract | DEC-135 opened with the label `PROVISIONAL (DEC-068 default)`; contract `0.9.0-unmerged` with four new operations, marked `x-aleekhan-provisional-by`. No permission key, no grant of a permission |
| Events | Four new types (requested, approved, rejected, withdrawn), version 1, in catalogue and golden file |
| Pages 42 and 47 | The text "waits for DEC-135" is replaced by the flow. Disabled buttons say why. The pages say that the rule is provisional |
| Way back to one person | Two flags, one small migration, texts: `docs/engine/PHASE_11_ENGINE.md`, section 12. A test runs it |

**Which recommendation applied.** Step 11.1 had recommended one person. The card of 2026-12-23 21:54 UTC recommended two people (REV-1175 and the
employer's earlier answers about a second person). It stayed unanswered for 2 hours, so DEC-068 applied the card's recommendation; the log says
PROVISIONAL. After the merge of the log the orchestrator ran the red tests again: `final-rules.txt` 172, `final-fields.txt` 194 and
`final-phase06.txt` 6 passed (the PHASE_06 registry test now names the PHASE_11 decisions).

| Test group | Result | Log |
|---|---|---|
| Rules, fields, schema, review cases, registry | 235 passed, **1 failed** (a) | `dec135-engine.txt` |
| HTTP, contracts, event catalogue | 243 passed, **1 failed** (b) | `dec135-api.txt` |
| Races of PHASE_11, route parity | 5235 passed | `dec135-races.txt` |
| Assistant | 1005 passed | `dec135-assistant.txt` |
| Migrations up and down, phases 03 to 06 and 11 | 47 passed | `dec135-migrations-a.txt`, `-b`, `-c` |
| Least-privilege roles | 321 passed | `dec135-roles-check.txt` |
| Frontend unit tests; type check and eslint | 252 passed; clean | `dec135-frontend-unit.txt`, `dec135-frontend-static.txt` |
| Playwright page 42 and 45 / page 47 and 36 | 4 and 7 passed | `dec135-e2e.txt`, `dec135-e2e-page47.txt` |
| Fidelity, enforced | page 42: 96.6 / 97.2 / 98.1 / 96.1 %, page 47: 98.2 / 96.1 / 96.4 / 96.5 % | `dec135-fidelity-42-47.txt`, `fidelity/` |
| ruff, mypy, Django check, missing migrations, OpenAPI, secret scan | clean | `dec135-*.txt` |

- (a) `test_the_numbers_of_the_proposals_are_those_of_the_decision_log` and (b) `test_blocked_operations_are_refused_and_decided_ones_are_logged`
  compare with `DECISION_LOG.csv`. They fail until DEC-135 is there as `PROVISIONAL`. With a made-up row in a temporary copy both pass
  (`dec135-log-row-copy.txt`). They were not weakened.
- Also red, and not caused by this addition: `test_production_registry_opens_the_approved_decisions_and_keeps_the_others_closed` (PHASE_06,
  `test_phase06_engine_services.py`) expects exactly four decisions in the registry; the PHASE_11 decisions were already there before. Its
  owner has to update it.
- `dec135-e2e.txt` holds a first run in which one test of page 47 failed: the synthetic rule named a decision that is in no registry. The seed
  was corrected; the page-47 file ran again.
- Found by the tests: with PHASE_11 data the reverse took 1104 away before 1103 refused, so its guards were gone. 1104 now refuses first.
- Screenshots of the new states at four sizes: `screenshots/`.
- Not possible: a restored version cannot be taken back by who put it back, only rejected by the second person, like every version in review.
- Real use still waits for the permissions (DEC-134): today every one of these operations ends with 403.

## 9. Addition: review issues of 11.6

| Issue | Status |
|---|---|
| REV-1191 | Closed. Unit and timer template `dxf-extractions`, without limits. A test holds that every runner with a window has a unit |
| REV-1192 | Closed for all three sweeps and the repeats: a row that fails is logged and counted, the rest goes on, exit code 1. Inside one batch of the deletion itself (one transaction) a failing row still stops that batch |
| REV-1193 | Closed. A lost lock is taken again at the next checkpoint; the exception is named in the engine notes, in `liveness.py` and under `RUNNER_LOST`. A gap up to that checkpoint remains |
| REV-1194 | Closed. Only what this call closed is counted; three parallel sweeps give 1 in all |

Tests: 105 passed (`dec135-rev119x.txt`). Without the re-check of the lock its test fails (`dec135-faults.txt`). Unit check: `dec135-systemd-verify.txt`.

**Rollback of this addition:** revert the commit after `migrate platform_core 1103_phase11_seed_rollback_guard`. The reverse is refused while PHASE_11 data exists.
