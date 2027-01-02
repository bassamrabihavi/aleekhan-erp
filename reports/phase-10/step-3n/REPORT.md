# PHASE_10 / 10.3n — a deputy for the HR manager's stage; the way back names a role that is in the way
1. IDENTITY: worktree at 2cac301, **not staged, not committed**. Backend, ops and documents. Synthetic data only.
2. SCOPE: P10-D20 (a), answered by the employer 2027-01-02 07:26 UTC; REV-1526; REV-1528; REV-1530 examined, not built. Not touched: REV-1084, pages.
3. THE DEPUTY OF THE HR MANAGER
   - Role `pay_deputy_hr` with `hr.payroll_hr.deputise`. Same rules as the two of 10.3l: he finds and decides only a request about somebody who holds the HR stage, only at that stage; fresh MFA; each view logged; `as_deputy` in the audit.
   - Naming him needs a second person, also the first time. Nobody is assigned.
   - `waiting_for`: a request about the HR manager without a deputy now says `DEPUTY_MISSING` (before: `STAGE_HOLDER_MISSING`).
   - Cancellation: decided at the management stage only, so he has no part in it, also not for a change he approved.
4. MIGRATION `1013_phase10_hr_deputy`, matrix v10.4: one permission, one role, two functions of 1010 learn the HR stage. No table, no row changed. The reverse restores the two functions of 1010 byte for byte.
5. REV-1526: the question is in the reverse of **1013**, not in 1010. 1010 is committed and stays as it is; and there it would come after 1012 and 1011 are gone. 1013 is the first step of every way back, so
   `PHASE10_DEPUTY_ROLLBACK_REFUSED` names the role before anything is undone, for all three rights, drafts too. Consequences: going back by 1013 alone is refused as well, until the right is taken from that role;
   and a database that stands at 1012 without 1013 still gets the bare error. An assignment to the two roles of 1010 is refused by 1010 as before, after 1013 to 1011 are undone.
6. REV-1528: packet P10-D17 item 4 names the answer of P10-D19 (a); "1001-1011" in five migration tests is 1001-1013.
7. REV-1530: **not built.** The fitting place exists: "decisions waiting for me" (`GET /me/decision-inbox`). It needs its contract in `openapi-draft.yaml` (closed kinds and number pattern; not ours to change) and the page (an unknown
   kind would be shown as raw code and linked to the code rules). It opens without a fresh MFA, so the security review has to accept kind, number and time there. What is missing is written in the packet under P10-D11.
8. KNOWN LIMITS
   - The name of the deputy is open. Without the link between roster entry and user of the HR manager the system cannot know that a request is about him (checklist, section 4 item 4).
   - Our own choices are listed in the packet under P10-D20.
   - Not run: full suite, frontend, e2e, performance, general drill.
9. ROLLBACK: migrate to 1012 and revert the code, in this order, while nobody is or was this deputy.

| Log | Command | Result |
|---|---|---|
| `static.log` | ruff, ruff format, mypy (610 files), makemigrations --check | clean |
| `first_run_01_cancellation_pay.log` | pytest pay, first run | **1 failed**, 127 passed: my new test expected an empty list for a unit scope, the answer is 404 as documented |
| `01_cancellation_pay.log` | pytest deputies, cancellation, HR services, races, rules, inactive person; 1009, 1010, 1012, 1013 down and up | 128 passed |
| `02_api.log` | pytest contract, access, pay API, security, known and empty | 73 passed |
| `03_matrix.log` | pytest matrix, pay role, estimated time; 1004 to 1013 down and up | 41 passed |
| `04_labour_jobs_schema.log` | pytest labour rates, disclosure, costing rules, jobs, schema, metrics, decision inbox | 237 passed |
| `05_migr_03_05.log` | pytest migration round trips of phases 03 and 05 | 10 passed |
| `06_pins.log` | pytest pins, schema, privacy, events of phases 01 to 06, matrix 06, DEC-011, DEC-055 | 443 passed |
| `07_migr_04_06.log` | pytest migration round trips of phases 04 and 06 | 18 passed |
| `roles_check.log` | ops/db/roles_check.sh, DATABASE_URL unset | 404 passed, 0 failed |
| `phase10_drill.log` | ops/backup/phase10_drill.sh, DATABASE_URL unset | 32 passed, 0 failed |
