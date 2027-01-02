# PHASE_07 step 07.5 — UI, the part that needs no warehouse data (pages 23, 28, 22, 48)

```
PROJECT: Aleekhan
PHASE: PHASE_07 (work ahead of the formal start, authorised by the project owner)
STEP: 07.5, part 1 of 2 (pages 21 and 51 are not part of it)
COMMIT SHA: round 1 = 9ab49b2; rework 1 = 6c0582fa (unfinished part saved as a179d62f)
BRANCH/PR: claude/project-thread-w4pp16
STATUS: review round 4 REWORK; review round 5 REWORK; review round 6 REWORK; rework 6 (section 58), not reviewed yet
TIME OF REPORT (UTC): 2026-12-24
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud VM — ALEEKHAN_PRIVATE_DIR not set; every value in seeds, tests and screenshots is synthetic and labelled
```

The mockups are PROVISIONAL (DEC-068 default, `control/decisions/PHASE_07_WORKAHEAD_DECISIONS.md`); the employer has not
answered. The pages follow them as shown.

**Section 51 (page 51) is an own part, built on `3d03c126` and not reviewed yet.**

**Sections 00 and 0 are the current state, 00 is the newer one. Sections 1 to 7 describe round 1; where they differ, the newer section applies.**

## 58. Rework 6, pages: REV-2121 to REV-2124, REV-2126, REV-2127, REV-2103 page side (2027-01-02)
Built on `0a925a1b`; first part saved as WIP `0504b851`, joined with the unfinished backend part 12 in `a6808e39`; the rest is not committed when this is written. Not reviewed. No change in `backend/`.
Harness: new data switches in `e2e/fidelity/fidelity.spec.ts`; `config`, `score`, `measure`, `structure`, specs, limit, masks and reference pictures are unchanged.

**Cause of REV-2121.** The panels had the height of the picture only as a minimum, so each new kind of content made one grow and pushed all below it. Now every panel of 22, 23 and 28 whose content can vary has exactly that height, from the
generator `p07_fit_css.py`. What does not fit scrolls inside, with the line that says so. Cycle and rules keep a minimum height.

| Finding | Now |
|---|---|
| 2121 | See above. Facts of 22, 23 and 28 scroll inside; the two figures of page 23 give way first. Several machines down: number in the panel, names in the alerts. Page 48 with 200-character names at 390: smaller line distance (was 93.50) |
| 2121, events | The last three events have one line each; a long one ends with "…". "مشاهده تاریخچه" is there as soon as there is one event and opens all of them with the whole text |
| 2122 | Red first, then decisions, then information, on 22, 23, 28 and 48. The line says "↓ ۳ هشدار پایین‌تر، ۱ فوری" when an urgent one is out of view. On 48 a quality hold stands behind stops and breakdowns |
| 2123 | The list stays focusable while it has the focus. When the entry with the focus disappears, the focus goes to the list |
| 2124 | 44 px to press for every button, list and field of 22, 23, 28 and 48, with an invisible edge; the look is the same. The page chips are links and stay lower |
| 2126 | `atRest` waits for the end of all transitions and for the same places in several samples; used by `shots7` and the tests that measure. The check itself is as strict as before |
| 2127 | Both notes stand above the scrolling part |
| 2103 | `counts_for_people === false`: page 28 says beside the late stop that it gives no minutes because it no longer matches the machine stop. Unit tests only |

**New switches:** `FIDELITY_FLOOR_NO_WORK=1`, `_NO_SHIFT=1`, `_TWO_WORKS=running|paused`, `_MACHINES_DOWN=2`, `_HANDOVERS=4`, `_LONGEST=1` (README of the harness). New ones are bold below.

| Enforced, 95; 1440 / 1180 / 768 / 390 | 22 | 23 | 28 | 48 | 51 |
|---|---|---|---|---|---|
| usual data (`usual`) | 96.71 / 96.14 / 96.97 / 95.65 | 96.70 / 96.52 / 97.13 / 95.83 | 96.30 / 95.55 / 96.58 / 95.57 | 97.62 / 98.14 / 98.42 / 98.44 | 97.00 / 97.87 / 97.85 / 98.23 |
| long names (`long`) | 96.33 / 95.87 / 96.77 / 95.59 | 96.62 / 96.50 / 97.07 / 95.70 | 96.14 / 95.44 / 96.49 / 95.39 | 97.39 / 97.94 / 98.38 / 98.49 | 97.01 / 97.88 / 97.68 / 98.28 |
| 15 more people (`people`) | 96.70 / 96.13 / 96.96 / 95.64 | 96.69 / 96.51 / 97.13 / 95.82 | 96.28 / 95.52 / 96.56 / 95.44 | 97.63 / 98.14 / 98.43 / 98.44 | 97.02 / 97.88 / 97.86 / 98.23 |
| open stop (`stop`) | 96.89 / 96.29 / 97.06 / 95.72 | 96.69 / 96.52 / 97.14 / 95.82 | 96.49 / 95.78 / 96.68 / 95.65 | 97.52 / 97.99 / 98.41 / 98.37 | 97.01 / 97.87 / 97.77 / 98.27 |
| 12 more entries (`entries`) | 96.57 / 96.01 / 96.79 / 95.62 | 96.72 / 96.55 / 97.06 / 95.80 | 96.37 / 95.63 / 96.67 / 95.65 | 97.60 / 98.12 / 98.41 / 98.43 | 97.00 / 97.85 / 97.72 / 98.35 |
| 6 more lines (`lines`) | 96.69 / 96.13 / 96.97 / 95.64 | 96.71 / 96.53 / 97.15 / 95.85 | 96.30 / 95.55 / 96.58 / 95.58 | 97.68 / 98.20 / 98.46 / 98.40 | 97.02 / 97.87 / 97.81 / 98.23 |
| older five together (`old_all`) | 96.47 / 95.95 / 96.62 / 95.69 | 96.65 / 96.55 / 97.00 / 95.69 | 96.37 / 95.76 / 96.67 / 95.48 | 97.14 / 97.56 / 98.24 / 98.39 | 96.99 / 97.85 / 97.68 / 98.33 |
| **no work runs** (`nowork`) | 96.50 / 95.92 / 96.79 / 95.49 | 96.67 / 96.60 / 97.08 / 95.80 | 96.34 / 95.62 / 96.66 / 95.64 | 97.60 / 98.13 / 98.41 / 98.44 | 97.02 / 97.88 / 97.85 / 98.23 |
| **no work, no shift** (`noshift`) | 96.53 / 95.94 / 96.79 / 95.52 | 96.60 / 96.58 / 97.03 / 95.94 | 96.42 / 95.90 / 96.89 / 95.92 | 97.73 / 98.27 / 98.64 / 98.56 | 97.02 / 97.88 / 97.82 / 98.24 |
| **two open works** (`two_running`) | 96.73 / 96.17 / 96.93 / 95.61 | 96.62 / 96.51 / 97.02 / 95.68 | 96.30 / 95.56 / 96.62 / 95.61 | 97.63 / 98.15 / 98.42 / 98.44 | 97.01 / 97.87 / 97.81 / 98.23 |
| **two open works, first paused** (`two_paused`) | 96.72 / 96.13 / 96.92 / 95.59 | 96.46 / 96.37 / 96.77 / 95.50 | 96.30 / 95.56 / 96.62 / 95.61 | 97.62 / 98.14 / 98.42 / 98.43 | 97.04 / 97.89 / 97.86 / 98.24 |
| **two more machines down, 57-character names** (`down2`) | 96.85 / 96.23 / 97.00 / 95.69 | 96.71 / 96.53 / 97.15 / 95.84 | 96.30 / 95.55 / 96.58 / 95.57 | 97.60 / 98.12 / 98.41 / 98.43 | 97.02 / 97.87 / 97.84 / 98.22 |
| **four more days waiting** (`handovers4`) | 96.71 / 96.14 / 96.97 / 95.64 | 96.70 / 96.52 / 97.14 / 95.84 | 96.30 / 95.60 / 96.59 / 95.57 | 97.61 / 98.13 / 98.41 / 98.43 | 97.01 / 97.87 / 97.82 / 98.23 |
| **longest names: 200, 64 for a person** (`longest`) | 96.07 / 95.79 / 96.31 / 95.40 | 96.21 / 96.08 / 96.77 / 95.69 | 95.99 / 95.39 / 96.23 / 95.52 | 97.38 / 97.94 / 98.41 / 98.51 | 97.02 / 97.87 / 97.83 / 98.23 |
| **busy: two works / paused, down, days, older five** (`new_busy`) | 96.48 / 95.95 / 96.77 / 95.68 | 96.48 / 96.38 / 96.62 / 95.41 | 96.37 / 95.73 / 96.64 / 95.46 | 97.14 / 97.56 / 98.24 / 98.47 | 97.00 / 97.86 / 97.71 / 98.33 |
| **still: no work, no shift, down, days, long names** (`new_still`) | 96.42 / 95.89 / 96.61 / 95.59 | 96.56 / 96.53 / 97.00 / 95.89 | 96.42 / 95.90 / 96.89 / 95.92 | 97.48 / 98.03 / 98.60 / 98.57 | 97.02 / 97.88 / 97.68 / 98.29 |

Exit code 0 each. Lowest: 22 95.40 (`longest`, 390), 23 95.41 (`new_busy`, 390), 28 95.39 (`long`, 390), 48 97.14 (`old_all`, 1440), 51 96.99 (`old_all`, 1440).
Logs: `logs/rework6_fidelity_<name>.log`, `.md`, `.json` (the `.json` has all decimals); all figures: `rework6_fidelity_figures.txt`.

**Other data states.** 31 states with altered answers of the server (empty, one, many, longest texts, each status) on 22, 23 and 28, scored with the same harness, not enforced (`rework6_probe_states.log`). None is below 95. Lowest: 28 after the end
of the day at 1180, 95.27; 23 with two long-named works, the first paused, at 390, 95.28. The probe is a private tool and not in the repository.

| Check | Result | Log in `logs/` |
|---|---|---|
| Unit tests, all of the frontend | 389 passed, **1 failed** | `rework6_unit.log` |
| E2E, all PHASE_07 specs | 94 passed, backend stopped 1 passed | `rework6_e2e_phase07.log` |
| `phase07-maint.spec.ts`, long names, ten runs on ten new databases | 10 passed | `rework6_e2e_maint_ten_runs.log` |
| Typecheck, lint, build, fit CSS of 05, 06, 07, secret scan (tree only) | exit 0 | `rework6_typecheck`, `_lint`, `_build`, `_css`, `_secret_scan` |

**The failed unit test** is `phase07.contract.test.ts`: the contract of the unfinished backend part has the new reason `MATERIAL_NOT_MEASURED`, and the pages have no Persian text for it. It is not in `0a925a1b`. The text belongs to that part and was not added here.
First full E2E run: 90 passed, 1 failed, 3 not run (`rework6_e2e_phase07_first_run.log`): the new 44 px test opened the hall board with a person who may not see it. The same test ten times on one database failed nine times
(`rework6_e2e_maint_repeat_one_database.log`): its rows "SYN-LONG" pile up there.

**Limits.** The margin of 22, 23 and 28 at 390 is about 0.4. With a paused work the button says "ادامه", so the label "شروع" of the picture is missing (work panel 0.92). The strips "saved" and "offline" still push the page down while they are shown.
Runs used a private copy with own ports; node 22 instead of 24; chromium 1243 in place of 1248. Other fidelity pages, backend suites and real phones were not run. REV-2125 is not part of this rework.

New screenshots: `phase07-23-paused-*`, `phase07-23-nowork-*`; the others were not refreshed and show the state before this rework.

## 57. Two people of the own line with one name; DEC-164 by its number (part 11, 2026-12-30 and 2027-01-02)
Commit: saved as WIP `668eb5e0`, built on `66dde803`; what was finished after it is not committed when this is written. Not reviewed. Server side: section 21 of step 4. This closes the
two limits of section 56 about the own line and about `DEC-068`.

| Point | Now |
|---|---|
| REV-1964, own line | The username stands beside the name when the server sends `name_mark`: in the start dialog, in "ادامه کار متوقف", in the people list, in the figures of one person, in the presence dialog and in the message after saving. Without the field the page works as before. The search of the people list finds the username too |
| DEC-164 | `labels07.ts` names voiding a late stop by DEC-164; the entry for DEC-068 is gone, because the server names each rule by its own number. DEC-165 has no text on a page |
| Contrast | Found by the E2E test: on a chosen person the grey username had too little contrast. That was so for helpers of other lines since rework 5. It takes the colour of the text now (`phase07.css`) |

| Enforced, 95; 1440 / 1180 / 768 / 390 | 23 | 28 |
|---|---|---|
| usual data | 96.6 / 96.4 / 96.9 / 95.5 | 96.4 / 95.7 / 96.7 / 95.4 |
| all switches together | 96.6 / 96.5 / 96.8 / 95.1 | 96.4 / 95.6 / 96.7 / 95.4 |

| Check | Result | Log in `logs/` |
|---|---|---|
| Unit tests, all of the frontend | 372 passed | `part11_unit.log` |
| E2E, all PHASE_07 specs | 90 passed, backend stopped 1 passed | `part11_e2e_phase07.log` |
| `phase07-startfor.spec.ts` alone (no other namesakes in the database) | 7 passed, 1 passed | `part11_e2e_startfor_alone.log` |
| Fidelity of 23 and 28, enforced | exit 0, twice | `part11_fidelity_usual`, `part11_fidelity_all` (`.log`, `.md`) |
| Lint, typecheck, build, fit CSS of 05, 06, 07 | exit 0 | `part11_lint`, `_typecheck`, `_build`, `_css` |

New E2E case: two people of one line get one name; both usernames are in the list and in the dialog, the second is chosen, and the database holds exactly him as the one who started.
First full run: 83 passed, 1 failed, 6 not run (`part11_e2e_phase07_first_run.log`): the contrast above. Two expected texts of the same spec now allow a username, because the specs of one run seed the same names.
A run of the spec alone failed once because the new test stood after the one that adds a skill and a machine to that work; it was moved, that log was not kept.

**Limits.** People of other lines who worked on this shift have no mark in the people list: their names come from the figures, which have no such field. Who reads the figures without the right on the shift (management) sees no
mark. Two people without accounts still look alike. On a phone the name column is narrow, so a long name with a username takes several lines.

Screenshots `28-one-name-list-*` and `28-one-name-start-*` are new; the others were not refreshed.
**Not run:** fidelity of the other pages (the style change touches only chosen entries of a dialog), E2E of the other phases. Chromium 1243 stood in for 1248.

**Rollback:** revert the files; no migration.

## 56. Rework 5, pages: REV-1961 to REV-1965 (2026-12-30)
Built on `b9ad90ce`; commit `d9b814d7`. Not reviewed. Pages and tests only, no change in `backend/`. Harness: data switches added in
`e2e/fidelity/fidelity.spec.ts`; `config`, `score`, `measure`, `structure`, specs, limit, masks and reference pictures are unchanged.

| Finding | Now |
|---|---|
| 1961 | On 22, 23 and 28 the table, the alerts and the last three events keep the room of the picture and scroll inside. A line below says how many are out of view ("↓ ۳ هشدار پایین‌تر", also upwards); the list is then reachable with Tab and moves with the arrow keys. An entry that is cut counts as out of view. At 1100 px and less the picture has no box for alerts, so they are the last panel and show everything. Page 48 has the same sign. Found on the way: page 22 hid the fourth open stop behind "N more" and the third broken machine without any sign; now all are in the list |
| 1962 | 44 px for the text buttons of the dialogs and for "تعیین سرپرست جایگزین"; the start and stand-in tests have no exception for `.btn--link` |
| 1963 | A person taken out stays in the list until the search changes, so the focus stays on him |
| 1964 | `name_mark` of helpers and of candidates is shown beside the name, also in the message after saving; without the field the pages work as before. Unit tests only, until the backend is merged |
| 1965 | "جایگزین" everywhere. No page calls a rule "موقت". The own line, the absent supervisor and voiding have topics of their own (DEC-158 to DEC-161) |

**New switches** (act after the floor is seeded; the run prints what it found): `FIDELITY_FLOOR_LONG_NAMES=1`, `_MORE_PEOPLE=15`,
`_OPEN_STOP=1`, `_MORE_ENTRIES=12`, `_MORE_LINES=6`. For page 51 long names, entries and stop become its own machines, orders and
instruments; people and lines change nothing there.

| Enforced, 95; 1440 / 1180 / 768 / 390 | 22 | 23 | 28 | 48 | 51 |
|---|---|---|---|---|---|
| usual data | 96.6 / 95.9 / 96.9 / 95.1 | 96.5 / 96.4 / 96.9 / 95.5 | 96.4 / 95.7 / 96.7 / 95.4 | 97.6 / 98.1 / 98.4 / 98.4 | 97.0 / 97.9 / 97.8 / 98.2 |
| long names | 96.1 / 95.5 / 96.6 / 95.0 | 96.6 / 96.4 / 96.9 / 95.2 | 96.3 / 95.6 / 96.6 / 95.4 | 97.4 / 97.9 / 98.4 / 98.5 | 97.0 / 97.9 / 97.7 / 98.3 |
| 15 more people | 96.6 / 95.9 / 96.9 / 95.2 | 96.5 / 96.4 / 96.9 / 95.5 | 96.3 / 95.6 / 96.6 / 95.4 | 97.6 / 98.2 / 98.4 / 98.4 | 97.0 / 97.9 / 97.8 / 98.2 |
| open stop | 96.7 / 96.0 / 97.0 / 95.3 | 96.5 / 96.4 / 96.9 / 95.5 | 96.5 / 95.7 / 97.0 / 95.7 | 97.5 / 98.0 / 98.4 / 98.4 | 97.0 / 97.9 / 97.8 / 98.2 |
| 12 more entries | 96.5 / 95.8 / 96.7 / 95.1 | 96.5 / 96.4 / 96.8 / 95.3 | 96.4 / 95.7 / 96.7 / 95.5 | 97.6 / 98.1 / 98.4 / 98.4 | 97.0 / 97.8 / 97.7 / 98.3 |
| 6 more lines | 96.6 / 95.9 / 96.9 / 95.1 | 96.5 / 96.4 / 96.9 / 95.5 | 96.4 / 95.7 / 96.7 / 95.4 | 97.7 / 98.2 / 98.5 / 98.5 | 97.0 / 97.9 / 97.8 / 98.2 |
| all together | 96.1 / 95.5 / 96.4 / 95.1 | 96.6 / 96.5 / 96.8 / 95.1 | 96.3 / 95.6 / 96.8 / 95.6 | 97.1 / 97.6 / 98.3 / 98.4 | 97.0 / 97.8 / 97.7 / 98.3 |

Logs: `logs/rework5_fidelity_{usual,long,people,stop,entries,lines,all}.log` and `.md`, exit code 0 each.

Before the change, all cases together: lowest 22 90.3, 23 95.2, 28 93.5, 48 97.2, 51 97.0 (`rework5_fidelity_before_all`; the long name of
the first line was shorter then).
**Thin:** page 22 at 390 with long names is 95.017. Usual figures of 22 and 23 are up to 0.2 lower than in section 55.

| Check | Result | Log in `logs/` |
|---|---|---|
| Unit tests, all of the frontend | 370 passed | `rework5_unit.log` |
| E2E, all PHASE_07 specs, final tree | 89 passed, backend stopped 1 passed | `rework5_e2e_phase07.log` |
| The same on the base `b9ad90ce` | 84 passed, 1 passed | `rework5_e2e_phase07_base_b9ad90ce.log` |
| Lint, typecheck, build, fit CSS of 05, 06, 07, secret scan | exit 0 | `rework5_lint`, `_typecheck`, `_build`, `_css`, `_secret_scan` |

Earlier E2E runs: `_e2e_new_specs_first_run` (a mistake in a new test); `_e2e_phase07_first_run` (1 failed: the new line moved the panels of page 48 at 768 by 22 px;
corrected in the page); `_e2e_phase07_second_run` (88 passed, 1 failed).
**That last failure is not explained.** The page 51 test `phase07-maint.spec.ts:430` found the upper edge of nine buttons 1 px out of reach. The tree was the one that passed afterwards; the test
also passed three times alone (`_e2e_maint_alone_*`) and once after the specs before it (`_e2e_maint_order`, with a longer failure message in the test copy). None of the new style rules
matches page 51. A rounding of the position is a guess. The test may fail again.

**Limits.**
- The API gives `name_mark` for people found by the search, which are those of other lines. Two people of the **own** line with one name still look alike: their names come from other reads that have no mark. This half of REV-1964 needs one more backend field.
- The server still answers `DEC-068` for the own line, the stand-in and voiding when a rule is switched off; the page then shows a topic without "موقت".
- Outside the dialogs, small text buttons ("مشاهده تاریخچه", names in the people table) keep their size.
- The alerts keep their order; they are not sorted by severity. At 1440 and 1180 one or two are in view at once.

Screenshots of pages 22, 23, 28 and 48 were refreshed on purpose; `28-full-*` is new.
**Not run:** fidelity of the other 29 pages, E2E of the other phases, backend tests. Chromium 1243 stood in for 1248.

**Rollback:** revert the files; no migration.

## 55. Part 9, page 28: before a start, an absent supervisor, late stops (2026-12-25 and 2026-12-28)
Commit: committed in a8efa262 (first half saved as WIP `b40d2a7c`; built on `d20327b6`). Not reviewed. The harness is unchanged. Backend: section 19 of step 4.

| Action | Now |
|---|---|
| Start for other people | A search by name (two letters or more) finds people of other lines, with their line and "busy". Before the button is pressed the page shows the largest number of people, whether a skill is needed and the machine class; each chosen person has "has / has not the needed skill". What the server would refuse is said and the button is off. Only machines of the class are offered. Waiting time starts without people |
| Absent supervisor | The production manager has "تعیین سرپرست جانشین" beside the waiting day: which days wait since when, the candidates of the server, a reason, and what changes for both people. The new one finds the handover on his page 28 |
| Late stop | With a reason that needs a machine, only machine stops that overlap the entered time are offered; another time drops the choice |
| Late stop entered wrongly | "توقف خط" leads to the late entries of the line. The production manager voids a finished one with a reason; the entry stays with who, when and why. The supervisor reads the list without the button |

Lost answer, double click and 412 follow `useIntent` in all of them.

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 22 | 96.8 | 96.1 | 96.9 | 95.2 |
| 23 | 96.7 | 96.5 | 96.6 | 95.3 |
| 28 | 96.4 | 95.7 | 96.7 | 95.3 |
| 48 | 97.6 | 98.1 | 98.4 | 98.4 |
| 51 | 97.0 | 97.9 | 97.8 | 98.2 |

Corrected in rework 5: these are the usual data only; with more people or an open stop pages 22, 23 and 28 were below 95 (section 56).

Logs (`logs/part9_*`): `fidelity_enforced` (threshold 95); E2E of PHASE_07 84 passed plus 1 server-down (`e2e_phase07`); unit 362 passed (`unit`); `lint`,
`typecheck`, `build`, `css`, `secret_scan`: exit 0. `e2e_first` has two failures of the new cases, both in the tests (a user without the synthetic mark, a name that several
seeds share); `e2e_second` and `e2e_latestop` are the repeats. In the E2E the skill and machine need of a released operation is written past its lock, in the throw-away database only.
Chromium 1243 stood in for 1248. Screenshots `28-start-for-*`, `28-resume-for`, `28-late-*`, `28-standin`, `28-void-late-stop` were refreshed or added on purpose.

**Limits.** People of other lines are found by name only, never listed. "Busy" is not shown for a person of this line who works on another one. Resuming does not show the skill check. Only machines
of this line are offered, and work that needs several machine classes cannot start. The system sends no message to the new supervisor; the page says so. Dialogs are not part of the fidelity measurement.

**Commands of PHASE_07 without a page that need no warehouse data (not built).** The handoff names pages only for the first two rows.

| Page | Commands |
|---|---|
| 21 (cutting, not built) | `proposeBatchTransfer` for the first count (page 28 has the recount only) and `withdrawBatchTransfer`; `createBundle`, `voidBundle` |
| 21, "extra material" | `requestReplacement`, `approveReplacement`, `rejectReplacement`, `cancelReplacement`: the request and its decision; the material itself needs the warehouse |
| none named; 21 fits | `createWorkOrder`, `releaseWorkOrder`, `holdWorkOrder`, `resumeWorkOrder`, `closeWorkOrder`; `createWorkBatch`, `assignBatchLine`, `splitWorkBatch`, `mergeWorkBatches`, `decideBatchOperationRoute`; `requestLineSplit`, `approveLineSplit`, `rejectLineSplit`, `withdrawLineSplit` |
| none named; 23 or 28 fits | `sendToStationRework`, `planRework`, `completeReworkOrder`, `submitToQuality` (its other side is page 25, PHASE_08) |
| none named; 47 (master data, PHASE_11) fits | `proposeReasonCode`, `approveReasonCode`, `retireReasonCode`, `createProductionStation`, `updateProductionStation` |

Left out: material receipts, use and returns (warehouse), labels, devices and offline work (DEC-018), `cancelWorkOrder` (DEC-123).

**Rollback:** revert the files.

## 54. Rework 4, pages: REV-1221 to REV-1225, and page 28 starts work for others (2026-12-25)
Commit: committed in a3c17a15 (built on 546f6521). Not reviewed. No change in the backend, the API or the fidelity harness.

**REV-1221.** Page 48 has the wall layout (lines and alerts turn, menu and bars off) with the button, with full screen of the
browser (F11, kiosk) and for the account of the hall screen without any touch, also right after a sign-in. An ordinary window of
another person keeps the ordinary page. Phones and tablets get the ordinary page; for the hall account its lines turn there too.
The account signs out with a button on the wall, because the menu is hidden. Its ordinary window needs 1280 x 560 (or
1080 x 1400 upright); below that the page stays ordinary.
**REV-1222.** The batch number is Latin as printed and kept apart from the Persian text (pages 23 and 28, lists and plain texts).
**REV-1223.** Refusals of a line stop name the field in Persian and say what to do; "9:00" and Persian digits are accepted; the
topic shown for a switched-off rule names the three provisional rules of the hall. **REV-1224.** After "look" the focus stays in the dialog.
**REV-1225.** (a) Only the oldest count sent back has the recount button. (b) State and figure no longer overlap at 390 (measured
with "۱۰۰٪" and "شیفت باز نشده"; 360 was not measured).

**Page 28, "شروع یا ادامه کار".** The supervisor chooses ready work or open rework of his line, then one to 20 people; or he
resumes paused work. Blocked work gives its reason and cannot be chosen. Busy, absent, no line and "no approved skill" are notes
and not blocks, because the server does not refuse the first three and only the server knows which skill the operation asks for.

**Missing reads (said on the page then; section 55 closes them):** people of other lines who have no assignment to this line today; skill, machine class
and the largest number of people of an operation. So a helper of another line can be chosen only after he is assigned
(or if he already worked in this shift, or the supervisor has that line too).

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 22 | 96.8 | 96.1 | 96.9 | 95.2 |
| 23 | 96.7 | 96.5 | 96.6 | 95.2 |
| 28 | 96.5 | 95.7 | 96.7 | 95.3 |
| 48 | 97.6 | 98.1 | 98.4 | 98.4 |
| 48, long names and six more lines | 97.4 | 98.0 | 98.4 | 98.4 |
| 51 | 97.0 | 97.9 | 97.9 | 98.2 |

Logs (`logs/rework4_*`): E2E of PHASE_07 76 passed plus 1 server-down (`e2e_phase07`; `e2e_a_*` are the earlier runs, with
failures of new cases); unit 343 passed (`unit`); `fidelity_enforced`, `fidelity_48_long_names` (measured with page 3, because
the harness adds names and lines only there); `lint`, `typecheck`, `build`, `css`, `secret_scan`: exit 0.
`browser_full_screen`: a headed Chromium with `--kiosk` and `--start-fullscreen` reports the full screen the page asks for.
In the E2E case for F11 this answer is simulated; the F11 key itself was not pressed.
Chromium 1243 stood in for 1248, as in earlier rounds. Screenshots of pages 28 and 48 and `23-start-choice` were refreshed on purpose.

## 53. Rework 3, pages: REV-1161, 1162, 1164, 1165, 1166, 1167 (2026-12-24)
Commit: committed in c84e5b26 (built on 7c6fbcf0). Not reviewed. REV-1163 and the server side of REV-1165 are not part of it.
Correction to section 52: page 48 with long names and more lines was 92.8 at 1440, not 97.3, and long names alone were enough.

| REV | Now |
|---|---|
| 1161 | The cards share the height of the picture. With a name over 20 characters every name gets the full width of its card, smaller from 35 characters on, never cut; the state stands beside the figure. Up to 3 page buttons in one row, with more pages "previous / next". More alerts than fit scroll inside their panel, their number is in its head |
| 1162 | Full screen has exactly the height of the screen. 4 lines and 3 alerts at a time, the next ones every 15 s, "alerts 1 to 3 of 7" is said |
| 1164 | Display account: only the board in the menu; no search, no own sessions, no status link, no bottom bar. Every address, also `#/status`, is replaced by that of the board |
| 1165 | A return time in the future is refused in the dialog, by the clock of the server |
| 1166 | While only the lists are read again: "فهرست‌ها تازه می‌شود…", and "بستن" works |
| 1167 | The certificate dialog opens on the page that is open now; on another page the message names "سابقه" |

| Fidelity (enforced, 95; harness unchanged) | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 22, usual data | 96.8 | 96.1 | 96.9 | 95.2 |
| 23, usual data | 96.7 | 96.5 | 96.6 | 95.2 |
| 28, usual data | 96.5 | 95.7 | 96.7 | 95.3 |
| 51, usual data | 97.0 | 97.9 | 97.8 | 98.2 |
| 48, usual data | 97.6 | 98.1 | 98.4 | 98.4 |
| 48, long names | 97.4 | 97.9 | 98.4 | 98.4 |
| 48, six more lines | 97.7 | 98.2 | 98.5 | 98.4 |
| 48, both | 97.5 | 98.0 | 98.4 | 98.4 |

| Check | Result | Log in `logs/` |
|---|---|---|
| Fidelity | four runs passed | `rework3_fidelity_usual`, `_long`, `_more`, `_long_more` (`.log`, `.md`) |
| Lint, typecheck, build, CSS checks, secret scan | pass | `rework3_lint.log`, `_typecheck`, `_build`, `_css_checks`, `_secret_scan` |
| Unit tests | 305 passed | `rework3_vitest.log` |
| All PHASE_07 E2E specs and `phase05.spec.ts` | 72 passed, 1 failed (display account, new assertion) | `rework3_e2e_first_run.log` |
| `phase07-hall.spec.ts` again | 7 passed, 1 failed: after the end of the session `#/status` showed no sign-in; corrected | `rework3_e2e_hall_first_run.log` |
| `phase07-hall.spec.ts`, final tree | 8 passed | `rework3_e2e_hall.log` |
| `phase01.spec.ts`, `system-status.spec.ts` (shell changed), final tree | 22 passed | `rework3_e2e_shell.log` |

After the 73-test run and the fidelity runs only the display account's address in `App.tsx` and its tests changed; those runs were not repeated.
Pictures: `screenshots/phase07-48-wall-1920x1080.png`, `-1366x768`, `-3840x2160` (simulated lines); the other pictures of page 48 are renewed.

**Open**
- Names near the limit of 200 characters, with all three alerts on every card, still push the lower panels down at 768 and 390 (own probe, overlap below 0.50). 95 characters with all alerts hold.
- Full screen by F11 or a kiosk browser is not the button's full screen: the ordinary page is shown and may need scrolling.
- `#/status` is public and may show for a moment until the page knows who is signed in.
- An answer that arrives by itself after the page was left and opened again still brings neither message nor certificate dialog; "سابقه" has it (read in the code).

## 52. Page 51 joined with the backend, corrections, page 22, hall screen (2026-12-24)
Commit: committed in 8d4ad0e3 (built on 6fa6ee29). Not reviewed. Where it differs from section 51, this section applies: its limits on units, certificates,
«رها کردن», notes of an order and the device clock are solved.

| Page | Now |
|---|---|
| 51 | units from `listMaintenanceUnits`. The certificate is a step of its own right after the calibration (also after «ارسال دوباره») or later from «سابقه»; «بدون گواهی» stays with «فایل در حال بررسی است» until the scan has passed, a refused file says so and another may come. Mark, filter and count come with the list, without a call per row. An order shows its opening, result or reason. "Late" and "days left" follow `as_of`, moved on by the monotonic clock |
| 23, 28 | who may correct, from `corrected_by`: in the rules, in the alert, in the handover, at every entry of «اصلاح ثبت»; an entry whose turn is somebody else's cannot be chosen |
| 22 | one long machine name made all four fact lines of a card taller; now only its own line grows. On a phone a long line name no longer pushes the other columns out of view |
| 48 | E2E with a real display account: first sign-in, its board from every address, no person, 403 elsewhere, signed out when the owner disables it |
| 3 | the REV-1074 test passes after the removal of the second `.caplist5__more` rule |

| Fidelity (enforced, 95) | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 03, usual data | 97.2 | 97.1 | 96.6 | 96.3 |
| 22, usual data | 96.8 | 96.1 | 96.9 | 95.2 |
| 23, usual data | 96.7 | 96.5 | 96.6 | 95.2 |
| 28, usual data | 96.5 | 95.7 | 96.7 | 95.3 |
| 48, usual data | 97.6 | 98.1 | 96.2 | 98.5 |
| 51, usual data | 97.0 | 97.9 | 97.8 | 98.2 |
| 03, long names, six more rows | 97.1 | 96.8 | 96.4 | 96.3 |
| 22, usual data (switches without effect here, see below) | 96.7 | 95.8 | 96.7 | 95.2 |
| 23, usual data (switches without effect here, see below) | 96.7 | 96.5 | 96.6 | 95.3 |
| 28, usual data (switches without effect here, see below) | 96.5 | 95.7 | 96.7 | 95.3 |
| 48, long names, six more rows | 97.3 | 93.0 | 93.6 | 93.4 |
| 51, long names, six more rows | 97.0 | 97.9 | 97.8 | 98.4 |

**Corrected in rework 5 (REV-1961):** the rows 22, 23 and 28 of the second run were labelled "long names, six more rows". The switches
`FIDELITY_LONG_NAMES` and `FIDELITY_MORE_LINES` act before the floor of these pages is seeded, so their people, entries, stops and
own line were the usual ones. The rows prove nothing about more data; section 56 has the real measurement.

Logs: `join_fidelity.md`, `join_fidelity_long_more.md` (this run ends with an error because of page 48), page 22 alone `join_p22_long_more.md`.

| Check | Result | Log in `logs/` |
|---|---|---|
| Lint, typecheck, build, CSS checks, secret scan | pass | `join_lint.log`, `join_typecheck.log`, `join_build.log`, `join_css_checks.log`, `join_secret_scan.log` |
| Unit tests | 296 passed | `join_vitest.log` |
| All PHASE_07 E2E specs and `phase05.spec.ts`, final tree | 69 passed, with the backend stopped 1 passed | `join_e2e_final.log` |

Earlier runs: `join_e2e_a.log` and `join_e2e_b.log` (each with failures of new test code, corrected), `join_e2e_hall.log`, `join_e2e_phase07.log` (59 passed),
`join_e2e_final_first_run.log` (68 passed, 1 failed: the accessibility check ran while a menu was fading; the helper now waits).

**Open:** who reads machines but neither orders nor instruments gets no server time, so the start of a planned stop follows the device clock there.
**Page 48** falls below 95 with long names and the extra lines of page 3 together (12 lines: page buttons and two-line titles); not part of this task, not changed.

## 51. Page 51 — maintenance and calibration

```
COMMIT SHA: committed in dbec907e (built on 3d03c126, branch claude/tmp-ui07)
STATUS: complete for what the backend offers; not reviewed
TIME OF REPORT (UTC): 2026-12-24
```

The employer approved the mockup of page 51 as fidelity target on 2026-12-24. Its sample numbers are not shown.

### What works
| Part | Read | Write (maintenance officer) |
|---|---|---|
| Machines | state, place, next service (from open orders and planned stops), effect on capacity | record, release and cancel a stop (PHASE_05 commands, now with the same retry rules) |
| Repair and service orders | open and ended, filter by state and machine, order with its part needs | open, add a part need (see limits), complete, cancel |
| Instruments | state of calibration, days left, filter and search | register |
| Calibrations | history per instrument; «بدون گواهی» on the row, in the history and in the form | record (passed or failed), without a certificate |

Quality reads instruments and calibrations only. The production manager reads. The line supervisor reads machines and the
orders of his line. Every write goes through `useIntent`; a 412 shows the figures again and asks for a new confirmation;
«ثبت شد» comes with the 2xx; a button that is off says why.

### Said on the page instead of invented
- A part need requires a unit and the officer may not read units: the form says so. One place to connect: `useNeedUnits`
  in `src/lib/queries07.ts`.
- No upload of a certificate, and none can be added later to a recorded calibration. One place to connect:
  `CertificateField` in `src/pages/maintenanceInstruments.tsx`.
- No renaming or retiring of an instrument, no change of an open order, no removal of a part need, no purchase or stock
  reference of a part. Three steps of the service flow and training have no record in the system.

### Verification of the final tree
| Check | Result | Log in `logs/` |
|---|---|---|
| Lint, typecheck, build | clean | `p51_lint.log`, `p51_typecheck.log`, `p51_build.log` |
| Unit tests | 284 passed | `p51_vitest.log` |
| All PHASE_07 E2E specs, real backend | 56 passed (11 for page 51), backend stopped 1 passed | `p51_e2e_phase07.log` |
| `phase05.spec.ts` without the REV-1074 test | 9 passed, backend stopped 1 passed | `p51_e2e_phase05.log` |
| Fidelity, enforced: 51, 22, 23, 28, 48 | passed | `p51_fidelity.log`, `.md` |
| The same with long names and 6 more rows | 51 passes; the run FAILS on page 22 | `p51_fidelity_long_more.log`, `.md` |
| Fit CSS of PHASE_05, 06, 07 | up to date | `p51_css_checks.log` |
| Secret scan | clean | `p51_secret_scan.log` |

| Page 51 | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| gate data | 97.0 | 97.9 | 97.8 | 98.2 |
| long names, 6 more machines, orders, instruments | 97.0 | 97.8 | 97.8 | 98.2 |

The harness changed in its data only: orders and instruments are seeded before page 51 and the viewer becomes maintenance
officer. Weights, thresholds and specs are unchanged. The two upper panels have the fixed height of the picture and scroll
inside, so about two rows show at once at 1440; the whole lists stand below.

Corrected in rework 5: the two switches of that run did not reach the floor of pages 22, 23 and 28 (people, entries, stops, their own
line), only the machines of page 51 that page 22 also shows. See section 56.

### Failures that are not from this part
- **Page 22 at 1180 with long machine names: 90.8** (alerts, tasks and rules slip down). The base application gives the
  same 90.8 with the same data: `p51_base_page22_long_more.md`.
- **The REV-1074 test of page 3 fails** (`p51_e2e_page3_known_failure.log`, an earlier run; its second failure, in the
  page 51 spec, is solved). Merge `d12981d6` left a second `.caplist5__more` block in `phase05.css` that sets 24 px after
  the block with 44 px.

### Backend findings (nothing changed there; 1 to 6 are read in the code, not probed)
1. `CommandOutcomeView` needs `production.activity.read`, which the maintenance officer does not hold. He cannot close a
   lost write: «رها کردن» gets 403. The page says so and offers the retry.
2. `closed_keys.py::_known` looks in `ProductionPosting` only. After the idempotency record expires, a recorded
   maintenance write would be reported as not recorded.
3. The instrument answer does not say whether its last calibration has a certificate. The page reads the calibrations per
   visible row; a count for the whole factory is not possible.
4. The order answer has no opening time, result note or reason of cancellation.
5. The officer cannot read units and cannot upload documents.
6. The lists carry no server time; "late" and "days left" use the clock of the device (display only).

### Not run
Fidelity of the other pages (the menu label of page 51 changed for all of them), the E2E specs of PHASE_01 to 04 and 06,
the backend tests (no backend change).

## 00. Rework 2 (REV-1071 to REV-1074)

Commit sha: committed in c70d29a0 (worktree branch `claude/tmp-ui07`, on 05edf0d3). REV-1075 is left to the older phases.
Where section 0 speaks of `getCommandOutcome`, this section applies.

| REV | Change | Proof |
|---|---|---|
| 1071 | «رها کردن» now closes the key on the server. `POST /production/command-outcome` (`closeCommand`) replaces the read `getCommandOutcome`; the `Idempotency-Key` header is the key of the write itself, there is no body. In one transaction either the write is RECORDED, or the key is taken by a marker and the answer is NOT_RECORDED. A late request books nothing and gets 409 with the new reason `COMMAND_CANCELLED`, also for writes without a quantity. The closing is audited once (`production.command.cancel`) | `test_api_phase07_closed_keys.py`: a late request waits for the uncommitted marker and is refused; a request without its lease cannot finish; a request inside its transaction is not dropped; both at the same moment, 24 rounds on two sessions. E2E `phase07-late.spec.ts`, tests 1 and 2 |
| 1072 | «ثبت شد» is said directly after the 2xx and the dialog closes. New entries stay off until the lists are read again («ثبت شد؛ فهرست‌ها تازه می‌شود»). While the own action is open, neither «changed meanwhile» nor «no longer there» is shown. The keyboard focus returns to the button of the action | E2E: pause, reversal and handover with a list slowed by 6 s, watched for every appearance of the two messages; 3 unit tests |
| 1073 | IN_PROGRESS only while the lease (5 min) runs; afterwards the key can be closed. A quantity stays RECORDED when its request record has expired or is deleted, by its permanent key | `test_lease_and_expiry_of_a_key` |
| 1074 | The button has a real target of at least 44 x 44 px without more height. Line names are never cut: they take up to 62 % of the row, longer ones wrap | `phase05.spec.ts`, new test at 390 with a simulated answer (size, both edges tapped, names whole); fidelity below |

**Where the marker lives.** In the existing `platform_idempotency_record`: a finished record with an endpoint no request can
have. No migration, no change of the engine or of a table (`production/closed_keys.py`).

**Page 3, files:** `frontend/src/styles/phase05.css`, test in `frontend/e2e/phase05.spec.ts`. Measuring aid, off by default:
`FIDELITY_LONG_NAMES=1` in `e2e/fidelity/fidelity.spec.ts` with its README line. Weights, thresholds and page specs are unchanged.

| Page | 1440 | 1180 | 768 | 390 | Record |
|---|---|---|---|---|---|
| 03 | 97.1 | 97.1 | 96.6 | 96.2 | `logs/rework2_fidelity.md` |
| 03, six more lines, names of 35 to 60 characters | 97.1 | 96.8 | 96.4 | 96.4 | `logs/rework2_page03_long_names.md` |
| 22 | 96.8 | 96.1 | 96.9 | 95.0 | `logs/rework2_fidelity.md` |
| 23 | 96.7 | 96.6 | 96.7 | 95.1 | same |
| 28 | 96.5 | 95.7 | 96.8 | 95.4 | same |
| 48 | 97.6 | 98.1 | 96.2 | 98.5 | same |

The first tries with long names failed (page 3: 90.0 at 390, then 94.9 at 1180 and 94.2 at 768); the page was changed, not the
harness. `fidelity/` still holds the last run of all 34 pages (rework 1).

| Check | Outcome | Log |
|---|---|---|
| lint, typecheck, build | PASS | `rework2_lint.log`, `rework2_typecheck.log`, `rework2_build.log` |
| vitest, whole frontend: 269 passed | PASS | `rework2_vitest.log` |
| E2E, six PHASE_07 specs: 45 passed, backend-down 1 passed | PASS | `rework2_e2e_phase07.log` |
| E2E `phase05.spec.ts` (page 3): 10 passed, backend-down 1 passed | PASS | `rework2_e2e_page3.log` |
| Fidelity, enforced ≥ 95, pages 03, 22, 23, 28, 48 | PASS | `rework2_fidelity.log` |
| Backend, PHASE_07 set, contract, idempotency engine, route parity: 5803 passed (most of them are the generated cases of the route parity) | PASS | `rework2_backend_tests.log` |
| ruff check, ruff format, mypy | PASS | `rework2_backend_lint.log` |
| `p05_fit_css.py --check`, `p07_fit_css.py --check` | PASS | `rework2_fit_css_check.log` |
| Secret scan | PASS, 0 findings | `rework2_secret_scan.log` |

The first E2E run had one failure: the keyboard test of page 23 pressed a button that is off until the lists are fresh. The
test now waits for it. The run also led to the focus fix in the row of REV-1072. The fidelity run is older than that fix, which
changes no layout.

**Limits that remain.** A closed key is kept for 24 hours; a request that arrives even later is stopped by the permanent key only
if its quantity was recorded. If the server crashed in the middle of a write, the person waits up to 5 minutes until the key can
be closed. Page 22 at 390 has almost no margin (95.04).

## 0. Rework 1 (REV-1051 to REV-1065)

### What changed
| REV | Change | Proof |
|---|---|---|
| 1051, 1052, 1055 | One design for all writes (`lib/useIntent.ts`, `lib/useSaver.ts`). An entry keeps its key until the server gave a final answer to that key; no answer, time-out, 429, 5xx, 401 and a CSRF 403 are not final. A write waits 15 s, then the dialog says the result is unknown and offers the same entry again. «رها کردن» asks the server what it recorded under the key (new read `getCommandOutcome`), reloads the lists and shows the answer; until both succeeded no new entry is possible, also on the other shop-floor pages of the same person | `phase07-writes.spec.ts` tests 1 to 3; unit tests |
| 1053 | A stop without a typed time sends no time; the server uses its own clock. A typed time stays possible within the existing limits | same file, device 10 min fast and 10 min slow; backend tests |
| 1054 | Every waiting handover is listed, oldest first; each one can be decided only by the person the server allows (`receiver_user_id`) | same file, two days with the same and with different supervisors |
| 1056 | After a 412 the current version is loaded, the dialog shows the figures before and now, and the person confirms again | same file, a colleague's change in between |
| 1057 | `scripts/e2e.sh` sets the stand-in file itself, in its throw-away directory. The specs find their own lines, so their order does not matter | complete run as CI calls it; a second run in reversed order |
| 1058 | Page 3 shows four lines, the fullest first; the button «N خط دیگر» in the panel head opens the rest | see "Page 3" below |
| 1059 | Correction on page 28 also finds a batch by its serial (3 to 14 digits), finished batches included, also for the production manager after the shift was handed over | same file, finished batch |
| 1060 | The harness opens page 28 on the line with the running shift, so the filled table is measured; README corrected. The page itself opens the line with a running shift first | fidelity table |
| 1061 | The menu shows page 28 to management | unit test |
| 1062 | The data exists (`rework_person_min`). Rework minutes are shown apart from the other working minutes | unit test |
| 1063 | A disabled button has its reason as text next to it | unit test |
| 1064 | Page 48 reads the board only; the board's own answer has the start and end of the shift, no persons | unit and backend tests |
| 1065 | Long names and titles wrap; decision numbers and English terms removed from the shop-floor texts | `phase07-writes.spec.ts`, long texts |

In the E2E file the 429, the hang and the long texts are simulated in the browser and named so. The lost answer (the request
reached the server), the ended session, the 412 and the clock tests run against the real server.

### Page 3 (REV-1058), can be taken over alone
Files: `frontend/src/pages/PlanningTowerPage.tsx`, `frontend/src/styles/phase05.css`, `frontend/src/phase05.test.tsx` (two
tests). Measuring aid, not needed by the page: `FIDELITY_MORE_LINES=n` in `e2e/fidelity/fidelity.spec.ts` with one README
line; the default is 0 and leaves the harness data as it was. Weights, thresholds and page specs are unchanged.

| Page 3 | 1440 | 1180 | 768 | 390 | Record |
|---|---|---|---|---|---|
| usual data | 97.1 | 97.1 | 96.7 | 96.2 | `fidelity/BASELINE.md` |
| two more lines | 97.0 | 96.9 | 96.4 | 96.2 | `logs/rework1_page03_plus2.md` |
| six more lines | 97.0 | 96.9 | 96.4 | 96.2 | `logs/rework1_page03_plus6.md` |

### API changes (additive; no migration, no permission change)
- New read `getCommandOutcome` GET `/production/command-outcome?idempotency_key=`: RECORDED, NOT_RECORDED or IN_PROGRESS,
  for the caller's own keys only (`production.activity.read`).
- `started_at` and `ended_at` of a stop are optional; without them the server's time counts.
- `GET /production/shifts?status=`, field `receiver_user_id`; `GET /production/batches?serial_number=`, field
  `serial_number`; `shift_start_at` and `shift_end_at` in the public board.
- `docs/api/planned/phase-07.yaml` now has 106 operations on 96 paths. `production/ports.py` and `apply_fg_receipt` untouched.

### Verification of the final tree
Logs in `logs/`, prefix `rework1_`.

| Check | Outcome | Log |
|---|---|---|
| lint, typecheck, build | PASS | `rework1_lint.log`, `rework1_typecheck.log`, `rework1_build.log` |
| vitest, whole frontend: 258 passed | PASS | `rework1_vitest.log` |
| **Complete E2E as CI calls it** (`tools/ci_local.sh <out> e2e`): 109 passed, backend-down 1 passed. It contains `phase06.spec.ts` and the five PHASE_07 specs | PASS | `rework1_e2e_ci.log` |
| All spec files in reversed order on one database: 86 passed, 3 failed, 20 did not run. PHASE_07 and PHASE_06 specs all passed | **FAIL in three older specs**, see below | `rework1_e2e_reversed.log` |
| Fidelity, enforced ≥ 95, 34 pages × 4 widths | PASS (lowest: page 24 at 1180, 95.02) | `rework1_fidelity.log`, `fidelity/BASELINE.md` |
| Backend, PHASE_07 API, contract, planned contract, boards, shifts, people, downtimes, walk, matrix, interfaces: 195 passed | PASS | `rework1_backend_tests.log` |
| ruff check, ruff format, mypy | PASS | `rework1_backend_lint.log` |
| `p05_fit_css.py --check`, `p07_fit_css.py --check` | PASS | `rework1_fit_css_check.log` |
| Secret scan | PASS, 0 findings | `rework1_secret_scan.log` |

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 23 | 96.7 | 96.6 | 96.6 | 95.1 |
| 28 (filled) | 96.5 | 95.7 | 96.7 | 95.3 |
| 22 | 96.8 | 96.1 | 96.9 | 95.1 |
| 48 | 97.6 | 98.1 | 96.2 | 98.5 |

**Order of the spec files.** The PHASE_07 specs pass before and after the others. Three older specs do not run after later
ones: `phase04` (expects that no time policy is approved, `phase05` approves one), `phase02` (its product type segment 97 is
taken) and `phase01` (expects an empty organisation). The same three fail in the same way without any PHASE_07 spec (`rework1_e2e_reversed_without_phase07.log`), so this step does not cause it. They were not changed: they belong
to other phases, and CI runs the files in name order, where they pass. The reversed run used a temporary Playwright config
that is not in the repository.


### Limits that remain
- A reload of the browser drops the open entry from memory. The page then shows the fresh lists. The server knows a key for
  24 hours.
- A stop entered as "now" and sent again later begins when it reaches the server; the message shows that time.
- `ActionError`, shared with other phases, still prints the decision number of a rule that is not approved.
- Margins stay thin on the phone, mostly page 22, and page 24 at 1180.


## 1. What is built
| Page | Route | Permission | Built |
|---|---|---|---|
| 23 operator terminal | `#/production/terminal` | `production.activity.record` | own work, start / output / pause / resume / scrap / end, correction of an own entry (DEC-117), last entries of the shift |
| 28 line supervisor | `#/production/supervisor` | `production.shift.read`, or `performance.read` + `batch.read` (management) | open today's shift and take a wrongly opened one back, presence yes / no, handover and its acceptance or dispute on the next working day (DEC-118), line stops (DEC-119), correction (DEC-117), target (production manager), figures per person (DEC-120 (c)) |
| 22 production lines | `#/production/lines` | `production.batch.read` | lines with running operations, stations, people and machines, open stops, busy stations per line, minutes of today; read only |
| 48 hall board | `#/production/hall-board` | `production.public_board.read` | state and alerts per line, four lines a page, browser full screen with automatic page turn; read only |

Behaviour shared by the pages:
- **No network (DEC-018 (a))**: recording is disabled and nothing is kept on the device. A request without an answer is
  «ذخیره نشد»; «ارسال دوباره همین ثبت» sends the same body with the same Idempotency-Key. Two taps are one request.
- **Figures that wait** keep their place: SWU, percent, plan achieved = «تعیین نشده» (DEC-113). «سریال‌های در خطر» (48)
  = «تعیین نشده», because "at risk" has no approved definition. Quality steps = «در دست ساخت».
- Loading, empty, error, no-permission, offline and stale states; the time of the data by the server's clock; refusals
  with the reason in Persian (a unit test checks that every refusal reason of the contract has a Persian text).

### Differences from the mockups (content that would not be true)
- 28: the bars «بار خط» of the picture have no source. Shown instead: presence, busy people, elapsed shift, and target
  achieved («تعیین نشده»).
- 22: a load in percent of time does not exist anywhere. The bars show busy stations of a line at this moment (said in the
  panel) and machines in service; «درصد بار زمانی» = «تعیین نشده». «درخواست جابه‌جایی منبع» opens page 32 (PHASE_05).
- 48: no second shift. The two buttons of that place turn the pages of the board. The «شیفت ۱ / ۲» texts are not required
  by the spec.
- 23: the card scanner is «در دست ساخت»; the stop minutes per entry are not stored by the server and show «—».

## 2. API changes (additive; no migration, no permission change)
- `getShiftPresence` GET `/production/shifts/{id}/presence` (`production.shift.manage`).
- `getShiftPlan` GET `/production/shift-plan?line_id=` (`production.shift.manage`): the calendar shift of today, whose id
  `openShift` needs and no other read has.
- `getMyTerminalWork` also answers the operator's line, the open shift with its id, and his own entries of the shift.
- New fields for names: `operation_title_fa` (performance rows, handover lines), serial / batch / operation titles (board).
- Contract text in `docs/api/planned/phase-07.yaml` (105 operations on 95 paths), discovery sections 9 to 11.

## 3. Verification
Logs in `logs/`, redacted with `tools/redact_paths.py --in-place`.

| Check | Outcome | Log |
|---|---|---|
| `npm run lint`, `npm run typecheck`, `npm run build` | PASS | `lint.log`, `typecheck.log`, `build.log` |
| vitest, whole frontend: 244 passed (33 for PHASE_07) | PASS | `vitest.log` |
| E2E, four PHASE_07 specs against the real backend: 31 passed, backend-down 1 passed | PASS | `e2e.log` |
| E2E `phase06.spec.ts` (shared chips and error texts changed): 12 passed | PASS | `e2e_phase06.log` |
| Backend: PHASE_07 API, contract, boards, shifts, people, downtimes, walk, matrix, interfaces: 191 passed | PASS | `backend_tests.log` |
| ruff check, ruff format, mypy | PASS | `backend_lint.log` |
| `p07_fit_css.py --check` | PASS | `fit_css_check.log` |
| Fidelity, enforced ≥ 95, all 34 pages × 4 widths | PASS (lowest: page 24, 95.03) | `fidelity.log`, `../fidelity/BASELINE.md` |
| Secret scan | PASS, 0 findings | `secret_scan.log` |

Fidelity of the new pages (`fidelity/baseline.json`):

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 23 | 96.7 | 96.6 | 96.6 | 95.2 |
| 28 | 96.7 | 96.2 | 96.9 | 96.1 |
| 22 | 96.8 | 96.0 | 96.8 | 95.2 |
| 48 | 97.5 | 98.0 | 96.2 | 98.5 |

Found and fixed during verification:
- Page 28, correction dialog: the client expected a paged list of operations, the server sends one list; the dialog
  showed an error. Found by E2E.
- A linked page chip held its text at the top of the box. It lowered page 24; fixed for pages 22, 23, 24 and 28.
- First complete fidelity run: page 3 at 390 (89.9) and page 24 at 1180 (94.9) were below 95. Page 3 showed the shop
  floor lines of this step's seed. See the first judgement below.
- First complete E2E run: one page-22 test failed because it assumed an empty database; it now looks for its own serial.

## 4. Judgements to review
1. **Harness seed order.** `fidelity.spec.ts` seeds the PHASE_07 floor right before the PHASE_07 pages, so pages 1 to 44
   keep the data they were measured with. Weights, thresholds, tolerances and the existing specs are unchanged. What it
   hides: page 3 on the phone falls below 95 when two more lines exist, because its line list grows (89.9 in the first
   run). That is a property of page 3, not of this step.
2. Page 24 at 1180 has almost no margin (95.03). Its texts became longer in 06.8 after its last baseline.
3. Hand specs of 22, 23 and 28: method and assumptions are in `e2e/fidelity/tools/p07_hand_specs.py` and the harness
   README («PHASE_07 pages»). 22 and 28 have no phone render; they use the order of the phone render of 23.
4. **E2E stand-ins.** The real server refuses every start of work until Warehouse (PHASE_06) and Quality (PHASE_08) are
   connected. `e2e/phase07_server.py` answers for the batches named by the test only; a test shows the real refusal for
   another batch. The shift "of yesterday" is moved back by a test helper that writes to the throw-away database directly
   (triggers off). Neither is reachable from the application.

## 5. Not built, and why
- Page 21: not in this part. Page 51: see section 51.
- Screens to propose and approve reasons, to create stations and to link people to users: no page in the catalogue for
  them (the API exists). **Without an approved reason nobody can record a stop, a pause or scrap.**
- Page 23: scrap taken from already good pieces, and rework at a station.
- Page 28: a line issue as a task; per-person targets (no figure exists). Management does not see targets, stops and the
  handover, because the matrix gives it no `production.shift.read`.
- Page 48: a separate display account (contradicts DEC-052). The session of the signed-in person ends as usual, so a wall
  screen must be signed in again.

## 6. Risks
- Fidelity margins are thin on the phone (22 and 23).
- (Solved in rework 1) Finished batches can be corrected, see REV-1059.

## 7. Rollback
Remove the new files and revert the edited ones; no migration and no data change.
