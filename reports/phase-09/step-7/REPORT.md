# PHASE_09 step 09.7 — Security and ops (WORK-AHEAD)

PHASE/STEP: PHASE_09 / 09.7
STATUS: IN_REVIEW (advisory; PHASE_09 is not formally started)
COMMIT SHA: 350c4b9b, base aebcb80e
IMPLEMENTER: aleekhan-implementer subagent (logs 01-10). VERIFICATION: orchestrator (logs 30, 31, scripts and checklist read).

## Scope
- `docs/security/PHASE_09_SECURITY_CHECKLIST.md`: threat table, requirements, findings F-1 to F-10. Not signed.
- Privacy tests, performance test, backup drill and rollback scenarios M and N, database roles, monitoring, scans.
- Fixed: answers of all PHASE_09 writes had no `no-store` (F-1); default database names of two scripts (F-10).
- No migration, no change of the contract, no permission seeded.

## Evidence
| Check | Result | Log |
|---|---|---|
| PHASE_09 API contract and flows after the change (orchestrator) | 71 passed | 30 |
| privacy, contract, flows | 93 passed, 1 failed (rate limit inside the test); privacy 9 passed in 01b and 10 | 01, 01b, 10 |
| performance: 1,440 shipments, 11,361 ledger entries | slowest p95 540 ms, budget 5,000 ms | 02 |
| database roles | 487 passed, 0 failed | 03 |
| backup and restore drill | PASS, 0 FAIL | 04 |
| rollback rehearsal A-N | PASS, 0 FAIL | 05 |
| secret scan with history, licences, pip-audit, npm audit | no finding | 06 |
| static, makemigrations | clean | 07, 08 |
| ops tests of PHASE_05/06 | 14 passed | 09 |

Logs 01 to 06 were made on the working tree before the commit 350c4b9b; the files they cover did not change between. Log 31 is a failed run that proves nothing: a merge was started in the tree while it ran (two migration leaves). The repeat on the merged state is log 11 of `reports/phase-09/step-7-merge2/logs/`.

## Not run
Full suite (DEC-083), frontend and Playwright (no UI change), anything that needs a staging server (TLS, encrypted backup, scheduler, RPO/RTO).

## For the employer (checklist section 7)
Stock reading during one's own count; correcting one's own entry; limit for late entries; found goods; what a reason may contain and how long proofs are kept; when an old pick is reported.

## Rollback
Revert the commit.
