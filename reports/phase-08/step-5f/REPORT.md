# PHASE_08 step 08.5f — numbers of batch and serial for the product inspector (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.5, small addition (DEC-189, PROVISIONAL)
COMMIT SHA: f0bc738d (working tree on f4f63b15)
STATUS: complete
LAST MIGRATION: unchanged, 0811. No grant, no file of PHASE_07 changed
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. What changed
- `GET /quality/qc-submissions` has two more fields, `batch_no` and `serial_number`. Both are in the planned contract.
- **Who sees them:** the product inspector, and who may read every batch in Production anyway (material inspector, quality manager). For the owner role both are `null`, as he saw none before.
- **Nothing else:** no customer, order, work order or board. The inspector still gets 403 from the batch and serial reads.
- **Pages 25 and 50** take all numbers from this read: lists, releases, returns, cases, permits, choices, titles. They no longer ask Production for each batch.

## 2. Where a short id stays
- A serial that was never handed over to quality control, if somebody wrote a case or permit for it through the API.
- Releases, returns, cases and permits, when the list of hand-overs fails or passes 5000. The quality manager saw the numbers of releases in that case before; now he does not.

## 3. Checks
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, `makemigrations --check`, secret scan (history not scanned) | clean, 0 findings | `01_static.log` |
| Backend: product API, real and planned contract, flows, product engine, matrix | 165 passed | `02_backend.log` |
| tsc, eslint, build, all unit tests | clean, 486 passed | `03_frontend.log` |
| Playwright pages 24, 25, 50, real stack | 15 passed | `04_playwright.log` |
| Fidelity pages 25 and 50, enforced | passed | `05_fidelity.log` |

The first backend run (same log) had 3 failures, all in tests: a wrong field name, a person who may not open the list at all, and the contract sample without the new fields. After it the rule was made simpler, and the tests ran again.

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 25 | 95.8 % | 95.2 % | 96.6 % | 95.6 % |
| 50 | 97.4 % | 95.3 % | 98.1 % | 98.8 % |

Not run: full suite (DEC-083), migration round trip and `roles_check.sh` (no migration, no grant).
