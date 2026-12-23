VERDICT: REWORK
PHASE/STEP: PHASE_07 / 07.3 part A — pure production engine (WORK AHEAD, phase not formally started)    COMMIT: 5267ec3 (engine rework 2 = 0abc11f; kit confirmation = 5267ec3)
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 3, 2026-12-23, cloud-vm (no PostgreSQL used, ALEEKHAN_PRIVATE_DIR not set). The database part (07.2) is not reviewed here.
MEANING: REV-0941 to 0945 are closed and the counting rule is right when the pieces that leave a kit are separate pieces. One P1 is left: the person is asked the wrong question. "Nothing is cut or joined here" can be true and the count is still too high. The repair is small: the question, not the counting rule. After it, the rule "every cut part has an operation of its own" can become a warning.

HISTORY:
- Round 1 (2c03b17): PASS, REV-0931 to 0937. Its statement "no route is counted too high" was wrong.
- Round 2 (ebb2820): REWORK, REV-0941 to 0943 (P1), 0944 and 0945 (P3).
- Round 3 (5267ec3): REWORK, REV-0951 (P1), 0952 (P2), 0953 (P3).

CHECKS:
- R01 ✔ `git diff --stat ebb2820 HEAD` for `production/`, PHASE_07 tests, discovery, contract, reports: in scope. `models.py`, guards and DB tests belong to 07.2.
- R02 ✔ policy.py: APPROVED holds DEC-116 only; DEC-114 and DEC-115 are marked PROVISIONAL (DEC-068); DEC-117 and DEC-018 are in RECOMMENDED only.
- R03 n/a here (database part: other review).
- R04 ✘ Finished 9 where 8 bodies exist, after an honest confirmation (REV-0951).
- R05 ✘ The tests cover a *false* confirmation, not a true one that is still counted too high (REV-0951).
- R06 ✔ (contract) planned contract test passes. The meaning of the confirmation must change (REV-0951).
- R07 n/a No UI.
- R08 ✔ secret_scan findings=0; synthetic data only.
- R09 ✔ The engine files import no Django and write nothing.
- R10 n/a. R11 n/a.
- R12 ✔ Re-run: ruff check and format pass (825 files); mypy 524 files, no issue; engine + planned contract 244 passed (215 + 29, as reported); backend without DB 975 passed, 6 skipped, as reported. The campaign at scale 20 was not repeated.
- R13 ✘ Discovery 7.2.1: the definition of a kit contradicts its confirmation (REV-0951); "the total stays right" is not always true (REV-0953).
- R14 n/a Left to the employer at Gate time.

ROUND 2 ISSUES (my own routes, not the rewritten ones):
- REV-0941 closed: 02, 13, 15, 20, 27, 39 right in 200 of 200 runs; 26 (work on one of two fixed handles) refused with a useful text; 03 only too low, with warnings.
- REV-0942 closed: 36 right in 200 of 200 runs.
- REV-0943 closed: 38 right in 200 of 200 runs, warning names both operations.
- REV-0944 closed: 16 warns with `COUNTED_AS_ONE_UNIT` and both operations.
- REV-0945 closed: the text now limits the claim to the tested routes.

INDEPENDENT ORACLE (own scripts, not in the repository). 41 earlier routes, 8 new ones, and random processes of my own generator (2 to 4 parts, joins, parallel work with material coming in, nested assembly, parts named in any permitted way; 25 runs each). Two kinds of process, 1 500 each: (a) every part leaves the kit as its own piece; (b) one part comes in ready made and is worked on directly.

| Random processes | Current rule | Scratch copy without "every cut part has its own operation" |
|---|---|---|
| (a) separate pieces: too high | **0** | **0** |
| (a) too low, warned | 43 | 0 |
| (a) refused, `OPERATION_UNIT_UNCLEAR` | 280 | 0 |
| (a) refused, `SHARED_UNIT_ROUTE_NOT_SUPPORTED` | 195 | 247 |
| (a) right in every run | 982 | 1 253 |
| (b) one ready-made part: too high | **38** | **58** |

One further process of kind (b) did not reach the plan after replacement, in both columns; not analysed.

OPINION ON THE PROPOSAL "every cut part has an operation of its own":
- **Yes, it can become a warning, but only together with REV-0951.** When the confirmed statement is true in the sense "separate pieces", I found no too-high count without the rule: 0 of 1 500 random processes; routes 01, 05, 08, 11, 21, 30, 32 and 33 are all accepted and right in 200 of 200 runs; 03 and 29 become right instead of too low.
- **Not with today's question.** The rule catches some of the ready-made cases by luck (route 52: right with the rule, too high without). It does not catch them all (routes 50, 51), so it is no protection to rely on.
- This is testing, not a proof. The reason it holds: two parallel operations can share a piece only if that piece existed before both, and the corrected statement excludes exactly that.

REFUSALS IN PRACTICE:
- Acceptable: 23 (a strip named as a part), 26 and 35 (one of several pieces): the text says what to write. Two parallel groups directly after one another on one unit (`SHARED_UNIT_ROUTE_NOT_SUPPORTED`): a joining step between them solves it, but the text does not say so.
- Not acceptable for long: the eight routes above. See REV-0952.

ISSUES:
- REV-0951 [P1] docs/api/planned/phase-07.yaml (`KitConfirmation`, `confirmed_kit_operation_ids`), route.py `_KIT`, models.py `WorkOrderKit`, discovery 7.2.1 — the releasing person states "nothing is cut or joined there". What the count needs is something else: that parallel operations behind the kit do not work on the same piece. — repro: material and a **ready-cut** body are checked [no part] → edge paint of the body [body] and gluing the lining onto it [lining] in parallel → assembly → QC → pack; 10 bags, one spoiled at each. Nothing is cut or joined at the check, so the honest answer is yes. Result: attainable and finished 9, 8 bodies are left; the only warning is `OPERATION_WITHOUT_PART` for the check. Every BOM part has an operation, so the rule above does not help. TC/01 has such a start: PCK-010 "receive part and material". — the opposite error: discovery 7.2.1 counts "common cutting" and "a strip" as kits, and they are counted right (route 54), but there something **is** cut, so an honest person cannot confirm; one cutting operation for several parts (SHOE-020) cannot name one part either. — also without a kit: two starts, [body] and [lining], that both work on one ready-made body are counted apart, and nobody is asked. — expected fix: ask for the fact that is used. Best: the route check lists the pairs of parallel operations that are counted as *separate pieces* (the mirror of `COUNTED_AS_ONE_UNIT`), two starts included, and the person confirms that these never work on the same piece. At least: change the statement to "each part leaves here as its own piece; operations behind it that name different parts never work on the same piece". Cutting then is allowed. If the statement is not true, engineering names the same part or the assembly on both. — regression test required: this route, 51 (zip then paint, lining in parallel), common cutting confirmed, two starts on one piece.
- REV-0952 [P2] route.py `_shared_pairs` (`missing`) — a BOM part without an operation (bought in, cut elsewhere, forgotten) stops the release of ordinary routes of bag, belt and shoe, although it has nothing to do with the operations named. If the part is bought in, engineering would have to invent an operation. — expected fix: with or after REV-0951, turn the refusal into the warning `PART_WITHOUT_OPERATION` and count the pieces apart. Not before REV-0951. — regression test required: the eight routes; route 52 must be answered by the new statement.
- REV-0953 [P3] discovery 7.2.1 "What a count cannot see … the total stays right" — not always. — repro: zip and handles go onto one body in parallel, 5 bodies, 4 sets of each; if the zips go on bodies 1 to 4 and the handles on 2 to 5, 3 bags can be made. The engine says attainable 4, the join would accept a false fourth, and the order stays open until the half-finished bodies are changed or scrapped. — expected fix: say this in the text, and at the terminal prefer pieces that already passed the other branch. — regression test: none.

FOR PART B: do not build the confirmation screen or store confirmations with today's wording. The points from round 2 stay (key for `create_batch`, count the refused packages before the pilot).

EMPLOYER ATTENTION:
- فعلا تصمیمی از شما لازم نیست و چیزی برای تست آماده نشده است.
- شمارش اصلاح شده و درست است. فقط سؤالی که هنگام آزادسازی سفارش از مسئول پرسیده می‌شود باید دقیق‌تر شود: «آیا این کارهای هم‌زمان روی قطعه‌های جدا انجام می‌شود؟»
- پس از این اصلاح، بسیاری از مسیرهای عادی کیف، کمربند و کفش که الان رد می‌شوند پذیرفته خواهند شد.
