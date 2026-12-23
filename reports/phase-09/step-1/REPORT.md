# PHASE_09 step 09.1 — Discovery & Contract (work-ahead)

```
PROJECT: Aleekhan
PHASE: PHASE_09   STEP: 09.1
COMMIT SHA: eeca1c2 reviewed in round 4 (first version 1805452); §14 comes after it
BRANCH: claude/project-thread-3syo2e (base: claude/project-thread-gezt1z at 0277598)
STATUS: PARTIAL — documents, planned contract and pure rules done; PHASE_07 / 08 accepted the interface in
        messages (one point open, §14); the phase is not formally started, so no step state is recorded in PROJECT_STATUS.json
TIME (UTC): 2026-12-22 / 23
IMPLEMENTER: Claude Code (this thread's main session)
MACHINE: cloud, without ALEEKHAN_PRIVATE_DIR
```

## 1. Purpose & acceptance
FG-01, FG-02, QC-02 (blocking side), QC-01 (asked of PHASE_08); pages 26 and 27. Trace: PHASE_09_DISCOVERY §1, §11.
Authority to work ahead: employer, project chat 2026-12-22 16:31 and 16:33 UTC (phases in parallel threads, 09 and 10
included). PHASE_09.md forbids executing a dependent phase before its Gate; so nothing here is wired, migrated or routed.

## 2. Changes (all new files)
- `docs/discovery/PHASE_09_DISCOVERY.md` — scope, 16 conflicts C9-x, needs from other phases, tables, 13 invariants,
  quantity rules, state machines, UI binding, 9 risks, Gate trace.
- `docs/discovery/PHASE_09_DECISION_INPUTS.md` — DEC-020 and N9-1 … N9-12; `…_PACKET_DRAFT_FA.md` for the employer.
- `docs/api/planned/phase-09.yaml` — 49 planned operations on 42 paths, 64 schemas (one operation added after review R4: `returnWronglyGradedStock`, not re-reviewed), step 09.4, not routed.
- `backend/platform_core/dispatch/rules.py` — pure rules prepared for 09.3; imported by tests only.
- Tests `test_api_contract_planned_phase09.py` (11), `test_phase09_rules_pure.py` (36).
Not touched: status file, lock, shared registers, `openapi-draft.yaml`, permission matrix, CHANGELOG.

## 3. Migrations
None.

## 4. Test evidence (`logs/`)
| Command | Result | Log |
|---|---|---|
| `ruff check .` + `ruff format --check .` (backend) | PASS | `ruff.txt` |
| `mypy` on the 4 new Python files | PASS | `mypy.txt` |
| `pytest test_api_contract_planned_phase09.py` (includes OpenAPI validation of the merged contract) | 12 passed | `pytest-contract-planned-phase09.txt` |
| `pytest test_phase09_rules_pure.py` | 36 passed | `pytest-rules-pure.txt` |
| `tools/secret_scan.py` | findings=0 | `secret_scan.txt` |

Not run: the rest of the backend suite, database tests, UI (no existing file was changed).

## 5. Security
Every planned operation needs a session and a permission no role holds. 4 permissions need fresh MFA. No price, invoice,
address or telephone field. Receiver name is optional, masked, never in events.

## 6. Open
Answered by the employer on 2026-12-22: N9-2 (a) = DEC-107, N9-1 (b) = DEC-108, DEC-020 (b). N9-7 (b) = DEC-109, answered 19:54 UTC (see §12). Still open P0: N9-4 (with DEC-019). 09.2 waits for the committed PHASE_07 / 08
tables. Page texts were read from a low-resolution preview.

## 6a. Rework 1 (REVIEW R1: REV9-01 … REV9-14)
| Issue | Change |
|---|---|
| 01 | serial status is an allow-list; test over every `SerialStatus` and unknown values |
| 02 | returned goods carry no QC release; only `closeReturn` takes them out of quarantine (INV-09-10); their new release cannot be received again |
| 03 | sales document state and fit are inputs of the check at pick and dispatch; a document in use cannot be cancelled |
| 04 | limits judge the whole shipment per serial and per document line |
| 05 | effect table §6.3; repeatable departure after reversal; refused goods have their own return origin |
| 06 | N9-2 receipt side not defaultable, strict option applies; Persian text says so |
| 07 | nothing ships before DEC-019; three texts aligned |
| 08 | one limit per release over all sources; opening = approved count; earlier delivery proposed and approved by two users |
| 09 | N9-12 (lost goods) added; closing needs reconciled shipments and no discrepancy |
| 10 | normalised document key, warning on similar numbers |
| 11 | C9-14 and the needed PHASE_02 / 05 changes recorded |
| 12 | DEC-019 gates in the machine; the reversal is left out until N9-6 has an id |
| 13, 14 | lists aligned; every employer question has its options |

## 7. Rollback
Revert the commit; no data, no migration.

## 8. Review request
PASS on the content of 09.1 as an advisory verdict.

## 9. After review R2 (PASS, advisory)
REV9-15 … REV9-19 closed in the texts and the fragment: release limit includes goods put back from returns; opening stock and returns wait for N9-2; unaccounted pieces stay in transit; return details and stale rows. PHASE_07 and PHASE_08 accepted the interface; `reverseFgReceipt` and its event added at PHASE_07's request. Contract test re-run (`logs/`). These last edits were made after R2 and are not re-reviewed.

## 10. Employer answers of 2026-12-22 (after R2)
N9-1 (b) and DEC-020 (b) differ from the recommendation. DEC-020 changed rules and contract: a serial closes by itself when its full
quantity has left, `closeSerial` and `reopenSerial` are gone, the customer's receipt is optional (INV-09-07). Reviewed
in round 3: PASS (advisory) at 2859dd9.

## 11. After review R3 (PASS, advisory)
| Issue | Change |
|---|---|
| REV9-20 | roles named per permission (`x-aleekhan-planned-roles`), with a test |
| REV9-21 | returns per line in any state after departure; a refusal opens its return at once; `return_refusals`, tests |
| REV9-22 | recorded as C9-16 and in N9-7; asked of PHASE_08; still open, opening stock cannot ship |
| REV9-23 | earlier deliveries are corrected by a second approved record and can be returned; limit stated; tests |
| REV9-24 | logged by the PHASE_06 thread in b07e5bb: DEC-108, DEC-020, DEC-109. The DEC-020 gate is therefore gone |
| REV9-25 | (a)–(g) closed in the texts and the fragment |
These edits were made after R3 and are not re-reviewed.

## 12. Employer answer N9-7 (b), 19:54 UTC (after R3, not re-reviewed)
Replaces the provisional (a): new production only. Opening counts and earlier deliveries are removed from rules, contract and tables, so
REV9-22 and REV9-23 no longer apply. New consequence R9-3: orders half delivered before go-live.
N9-5 answered (a) at 19:58 UTC, as recommended; texts only, nothing else changed.
N9-10 answered (a) at 19:59 UTC, as recommended; texts only.
N9-12 answered (a) at 20:01 UTC, as recommended; texts only.
N9-3 (a) PROVISIONAL by DEC-068 default since 2026-12-23 00:32 UTC; it is the rule already built.
Logged ids: N9-5 = DEC-125, N9-10 = DEC-126, N9-12 = DEC-127, N9-3 = DEC-128 (provisional), DEC-109 (b) in f55a4aa. Contract gates of the
three approved ones lifted.
N9-6 (a) PROVISIONAL by DEC-068 default since 2026-12-23 02:37 UTC; its contract gate stays.
N9-3 (DEC-128) answered (a) by the employer at 2026-12-23 04:31 UTC.

## 13. Employer answers N9-6 (b) and N9-8 (a), 2026-12-23 04:33 UTC (not re-reviewed)
N9-6 (b) replaces the provisional (a): nothing is reversed in place, a wrong entry goes through a return. `reverseDispatch` is gone,
`reverseFgReceipt` became `returnFgReceipt`. PHASE_08 accepted a re-inspection request that names a receipt instead of a
shipment line (2026-12-23 05:32 UTC). N9-8 (a) is the rule already built.
New sales document only for returned and lost goods, answered 04:45 UTC; texts and one contract description.
N9-11 answered (a) at 04:49 UTC, as recommended; texts only.
N9-9 answered (a) at 04:56 UTC. The two short questions of N9-2 are dropped: year + number and drawing per line cover every case.
Every N9 question is answered except N9-4, which waits for DEC-019 (PHASE_08).

## 14. After review R4 (PASS, advisory)
| Issue | Change |
|---|---|
| REV9-26 | a wrong departure frees nothing before the count, then only the counted pieces; test 10 authorised, 3 found |
| REV9-27 | PHASE_07 confirmed RELEASED with the original submission; REWORK / SCRAP of a batch with a second receipt is open (INV-09-13), fails closed |
| REV9-28 | `return_refusals` counts per origin and only what awaits its count; the three cases tested |
| REV9-29 | texts, DEC-130 … 132 and gates brought up to date |
These edits are not re-reviewed.
