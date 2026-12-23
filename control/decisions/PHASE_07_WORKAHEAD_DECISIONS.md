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
| N7-4 | P0 | 2026-12-22 20:29 (card) | PROVISIONAL (DEC-068 default), 2026-12-23 00:33 | (a) | no answer after 2 h; production manager approves every replacement, at most the scrapped quantity, no extra cutting |
| N7-3 | P0 | 2026-12-23 00:33 (card) | PROVISIONAL (DEC-068 default), 2026-12-23 02:38 | (a) | no answer after 2 h; supervisor or planner asks, planning manager approves (another person, MFA) |
| N7-2 | P0 | 2026-12-23 02:39 (card) | ASKED; default from 04:39 = no SWU shown, rework earns nothing | — | the SWU number itself is never defaulted |
