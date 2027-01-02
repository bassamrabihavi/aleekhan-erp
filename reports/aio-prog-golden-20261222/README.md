# Aio-Prog private golden runs, 2026-12-22

Code under test: `8d28349` (origin/main, clean worktree, Python 3.12.10, own venv from `requirements.lock`, PostgreSQL 17.9 on the local test cluster). No test or source file was changed. Logs hold counts and file hashes only.

| Test file | Passed | Failed | Skipped | Log |
|---|---|---|---|---|
| test_phase02_golden_harness.py | 7 | 0 | 0 | `test_phase02_golden_harness.log` |
| test_phase03_golden_harness.py | 3 | 0 | 0 | `test_phase03_golden_harness.log` |
| test_phase03_golden_import.py (named by REV-0361) | 2 | 0 | 0 | `test_phase03_golden_import.log` |
| test_phase04_gate_b_golden.py | 0 | 0 | **1** | `test_phase04_gate_b_golden.log` |

- PHASE_02: 2313 cases, 5 families, not_reproduced=0, C-77 1218 checked / 0 disagree, belt_checked=169. `ALEEKHAN_GOLDEN_FILE` was unset on the machine; it was pointed at the newest file there, `golden_phase02_v3.json` (sha256 `3015d844f3a1...`). The file version is the runner's choice; the counts equal those in the PHASE_02 reports.
- PHASE_03: DEC-008 replay 1049/1049 checkable formula codes; 12 further formula rows are not checkable (no T). The server-side import and golden run give the same 1049/1049, golden_skipped=0.
- PHASE_04 Gate (b) is **not proven**: the reviewed extract `phase04_gate_b/reconciliation_extract.json`, signed by engineering, does not exist in the private dir (`docs/integration/GATE_B_AIO_PROG.md`). It was not made up here.
- The first run of test_phase03_golden_import.py ended with 2 connection-timeout errors, because the runner had started PostgreSQL on port 5432 instead of 5433. The log is from the rerun on the correct port. The other three files ran before that correction; none of them needed the database.

## REV-0382: fidelity in Microsoft Edge

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 08 | 97.2% | 97.3% | 97.0% | 96.6% |
| 10 | 96.1% | 95.6% | 96.0% | 95.2% |
| 12 | 96.4% | 96.1% | 96.1% | 95.5% |

All are at or above 95%. The run was limited with `FIDELITY_PAGES=08,10,12`; the harness README calls that a development aid, and the full gate run scores every page. Evidence: `fidelity/BASELINE.md`, `fidelity.log`.
