VERDICT: REWORK

(Advisory. PHASE_11 is not formally started, so this is no formal step status and no Gate result.)

PHASE/STEP: PHASE_11 / 11.4, second follow-up (REPORT.md section 10), and the conflict resolution of the PHASE_06 merge
COMMIT: dc909ca (follow-up bb17f71, base ea65dde), read and run at 343d862

One P1: with DEC-136 opened, the author of a layout can change the live form alone through a rollback (REV-1175). REV-1165 and 1166 are closed. The merge is correct, except for one wrong rollback command in a document (REV-1177). Nothing is reachable today: nobody holds the permissions and the assistant is off.

EARLIER ISSUES:
| Issue | State | Evidence |
|---|---|---|
| REV-1165 | closed | Own probe, below |
| REV-1166 | closed | 150,000 random texts with numbers and separators through question, answer and note: no exception. The question of the review is refused and stored |
| REV-1167 | closed | Final logs and the two failures are named (`REPORT.md:69`) |
| Refused revocation not audited | closed | One `DENIED` row, also for an unknown id (tests rerun). The row is written before the unit of work opens (`ai_views.py`, `_OwnerView`) |

REV-1165, OWN GLUED FORMS (about 85 forms, 200 random ids each, answer and note):
- Names in Persian and Latin, before, after, between and split by one or two ids; with `_ - . / :`, half-space, tatweel, zero-width and direction marks, Markdown, capitals, full-width letters; customer numbers. Amounts, phone, card, account and national numbers, e-mail, currency words, split words, Persian digits.
- No form passes **because of** a known id. What passed also passes without any id, in the old version too: `t.me/…`, a name glued to an ordinary word («مشتری<name>»), a plain 7-digit number in a note, a customer number in the note of a person who may not see customers.
- A name glued to an id the system does **not** know (invented by the model) passes in 8 (Persian) and 19 (Latin, `_`) of 2,000. Included in REV-1176.

DEC-136 AS LOGGED («five forms; a second person approves a change; mandatory only for records after its start»):
- Five forms only: ✔ (`form_fields.py`, test).
- Second person: ✔ for approving a layout and publishing a field; creator, editor and submitter count, the owner has no exception. ✘ for rollback and retirement (REV-1175).
- Mandatory only for new records: ✔ (`layouts.py`, `demanded`): a duty that was dropped and came back starts again.
- S3 is named as a design limit, not as his words: ✔.

MERGE:
- 1101 depends on `0060_dec015_matrix_v61`; one leaf, 1103; all head pins agree; migration from zero and down to 0060 and up again pass.
- Registry holds exactly DEC-015, 016, 095, 097 and DEC-110, 111, 133, 136, 137, each APPROVED in the log. DEC-096 (PROVISIONAL) is not in it.
- The two tests that waited for the log entry of DEC-136 now pass.

CHECKS:
- R01 ✔ Only the follow-up items.
- R02 ✘ REV-1175.
- R03 ✔ No new migration; up / down of 1101 to 1103 rerun.
- R04 ✔ Audit and event with every change; refusals audited outside the rolled-back unit of work.
- R05 ✔ with REV-1175.
- R06 ✔ Contract markers equal the gates (test); `EffectiveLayoutField` equals the answer.
- R07 n/a
- R08 ✔ with REV-1176. The label of an S2 field is absent for a person who may not see it (test).
- R09 ✔ Views call services only.
- R10 n/a
- R11 ✔
- R12 ✔ Reruns below; ruff clean. mypy, secret scan and the full suite not repeated.
- R13 ✔ with REV-1177.
- R14 n/a Left to the employer at Gate time.

RERUNS (databases dropped):
| Group | Result |
|---|---|
| PHASE_11 contract, HTTP, flows, hardening, rules, fields, system ids, migrations; rule registry; PHASE_06 contract | 475 passed |
| own probes (outside the repo) | above |

ISSUES:
- REV-1175 [P1] `backend/platform_core/rules/gates.py:62` and `:58`; `backend/platform_core/params/layouts.py:438`, `:458` (`needs_review=False`), `:73`; `backend/platform_core/params/fields.py:180` — The author of a layout can put his older layout back in force alone, and the author of a field can retire it alone. The log says a second person approves a change. The same question is open for rules (DEC-135), and there the author is refused at least. The report admits that the answer does not speak about it, yet the gate is open and the contract marks both as decided by DEC-136. The earlier approval covered the old content, not the change of today's form. — Repro (real registry, author also holding the publish permissions): publish layouts 1 and 2, then `rollback_layout` by the author: status PUBLISHED, `published_by` = author, `decided_by` empty, in force at once. `retire_field` by the author: RETIRED. — Fix: close both behind an open decision (for the rollback DEC-135 fits), or require a second person (`needs_review=True`; a decision step for the retirement). Correct the contract markers and the documents, and ask the employer. — Test: author alone is refused for both, with the real registry.
- REV-1176 [P3] `backend/platform_core/ai/outbound.py:1017` (`answer_problem`) — (a) Correct answers are refused when figures stand on both sides of an id with spaces only, also when a tool **did** return them: «سریال 7731 <id> 480», «<id> 480 <id> 1200»: 200 of 200 refused, 0 before. `REPORT.md:176` says this happens to figures no tool returned. With a word, sign or unit between them the answer passes. (b) A name glued to an unknown id passes in about 1 % (above). — Fix: (a) judge the parts beside an id separately when each is a returned figure, or correct the report; (b) run the name check with every id replaced, not only the known ones. — Test: both forms.
- REV-1177 [P3] `docs/db/PHASE_11_ERD.md:55` — The rollback command still names `0057_phase06_count_entry_mark`. It would also undo 0058 to 0060 of PHASE_06, among them the permission matrix v6.1. — Fix: `0060_dec015_matrix_v61`. No test needed.

EMPLOYER ATTENTION:
- یک پرسش باز (DEC-136): آیا برگرداندن فرم به نسخه قبلی و کنار گذاشتن یک فیلد هم نفر دوم می‌خواهد؟ پیشنهاد: بله، مثل بقیه تغییرهای فرم.
- دستیار هنوز خاموش است و هیچ پرسشی بیرون نمی‌رود.
