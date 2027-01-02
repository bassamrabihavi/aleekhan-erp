# PHASE_10 events: costing, HR and metrics (step 10.3)

Work ahead of the formal start: PHASE_10 is not ACTIVE. The types are registered in
`backend/platform_core/engine/events.py`; the shared `EVENT_CATALOGUE.md` is not changed. Each event is
written to the outbox in the transaction of its change, together with one audit row.

**Payload rule (P10-C16).** Ids and revision numbers only: no amount, quantity, margin, state, name, reason,
note or margin basis. A consumer that needs a figure reads it through the API with its own permission.

| Event | Written when | Ids besides `id` |
|---|---|---|
| `costing.rate_card.created` | a rate card is created | `resource_class_id` (null for the overhead card) |
| `costing.rate_revision.proposed` | a rate is proposed | `card_id`, `revision_no` |
| `costing.rate_revision.approved` | another person approves it | same |
| `costing.rate_revision.rejected` | another person rejects it | same |
| `costing.rate_revision.superseded` | the approval of a later rate ends it, same transaction | same |
| `costing.material_price.proposed` | a material price is proposed | `material_id`, `revision_no` |
| `costing.material_price.approved` | another person approves it | same |
| `costing.material_price.rejected` | another person rejects it | same |
| `costing.material_price.superseded` | the approval of a later price ends it, same transaction | same |
| `costing.estimate.calculated` | an estimate is stored, complete or not | `style_revision_id`, `bom_revision_id`, `opc_revision_id` |
| `costing.estimate.reviewed` | another person reviews a complete estimate | same |
| `costing.quote.created` | a quote is created; its first revision has its own event | none |
| `costing.quote_revision.created` | a revision is added | `quote_id`, `estimate_id`, `revision_no` |
| `costing.quote_revision.reviewed` | another person reviews it | same |
| `costing.quote_revision.issued` | another person issues it | same |
| `costing.quote_revision.revised` | the issue of a newer revision closes it, same transaction | same |
| `costing.quote_revision.expired` | after its last valid day a newer revision is issued (same transaction) or it is withdrawn | same |
| `costing.quote_revision.withdrawn` | an issued revision is withdrawn up to its last valid day | same |

## HR and metrics (part 2)

| Event | Written when | Ids besides `id` |
|---|---|---|
| `hr.skill_assessment.proposed` | a skill level is proposed (closed while P10-D6 is open) | `skill_validity_id` |
| `hr.skill_assessment.approved` | another person approves it | same |
| `hr.skill_assessment.rejected` | another person rejects it | same |
| `hr.skill_assessment.superseded` | the approval of a later level ends it, same transaction | same |
| `hr.certificate.created` | a certificate is recorded | `member_id` |
| `hr.certificate.expired` | the sweep finds it after its last valid day | same |
| `hr.certificate.revoked` | a certificate is revoked | same |
| `hr.training_record.created` | a training is recorded | `member_id` |
| `hr.training_record.completed` | a training in progress gets its result | same |
| `hr.labour_rate_run.created` | HR has computed a labour rate run | `resource_class_id` |
| `analytics.metric_revision.proposed` | a metric definition is proposed | `metric_id`, `revision_no` |
| `analytics.metric_revision.approved` | another person approves it | same |
| `analytics.metric_revision.rejected` | another person rejects it | same |
| `analytics.metric_revision.published` | an approved definition is published | same |
| `analytics.metric_revision.retired` | it is retired, or the publication of a later one ends it, same transaction | same |
| `analytics.metric_snapshot.stored` | a snapshot is stored with its lineage; the same inputs store nothing | `metric_revision_id` |

**No event about pay.** A pay change request, its decisions, its cancellation (10.3m), the pay record and every read of pay write audit rows
(`hr.pay_change_request.*`, `hr.pay_record.create`, `hr.pay.read`) and, for reads, `hr_pay_access_log`; nothing goes to
the outbox (discovery 6.6). The event of a labour rate run says neither the member
count nor whether its rate is hidden, and its audit row (`hr.labour_rate_run.create`) does not either.

Limits today:

- A quote is shown as `ISSUED` after its last valid day until the sweep has run (10.6: normally within minutes after midnight
  in Tehran), so a consumer compares `valid_until` itself.
- Since 10.3c an estimate with approved rates, prices and standards is complete, so `estimate.reviewed` and the quote events
  from `reviewed` on can occur.
- Reading a pay-restricted figure writes the audit action `costing.restricted_rate.read`, not an event.
- The three sweeps are scheduled since 10.6 ([PHASE_10_JOBS.md](../ops/PHASE_10_JOBS.md)). A certificate is shown as EXPIRED after
  its last valid day even before the sweep has run; an approved pay change stays APPROVED until it runs on or after its start date.

## Events of the sweeps (10.6)

Each run of a job emits `platform.ops.job.changed` (id, job type, state). Besides that, `quote_expiry_sweep` emits
`costing.quote_revision.expired` and `certificate_expiry_sweep` emits `hr.certificate.expired`, one per record. `pay_effect_sweep` emits
nothing about pay, only audit rows. The number of due persons is a count in `job_status`.

## Events of other phases: what PHASE_10 needs (10.6)

**No consumer is built.** PHASE_10 keeps no copy of another module's data: every calculation reads the owning tables in the
transaction that stores its result, and a stored result names its source revisions and never changes. A consumer would have nothing
to write. Events of PHASE_10 have no consumer either; the dispatcher acknowledges them.

| Change elsewhere | Events | Why no consumer |
|---|---|---|
| A person leaves or comes back | `workforce.member.changed` | A labour rate run counts who is ACTIVE when it is made; earlier runs stay as they were. Certificates expire by date for everybody. A pay change of a person who left is not created, submitted or approved: read under the lock at each step (P10-D12, 10.3k). One approved before still takes effect unless it is cancelled before its start date (P10-D11, 10.3m); nothing is announced |
| Skill approved, rejected, revoked | `workforce.skill.*` | Read by the run and by every use case on a skill level |
| Shift assignment, calendar | `workforce.shift_assignment.*`, `resource.calendar_revision.*` | The run reads assignment and approved calendar of the whole year; a missing or replaced calendar refuses it with the first missing day. An approved rate stays in force until a new one is approved |
| Planned absence | `workforce.absence.*` | Not part of the attendance minutes (P10-D9, own choice 5) |
| BOM or OPC replaced, package released | `engineering.bom_revision.*`, `engineering.opc_revision.*`, `engineering.package.*` | An estimate names its two revisions and an issued quote never changes (INV-10-05); a new estimate reads what is chosen for it. An outdated estimate is refused, see below |
| Time standard published, superseded, flagged | `engineering.time_standard.*` | Read when an estimate is made; a flagged or missing one is a named problem |
| Material, unit, conversion, resource class | `material.*`, `engineering.resource_class.*` | Read when an estimate is made |
| Customer deactivated | `identity.customer.*` | Checked when an offer is drafted, reviewed and issued (10.3d) |
| Style revision released, replaced; product | `identity.style*`, `identity.product*` | An estimate is made for a style revision in any state and names it; nobody is told when that revision is replaced. The outdated estimate is refused, see below |
| Document revised or withdrawn | `platform.document.*` | A certificate and a training record may name a document. They keep the name; nothing is computed from it |
| User or role changed | other `platform.*` | Permissions are read at every request |
| Orders, stock, planning | `commercial.*`, `warehouse.*`, `planning.*` | Only metrics could use them. The lists of approved sources and dimensions are empty (P10-D5, P10-D7), so no metric can be defined |

**Outdated estimates and inactive customers** (P10-D13, approved 2026-12-24; built in 10.3d, `costing/outdated.py`). An estimate whose style
revision, BOM, OPC, time standard, rate, price or unit conversion was replaced is refused (409) when it is reviewed and when an offer on it is drafted,
reviewed or issued; so is an offer to a customer who is not active. The engine checks it at each of these steps by reading the owning
tables, so no consumer is needed. Nobody is told on his own at the moment of the replacement; whoever opens the estimate sees it.

**Freshness.** The age from which a source is too old is not decided (P10-D7). No number is built, no value becomes STALE by its age, and
there is no metric job, because no metric can be defined. Every answer shows the time of calculation and of its sources.

**Staging, conflict queue, compensation.** PHASE_10 imports nothing, so there is nothing to stage or to reconcile. A failed sweep
rolls back the record it failed on and is tried again; nothing has to be compensated.
