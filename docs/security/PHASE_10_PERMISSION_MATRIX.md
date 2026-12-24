# Permission matrix v10.1 — PHASE_10 (costing, HR and pay, metrics)
Status: P10-D1 option (a), **approved by the employer 2026-12-24 08:23 UTC** (applied since 2026-12-23 02:35 UTC as a default).
A later answer becomes a new matrix version. Seeded by
`backend/platform_core/migrations/1004_phase10_matrix_v100.py` (v10.0) and `1005_phase10_labour_overhead.py` (v10.1:
`hr.labour_rate.run` for `hr_officer`, and the approvers of a pay change for `production_manager` and `owner_admin`; temporary
numbers, reversible), pinned by
`backend/platform_core/tests/test_phase10_matrix.py`, which also reads the table below. To be moved into
`PERMISSION_MATRIX_DRAFT.md` when the phases are merged. Conventions as there: `MFA` = fresh MFA, `BA` = business
approval, `SoD` = maker ≠ checker, enforced by the engine. Scope: GLOBAL for every row.

**No person is assigned to a new role** (DEC-003). People who already hold one of the seven existing roles get the new
cells of that role as soon as the migration runs.

New roles (BUSINESS): `cost_officer` (COST), `finance_manager` (FIN), `hr_officer` (HRO), `hr_manager` (HRM). Existing roles
that gain cells: `commercial_officer` (CO), `commercial_manager` (CM), `supply_officer` (SO), `supply_manager` (SM),
`owner_admin` (OA), `management_viewer` (MGT), `production_manager` (PM). Every other role holds nothing of PHASE_10.

| Permission | Flags | COST | FIN | HRO | HRM | CO | CM | SO | SM | OA | MGT | PM |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `costing.rate.read` |  | ● | ● | — | — | — | — | — | — | — | — | — |
| `costing.rate.propose` |  | ● | — | — | — | — | — | — | — | — | — | — |
| `costing.rate.approve` | MFA, BA, SoD | — | ● | — | — | — | — | — | — | — | — | — |
| `costing.material_price.read` |  | ● | ● | — | — | — | — | ● | ● | — | — | — |
| `costing.material_price.propose` |  | — | — | — | — | — | — | ● | — | — | — | — |
| `costing.material_price.approve` | MFA, BA, SoD | — | — | — | — | — | — | — | ● | — | — | — |
| `costing.estimate.read` |  | ● | ● | — | — | ● | ● | — | — | — | — | — |
| `costing.estimate.manage` |  | ● | — | — | — | — | — | — | — | — | — | — |
| `costing.estimate.review` | SoD | — | ● | — | — | — | — | — | — | — | — | — |
| `costing.breakdown.read` |  | ● | ● | — | — | — | — | — | — | — | — | — |
| `costing.margin.read` |  | ● | ● | — | — | — | ● | — | — | — | — | — |
| `costing.quote.read` |  | — | — | — | — | ● | ● | — | — | — | — | — |
| `costing.quote.manage` |  | — | — | — | — | ● | ● | — | — | — | — | — |
| `costing.quote.issue` | MFA, BA, SoD | — | — | — | — | — | ● | — | — | — | — | — |
| `hr.skill.read` |  | — | — | ● | ● | — | — | — | — | — | — | — |
| `hr.skill.manage` |  | — | — | ● | — | — | — | — | — | — | — | — |
| `hr.skill.approve` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | — | — |
| `hr.performance.read` |  | — | — | — | — | — | — | — | — | — | — | — |
| `hr.labour_rate.run` | MFA | — | — | ● | — | — | — | — | — | — | — | — |
| `hr.payroll.read` | MFA | — | — | ● | ● | — | — | — | — | ● | — | — |
| `hr.payroll_request.read` | MFA | — | — | ● | ● | — | — | — | — | ● | — | ● |
| `hr.payroll_request.create` |  | — | — | ● | — | — | — | — | — | — | — | — |
| `hr.payroll_request.decide` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | ● | — | ● |
| `hr.payroll_performance.decide` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — | ● |
| `hr.payroll_hr.decide` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | — | — |
| `hr.payroll_management.decide` | MFA, BA, SoD | — | — | — | — | — | — | — | — | ● | — | — |
| `analytics.metric.read` |  | — | — | — | — | — | — | — | — | ● | ● | — |
| `analytics.metric.manage` |  | — | — | — | — | — | — | — | — | — | — | — |
| `analytics.metric.approve` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — | — |

Nobody holds, on purpose:
| Permission | Why |
|---|---|
| `hr.performance.read` | P10-D5 is open and the operation waits for PHASE_07 |
| `analytics.metric.manage`, `analytics.metric.approve` | nobody is named; the lists of sources and dimensions are empty (P10-D7) |

## From a decision or the packet
- P10-D1 (a): who proposes and who approves rates, material prices, estimates, quotes, skills and the HR stage of pay.
- DEC-022, the employer's words: «مالک بغیر از مالی هم بتواند ببیند». Confirmed by his card of 2026-12-24 07:20 UTC: HR and the
  owner see individual pay; Finance does not. `owner_admin` is the role of the owner, who is also the
  main administrator (DEC-003). The other technical roles, `it_ops` and `security_auditor`, see nothing. **Whoever is
  given `owner_admin` sees pay, and since v10.1 gives the last approval of a pay change.** It is his only approval in PHASE_10.
- DEC-022, approvers (employer card 2026-12-23 10:32 UTC): performance stage = production manager, HR stage = HR manager,
  management stage = owner. `owner_admin` is a technical role, so this is a further entry in the explicit list of
  business approvals of the owner (32 -> 34 pairs, in `authz/policy.py` and in three database guards; same way as PHASE_01 to 06).
- The production manager has no `hr.payroll.read`. He lists the requests that wait at his stage and opens the amount of these only
  (fresh MFA, purpose, one access-log row each). Before and after his stage the request does not exist for him (404), and he sees
  no pay record of anybody. A request does not show the person's present pay.
- Rates and the cost breakdown are never shown to Commercial (discovery, P10-C21).

## Our own choices, for the employer to confirm
1. The commercial manager sees cost and margin (`costing.margin.read`), because he decides on the offer; the commercial
   officer does not, and neither sees the breakdown.
2. The owner and the management viewer see no rate, price, estimate or quote; they see metrics only.
3. The owner sees all requests for a change, in every stage, because he may read all pay; he decides only the last stage.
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
11. Whoever may read a pay request (requester, decider at his stage, reader of pay) sees the name of the person in it, also the HR
    manager, who has no `resource.workforce.read` (REV-1262). No new permission.

## Names of employees and skill groups (P10-D14)
Employer card 2026-12-24 07:21 UTC: HR (officer and manager) reads the names of employees and the skill groups, the cost officer
the skill groups; nobody of them changes either. **No permission was added to a role for this**, because the two existing ones
open much more than the answer allows:
- `resource.workforce.read`: also the line, crew and user account of everybody, proposed and rejected skills with who decided,
  and the shift assignments (`/resources/shift-assignments`: who works where and when).
- `engineering.opc.read`: also every OPC with its operations, times and requirements, the operation templates and the check of an
  OPC. Only `/engineering/resource-classes` would have been wanted.

Instead three narrow reads under permissions these roles already hold. The first also shows who holds which approved skill,
also for people who are no longer active and for skills that start later:
| Operation | Permission | Holders | Shows |
|---|---|---|---|
| `GET /hr/members` | `hr.skill.read` | HRO, HRM | name, active or not, approved skills that have not ended |
| `GET /hr/skill-groups` | `hr.skill.read` | HRO, HRM | code, name, active or not |
| `GET /costing/skill-groups` | `costing.rate.propose` | COST | the same |

The finance manager does not get the names of the groups: he was not in the answer. The cost officer has no names of machine
groups either, although he enters machine rates: not asked yet.

## Basis of an estimate for the cost officer (P10-D15)
PROVISIONAL (DEC-068 default, 2026-12-24 17:12 UTC): he picks style, BOM and OPC revision by name and number. **No permission was added**:
`identity.product.read`, `engineering.bom.read` and `engineering.opc.read` open contents and stay closed to him.
| Operation | Permission | Holder | Shows |
|---|---|---|---|
| `GET /costing/estimate-bases` | `costing.estimate.manage` | COST | names and numbers of the active styles with an approved BOM and OPC revision, and the three ids `createEstimate` needs |
| `GET /costing/estimates/{id}`, field `basis` | `costing.estimate.manage` besides `costing.estimate.read` | COST | the same names of the stored basis; absent for everybody else |

## A request about a decider himself
Nobody decides a request about himself, and nobody decides two stages of one request.
- About the production manager: the request does not exist for him: not in his list, and 404 when he opens or decides it. It waits at the performance stage until
  **another person with the role `production_manager`** decides. The owner, HR and the system never step in.
- About the owner: he sees it, because he may read all pay, and gets 403 (`OWN_RECORD`) when he decides. It passes the first two stages and waits at the last one until **another person with `owner_admin`** decides.
- A submitted request cannot be withdrawn (only a draft can), so without a second holder of the role it stays open without any
  effect. Assigning the role to a second person is an ordinary, audited assignment. A person who then decides an earlier stage cannot
  decide a later one. Whether a named deputy should exist is a question for the employer.
- The rule compares the user with the user linked to the roster entry of the person. **Without that link the system cannot know that
  the request is about him**: link the roster entries of the production manager and the owner before pay is used.

## Known limits
- **Review of an offer.** The contract has one permission for drafting and reviewing (`costing.quote.manage`), so the
  commercial manager can draft too and a second commercial officer can review. The author never reviews or issues, and
  only a commercial manager issues. A separate review permission would be a change of the contract.
- The new roles hold no permission of another module. Names of people and skill groups: P10-D14 above; style, BOM and OPC of
  an estimate: P10-D15 above. The cost officer still sees no names of machine classes and materials: not asked yet.
- `decision_id` of the 29 rows is DEC-068, because P10-D1 has no DEC number yet.
