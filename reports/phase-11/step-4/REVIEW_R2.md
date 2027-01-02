VERDICT: PASS

(Advisory second review of the follow-ups. PHASE_11 is not formally started, so this is no formal step status and no Gate result.)

PHASE/STEP: PHASE_11 / 11.4 follow-ups
COMMIT: 4a2b58d (diff against f961d87)

No P0 or P1. REV-1161 to 1164 are closed. The new filter lets one thing pass that the earlier version nearly always stopped (REV-1165, P2): close it before the assistant is turned on.

EARLIER ISSUES:
| Issue | State | Evidence |
|---|---|---|
| REV-1161 | closed | `api/phase11/ops_views.py:160` catches `RequestDataTooBig`. Test rerun: 2,000,000 characters, with and without the right, one `DENIED` row each, job still running. Runtime notes name the refusals before the engine |
| REV-1162 | closed | Known ids are left out of the money check in question, answer and note; an unknown id and a typed «fee» stay refused. Rerun: four fixed ids, three with «fee». Side effect: REV-1165 |
| REV-1163 | closed for the listed inputs | Hardening file rerun. 20,000 nested lists still give 500 on the older endpoints; declared in REPORT section 9 |
| REV-1164 | closed | The tests now check the stored hash for form values, notes and titles, and `dismiss` of another person's note (404, same as an invented id). Tests rerun; the deliberate faults were read in the log, not repeated |

OUTBOUND FILTER (old and new version side by side, 60,000 random texts plus targeted cases):
- To the provider: no new way found. Screening of a typed question is unchanged. The second check before sending drops only ids of this question from the money check; the name check still reads the full text.
- Words split by an id are caught better than before: «قی <id> مت» was never stopped with this input, now always.
- In the answer shown to the person, and in a stored note: weaker in the cases of REV-1165. The model itself never receives a customer name, so this is a second line of defence.
- Amounts or phone numbers split by an id between plain spaces («021887 <id> 76655») passed before and pass now; no change.

SHARED CHANGES (existing endpoints):
- `engine/idempotency.py`: same hash for every valid body; only what used to be 500 is now 400.
- `api/idempotent.py`: only a path with NUL or longer than the column is new: 404.
- `api/pagination.py`: `page_size` with more than 9 characters is 400. The only valid input affected is one with many leading zeros; harmless.
- `api/problems.py`: only names that cannot be encoded change.

WHO CAN MOVE THE SWITCH OR REVOKE A TOOL:
- `ai/gateway.py:98` (`require_switch`) and `ai/tool_policy.py:165`: permission and the role `owner_admin`, in the service itself. IT with the permission gets 403 over HTTP for all three, and also in the service for the switch. No other code path changes the state, except the automatic stop (`suspend_for_cost`), which can only stop.
- A refused switch attempt is audited. A refused tool revocation is not; the documents do not promise it.

CHECKS:
- R01 ✔ Only the follow-ups and the owner rule; no UI, permission key or grant.
- R02 ✔ No invented rule. The answers of 08:14, 10:41 and 11:04 UTC are not in `control/decisions/` at this commit (declared); record them.
- R03 ✔ No model or migration in the diff.
- R04 ✔ A refused malformed request claims no key (rerun).
- R05 ✔ with REV-1165, 1166.
- R06 ✔ Contract file of PHASE_11 rerun, with the hardening file.
- R07 n/a No UI.
- R08 ✔ with REV-1165. Owner checks as above; no private text in the diff.
- R09 ✔ Views call services only.
- R10 n/a No import.
- R11 ✔ The rate limit is checked before the audited refusal (`api/base.py:27`).
- R12 ✔ Reruns below. ruff clean. mypy, migrations, secret scan and the full suite not repeated.
- R13 ✔ with REV-1167.
- R14 n/a Left to the employer at Gate time.

RERUNS (database `test_rev11`, dropped):
| Group | Result |
|---|---|
| hardening, system ids, PHASE_11 flows, assistant engine | 196 passed |
| PHASE_11 contract, idempotency, errors, assistant filter, its two review files | 900 passed |
| platform API, utilities, integration, BOLA, PHASE_01 flows, idempotency record | 116 passed |
| own probes (outside the repo) | REV-1165, 1166 |

ISSUES:
- REV-1165 [P2, before the assistant is turned on] `backend/platform_core/ai/outbound.py:82` (`_SYSTEM_ID`), `:998` (`answer_problem`), `:777` (`screen_note`) — A customer name, or parts of an amount or phone number, glued to a known record id passes. Before, the digits of the id made the filter refuse nearly all of these texts by accident. Now the id is removed for the digit check, while the name check still sees name and id as one word. — Repro: answer «سفارش <customer name><order id> آماده است [1]» with no space: `ANSWERED`, name visible; with a space: `OUTPUT_BLOCKED`. Function level, 2,000 random ids each: Persian name + id refused 1,985 before, 1,301 now; Latin name + `_` + id 1,978 before, 0 now, and the note stores that name as typed (22 before, 2,000 now). `1_<id>_2500000`, `021887_<id>_76655`: 500 of 500 before, 0 now. — Fix: also run the name check on the text with the known ids replaced by a space (answer and note), and do not accept `_` as the edge of an id. Tried in memory for the answer: Persian name 300 of 300, amount 300 of 300, Latin name 294 of 300 refused. — Test: these forms, for answer and note.
- REV-1166 [P3, 11.3 code, not changed here] `backend/platform_core/ai/outbound.py:274` (`_ordinary`) — A 10-character number with separators after «ماده», «سریال» or «محصول» crashes the filter: `int(',')` in `_national_id`. — Repro: `POST /ai/conversations/{id}/requests` with «وضعیت ماده 12,500,000»: 500, nothing stored or sent. «قیمت سفارش 12,500,000» is refused correctly. In an answer the same text ends as `INTERNAL_ERROR`. — Fix: judge the items only when all of them are digits. — Test: this question is refused, not 500.
- REV-1167 [P3] `reports/phase-11/step-4/REPORT.md:101`, `REPORT.json:4` — The sha is still `PENDING_COMMIT_SHA`. The test table shows the runs before the tool revocation was added; the later logs `final-pytest-*.txt` are not named, and one of them has 2 failures (76 passed) that were rerun alone and passed. Both files pass in my rerun. — Fix: fill in the sha, name the final logs and the two failures. No test needed.

EMPLOYER ATTENTION:
- دستیار هنوز خاموش است و هیچ پرسشی بیرون نمی‌رود.
- طبق تصمیم شما، روشن و خاموش کردن دستیار و قطع دسترسی آن به داده‌ها فقط با مالک است؛ واحد IT نمی‌تواند. توقف خودکار هنگام هزینه غیرعادی باقی مانده است.
- یک پرسش باز: هنگام توقف خودکار، چگونه به شما خبر داده شود؟ هنوز راهی برای ارسال پیام وجود ندارد.
