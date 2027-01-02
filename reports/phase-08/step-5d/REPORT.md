# PHASE_08 step 08.5d — page 50, nonconformity, CAPA and deviation permits (WORK-AHEAD)

```
PROJECT: Aleekhan
PHASE: PHASE_08 (NOT formally started)
STEP: 08.5, third page
COMMIT SHA: 8d313a2d
STATUS: page 50 complete on the real API, with the gaps of section 4
LAST MIGRATION: unchanged, 0810. No backend change, no grant
IMPLEMENTER: Claude Code (aleekhan-implementer subagent)
MACHINE: cloud-vm — ALEEKHAN_PRIVATE_DIR NOT set (no private source read, no factory value used)
```

## 1. What the page does (`/qa/nonconformity`)
- **Cases:** list with defect, severity, state, required grade and who is next. An inspector opens a case for a serial or a lot, on this page or from pages 24 and 25 after a critical defect; from the case a link leads back to the waiting decision.
- **Steps:** opened, contained, root cause, action, carried out, effect checked, closed. The case says what comes next, who does it, and why this person cannot. DEC-147 is kept by the server: one effective corrective action, evidence, and a quality manager who did not work on the case.
- **Permits:** request for a grade below the order, consent of the customer as a file, approval by the quality manager and the commercial manager (two people), quantity, validity, used and remaining pieces, rejecting, revoking.
- **Not offered:** permits for a material, an appearance or a process (N8-8 is open). The page says that there is no rule yet.
- **Files:** each person uploads his own (DEC-169).

Found by the browser test and corrected: all files of a record have the same title, so nobody could tell them apart when ticking evidence. The name of the file stands there now, on pages 24, 25 and 50.

## 2. Fidelity (enforced, no exception)
| Page | 1440 | 1180 | 768 | 390 |
|---|---|---|---|---|
| 50 | 97.4 % | 95.3 % | 98.2 % | 98.8 % |
| 24 | 96.1 % | 95.7 % | 96.2 % | 95.4 % |
| 25 | 95.6 % | 95.1 % | 96.4 % | 95.5 % |

Spec of page 50 extracted from the HTML mockup (DEC-163), G-1. At 1180 only the search box of the shared top bar is misplaced. The list of requests and permits is not in the mockup and stands below it.

## 3. Tests
| Check | Result | Log |
|---|---|---|
| tsc, eslint, build, all unit tests | clean, 467 passed | `01_frontend.log` |
| Playwright page 50, real stack, `--trace off` | 5 passed; axe without findings on the page, a case, a permit | `02_playwright.log` |
| Playwright pages 24 and 25, again | 10 passed | `02_playwright.log` |
| Fidelity pages 24, 25, 50, enforced | passed | `03_fidelity.log` |
| Secret scan (tracked and new files) | 0 findings; history not scanned | `04_secret_scan.log` |

Not run: backend tests (no backend change) and the whole fidelity set of 36 pages. The case "a manager carried out the action himself" (NC-02) is written by the seed: with today's roles a quality manager cannot carry out an action at all.

## 4. Gaps (notes §65)
- **An action cannot be given to somebody else.** Inspectors may not read the users, so the owner is the person who plans it. People are shown as "you" or "another colleague".
- **The commercial manager** can read the consent and approve, but sees neither the cases nor which standard the permit names.
- The inspector of products sees short ids of serials and no lots; the inspector of materials sees no permits.
- Who contained or analysed a case is not in the read: such a person learns only from the refusal that he may not decide.
- Dispatched pieces of a permit stay zero until PHASE_09 is connected.
- The list of standards shows those of all customers.

## 5. Questions to the employer
1. May inspectors see the names of colleagues, to give an action to somebody else? Proposal: a short list of names of quality people only, not the right on users.
2. May the commercial manager read the standard that a permit names? Proposal: yes, read only.
3. N8-8: who approves a permit for a material, an appearance or a process?
