VERDICT: REWORK

(Advisory content review. PHASE_11 is not formally started, so this is not a formal step status or Gate result.)

PHASE/STEP: PHASE_11 / 11.3 Domain Engine (preparatory)
COMMIT: 49c4ece (part A), 2b3d4f8 (part B). b8b84a2 changes only the sha in REPORT.md / REPORT.json.

One P1: a phone number typed in groups of up to three digits reaches the provider message without any confirmation. Nothing leaves today: there is no provider, no network client, and every gate is closed. The rule engine, publish / rollback, budget, stop, retry and dead letters held against all probes.

CHECKS:
- R01 ✔ Only D2-D5, D8, D10, D11, D15, D17, D17a. No HTTP view, UI, grant or PHASE_06 file in the diff.
- R02 ✔ Open items are gated, not assumed: `rules/gates.py` `PROPOSAL_DECISION` all `None`, `ai/provider.py` `PROVIDERS` empty, `ai/policy.py` `RETENTION_DAYS = None`. DEC-110 / DEC-111 are in `DECISION_LOG.csv` l.156-157 and correctly not yet in the registry.
- R03 ✔ Migrations up / down rerun (PHASE_11 and PHASE_06 groups). 1102 and 1103 were changed in place: acceptable while they exist only on this branch, see the note below.
- R04 ✔ Races rerun (7 assistant, 12 engine). Each write leaves audit and event; 41 event types added, 0 of 358 changed (golden files compared by script).
- R05 ✔ Own differential test of the interpreter against exact fractions: 3947 random trees, 0 differences. Type confusion, NaN, exponent, Persian digits, 40 levels, a self-containing tree and more than 500 nodes are refused; widest tree 5 ms. DEC-111: an editor who is the owner cannot approve, publish or roll back his own content, also not through a restored copy made by somebody else.
- R06 n/a No API in this step.
- R07 n/a No UI.
- R08 ✘ REV-1141, REV-1142, REV-1143. Held: customer, brand, PO number, representative and record ids of people never in a sent message; no question or answer text in audit or outbox; an id the model was not given is refused; unknown tools end the question; the tool transaction is READ ONLY; the fake provider exists only in test. `secret_scan.py` rerun: 0 findings.
- R09 ✔ The AI package reads company data only through `ai/tools.py`; the new `reads.py` files hold no write. AI operations write only `platform_ai_*`, audit and outbox.
- R10 n/a No import or integration.
- R11 ✔ Queue, heartbeat, sweep and rollback work. Known gaps are declared in the report (timers, dead housekeeping run).
- R12 ✔ Reruns below. The 13 deliberate faults were judged from the log.
- R13 ✔ Engine notes and ERD updated. Statements to correct are in the issues.
- R14 n/a Left to the employer at Gate time.

RERUNS (own databases test_rev113_*, since dropped):
| Check | Result |
|---|---|
| assistant: static, filter, engine, races | 252 passed, same as the report |
| monitoring, rules, fields, expression, engine races, params / jobs | 167 passed |
| PHASE_11 migrations, integration events | 25 passed |
| sample of the existing group: PHASE_06 migrations, PHASE_01 step 7 ops | 30 passed |
| ruff, format, mypy (560 files), makemigrations --check, secret scan | clean |
| own probes: filter, assistant, force stop, expression, DEC-111 | results in the issues |
| remaining existing migrations, db_roundtrip, roles_check (309 / 0), PHASE_06 matrix | log only, not rerun |

CHANGES TO EXISTING FILES:
- `test_phase01_params_jobs_engine.py`: the new expectation is justified. A person without the right now gets `ACCESS_DENIED`, and the test also checks the audit row. It is stricter than before; DEC-024 is still tested for a person with the right.
- 1102 (start of a restored revision) and 1103 (heartbeat no longer blocks the rollback): correct. A database that already ran the 11.2 version does not get them; recreate it.

ISSUES:
- REV-1141 [P1] `backend/platform_core/ai/outbound.py:62` (`_DIGIT_RUN`), `:59` (`_DATE`), `:398` (`_kind_of`) — Contact data leaves without a refusal or a confirmation. Digit groups of up to three pass as "small numbers", and separators such as comma, Persian comma, slash with spaces, `|` or «و» are not seen as one number. A 4-2-4 grouping is taken for a date. DEC-110: contact data never. — Repro: `ask(…, "سفارش 091,234,567,89 دیر است؟")` -> state QUEUED at once, and the fake provider receives exactly this text. Same for `091، 234، 567، 89`, `091 / 234 / 567 / 89`, `091|234|567|89`, `۰۹۱ و ۲۳۴ و ۵۶۷ و ۸۹`; `9123-45-6789` passes as a date. An amount such as `850,000,000` passes the same way. The answer check uses the same function. — Fix: join digit groups over any short separator before judging; accept a date only with plausible year, month and day; let every other long digit group wait for confirmation or become the marker. Titles, notes and answers use the same rule. — Regression test: these forms, for a person with and without the customer right, in question, title, note and answer; real dates and quantities still pass.
- REV-1142 [P2] `outbound.py:187` (`NameBook.add`, `parts`), `:221` (`known`) — Part of a customer name leaves without a confirmation if it is an ordinary word plus an ending. The notes say that a part of a name becomes the marker. — Repro: customer «نساجی آزادی»; question «سفارش آزادی دیر است؟» («آزاد» + «ی») -> QUEUED and sent unchanged, with and without the customer right. — Fix: a word that is part of a known name and is not itself in the word list becomes the marker, or at least waits for confirmation; do not judge it by its stem. For a person without the right the answer must stay the same for an existing and an invented name. — Regression test: this case, both kinds of person.
- REV-1143 [P2] `backend/platform_core/jobs/service.py:295` (`force_kill`) — An attempt can avoid its audit row (P11-INV-10, SEC-02). The reason is written unchecked: with a NUL character or a lone surrogate the insert fails, the caller gets a server error and no row is kept. A reason that is not a text fails before the audit. The job is not stopped. — Repro: `force_kill(caller, run.pk, reason="abc\x00d")` -> `DataError`, no row. — Fix: clean the reason for the audit row (replace such characters, cut the length) and never fail on it. — Regression test: NUL, surrogate, `None`, a number, 5000 characters; each leaves one DENIED row.
- REV-1144 [P3] `outbound.py:411` (`_replace_names`, `ordinary_only`) with `runner.py` `_forbidden_question` — A customer whose name is only digits (for example «313») is not replaced for a person without the customer right. The second check stops the question, so nothing leaves, but it ends `OUTPUT_BLOCKED` while an invented number is sent. That shows that the customer exists, against the statement "the same answer" in REPORT section 5. — Fix: replace digit names in the first check and treat other bare numbers the same way. — Test: 313 (exists) and 314 (does not) give the same result.
- REV-1145 [P3] `outbound.py:482` (`value_allowed`) — A tool value is compared with full names only. `ALFAPOOSH-SPECIAL` and «آلفاپوش_ویژه» are allowed. In practice this reaches `order_type`, a code that an administrator types (`^[a-z][a-z0-9_]{2,63}$`). — Fix: check the parts of a name as well for values that are not a number, time or id. — Test: an order type that contains a customer name is withheld.
- REV-1146 [P3] `runner.py` `_still_allowed` — During a question only `ai.assistant.use` is checked again. If the right to read orders is taken away after the tool call, the result is still sent and answered. The notes say "right still there". — Repro: role revoked between call and next message -> ANSWERED. — Fix: check the permissions of the tools already used before each message and before the answer is stored, or state the limit (at most 180 seconds). — Test: revocation between tool and next message.
- REV-1147 [P3] `outbound.py` `screen_question`, `conversations.py` `ask` — Unusual texts. 4000 characters such as `1 1 1 …` take 5 s, «دستور» repeated 2 s, on the web thread; a lone surrogate gives a server error; a text of invisible characters is queued as an empty question and sent (costs money). — Fix: bound the patterns, refuse surrogates and a text that is empty after `canonical`. — Test: a time limit and the two texts.
- REV-1148 [P3] `outbound.py:66` (`_CONFIDENTIAL_WORDS`) — Common words for money are missing: «نرخ», «درآمد», «بدهی» (this one leaves without confirmation), `revenue`, `money`, `earnings`. No price or payroll can be returned, only the question itself leaves. — Fix: add them. — Test: extend the corpus.
- REV-1149 [P3] `budget.py` `settle` — A provider report above the calculated upper bound is booked without a sign (probe: 384 reserved, 3,000,000,000 booked). The next question is refused, so the ceiling reacts, but one false or unexpected report can block the assistant for the whole period without an explanation. — Fix: mark it (audit or reason code) and show it in the usage view. — Test: report above the bound.

REGISTRY LINES (for the coordinator): DEC-111 is implemented correctly; its line can be added after the rework. DEC-110 must wait until REV-1141 and REV-1142 are closed.

EMPLOYER ATTENTION:
- چیزی از شرکت بیرون نمی‌رود: دستیار خاموش است و هنوز سرویس‌دهنده‌ای ندارد.
- قانون «تأیید و انتشار با نفر دوم یا مالک، نه نویسنده» درست پیاده شده است.
- پیش از روشن شدن دستیار این‌ها لازم است: انتخاب سرویس‌دهنده و سقف هزینه، مدت نگهداری پرسش و پاسخ، و اینکه چه کسی از دستیار استفاده کند.
- نامی که با غلط املایی نوشته شود شناخته نمی‌شود؛ کاربر متن را پیش از ارسال می‌بیند و تأیید می‌کند. این را هنگام آزمون کاربری بررسی کنید.
