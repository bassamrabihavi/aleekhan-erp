# PHASE_08 step 08.5g — review points REV-1420 to 1424 of page 50 (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.5, rework of page 50
COMMIT SHA: c38b895e (working tree on 2f0ead8c)
STATUS: complete
LAST MIGRATION: unchanged, 0811. No grant, no file of another phase changed
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. What changed
| Point | Now | Regression test |
|---|---|---|
| REV-1420 | Both tables of page 50 are filtered, searched and paged by the server (`open_only`, `q`, 50 rows a page). Permits start with what waits. Figures count whole lists | 51 cases and 51 permits over HTTP and on the page: the oldest is found by filter, number and next page |
| REV-1421.1 | A permit is sent and approved only if its grade is the one the order asks for now; checked at each approval | order changed before sending, before the first and before the second approval; order without a known grade |
| REV-1421.2 | One consent file, compared by content, never serves permits of two customers. Same customer: allowed. A rejected permit frees the file | creating, changing, sending, approving |
| REV-1421.3 | Draft, form and approval say that the order has changed; the form takes the new grade | page test |
| REV-1422 | Three whole rows at 1440, 1180 and 768; the head says how many cases there are and that more follow, on the phone also to the side | screenshots |
| REV-1423 | Notes §65, §68 and the report of 08.5e corrected | none, text |
| REV-1424 | Rule unchanged. The help says exactly who is shut out | who only planned an action may check its effect; who owned or did it may not |

- **No new business rule:** REV-1421 follows from DEC-019 Q1 and Q6.
- **A search reveals nothing:** serial and lot numbers are searched only for who may see them.
- **Page 25:** the quality manager keeps the numbers of releases when the list of hand-overs fails or is too long.
- **Two new reasons** (409): `DEVIATION_ORDER_GRADE_CHANGED`, `DEVIATION_CONSENT_OF_OTHER_CUSTOMER`. A test of PHASE_09 that reads this list has to know them (notes §71).

## 2. Checks
| Check | Result | Log |
|---|---|---|
| ruff, format, mypy, `makemigrations --check`, secret scan (history not scanned) | clean, 0 findings | `01_static.log` |
| Backend: engine, flows, real and planned contract | 158 passed | `02_backend.log` |
| Backend: races, products, uploads, rework, returns | 177 passed | `02_backend.log` |
| Backend: new file `test_phase08_page50.py` | 9 passed | `02_backend.log` |
| tsc, eslint, build, all unit tests | clean, 492 passed | `03_frontend.log` |
| Playwright pages 25 and 50, real stack | 11 passed | `04_playwright.log` |
| Fidelity pages 25 and 50, enforced | passed | `05_fidelity.log` |

- **Corrected on the way:** six older backend tests failed first. Five used a permit whose order asked for no grade, which is now refused; one did not know the new query parameters. One browser test expected a table where the list is now empty. The log holds the last runs.
- **Order of runs:** one style rule (line break in the defect column) was written after the unit tests and the build log. eslint, fidelity and Playwright, which builds the page, ran after it.

| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 25 | 95.8 % | 95.2 % | 96.6 % | 95.6 % |
| 50 | 97.4 % | 95.1 % | 95.5 % | 96.2 % |

Page 50 lost 2.6 points at 768 and at 390, and 0.2 at 1180: the search and the count need room in the panel of cases.

Not run: full suite (DEC-083), `roles_check.sh` and round trip (no migration, no grant), page 24 (no shared part touched), the tests of PHASE_09.

## 3. Limits and open points
- Figures above 5000 show "—"; the tables still reach every row.
- On the phone two rows of cases are in sight at once; the hint stands above them.
- A consent is recognised by identical content only. A second scan of the same letter is another file.
- For the employer, raised by the review: should a manager who only planned an action also be kept from checking its effect? DEC-147 does not say so; today he may.
- Open from before: N8-8, DEC-162, names of colleagues for an action.
