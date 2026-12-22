# PHASE_10 / 10.3, part 1 — Costing engine
1. IDENTITY: branch `claude/project-thread-nqm510`, commit `bfea8fc`, base `63f1f9e`. **Ahead of the formal start**; no lock, no
   status change. Machine: cloud, no private sources.
2. SCOPE: rate cards and rates, material prices, standard-cost estimates, quotes, field access and idempotent commands. Not
   included: pay, labour-rate runs, skills, training, metrics (part 2); API (10.4); UI (10.5); actual cost and variance
   (wait for PHASE_07 / 09).
3. CHANGES: `platform_core/costing/*`; 18 event types; `docs/integration/PHASE_10_EVENTS.md`; tests; the BOM-without-lines
   duty in `docs/db/PHASE_10_TABLES.md` section 4 (REV-1032).
4. MIGRATIONS: none.
5. TEST EVIDENCE (`logs/`): engine 53 passed (06_orch_engine) and schema + contract 64 passed (06_orch_schema), both run by the
   orchestrator; related sets 115 passed (05, implementer's run, not repeated); REV-1032 regression test 1 passed (07; result
   line copied by hand from the terminal); ruff, mypy, makemigrations --check clean (01 to 03). Full suite not run (DEC-083).
6. DEMO: none. No PHASE_10 permission exists yet (P10-D1), so on a real database every use case answers 403.
7. DECISIONS: DEC-021 (c) and P10-D9 (a) applied. Finance not seeing individual pay is our narrower reading of the DEC-022
   answer, not confirmed. P10-D8 is unanswered: until then every labour-group rate is treated as pay data.
8. KNOWN LIMITS: with the shipped policy every estimate is INCOMPLETE (minutes basis, set-up batches, waiting, overhead,
   tooling, packaging and fixed cost are undecided), so none can be reviewed or quoted. COMPLETE paths are tested only with
   a test policy. No job expires quotes. The author of a quote may withdraw it.
9. CONTRACT GAPS for 10.4: `uom_id` typed uuid but the unit is a code; no waiting component; an estimate line cannot name its
   operation; six extra refusal reasons.
10. ROLLBACK: revert the commit; no schema change.
11. REVIEW REQUEST: PASS (advisory).
