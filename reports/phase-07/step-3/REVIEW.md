VERDICT: REWORK
PHASE/STEP: PHASE_07 / 07.3 part A — pure production engine (WORK AHEAD, phase not formally started)    COMMIT: ebb2820 (rework 1; range 2c03b17..ebb2820)
REVIEWER: aleekhan-reviewer (independent, read-only on code), round 2, 2026-12-22, cloud-vm (no PostgreSQL used, ALEEKHAN_PRIVATE_DIR not set).
MEANING: REV-0931 to 0937 are closed and the kit definition is right. But ordinary routes are still released **without any warning** and counted too high when parts are siblings in the BOM, which is the only form our own BOM allows for cut parts. One of these cases was right before this rework. Three P1 are open. Do not build `releaseWorkOrder` (part B) on this route check yet.

HISTORY:
- Round 1 (2c03b17): PASS with REV-0931, 0932 (P2) and 0933 to 0937 (P3). It said "no route is counted too high". **That was wrong:** REV-0941 and REV-0943 were already in 2c03b17 (re-run on that commit), and round 1 did not try sibling parts after a join.
- Round 2 (ebb2820): REWORK, REV-0941 to 0945.

CHECKS:
- R01 ✔ `git diff --stat 2c03b17 ebb2820`: only `production/`, its tests, PHASE_07 documents, planned contract, reports. handoff/, status file and openapi-draft.yaml untouched.
- R02 ✔ N7-5 reduced to the approved (a); (b) and (c) answer START_RULE_NOT_APPROVED (policy.py, start.py). Other open items still need a policy.
- R03 n/a No table or migration in part A.
- R04 ✘ Too-high count: attainable and finished 9 where 8 bags exist (REV-0941, 0942, 0943).
- R05 ✘ Repository tests pass, but they cannot see this: the oracle has the same definition, and its BOMs nest parts in a way the real BOM forbids (REV-0941).
- R06 ✔ (contract) planned contract test passes; `passed_operation_ids` is in the offline event.
- R07 n/a No UI.
- R08 ✔ secret_scan findings=0; synthetic data only.
- R09 ✔ No Django import and no foreign write in `production/`.
- R10 n/a. R11 n/a.
- R12 ✔ Re-run: ruff check and format pass (804 files); mypy 508 files, no issue; engine + planned contract 178 passed (150 + 28, as reported); backend without DB 905 passed, 6 skipped, as reported. The 20-times campaign was not repeated.
- R13 ✘ Discovery 7.2.1 says "both inside something that was already put together" = same unit, and 7.7 says "every graph the release check accepts is counted exactly". Neither holds for sibling parts.
- R14 n/a Left to the employer at Gate time.

ROUND 1 ISSUES:
- REV-0931 closed: kit starts, common cutting and waiting steps are accepted with the right unit (routes 01, 05, 07 to 12, 14, 21, 30, 31).
- REV-0932 closed where the parts are named. Where no part is named at all, see REV-0944.
- REV-0933 closed (own run: switching the branch on or off after use is refused).
- REV-0934 closed (engine, content hash, contract; repository test read and run).
- REV-0935 closed (own run: the skip is reported in `refused_choices`).
- REV-0936 closed (8 + 2 after rework = 8, text agrees). REV-0937 closed.
- REV-0917 (step 1, DECISION_LOG) not touched by this range.

INDEPENDENT ORACLE (own throw-away scripts, not in the repository). For each route I wrote by hand what physically goes into and comes out of each operation, without the engine's or the implementer's idea of a unit. 400 random runs per route (200 for some), 2 to 8 pieces, about 25 % loss at any place, then finish, then replace all scrap and finish again. Compared: attainable, finished, one more unit accepted, plan reached after replacement.

| Routes | Result |
|---|---|
| 25 routes: bag with kit, lamination, cutting, handles 2, drying; paint and stamp in parallel; 2 pockets with 2 zips each; shoe with parts 2, nested shoe, left and right; belt with 2 colour passes and 2 keepers; belt with only the strap named; wallet with 4 slots; strip into body and 2 handles; glued lining, then parallel body work; two sub-assemblies without a part; check of a set before assembly; separate leather and hardware checks; assembly node named | equal to the pieces in every run |
| 02, 03, 13, 15, 20, 27, 39: part fixed on a sibling part, then parallel work on both | **too high**, REV-0941 |
| 26: 2 handles fixed on the body, then work on the handles | **too high**, REV-0941 (exact example, not random runs) |
| 36: assembly without a part, then zip and lining work in parallel | **too high**, new in this rework, REV-0942 |
| 38: zip and lining both fixed on the cut body, in parallel | **too high**, REV-0943 |
| 16: no part named anywhere, body and lining in parallel | too low, warned, REV-0944 |
| 17, 19, 34, 35: only one of two parallel parts named; glue without a part, then body and lining work; two parallel steps without a part on one of several parts; set check between works on parts | refused; the text says what to correct. Acceptable: each can be read in two ways or needs only the part name |

ISSUES:
- REV-0941 [P1] backend/platform_core/production/route.py `_units` (`came |= out[p].holds & parts.inside(op.node)`) and `_shared_pairs`; the check OPERATION_ON_BUILT_IN_PART in `build_route` — a part that flows into an operation naming a **sibling** part is forgotten: only parts below the named node are kept. Later parallel work on the two counts as different pieces, although they are one. The real BOM forbids a child under a PART (`engineering/bom.py`, adding a node: "An ASSEMBLY or PART under a non-PART node"), so body, zip, buckle, slot and lining are always siblings. — repro: cut body, cut zip → fix zip [part body] → paint [body] and stitch zip end [zip] in parallel → assembly → QC → pack, all quantities 1, 10 bags; bag A spoiled at paint, bag B at stitching. 8 bags exist; attainable 9, assembly accepts 9, finished 9, release warnings empty. With all scrap replaced the plan is not reached in some runs, because too few new pieces are allowed. Same with buckle on strap, slots on panel, and when an assembly node exists but is not named. In one line: 2 handles fixed on the body, then handle edge [handle, 2]: one handle of bag A and one of bag B spoiled gives 9, 8 bags are whole; with nested nodes this is refused, with siblings it passes. — expected fix: what flows into an operation stays in its unit, whatever the BOM level; or refuse with a text that says to name the assembly node (route 40, assembly named, is counted right). — regression test required: these routes with BOMs that `engineering/bom.py` accepts; the oracle, the random BOMs and FAMILIES must use only such BOMs (FAMILIES cuts the `pocket` that contains the zip, World and PartsView nest parts too).
- REV-0942 [P1] route.py `_units` rule 4 (`before and later and one.m == 1` → PART) — **regression**. An operation without a part after a single part is taken as that part even when it is the assembly, and `later` counts work on parts that were not there before. — repro: prep → cut body [body] → assembly (no part) → zip [zip] and lining [lining] in parallel → closing step → QC → pack. 2c03b17: one section, 200 of 200 runs right. ebb2820: no section, 46 of 200 runs too high. The warning lists the operation but not that losses are counted separately. — expected fix: with REV-0941; when the later parallel parts come only through this operation, treat them as one unit or refuse. — regression test required: this route.
- REV-0943 [P1] route.py `_shared_pairs` (not related → no finding) — after a named part, two parallel operations that name two other parts are always read as "cut apart", never as "both fixed on it". The higher reading is taken silently. — repro: cut body [body] → fix zip [zip] and fix lining [lining] in parallel → closing step. 10 bodies, one spoiled at each: 8 exist, engine 9, no warning. The same graph with a strip that is cut into body and handles (route 23) is right with 9. — expected fix: the graph alone cannot tell; refuse with OPERATION_UNIT_UNCLEAR or require a statement by engineering (cut apart, or fixed on). A kit as start stays accepted. — regression test required: both readings.
- REV-0944 [P3] route.py `_units`, `check_release` — when no operation names a part, parallel body and lining work after a common start still count as one unit (8 instead of 9). Too low, never too high; the warning names only the start. — expected fix: name the parallel operations of such a section in the warning. — regression test required: yes.
- REV-0945 [P3] REPORT.md 12, discovery 7.2.1 and 7.7 — "all are accepted and counted exactly" and "every graph … counted exactly" are true only for the implementer's own definition and nested BOMs. — expected fix: correct with REV-0941. — regression test: none.

WHY P1: round 1 rated the too-low case P2 because it was never too high and was warned. Here a normal route passes silently, one bag that does not exist can be recorded as finished, `short_qty` hides the shortage, and replacement gives too few pieces. No stock is affected yet: nothing uses the engine before part B.

FOR PART B (unchanged): `create_batch` has no key of its own; count the refused packages over all released ones before the pilot; the release answer needs fields for warnings, derived units and refused choices.

EMPLOYER ATTENTION:
- فعلا تصمیم تازه‌ای از شما لازم نیست و چیزی برای تست شما آماده نشده است.
- در بعضی مسیرهای عادی (مثلا وقتی زیپ به بدنه وصل شده و بعد روی هر دو هم‌زمان کار می‌شود) سامانه یک کیف بیشتر از تعداد واقعی می‌شمرد. این بخش برای اصلاح برگشت و هنوز در تولید استفاده نشده است.
- پیش از پایلوت، مهندسی باید در مسیر هر محصول بنویسد هر عملیات روی کدام قطعه یا کدام مجموعه مونتاژشده انجام می‌شود.
