# PHASE_10 / 10.3 — Engine: costing, HR and pay, metrics
1. IDENTITY: branch `claude/project-thread-nqm510`, commit `72074e5`, base `63f1f9e`. **Ahead of the formal start**; no lock, no
   status change. Machine: cloud, no private sources.
2. SCOPE: service layer. Costing: rates, material prices, standard cost, quotes. HR: skill levels, certificates, training, pay
   changes, pay records, logged pay reads. Metrics: definitions, snapshots, lineage. Not included: API (10.4), UI (10.5), jobs
   (10.6); actual cost, variance, performance summary and SWU (wait for PHASE_07 / 09).
3. CHANGES: services in `platform_core/{costing,hr,analytics}`; 33 event types; `identity/crypto.py` (keyed digest, shared
   module); `docs/integration/PHASE_10_EVENTS.md`; `docs/db/PHASE_10_TABLES.md` section 4; decision packet.
4. MIGRATIONS: none.
5. TEST EVIDENCE (`logs/`), orchestrator runs on the committed code: costing engine 82 passed (r4_orch_costing), HR and metrics
   78 passed (r4_orch_hr), contract, schema and events 81 passed (r4_orch_contract). Implementer run before the last small
   fixes: identity, crypto and idempotency 212 passed (r2_07). ruff and mypy re-run clean on this code (terminal, the logs
   r3_01 to r3_04 are of the state just before it). Full suite not run (DEC-083).
6. REVIEW: part 1 R1 REWORK, R2 PASS (`REVIEW.md`); part 2 R1 REWORK, R2 PASS (`REVIEW_PART2.md`), both advisory. The
   leftovers REV-1082, 1084, 1085, 1101 and 1102 were fixed AFTER those reviews and are to be checked with 10.4.
7. DECISIONS: DEC-021 (c), P10-D9 (a) by the employer. P10-D8 (fewer than 3 hidden) is PROVISIONAL (DEC-068 default).
   P10-D10 is our own strict choice, not asked yet. Finance not seeing individual pay is our narrower reading of DEC-022.
8. FAILS CLOSED TODAY: no role holds a PHASE_10 permission (P10-D1), so every use case answers 403; labour-rate runs are refused
   (minutes basis; and REV-1081: successive runs reveal one person's pay, to settle first); no skill scale (P10-D6); no metric,
   dimension or source is listed (P10-D7, P10-D5); every estimate is INCOMPLETE until the open cost rules are decided.
9. FOR 10.4: contract gaps listed in the hand-over (unit code, waiting component, stage permissions, completeTrainingRecord,
   unstored reasons, several metric values, limits, refusal reasons); pay writes go only through `hr.commands.run`; rate limit.
   FOR 10.6: pay sweep, certificate expiry and quote expiry are not scheduled.
10. ROLLBACK: revert the commits; no schema change.
11. REVIEW REQUEST: PASS (advisory).
