VERDICT: PASS

(Advisory content review. PHASE_11 is not formally started, so this is not a formal step status or Gate result.)

PHASE/STEP: PHASE_11 / 11.4 Backend/API (preparatory)
COMMIT: 2a64445 (base 0d3e11c). c7b5ff1 fills in the sha only.

No P0 or P1. No probe reached a record, question, answer or note of another person, and no private text was found outside its encrypted table. Two P2 must be closed before the permissions are granted (REV-1161) and before the assistant is turned on (REV-1162).

CHECKS:
- R01 ✔ Only the planned PHASE_11 operations. Existing files change only in helpers and tests for them. No permission key, grant, migration or UI.
- R02 ✔ The registry gains DEC-137 only, APPROVED in `DECISION_LOG.csv` l.192. With the delivered registry and every right, title, question and confirmation answer 409 with DEC-140, a note with DEC-138; nothing reaches the provider.
- R03 ✔ No model or migration in the diff. `makemigrations --check` clean (it cannot compare with a database here). Up/down not run: nothing changed.
- R04 ✔ Six parallel writes with one key: one row (one 201, five 409). A replay runs nothing twice.
- R05 ✔ Engine group rerun. The change to `disable` (audit row, no event) is justified. An 11.3 defect found on the way: REV-1162.
- R06 ✔ with REV-1161, 1163. 64 paths, 77 operations. About 4,300 odd requests: every answer fits the contract file, but some are 500. Stale ETag on 16 writes of real rules, fields and layouts: 412 each time.
- R07 n/a No UI in this step.
- R08 ✔ with REV-1161. Details below.
- R09 ✔ Views call services only; no direct write to a table of another module.
- R10 n/a No import.
- R11 ✔ Limits work, 429 carries `Retry-After`. Missing timers and per-cache counters are declared.
- R12 ✔ with REV-1162, 1164. Reruns below.
- R13 ✔ Runtime and engine notes and contract match the code, except the sentence in REV-1161. The unmerged contract is by agreement.
- R14 n/a Left to the employer at Gate time.

ACCEPTANCE:
- AI-01 ✔ A payroll question is refused and never sent; a model that asks for a payroll tool is refused (flow test rerun, own probe).
- AI-02 ✔ An order is unchanged after a request to cancel it; a note has no effect (flow test rerun).
- SEC-02: a job is never stopped ✔. "Every attempt is recorded" fails in one case: REV-1161.

SECURITY PROBES OVER HTTP (own scripts, outside the repo):
| Probe | Result |
|---|---|
| no or wrong session, all 77 operations | 401 |
| no CSRF token, every write | 403, nothing written |
| conversation, question, trace, note of another person (three people, also the owner) | 404, same body and headers as for an invented id |
| time of the answer, 120 pairs | 27.5 ms (exists) against 28.1 ms (does not) |
| list cursor of another person | empty page |
| name of an existing and an invented customer, for a person without the right | same answer |
| same key with another body or path | 422 |
| same key used by another person | a record of his own |
| replay after the right is lost | 403 |
| title, question, answer, note, refused text searched in every table and in the logs | not found |
| form values by class | S2 neither shown nor writable without the grant, same reason code as an unknown field; S2 value not in audit, events or stored answers |
| existing routes | none of the new paths is caught by an old one; main contract and version unchanged |

RERUNS (own databases, since dropped):
| Check | Result |
|---|---|
| PHASE_11 HTTP: contract and flows | 64 passed |
| route parity, contracts, permissions, settings | 5229 passed |
| PHASE_06 contract, registry, platform API | 173 passed |
| BOLA, login, idempotency + PHASE_11 contract again | 86 passed |
| rules, fields, monitoring, races | 179 passed |
| assistant without the filter file | **676 passed, 1 failed** (REV-1162) |
| ruff, format, mypy (581 files), Django check, secret scan | clean |
| assistant filter file | log only |

DELIBERATE FAULTS (6, in a copy): 3 caught, 3 survive (REV-1164).

ISSUES:
- REV-1161 [P2, before DEC-134 grants anything] `backend/platform_core/api/phase11/ops_views.py:158` (`_reason`) — An attempt to force-stop a job leaves no audit row when the body is larger than the limit (1 MiB). `RequestDataTooBig` is not an `APIException`, so it escapes before the engine writes the row. The job is not stopped. Same class as REV-1143. — Repro: `POST /admin/jobs/{id}/request-force-cancel` with a reason of 2,000,000 characters, with and without the right: 413, 0 rows. — Fix: treat an unreadable body as an empty reason, as for the other wrong bodies. In `PHASE_11_RUNTIME.md` section 4 ("Every attempt is audited") also name the refusals before the engine: CSRF 403 and rate limit 429. — Test: an oversized body leaves one DENIED row, for a person with and without the right.
- REV-1162 [P2, before the assistant is turned on; 11.3 code, not changed by this commit] `backend/platform_core/ai/runner.py:256` (`_forbidden_question`), `backend/platform_core/ai/outbound.py:468` — A harmless question about a material is sometimes refused `OUTPUT_BLOCKED`. The code of the material is replaced by its record id, and the money filter reads letters of that id as «fee» (`39fee67e-…`, `…f-ee…`, `f6ee`). — Repro: 369 of 20,000 random ids are hit (1.8 %); 2 of 40 full runs of the stock question were refused. For one material it happens every time, because its id is fixed. This also makes `test_phase11_ai.py::test_the_stock_tool_behind_its_condition` fail at random. — Fix: leave out ids that the system itself put in place of a resolved code before the check, also in the answer check; an id typed by the user stays judged. — Test: a fixed id that contains `fee` works end to end; «fee» typed by the user is still refused.
- REV-1163 [P3] shared code: `engine/idempotency.py:88` (`canonical_request`), `api/pagination.py`, `api/problems.py`; new: `api/phase11/common.py` (`write11`) — Malformed input ends in 500 instead of 400. Nothing is written and no text leaks. Cases: a lone surrogate (`"\ud800"`) as a value or as an unknown field name; `%00` or a very long `field_key` / `entity_scope` in the path of a write; `page_size` of 5000 digits; a cursor with NUL in `listFormLayouts`; `1e999` or 20,000 nested lists in the body of confirm, cancel, archive and simulate. The surrogate and the path case also occur on the existing `/admin/dynamic-fields`, so this is older than the step. — Fix: refuse them once in the shared layer; check the path keys before `run_idempotent`. — Test: these inputs give 400 or 404.
- REV-1164 [P3] `backend/platform_core/tests/test_api_phase11_flows.py` — The code is right, but no test fails when (a) `private=True` is removed from `updateDynamicFieldValues`, (b) the same from `createAiActionProposal`, (c) the owner check is removed from `proposals.dismiss`, so that anybody with the right could dismiss a note of another person. — Fix: check the stored hash for both writes as for the question; add `dismiss` to the test of another person's records.

WHO CAN STOP THE GATEWAY (requested list; decision of 08:14 UTC, later than this commit, so no defect):
- `ai/gateway.py:127` (`disable`): checks only the permission `ai.gateway.disable`, no owner role. Any holder can stop it; `test_holder_passes_and_everybody_else_is_refused` even expects that. The view `ai_views.py` (`DisableGatewayView`) adds nothing.
- `ai/gateway.py:84` (`enable`) also has no owner check, only the permission. `budget.set_budget` shows the pattern (`require_owner_admin`).
- `docs/discovery/PHASE_11_DISCOVERY.md:278` proposes "OA, IT" for `ai.gateway.disable`. The DEC-134 migration must not grant it to IT. The contract text of `disableAiGateway` and `NARROWER` in `test_api_phase11_contract.py` change with it.
- The system stops it itself after an impossible cost report (`suspend_for_cost`). It is no person, but the question of any user can trigger it. Keep or drop this explicitly.
- Same effect without the switch: `ai.tool_policy.revoke`, proposed for "OA, IT" (line 280), lets IT revoke every tool, and then no question gets data. The decision should say whether this is meant.

EMPLOYER ATTENTION:
- دستیار هنوز خاموش است و هیچ پرسشی بیرون نمی‌رود.
- برای باز شدن این صفحه‌ها باید مشخص شود چه کسی کدام اجازه را دارد (DEC-134).
- طبق تصمیم شما فقط مالک دستیار را روشن و خاموش می‌کند. دو پرسش می‌ماند: آیا سیستم اجازه دارد هنگام گزارش هزینه غیرممکن، خودش دستیار را متوقف کند؟ و آیا واحد IT اجازه دارد دسترسی دستیار به داده‌ها را لغو کند؟
