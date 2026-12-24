# PHASE_07 work-ahead decisions (temporary register)

PHASE_07 is worked on ahead of its formal start. DEC ids are shared by parallel phases, so the entries here keep their
temporary N7-x ids until integration, when they move to `DECISION_LOG.md/.csv` with DEC ids. `PROJECT_STATUS.json` is not
changed from this branch. DEC ids are reserved (PHASE_06 thread, f55a4aa): N7-k = DEC-(111+k), so N7-1 = DEC-112 … N7-13 = DEC-124.
Options are described in `docs/discovery/PHASE_07_DECISION_INPUTS.md`.

PROVISIONAL (DEC-068 default) = asked, no employer answer within 2 hours, recommended option applied, reversible. A later
employer answer wins. A Gate needs APPROVED P0 decisions; a PROVISIONAL one is not enough.

| ID | P | Asked (UTC) | Status | Option | Note |
|---|---|---|---|---|---|
| N7-1 | P0 | 2026-12-22 17:23 (card) | **APPROVED** (employer card, 2026-12-22 19:55) | (a) | was PROVISIONAL (DEC-068 default) from 19:31 to 19:55; permission matrix v7.0 as in PHASE_07_DISCOVERY.md section 9 |
| N7-5 | P0 | 2026-12-22 19:39 (card) | **APPROVED** (employer card, 2026-12-22 19:58) | (a) | no skill record = no start; a missing committed plan only warns. Skills of the pilot line must be recorded before day one |
| N7-4 | P0 | 2026-12-22 20:29 (card) | **APPROVED** (employer card, 2026-12-23 04:32:02) | (a) | was PROVISIONAL from 00:33; production manager approves every replacement, at most the scrapped quantity, no extra cutting |
| N7-3 | P0 | 2026-12-23 00:33 (card) | **APPROVED** (employer card, 2026-12-23 04:32:15) | (a) | was PROVISIONAL from 02:38; supervisor or planner asks, planning manager approves (another person, MFA) |
| N7-2 | P0 | 2026-12-23 02:38 (card) | **APPROVED** (employer card, 2026-12-23 04:32:43) | (a) | only first-pass good work earns; rework and setup earn nothing, their time is shown apart. The SWU number is still open: no SWU is shown until the employer gives it |
| N7-6 | P0 | 2026-12-23 05:35 (card) | **APPROVED** (employer card, 2026-12-23 06:06:02) | (a) | operator corrects own entry until the end of the shift if the next stage has not used it; then the supervisor; after shift close the production manager |
| N7-7 | P0 | 2026-12-23 06:28 (card) | **APPROVED** (employer card, 2026-12-23 06:31:49) | (a) | supervisor closes the day (open work, stops, notes), the supervisor of the next working day accepts or disputes; same person on both sides is marked and the production manager sees it |
| DEC-018 | P1 | 2026-12-23 06:36 (card), offline part only | **APPROVED** (employer card, 2026-12-23 06:40:59) | (a) | nothing is recorded while the hall network is down ("for now"); limited recording on factory tablets (b) may be switched on later. Labels, devices and limits are asked apart |
| N7-14 (DEC-146) | P1 | 2026-12-23 07:39 (card) | **APPROVED** (employer card, 2026-12-23 08:14:08) | (a) | an order whose goods of a reversed receipt became scrap closes as short, with a reason (REV-0981, REV-0991) |
| N7-8 (DEC-119) | P1 | 2026-12-23 10:33 (card) | **APPROVED** (employer card, 2026-12-23 10:34:20) | (a) | the supervisor records a line stop with a reason, the operator only pauses his own work. The list of reasons (F-3) comes from the employer and is never defaulted |
| N7-9 (DEC-120) | P1 | 2026-12-23 11:14 (card) | **APPROVED** (employer card, 2026-12-23 11:29:48) | (c) | figures of one person: the person, the supervisor of the line, the production manager and management too; no ranking, no export, no link to pay. Differs from the recommendation (a). How long they are kept stays open and is never defaulted |
| N7-10 (DEC-121) | P1 | 2026-12-23 18:34 (card) | **PROVISIONAL (DEC-068 default)**, applied 2026-12-23 20:55 | (a) | hall board: line name, state, percent, alerts, time; no person, customer or price; read-only display account, factory network only; no percent for a line with one person. **The display account is NOT applied:** it contradicts DEC-052 (APPROVED: no shared terminal account), so it needs the employer's own answer. Until then the board opens for the production manager and the line supervisor only |
| N7-12 (DEC-123) | P1 | 2026-12-23 20:54 (card) | **PROVISIONAL (DEC-068 default)**, applied 2026-12-23 22:56 | (a) | an order in production is not cancelled for now, it can only be put on hold |
| Mockups (DEC-061) | — | 2026-12-23 22:57 (card) | **PROVISIONAL (DEC-068 default)**, applied 2026-12-24 02:46 | as shown | pages 21, 22, 23, 28, 48, 51 as fidelity targets; sample numbers never shown as real; shift 2 on page 48 is not built (one shift a day) |
| N7-13 (DEC-124) | P2 | 2026-12-24 02:47 (card) | **APPROVED** (employer card, 2026-12-24 04:36:18) | (a) | machine repair orders and calibration of measuring instruments belong to the maintenance officer. Not in code yet: the six operations of page 51 still refuse until they are built |
| N7-11 (DEC-122) | P1 | 2026-12-24 05:30 (card) | **APPROVED** (employer card, 2026-12-24 06:54:11) | (a) | the supervisor counts and confirms every warehouse handover; actual use and waste are measured only for the materials the employer names, the rest is computed from the BOM and labelled so. The list of materials is still open and stays empty until the employer gives it. Not in code yet (needs the warehouse) |
