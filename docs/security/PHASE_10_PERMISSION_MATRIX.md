# Permission matrix v10.1 — PHASE_10 (costing, HR and pay, metrics)
Status: **PROVISIONAL** — P10-D1 option (a), applied by the DEC-068 default on 2026-12-23 02:35 UTC without an answer of
the employer. A later answer wins and becomes a new matrix version. Seeded by
`backend/platform_core/migrations/1004_phase10_matrix_v100.py` (v10.0) and `1005_phase10_labour_overhead.py` (v10.1: only
`hr.labour_rate.run` for `hr_officer`; temporary numbers, reversible), pinned by
`backend/platform_core/tests/test_phase10_matrix.py`, which also reads the table below. To be moved into
`PERMISSION_MATRIX_DRAFT.md` when the phases are merged. Conventions as there: `MFA` = fresh MFA, `BA` = business
approval, `SoD` = maker ≠ checker, enforced by the engine. Scope: GLOBAL for every row.

**No person is assigned to a new role** (DEC-003). People who already hold one of the six existing roles get the new
cells of that role as soon as the migration runs.

New roles (BUSINESS): `cost_officer` (COST), `finance_manager` (FIN), `hr_officer` (HRO), `hr_manager` (HRM). Existing roles
that gain cells: `commercial_officer` (CO), `commercial_manager` (CM), `supply_officer` (SO), `supply_manager` (SM),
`owner_admin` (OA), `management_viewer` (MGT). Every other role holds nothing of PHASE_10.

| Permission | Flags | COST | FIN | HRO | HRM | CO | CM | SO | SM | OA | MGT |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `costing.rate.read` |  | ● | ● | — | — | — | — | — | — | — | — |
| `costing.rate.propose` |  | ● | — | — | — | — | — | — | — | — | — |
| `costing.rate.approve` | MFA, BA, SoD | — | ● | — | — | — | — | — | — | — | — |
| `costing.material_price.read` |  | ● | ● | — | — | — | — | ● | ● | — | — |
| `costing.material_price.propose` |  | — | — | — | — | — | — | ● | — | — | — |
| `costing.material_price.approve` | MFA, BA, SoD | — | — | — | — | — | — | — | ● | — | — |
| `costing.estimate.read` |  | ● | ● | — | — | ● | ● | — | — | — | — |
| `costing.estimate.manage` |  | ● | — | — | — | — | — | — | — | — | — |
| `costing.estimate.review` | SoD | — | ● | — | — | — | — | — | — | — | — |
| `costing.breakdown.read` |  | ● | ● | — | — | — | — | — | — | — | — |
| `costing.margin.read` |  | ● | ● | — | — | — | ● | — | — | — | — |
| `costing.quote.read` |  | — | — | — | — | ● | ● | — | — | — | — |
| `costing.quote.manage` |  | — | — | — | — | ● | ● | — | — | — | — |
| `costing.quote.issue` | MFA, BA, SoD | — | — | — | — | — | ● | — | — | — | — |
| `hr.skill.read` |  | — | — | ● | ● | — | — | — | — | — | — |
| `hr.skill.manage` |  | — | — | ● | — | — | — | — | — | — | — |
| `hr.skill.approve` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | — |
| `hr.performance.read` |  | — | — | — | — | — | — | — | — | — | — |
| `hr.labour_rate.run` | MFA | — | — | ● | — | — | — | — | — | — | — |
| `hr.payroll.read` | MFA | — | — | ● | ● | — | — | — | — | ● | — |
| `hr.payroll_request.read` | MFA | — | — | ● | ● | — | — | — | — | — | — |
| `hr.payroll_request.create` |  | — | — | ● | — | — | — | — | — | — | — |
| `hr.payroll_request.decide` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | — |
| `hr.payroll_performance.decide` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — |
| `hr.payroll_hr.decide` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | — |
| `hr.payroll_management.decide` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — |
| `analytics.metric.read` |  | — | — | — | — | — | — | — | — | ● | ● |
| `analytics.metric.manage` |  | — | — | — | — | — | — | — | — | — | — |
| `analytics.metric.approve` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — |

Nobody holds, on purpose:
| Permission | Why |
|---|---|
| `hr.payroll_performance.decide`, `hr.payroll_management.decide` | the approvers are not named (DEC-022). **A pay request therefore stops at its first stage** |
| `hr.performance.read` | P10-D5 is open and the operation waits for PHASE_07 |
| `analytics.metric.manage`, `analytics.metric.approve` | nobody is named; the lists of sources and dimensions are empty (P10-D7) |

## From a decision or the packet
- P10-D1 (a): who proposes and who approves rates, material prices, estimates, quotes, skills and the HR stage of pay.
- DEC-022, the employer's words: «مالک بغیر از مالی هم بتواند ببیند». **Our narrower reading, not confirmed by him:** HR and the
  owner see individual pay; Finance does not. `owner_admin` is the role of the owner, who is also the
  main administrator (DEC-003). The other technical roles, `it_ops` and `security_auditor`, see nothing. **Whoever is
  given `owner_admin` sees pay.** Seeing is not approving: the owner holds no approval of PHASE_10.
- Rates and the cost breakdown are never shown to Commercial (discovery, P10-C21).

## Our own choices, for the employer to confirm
1. The commercial manager sees cost and margin (`costing.margin.read`), because he decides on the offer; the commercial
   officer does not, and neither sees the breakdown.
2. The owner and the management viewer see no rate, price, estimate or quote; they see metrics only.
3. The owner sees the pay of a person, not the requests for a change.
4. The commercial roles see the list of estimates (number, state, quantity) without any amount: an offer names one.
5. Cost officer and finance manager see material prices. The supply roles see prices, nothing else.
6. Cost officer and finance manager see no quotes.
7. Skills, certificates and training are seen by HR only, not by production or line supervisors.
8. The HR officer also sees individual pay, because he prepares the request.
9. The HR officer starts a labour rate run (`hr.labour_rate.run`, v10.1). The rate from it is proposed by the cost officer and
   approved by the finance manager. **They propose and approve a hidden rate without seeing its amount**: it is computed from
   the run and never typed.
10. The list of labour rate runs is read with `costing.rate.read`: id, class, day, hidden or not and the general reason; no
    member count and no minutes. The HR officer does not hold it, so he sees his run only in the answer to it.

## Known limits
- **Review of an offer.** The contract has one permission for drafting and reviewing (`costing.quote.manage`), so the
  commercial manager can draft too and a second commercial officer can review. The author never reviews or issues, and
  only a commercial manager issues. A separate review permission would be a change of the contract.
- The new roles hold no permission of another module. To choose a person, a style, a BOM or a machine class on a page
  they need existing read permissions of those modules (for example `resource.workforce.read`): to be decided before 10.5.
  The HR officer needs one too, to choose the skill group of a labour rate run.
- `decision_id` of the 29 rows is DEC-068, because P10-D1 has no DEC number yet.
