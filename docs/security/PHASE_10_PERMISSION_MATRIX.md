# Permission matrix v10.4 — PHASE_10 (costing, HR and pay, metrics)
Status: P10-D1 option (a), **approved by the employer 2026-12-24 08:23 UTC** (applied since 2026-12-23 02:35 UTC as a default).
A later answer becomes a new matrix version. Seeded by
`backend/platform_core/migrations/1004_phase10_matrix_v100.py` (v10.0) and `1005_phase10_labour_overhead.py` (v10.1:
`hr.labour_rate.run` for `hr_officer`, and the approvers of a pay change for `production_manager` and `owner_admin`) and
`1007_phase10_owner_review.py` (v10.2: `costing.estimate.review` and the reads of estimates and their amounts for `owner_admin`, P10-D16 PROVISIONAL) and `1010_phase10_pay_deputies.py`
(v10.3: the deputies of the production manager and the owner, P10-D18) and `1013_phase10_hr_deputy.py` (v10.4: the deputy of the HR manager, P10-D20;
temporary numbers, reversible), pinned by
`backend/platform_core/tests/test_phase10_matrix.py`, which also reads the table below. To be moved into
`PERMISSION_MATRIX_DRAFT.md` when the phases are merged. Conventions as there: `MFA` = fresh MFA, `BA` = business
approval, `SoD` = maker ≠ checker, enforced by the engine. Scope: GLOBAL for every row.

**No person is assigned to a new role** (DEC-003). People who already hold one of the seven existing roles get the new
cells of that role as soon as the migration runs.

New roles (BUSINESS): `cost_officer` (COST), `finance_manager` (FIN), `hr_officer` (HRO), `hr_manager` (HRM), since v10.3 `pay_deputy_production` (DPM) and `pay_deputy_owner` (DOA), and since v10.4 `pay_deputy_hr` (DHR). Existing roles
that gain cells: `commercial_officer` (CO), `commercial_manager` (CM), `supply_officer` (SO), `supply_manager` (SM),
`owner_admin` (OA), `management_viewer` (MGT), `production_manager` (PM). Every other role holds nothing of PHASE_10.

| Permission | Flags | COST | FIN | HRO | HRM | CO | CM | SO | SM | OA | MGT | PM | DPM | DHR | DOA |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `costing.rate.read` |  | ● | ● | — | — | — | — | — | — | — | — | — | — | — | — |
| `costing.rate.propose` |  | ● | — | — | — | — | — | — | — | — | — | — | — | — | — |
| `costing.rate.approve` | MFA, BA, SoD | — | ● | — | — | — | — | — | — | — | — | — | — | — | — |
| `costing.material_price.read` |  | ● | ● | — | — | — | — | ● | ● | — | — | — | — | — | — |
| `costing.material_price.propose` |  | — | — | — | — | — | — | ● | — | — | — | — | — | — | — |
| `costing.material_price.approve` | MFA, BA, SoD | — | — | — | — | — | — | — | ● | — | — | — | — | — | — |
| `costing.estimate.read` |  | ● | ● | — | — | ● | ● | — | — | ● | — | — | — | — | — |
| `costing.estimate.manage` |  | ● | — | — | — | — | — | — | — | — | — | — | — | — | — |
| `costing.estimate.review` | SoD | — | ● | — | — | — | — | — | — | ● | — | — | — | — | — |
| `costing.breakdown.read` |  | ● | ● | — | — | — | — | — | — | ● | — | — | — | — | — |
| `costing.margin.read` |  | ● | ● | — | — | — | ● | — | — | ● | — | — | — | — | — |
| `costing.quote.read` |  | — | — | — | — | ● | ● | — | — | — | — | — | — | — | — |
| `costing.quote.manage` |  | — | — | — | — | ● | ● | — | — | — | — | — | — | — | — |
| `costing.quote.issue` | MFA, BA, SoD | — | — | — | — | — | ● | — | — | — | — | — | — | — | — |
| `hr.skill.read` |  | — | — | ● | ● | — | — | — | — | — | — | — | — | — | — |
| `hr.skill.manage` |  | — | — | ● | — | — | — | — | — | — | — | — | — | — | — |
| `hr.skill.approve` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | — | — | — | — | — |
| `hr.performance.read` |  | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| `hr.labour_rate.run` | MFA | — | — | ● | — | — | — | — | — | — | — | — | — | — | — |
| `hr.payroll.read` | MFA | — | — | ● | ● | — | — | — | — | ● | — | — | — | — | — |
| `hr.payroll_request.read` | MFA | — | — | ● | ● | — | — | — | — | ● | — | ● | ● | ● | ● |
| `hr.payroll_request.create` |  | — | — | ● | — | — | — | — | — | — | — | — | — | — | — |
| `hr.payroll_request.decide` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | ● | — | ● | ● | ● | ● |
| `hr.payroll_performance.decide` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — | ● | — | — | — |
| `hr.payroll_hr.decide` | MFA, BA, SoD | — | — | — | ● | — | — | — | — | — | — | — | — | — | — |
| `hr.payroll_management.decide` | MFA, BA, SoD | — | — | — | — | — | — | — | — | ● | — | — | — | — | — |
| `hr.payroll_performance.deputise` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — | — | ● | — | — |
| `hr.payroll_hr.deputise` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — | — | — | ● | — |
| `hr.payroll_management.deputise` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — | — | — | — | ● |
| `analytics.metric.read` |  | — | — | — | — | — | — | — | — | ● | ● | — | — | — | — |
| `analytics.metric.manage` |  | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| `analytics.metric.approve` | MFA, BA, SoD | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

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
  given `owner_admin` sees pay, and since v10.1 gives the last approval of a pay change.** It is his only business approval in PHASE_10; the review of an
  estimate (v10.2) is maker ≠ checker only.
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
2. The management viewer sees no rate, price, estimate or quote, only metrics. The owner sees no rate card, price list or quote; since
   v10.2 he sees every estimate with its amounts (P10-D16 below).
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

## Who reviews an estimate (P10-D16)
PROVISIONAL (DEC-068 default, 2026-12-24 23:25 UTC), option (a). `costing.estimate.review` is held by FIN and OA; the engine decides who may use
it for which estimate:
| The finance manager | Reviewer | The other one gets |
|---|---|---|
| sees the amounts | FIN | 403 `ESTIMATE_REVIEW_BY_FINANCE` |
| does not see them, because a labour rate is hidden (P10-D8) | OA | 403 `ESTIMATE_REVIEW_BY_OWNER` |

- One test for both: the function that hides the amounts on read, for what the role finance manager sees. It is asked inside the
  transaction of the review, before the state, completeness and age of the estimate.
- The refusals name no rate, group or person. Each leaves an audit row `costing.estimate.review` with the outcome DENIED.
- Whoever reads cost (`costing.margin.read`: COST, FIN, CM, OA) sees in `review_by` who reviews an estimate, and in `may_review` whether he
  may do it himself. That says at most that some labour rate in it is hidden. The commercial officer gets neither (10.3k, REV-1463).
- The owner's review needs the fresh MFA of `hr.payroll.read`, which shows him the amounts (401 `MFA_REQUIRED`; 10.3k, REV-1461). The finance
  manager's needs none. The wrong reviewer is refused before that and is not asked for an MFA.
- Maker ≠ checker for everybody. A person with both roles may review both kinds, but not his own.
- The permission is no business approval, so the list of 34 approvals of the owner and its three database guards are unchanged.
- **The owner reads estimates to decide on the amounts** (v10.2: `costing.estimate.read`, `costing.margin.read`, `costing.breakdown.read`). Our reading of
  option (a), not a separate answer. It opens every estimate with total, unit cost and lines, also those that Finance reviews. Amounts with a
  hidden rate also need his `hr.payroll.read` with a fresh MFA; without it they are absent for him too. He sees no quote, so no margin of an offer.
- Showing him such amounts is logged as for everybody: one audit row `costing.restricted_rate.read` with the ids of the runs, and for a group
  of one person also a row in `hr_pay_access_log` with that person. If the log cannot be written, nothing is shown.

## Assigning a role that reads individual pay (P10-D17)
PROVISIONAL (DEC-068 default, 2026-12-28 15:05 UTC), option (a), migration `1008_phase10_pay_role_approval`. No permission, grant or matrix version changes.
- **Rule**: an assignment waits (`PENDING_APPROVAL`) until a second person approves it when the role holds a business approval (DEC-032, as before)
  **or `hr.payroll.read`**. The permission counts, not the name, so a new role with it is covered. One database function
  (`phase10_role_needs_second_approval`) is asked by the engine and by the guard of the assignment.
- **Who approves**: as for every waiting assignment, a holder of `platform.workflow.approval.decide` (`workflow_approver` or another owner) with a fresh MFA, neither the one who
  assigned nor the one who gets the role. Without such a person the assignment waits and ends after 30 days.
- **Effect today**: only `hr_officer` is new. `hr_manager` and `owner_admin` read pay too, but waited already, because they hold business approvals.
- **The owner**: a further owner waits for a second person. The first owner, made at the server console, does not: nobody could approve him.
- **Exception that stays (DEC-055)**: the owner may approve his own assignment of the FIRST holder of a role with a business approval, once per role. That
  includes `hr_manager`, who reads pay. It does not work for `hr_officer`, who holds no business approval.
- **Adding `hr.payroll.read` to a role**: refused by the database (`ck_role_permission_pay_read_held`) while somebody holds the role or waits for it, also inside a later
  matrix migration. Revoke, migrate, assign again; the new assignments then wait for approval.
- **Assignments that are active already**: 1008 changes none. It refuses to run (`PHASE10_PAY_ROLE_NOT_APPROVED`, names the role) while one of a role
  that reads pay never needed an approval, except the first owner. No person holds `hr_officer` yet.

## A request about a decider himself: the deputies (P10-D18 and P10-D20, decided by the employer 2026-12-30 and 2027-01-02)
Nobody decides a request about himself, and nobody decides two stages of one request. Therefore each of the three stages
has a **named deputy**: a user with the role `pay_deputy_production`, `pay_deputy_hr` or `pay_deputy_owner`. No name is in the code; the employer names them before real pay is entered.
- **What a deputy sees**: only a request about somebody who holds that stage himself, only while it waits at that stage. Any other request is unknown to him (404).
  No pay record, labour rate, estimate or list of employees. Each view of the amount is logged; list, view and decision need a fresh MFA.
- **Naming** is the ordinary assignment of a role: audited, revocable, may have an end date, scope GLOBAL (with another scope it has no effect). It is active
  only after a second person approved it. **The owner cannot approve it alone, also not for the first deputy** (DEC-055 does not apply to these three roles; the first HR manager himself can still be
  named by the owner alone, P10-D19).
- **He is never** the requester, the person concerned or an earlier decider (403 with the known reasons; 404 for a request about himself). His decisions carry
  `as_deputy` in the audit.
- **A deputy holds none of the three stages** (REV-1566, 10.3p): who holds a stage cannot become a deputy of any stage, and a deputy cannot be given a stage; 409 with
  `PAY_DEPUTY_HOLDS_STAGE`, in both orders, also while the first assignment still waits for approval. Otherwise he decides one stage and then blocks the other: the owner as deputy of the HR manager could
  not give his own approval any more. It asks for the rights, not for names, so `owner_admin` counts. Only assignments for the whole factory count; a role for one unit gives no stage. One person may be deputy for several.
- **`waiting_for`** in list and view says who can decide now: `STAGE_HOLDER`, `DEPUTY`, `DEPUTY_MISSING` (it is about the holder, and nobody is named who may decide), `STAGE_HOLDER_MISSING`.

| Case | What happens |
|---|---|
| Two production managers | The other one may decide a request about the first, as before; the deputy may as well. Whoever is first decides. The deputy stands in for both |
| The person holds two of the roles | Each stage has its deputy. One person who is deputy for both decides only one of them; for the other a second person is needed |
| The deputy leaves or his account is off | The request waits (`DEPUTY_MISSING`); the next deputy finds it. What he decided stays |
| The person loses the role while the request waits | It is a request like any other: a new holder decides, the deputy no longer sees it |
| The person's account is off, the role is not revoked | Still his deputy |
| A request about the HR manager | His deputy decides the HR stage, or another HR manager. He reads the request, because he may read all pay, and gets 403 (`OWN_RECORD`) when he decides |
| A request about a deputy | An ordinary one |

- About the owner: he sees it, because he may read all pay, and gets 403 (`OWN_RECORD`) when he decides. The production manager does not see one about himself.
- A submitted request cannot be withdrawn (only a draft can), so it waits until somebody who may decides it.
- The rule compares the user with the user linked to the roster entry of the person. **Without that link the system cannot know that
  the request is about him**: link the roster entries of the production manager, the HR manager and the owner before pay is used.

## A request about an inactive person (P10-D12, decided by the employer 2026-12-30)
Nobody creates, submits or approves it (409 `PAY_MEMBER_INACTIVE`; engine and database). Rejecting and withdrawing stay possible. Who may not know the
request still gets 404. HR may read who is inactive anyway; the production manager learns it from this refusal, for a request that waits for him.

## Cancelling an approved pay change (P10-D11, decided by the employer 2026-12-30)
No new permission in 10.3m. Possible until the day before the start date in Tehran, also for an inactive person.
| Step | Who | Not |
|---|---|---|
| Ask, with a reason | `hr.payroll_request.create` (HR officer), for any change he may read | about himself |
| Decide, with a note and a fresh MFA | the management stage: `hr.payroll_management.decide` (owner); for a change about the owner another owner or his deputy (`hr.payroll_management.deputise`) | who asked for the cancellation, who asked for the change, the person concerned |

Who approved the change may decide its cancellation: undoing is not a second stage of the same approval. The deputy sees the change again while the cancellation waits, and only then. The
production manager, the HR manager and their deputies do not decide and are not told; the HR manager can read it, as all pay. Reason and note appear only in the logged view.

## The list "decisions waiting for me" (10.3t, REV-1530, PROVISIONAL)
`GET /me/decision-inbox` shows a pay change or a cancellation only to somebody who could decide it at that moment: the holder of the stage or the deputy, never the person concerned, the requester or an earlier
decider. It opens without a fresh MFA, so it gives the request number and the time only, writes no access log and never answers 403. The same condition guards both decisions.

## Known limits
- **Review of an offer.** The contract has one permission for drafting and reviewing (`costing.quote.manage`), so the
  commercial manager can draft too and a second commercial officer can review. The author never reviews or issues, and
  only a commercial manager issues. A separate review permission would be a change of the contract.
- The new roles hold no permission of another module. Names of people and skill groups: P10-D14 above; style, BOM and OPC of
  an estimate: P10-D15 above. The cost officer still sees no names of machine classes and materials: not asked yet.
- `decision_id` of the 29 rows is DEC-068, because P10-D1 has no DEC number yet.
