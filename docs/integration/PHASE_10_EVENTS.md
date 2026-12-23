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

**No event about pay.** A pay change request, its decisions, the pay record and every read of pay write audit rows
(`hr.pay_change_request.*`, `hr.pay_record.create`, `hr.pay.read`) and, for reads, `hr_pay_access_log`; nothing goes to
the outbox (discovery 6.6). The event of a labour rate run says neither the member
count nor whether its rate is hidden, and its audit row (`hr.labour_rate_run.create`) does not either.

Limits today:

- No job expires a quote. The status stays `ISSUED` after the last valid day until a newer revision is
  issued or it is withdrawn, so a consumer compares `valid_until` itself.
- With the shipped policy every estimate is incomplete (open follow-ups of DEC-021), so `estimate.reviewed` and
  the quote events from `reviewed` on do not occur yet.
- Reading a pay-restricted figure writes the audit action `costing.restricted_rate.read`, not an event.
- The sweeps `hr.skills.expire_certificates` and `hr.pay.apply_due_pay` are not scheduled (10.6). A certificate is shown as
  EXPIRED after its last valid day even before the sweep has run; an approved pay change with a future start date stays
  APPROVED until the sweep runs.
