# Event catalogue — PHASE_00 + PHASE_01 platform events (PHASE_01 / 01.6) + PHASE_02 (02.2 serial allocation, 02.3 domain engine, 02.6 Planning import) + PHASE_03 (03.3 domain engine: engineering, supply, toolroom, Commercial artwork) + PHASE_04 (04.3 domain engine: material master, BOM, OPC, time, release, production sheet; 04.6: legacy BOM dry run, column-map decision)

Source of truth: `backend/platform_core/engine/events.py` (`CATALOGUE`); reviewed golden copy:
`backend/platform_core/tests/golden/event_catalogue.golden.json` (JSON Schema per version). This table is
generated from the code and must be regenerated with it. Status: DRAFT (part of PHASE_01, not a Gate).

Envelope (every event, `platform_outbox_event`): `event_id` (consumer dedupe key), `event_type`, `schema_version`,
`aggregate_type`, `aggregate_id`, `aggregate_version`, `occurred_at` (UTC), `actor_type` / `actor_id`, `request_id`,
`correlation_id`, `causation_id`, `payload`, and the provenance of the producing code (migration `0016`):
`producer` (owning module), `build_commit` (`ALEEKHAN_BUILD_COMMIT`), `schema_migration` (`platform_core.0045_phase04_integration`
in this build). Source system: `aleekhan-erp`. Rows written before migration 0016 carry `''` (unknown).

Rules: producers emit only catalogued types, the matching aggregate type and the **current** version, with an exact
payload (no unknown key, no missing key, typed values) - otherwise the whole unit of work is rolled back
(`EngineContractError`). Consumers accept versions **N and N-1** (N-1 upcast to N; handlers see N only); older or
invalid payloads are dead-lettered at once (`SCHEMA_VERSION_UNSUPPORTED`, `SCHEMA_INVALID`), a newer version waits
with backoff (`SCHEMA_VERSION_AHEAD`). Sensitivity of every payload: **S1** - surrogate ids, status codes, system keys,
hashes and counts only; never names, free text, secrets or personal data.

Field kinds: `uuid` (canonical lower-case), `ref` (id of another resource, `[A-Za-z0-9_.:-]{1,64}`), `key` (system key
`[a-z][a-z0-9_]*`), `name` (dotted machine name), `code` (status/state/outcome `[A-Z][A-Z0-9_]*`), `sha256`, `count`
(integer >= 0). `?` = may be null.

| Event type | v | Producer | Aggregate | Payload | Meaning |
|---|---|---|---|---|---|
| `commercial.change_request.applied` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request applied (DEC-059) |
| `commercial.change_request.created` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request created (DEC-059) |
| `commercial.change_request.decided` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request decided (DEC-059) |
| `commercial.change_request.expired` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request expired (DEC-059) |
| `commercial.change_request.planning_approved` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request planning approved (DEC-059) |
| `commercial.change_request.planning_rejected` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request planning rejected (DEC-059) |
| `commercial.change_request.submitted` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request submitted (DEC-059) |
| `commercial.change_request.withdrawn` | 1 | `platform_core.commercial` | `commercial.change_request` | `id`:uuid, `order_id`:uuid, `kind`:code, `status`:code | order change request withdrawn (DEC-059) |
| `commercial.cliche_artwork.approved` | 1 | `platform_core.commercial` | `commercial.cliche_artwork` | `id`:uuid, `cliche_revision_id`:uuid, `decision`:code | customer artwork approved by Commercial (C-88) |
| `commercial.cliche_artwork.rejected` | 1 | `platform_core.commercial` | `commercial.cliche_artwork` | `id`:uuid, `cliche_revision_id`:uuid, `decision`:code | customer artwork rejected by Commercial (C-88) |
| `commercial.order.cancelled` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count | customer order cancelled |
| `commercial.order.changed` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count, `change_request_id`:uuid, `kind`:code | approved change request applied: new order version (DEC-059) |
| `commercial.order.confirmed` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count, `line_count`:count | order confirmed; every line got its serial in the same transaction (DEC-006 L-A, DEC-057) |
| `commercial.order.draft_changed` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count | customer order draft changed |
| `commercial.order.drafted` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count | customer order drafted |
| `commercial.order.released` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count | customer order released |
| `commercial.order.reopened` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count | customer order reopened |
| `commercial.order.validated` | 1 | `platform_core.commercial` | `commercial.customer_order` | `id`:uuid, `status`:code, `version`:count | customer order validated |
| `engineering.bom_attribute.changed` | 1 | `platform_core.engineering` | `engineering.bom_attribute` | `id`:uuid, `kind`:code, `status`:code | colour / finish / print list value changed (DEC-031 (a) controlled lists) |
| `engineering.bom_attribute.created` | 1 | `platform_core.engineering` | `engineering.bom_attribute` | `id`:uuid, `kind`:code, `status`:code | colour / finish / print list value created (DEC-031 (a) controlled lists) |
| `engineering.bom_column_map.confirmed` | 1 | `platform_core.engineering` | `engineering.bom_column_map` | `id`:uuid, `bom_import_id`:uuid, `status`:code | proposed legacy BOM column map confirmed by engineering (apply stays closed, DEC-031 (a)) |
| `engineering.bom_column_map.rejected` | 1 | `platform_core.engineering` | `engineering.bom_column_map` | `id`:uuid, `bom_import_id`:uuid, `status`:code | proposed legacy BOM column map rejected by engineering (apply stays closed, DEC-031 (a)) |
| `engineering.bom_import.failed` | 1 | `platform_core.engineering` | `engineering.bom_import` | `id`:uuid, `state`:code, `failure_code`:code | legacy BOM workbook dry run failed permanently (stable code; nothing staged into a BOM) |
| `engineering.bom_import.staged` | 1 | `platform_core.engineering` | `engineering.bom_import` | `id`:uuid, `state`:code, `source_sha256`:sha256 | legacy BOM workbook staged (file + hash only; nothing read before the DEC-031 column map) |
| `engineering.bom_import.validated` | 1 | `platform_core.engineering` | `engineering.bom_import` | `id`:uuid, `state`:code, `column_map_id`:uuid | legacy BOM workbook read on a dry run: rows staged, column map PROPOSED (no apply, DEC-031 (a)) |
| `engineering.bom_revision.approved` | 1 | `platform_core.engineering` | `engineering.bom_revision` | `id`:uuid, `bom_no`:ref, `revision_no`:count, `status`:code | BOM revision approved (DEC-078 (a); maker != approver) |
| `engineering.bom_revision.content_changed` | 1 | `platform_core.engineering` | `engineering.bom_revision` | `id`:uuid, `bom_no`:ref, `revision_no`:count, `status`:code, `change`:code, `ref_id`:uuid | draft BOM revision node / line added, changed or removed (change = NODE_* / LINE_*) |
| `engineering.bom_revision.created` | 1 | `platform_core.engineering` | `engineering.bom_revision` | `id`:uuid, `bom_no`:ref, `revision_no`:count, `status`:code | BOM revision created (DEC-078 (a); maker != approver) |
| `engineering.bom_revision.rejected` | 1 | `platform_core.engineering` | `engineering.bom_revision` | `id`:uuid, `bom_no`:ref, `revision_no`:count, `status`:code | BOM revision rejected (DEC-078 (a); maker != approver) |
| `engineering.bom_revision.submitted` | 1 | `platform_core.engineering` | `engineering.bom_revision` | `id`:uuid, `bom_no`:ref, `revision_no`:count, `status`:code | BOM revision submitted (DEC-078 (a); maker != approver) |
| `engineering.bom_revision.superseded` | 1 | `platform_core.engineering` | `engineering.bom_revision` | `id`:uuid, `bom_no`:ref, `revision_no`:count, `status`:code | BOM revision superseded (DEC-078 (a); maker != approver) |
| `engineering.change.approved` | 1 | `platform_core.engineering` | `engineering.change` | `id`:uuid, `change_no`:ref, `target_kind`:code, `status`:code | engineering change request approved (STATE_TRANSITIONS 6.6) |
| `engineering.change.created` | 1 | `platform_core.engineering` | `engineering.change` | `id`:uuid, `change_no`:ref, `target_kind`:code, `status`:code | engineering change request created (STATE_TRANSITIONS 6.6) |
| `engineering.change.implemented` | 1 | `platform_core.engineering` | `engineering.change` | `id`:uuid, `change_no`:ref, `target_kind`:code, `status`:code | engineering change request implemented (STATE_TRANSITIONS 6.6) |
| `engineering.change.rejected` | 1 | `platform_core.engineering` | `engineering.change` | `id`:uuid, `change_no`:ref, `target_kind`:code, `status`:code | engineering change request rejected (STATE_TRANSITIONS 6.6) |
| `engineering.change.submitted` | 1 | `platform_core.engineering` | `engineering.change` | `id`:uuid, `change_no`:ref, `target_kind`:code, `status`:code | engineering change request submitted (STATE_TRANSITIONS 6.6) |
| `engineering.change.withdrawn` | 1 | `platform_core.engineering` | `engineering.change` | `id`:uuid, `change_no`:ref, `target_kind`:code, `status`:code | engineering change request withdrawn (STATE_TRANSITIONS 6.6) |
| `engineering.cliche.created` | 1 | `platform_core.engineering` | `engineering.cliche` | `id`:uuid, `status`:code | cliche created |
| `engineering.cliche.status_changed` | 1 | `platform_core.engineering` | `engineering.cliche` | `id`:uuid, `status`:code | cliche status changed |
| `engineering.cliche_conflict.raised` | 1 | `platform_core.engineering` | `engineering.cliche_conflict` | `id`:uuid, `cliche_code`:ref, `status`:code | cliche code conflict raised (ENG-04, DEC-009) |
| `engineering.cliche_conflict.resolved` | 1 | `platform_core.engineering` | `engineering.cliche_conflict` | `id`:uuid, `cliche_code`:ref, `status`:code | cliche code conflict resolved (ENG-04, DEC-009) |
| `engineering.cliche_revision.approved` | 1 | `platform_core.engineering` | `engineering.cliche_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | cliche revision approved (ENG-03: an approved revision is never changed) |
| `engineering.cliche_revision.created` | 1 | `platform_core.engineering` | `engineering.cliche_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | cliche revision created (ENG-03: an approved revision is never changed) |
| `engineering.cliche_revision.rejected` | 1 | `platform_core.engineering` | `engineering.cliche_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | cliche revision rejected (ENG-03: an approved revision is never changed) |
| `engineering.cliche_revision.submitted` | 1 | `platform_core.engineering` | `engineering.cliche_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | cliche revision submitted (ENG-03: an approved revision is never changed) |
| `engineering.cliche_revision.superseded` | 1 | `platform_core.engineering` | `engineering.cliche_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | cliche revision superseded (ENG-03: an approved revision is never changed) |
| `engineering.die.created` | 1 | `platform_core.engineering` | `engineering.die` | `id`:uuid, `status`:code | die created |
| `engineering.die.status_changed` | 1 | `platform_core.engineering` | `engineering.die` | `id`:uuid, `status`:code | die status changed |
| `engineering.die_candidate.extracted` | 1 | `platform_core.engineering` | `engineering.extraction_run` | `id`:uuid, `dxf_artifact_id`:uuid, `state`:code, `entity_count`:count, `candidate_count`:count, `warning_count`:count | extraction run SUCCEEDED: candidates published in one transaction (ENG-01, T12); never a code |
| `engineering.die_candidate.status_changed` | 1 | `platform_core.engineering` | `engineering.die_candidate` | `id`:uuid, `status`:code, `die_id`:uuid? | die candidate triaged / registered / mirrored from its die (STATE_TRANSITIONS 6.2) |
| `engineering.die_code.cancelled` | 1 | `platform_core.engineering` | `engineering.die_code` | `id`:uuid, `code`:ref, `die_id`:uuid?, `status`:code | die code cancelled (DEC-008; only by engineering.die_code.issue) |
| `engineering.die_code.confirmed` | 1 | `platform_core.engineering` | `engineering.die_code` | `id`:uuid, `code`:ref, `die_id`:uuid?, `status`:code | die code confirmed (DEC-008; only by engineering.die_code.issue) |
| `engineering.die_code.reissued` | 1 | `platform_core.engineering` | `engineering.die_code` | `id`:uuid, `code`:ref, `die_id`:uuid?, `status`:code | die code reissued (DEC-008; only by engineering.die_code.issue) |
| `engineering.die_code.reserved` | 1 | `platform_core.engineering` | `engineering.die_code` | `id`:uuid, `code`:ref, `die_id`:uuid?, `status`:code | die code reserved (DEC-008; only by engineering.die_code.issue) |
| `engineering.die_code_rule.activated` | 1 | `platform_core.engineering` | `engineering.die_code_rule` | `id`:uuid, `revision_no`:count, `status`:code | die-code rule revision activated (DEC-008) |
| `engineering.die_code_rule.created` | 1 | `platform_core.engineering` | `engineering.die_code_rule` | `id`:uuid, `revision_no`:count, `status`:code | die-code rule revision created (DEC-008) |
| `engineering.die_code_rule.golden_recorded` | 1 | `platform_core.engineering` | `engineering.die_code_rule` | `id`:uuid, `revision_no`:count, `status`:code | die-code rule revision golden recorded (DEC-008) |
| `engineering.die_code_rule.retired` | 1 | `platform_core.engineering` | `engineering.die_code_rule` | `id`:uuid, `revision_no`:count, `status`:code | die-code rule revision retired (DEC-008) |
| `engineering.die_compatibility.approved` | 1 | `platform_core.engineering` | `engineering.die_compatibility` | `id`:uuid, `die_id`:uuid, `product_id`:uuid, `status`:code | die-product compatibility approved |
| `engineering.die_compatibility.proposed` | 1 | `platform_core.engineering` | `engineering.die_compatibility` | `id`:uuid, `die_id`:uuid, `product_id`:uuid, `status`:code | die-product compatibility proposed |
| `engineering.die_compatibility.rejected` | 1 | `platform_core.engineering` | `engineering.die_compatibility` | `id`:uuid, `die_id`:uuid, `product_id`:uuid, `status`:code | die-product compatibility rejected |
| `engineering.die_compatibility.withdrawn` | 1 | `platform_core.engineering` | `engineering.die_compatibility` | `id`:uuid, `die_id`:uuid, `product_id`:uuid, `status`:code | die-product compatibility withdrawn |
| `engineering.die_revision.approved` | 1 | `platform_core.engineering` | `engineering.die_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | die revision approved (ENG-03: an approved revision is never changed) |
| `engineering.die_revision.created` | 1 | `platform_core.engineering` | `engineering.die_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | die revision created (ENG-03: an approved revision is never changed) |
| `engineering.die_revision.rejected` | 1 | `platform_core.engineering` | `engineering.die_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | die revision rejected (ENG-03: an approved revision is never changed) |
| `engineering.die_revision.submitted` | 1 | `platform_core.engineering` | `engineering.die_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | die revision submitted (ENG-03: an approved revision is never changed) |
| `engineering.die_revision.superseded` | 1 | `platform_core.engineering` | `engineering.die_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | die revision superseded (ENG-03: an approved revision is never changed) |
| `engineering.die_tracker_link.confirmed` | 1 | `platform_core.engineering` | `engineering.die_tracker_link` | `id`:uuid, `tracker_entry_id`:uuid, `die_id`:uuid, `status`:code | legacy tracker row -> die link confirmed (DEC-007 C) |
| `engineering.die_tracker_link.rejected` | 1 | `platform_core.engineering` | `engineering.die_tracker_link` | `id`:uuid, `tracker_entry_id`:uuid, `die_id`:uuid, `status`:code | legacy tracker row -> die link rejected (DEC-007 C) |
| `engineering.die_tracker_link.revoked` | 1 | `platform_core.engineering` | `engineering.die_tracker_link` | `id`:uuid, `tracker_entry_id`:uuid, `die_id`:uuid, `status`:code | legacy tracker row -> die link revoked (DEC-007 C) |
| `engineering.die_tracker_link.suggested` | 1 | `platform_core.engineering` | `engineering.die_tracker_link` | `id`:uuid, `tracker_entry_id`:uuid, `die_id`:uuid, `status`:code | legacy tracker row -> die link suggested (DEC-007 C) |
| `engineering.dxf_artifact.alias_added` | 1 | `platform_core.engineering` | `engineering.dxf_artifact` | `id`:uuid, `status`:code, `purpose`:code | DXF artifact alias added (DEC-029; identity = SHA-256) |
| `engineering.dxf_artifact.approved` | 1 | `platform_core.engineering` | `engineering.dxf_artifact` | `id`:uuid, `status`:code, `purpose`:code | DXF artifact approved (DEC-029; identity = SHA-256) |
| `engineering.dxf_artifact.registered` | 1 | `platform_core.engineering` | `engineering.dxf_artifact` | `id`:uuid, `status`:code, `purpose`:code | DXF artifact registered (DEC-029; identity = SHA-256) |
| `engineering.dxf_artifact.rejected` | 1 | `platform_core.engineering` | `engineering.dxf_artifact` | `id`:uuid, `status`:code, `purpose`:code | DXF artifact rejected (DEC-029; identity = SHA-256) |
| `engineering.dxf_artifact.superseded` | 1 | `platform_core.engineering` | `engineering.dxf_artifact` | `id`:uuid, `status`:code, `purpose`:code | DXF artifact superseded (DEC-029; identity = SHA-256) |
| `engineering.extraction_run.failed` | 1 | `platform_core.engineering` | `engineering.extraction_run` | `id`:uuid, `dxf_artifact_id`:uuid, `state`:code | read-only DXF extraction run failed (ENG-01) |
| `engineering.extraction_run.queued` | 1 | `platform_core.engineering` | `engineering.extraction_run` | `id`:uuid, `dxf_artifact_id`:uuid, `state`:code | read-only DXF extraction run queued (ENG-01) |
| `engineering.extraction_run.requeued` | 1 | `platform_core.engineering` | `engineering.extraction_run` | `id`:uuid, `dxf_artifact_id`:uuid, `state`:code, `attempt_no`:count, `retry_of_id`:uuid | FAILED DXF extraction run re-queued as a new attempt by engineering_approver (DEC-073 PROVISIONAL) |
| `engineering.extraction_run.started` | 1 | `platform_core.engineering` | `engineering.extraction_run` | `id`:uuid, `dxf_artifact_id`:uuid, `state`:code | read-only DXF extraction run started (ENG-01) |
| `engineering.jig.created` | 1 | `platform_core.engineering` | `engineering.jig` | `id`:uuid, `status`:code | jig created |
| `engineering.jig.status_changed` | 1 | `platform_core.engineering` | `engineering.jig` | `id`:uuid, `status`:code | jig status changed |
| `engineering.jig_revision.approved` | 1 | `platform_core.engineering` | `engineering.jig_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | jig revision approved (ENG-03: an approved revision is never changed) |
| `engineering.jig_revision.created` | 1 | `platform_core.engineering` | `engineering.jig_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | jig revision created (ENG-03: an approved revision is never changed) |
| `engineering.jig_revision.rejected` | 1 | `platform_core.engineering` | `engineering.jig_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | jig revision rejected (ENG-03: an approved revision is never changed) |
| `engineering.jig_revision.submitted` | 1 | `platform_core.engineering` | `engineering.jig_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | jig revision submitted (ENG-03: an approved revision is never changed) |
| `engineering.jig_revision.superseded` | 1 | `platform_core.engineering` | `engineering.jig_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | jig revision superseded (ENG-03: an approved revision is never changed) |
| `engineering.material_role.changed` | 1 | `platform_core.engineering` | `engineering.material_role` | `code`:code, `status`:code | BOM material role changed (reference list, DEC-031 (a)) |
| `engineering.material_role.created` | 1 | `platform_core.engineering` | `engineering.material_role` | `code`:code, `status`:code | BOM material role created (reference list, DEC-031 (a)) |
| `engineering.opc_revision.approved` | 1 | `platform_core.engineering` | `engineering.opc_revision` | `id`:uuid, `opc_no`:ref, `revision_no`:count, `status`:code | OPC (operation process chart) revision approved (DEC-010 (a); acyclic, maker != approver) |
| `engineering.opc_revision.content_changed` | 1 | `platform_core.engineering` | `engineering.opc_revision` | `id`:uuid, `opc_no`:ref, `revision_no`:count, `status`:code, `change`:code, `ref_id`:uuid | draft OPC operation / dependency / resource requirement added or removed |
| `engineering.opc_revision.created` | 1 | `platform_core.engineering` | `engineering.opc_revision` | `id`:uuid, `opc_no`:ref, `revision_no`:count, `status`:code | OPC (operation process chart) revision created (DEC-010 (a); acyclic, maker != approver) |
| `engineering.opc_revision.rejected` | 1 | `platform_core.engineering` | `engineering.opc_revision` | `id`:uuid, `opc_no`:ref, `revision_no`:count, `status`:code | OPC (operation process chart) revision rejected (DEC-010 (a); acyclic, maker != approver) |
| `engineering.opc_revision.submitted` | 1 | `platform_core.engineering` | `engineering.opc_revision` | `id`:uuid, `opc_no`:ref, `revision_no`:count, `status`:code | OPC (operation process chart) revision submitted (DEC-010 (a); acyclic, maker != approver) |
| `engineering.opc_revision.superseded` | 1 | `platform_core.engineering` | `engineering.opc_revision` | `id`:uuid, `opc_no`:ref, `revision_no`:count, `status`:code | OPC (operation process chart) revision superseded (DEC-010 (a); acyclic, maker != approver) |
| `engineering.operation_template.changed` | 1 | `platform_core.engineering` | `engineering.operation_template` | `id`:uuid, `revision_no`:count, `status`:code | reference-route operation template revision changed (never approved generically, DEC-010 (a)) |
| `engineering.operation_template.created` | 1 | `platform_core.engineering` | `engineering.operation_template` | `id`:uuid, `revision_no`:count, `status`:code | reference-route operation template revision created (never approved generically, DEC-010 (a)) |
| `engineering.package.approved` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code | technical package approved (release locked until PHASE_04, DEC-063) |
| `engineering.package.created` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code | technical package created (release locked until PHASE_04, DEC-063) |
| `engineering.package.item_added` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code | technical package item added (release locked until PHASE_04, DEC-063) |
| `engineering.package.item_removed` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code | technical package item removed (release locked until PHASE_04, DEC-063) |
| `engineering.package.rejected` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code | technical package rejected (release locked until PHASE_04, DEC-063) |
| `engineering.package.released` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code, `bom_revision_id`:uuid, `opc_revision_id`:uuid | technical package RELEASED under the N-2 rule set (DEC-075 (a); Gate a) |
| `engineering.package.submitted` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code | technical package submitted (release locked until PHASE_04, DEC-063) |
| `engineering.package.superseded` | 1 | `platform_core.engineering` | `engineering.package` | `id`:uuid, `package_no`:ref, `status`:code | RELEASED technical package superseded by a newer release of its style revision |
| `engineering.production_sheet.issued` | 1 | `platform_core.engineering` | `engineering.production_sheet` | `id`:uuid, `sheet_no`:ref, `serial_id`:uuid, `sheet_revision`:count, `content_sha256`:sha256 | production sheet + cut list issued as an immutable hashed snapshot (DEC-079 (a)) |
| `engineering.production_sheet.superseded` | 1 | `platform_core.engineering` | `engineering.production_sheet` | `id`:uuid, `sheet_no`:ref, `status`:code | issued production sheet superseded by a newer issue of the same serial |
| `engineering.resource_class.changed` | 1 | `platform_core.engineering` | `engineering.resource_class` | `id`:uuid, `kind`:code, `status`:code | OPC resource class label / status changed |
| `engineering.resource_class.created` | 1 | `platform_core.engineering` | `engineering.resource_class` | `id`:uuid, `kind`:code, `status`:code | OPC resource class created (machine / workstation / skill / tool class) |
| `engineering.skiving_plan.created` | 1 | `platform_core.engineering` | `engineering.skiving_plan` | `id`:uuid, `status`:code | skiving plan created |
| `engineering.skiving_plan.status_changed` | 1 | `platform_core.engineering` | `engineering.skiving_plan` | `id`:uuid, `status`:code | skiving plan status changed |
| `engineering.skiving_revision.approved` | 1 | `platform_core.engineering` | `engineering.skiving_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | skiving revision approved (ENG-03: an approved revision is never changed) |
| `engineering.skiving_revision.created` | 1 | `platform_core.engineering` | `engineering.skiving_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | skiving revision created (ENG-03: an approved revision is never changed) |
| `engineering.skiving_revision.rejected` | 1 | `platform_core.engineering` | `engineering.skiving_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | skiving revision rejected (ENG-03: an approved revision is never changed) |
| `engineering.skiving_revision.submitted` | 1 | `platform_core.engineering` | `engineering.skiving_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | skiving revision submitted (ENG-03: an approved revision is never changed) |
| `engineering.skiving_revision.superseded` | 1 | `platform_core.engineering` | `engineering.skiving_revision` | `id`:uuid, `tool_id`:uuid, `revision_no`:count, `status`:code | skiving revision superseded (ENG-03: an approved revision is never changed) |
| `engineering.time_observation.anomaly_flagged` | 1 | `platform_core.engineering` | `engineering.time_observation` | `id`:uuid, `time_study_id`:uuid, `kind`:code, `exclusion`:code | raw time observation anomaly flagged (append-only; INV-04-10) |
| `engineering.time_observation.corrected` | 1 | `platform_core.engineering` | `engineering.time_observation` | `id`:uuid, `time_study_id`:uuid, `sequence_no`:count | correction appended to a raw observation (the original row is never changed; INV-04-11) |
| `engineering.time_observation.exclusion_decided` | 1 | `platform_core.engineering` | `engineering.time_observation` | `id`:uuid, `time_study_id`:uuid, `kind`:code, `exclusion`:code | raw time observation exclusion decided (append-only; INV-04-10) |
| `engineering.time_observation.exclusion_requested` | 1 | `platform_core.engineering` | `engineering.time_observation` | `id`:uuid, `time_study_id`:uuid, `kind`:code, `exclusion`:code | raw time observation exclusion requested (append-only; INV-04-10) |
| `engineering.time_observation.recorded` | 1 | `platform_core.engineering` | `engineering.time_observation` | `id`:uuid, `time_study_id`:uuid, `kind`:code, `exclusion`:code | raw time observation recorded (append-only; INV-04-10) |
| `engineering.time_policy.approved` | 1 | `platform_core.engineering` | `engineering.time_policy` | `id`:uuid, `revision_no`:count, `status`:code | time policy (method sheet) revision approved (approval needs DEC-011 implemented) |
| `engineering.time_policy.created` | 1 | `platform_core.engineering` | `engineering.time_policy` | `id`:uuid, `revision_no`:count, `status`:code | time policy (method sheet) revision created (approval needs DEC-011 implemented) |
| `engineering.time_policy.rejected` | 1 | `platform_core.engineering` | `engineering.time_policy` | `id`:uuid, `revision_no`:count, `status`:code | time policy (method sheet) revision rejected (approval needs DEC-011 implemented) |
| `engineering.time_policy.submitted` | 1 | `platform_core.engineering` | `engineering.time_policy` | `id`:uuid, `revision_no`:count, `status`:code | time policy (method sheet) revision submitted (approval needs DEC-011 implemented) |
| `engineering.time_standard.approved` | 1 | `platform_core.engineering` | `engineering.time_standard` | `id`:uuid, `standard_no`:ref, `opc_operation_id`:uuid, `revision_no`:count, `status`:code | standard time revision approved (draft -> approve -> publish, SoD; TIME-01) |
| `engineering.time_standard.drafted` | 1 | `platform_core.engineering` | `engineering.time_standard` | `id`:uuid, `standard_no`:ref, `opc_operation_id`:uuid, `revision_no`:count, `status`:code | standard time revision drafted (draft -> approve -> publish, SoD; TIME-01) |
| `engineering.time_standard.published` | 1 | `platform_core.engineering` | `engineering.time_standard` | `id`:uuid, `standard_no`:ref, `opc_operation_id`:uuid, `revision_no`:count, `status`:code | standard time revision published (draft -> approve -> publish, SoD; TIME-01) |
| `engineering.time_standard.rejected` | 1 | `platform_core.engineering` | `engineering.time_standard` | `id`:uuid, `standard_no`:ref, `opc_operation_id`:uuid, `revision_no`:count, `status`:code | standard time revision rejected (draft -> approve -> publish, SoD; TIME-01) |
| `engineering.time_standard.revalidation_flagged` | 1 | `platform_core.engineering` | `engineering.time_standard` | `id`:uuid, `standard_no`:ref, `opc_operation_id`:uuid, `revision_no`:count, `status`:code | standard time revision revalidation flagged (draft -> approve -> publish, SoD; TIME-01) |
| `engineering.time_standard.submitted` | 1 | `platform_core.engineering` | `engineering.time_standard` | `id`:uuid, `standard_no`:ref, `opc_operation_id`:uuid, `revision_no`:count, `status`:code | standard time revision submitted (draft -> approve -> publish, SoD; TIME-01) |
| `engineering.time_standard.superseded` | 1 | `platform_core.engineering` | `engineering.time_standard` | `id`:uuid, `standard_no`:ref, `opc_operation_id`:uuid, `revision_no`:count, `status`:code | standard time revision superseded (draft -> approve -> publish, SoD; TIME-01) |
| `engineering.time_study.cancelled` | 1 | `platform_core.engineering` | `engineering.time_study` | `id`:uuid, `study_no`:ref, `status`:code | time study cancelled (DEC-011 (a); no operator identity, DEC-080) |
| `engineering.time_study.changed` | 1 | `platform_core.engineering` | `engineering.time_study` | `id`:uuid, `study_no`:ref, `status`:code | time study purpose / method / observer list changed (no operator identity, DEC-080) |
| `engineering.time_study.closed` | 1 | `platform_core.engineering` | `engineering.time_study` | `id`:uuid, `study_no`:ref, `status`:code | time study closed (DEC-011 (a); no operator identity, DEC-080) |
| `engineering.time_study.created` | 1 | `platform_core.engineering` | `engineering.time_study` | `id`:uuid, `study_no`:ref, `status`:code | time study created (DEC-011 (a); no operator identity, DEC-080) |
| `engineering.time_study.started` | 1 | `platform_core.engineering` | `engineering.time_study` | `id`:uuid, `study_no`:ref, `status`:code | time study started (DEC-011 (a); no operator identity, DEC-080) |
| `engineering.tool.fit_confirmed` | 1 | `platform_core.engineering` | `toolroom.instance` | `id`:uuid, `tool_kind`:code, `tool_id`:uuid | engineering confirmed the fit of a received copy (stage 6) |
| `engineering.tool_fabrication.accepted` | 1 | `platform_core.supply` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request accepted (C-90, six stages) |
| `engineering.tool_fabrication.approved` | 1 | `platform_core.engineering` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request approved (C-90, six stages) |
| `engineering.tool_fabrication.cancelled` | 1 | `platform_core.engineering` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request cancelled (C-90, six stages) |
| `engineering.tool_fabrication.created` | 1 | `platform_core.engineering` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request created (C-90, six stages) |
| `engineering.tool_fabrication.in_fabrication` | 1 | `platform_core.supply` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request in fabrication (C-90, six stages) |
| `engineering.tool_fabrication.ready_announced` | 1 | `platform_core.supply` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request ready announced (C-90, six stages) |
| `engineering.tool_fabrication.ready_for_use` | 1 | `platform_core.engineering` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request ready for use (C-90, six stages) |
| `engineering.tool_fabrication.received` | 1 | `platform_core.toolroom` | `engineering.tool_fabrication` | `id`:uuid, `request_no`:ref, `tool_kind`:code, `tool_id`:uuid, `status`:code | tool fabrication request received (C-90, six stages) |
| `engineering.waste_rule.created` | 1 | `platform_core.engineering` | `engineering.waste_rule` | `id`:uuid, `revision_no`:count, `status`:code | waste-rule revision created (approval closed under DEC-031 (a)) |
| `engineering.waste_rule.submitted` | 1 | `platform_core.engineering` | `engineering.waste_rule` | `id`:uuid, `revision_no`:count, `status`:code | waste-rule revision submitted (approval closed under DEC-031 (a)) |
| `identity.code_rule.activated` | 1 | `platform_core.product_identity` | `identity.code_rule_revision` | `id`:uuid, `revision_no`:count, `status`:code | code rule revision activated (DEC-005) |
| `identity.code_rule.approved` | 1 | `platform_core.product_identity` | `identity.code_rule_revision` | `id`:uuid, `revision_no`:count, `status`:code | code rule revision approved (DEC-005) |
| `identity.code_rule.created` | 1 | `platform_core.product_identity` | `identity.code_rule_revision` | `id`:uuid, `revision_no`:count, `status`:code | code rule revision created (DEC-005) |
| `identity.code_rule.golden_cases_added` | 1 | `platform_core.product_identity` | `identity.code_rule_revision` | `id`:uuid, `revision_no`:count, `status`:code | code rule revision golden cases added (DEC-005) |
| `identity.code_rule.rejected` | 1 | `platform_core.product_identity` | `identity.code_rule_revision` | `id`:uuid, `revision_no`:count, `status`:code | code rule revision rejected (DEC-005) |
| `identity.code_rule.retired` | 1 | `platform_core.product_identity` | `identity.code_rule_revision` | `id`:uuid, `revision_no`:count, `status`:code | code rule revision retired (DEC-005) |
| `identity.code_rule.submitted` | 1 | `platform_core.product_identity` | `identity.code_rule_revision` | `id`:uuid, `revision_no`:count, `status`:code | code rule revision submitted (DEC-005) |
| `identity.customer.created` | 1 | `platform_core.product_identity` | `identity.customer` | `id`:uuid, `status`:code | customer created (in-app master data) |
| `identity.customer.updated` | 1 | `platform_core.product_identity` | `identity.customer` | `id`:uuid, `status`:code | customer updated (in-app master data) |
| `identity.customer_brand.created` | 1 | `platform_core.product_identity` | `identity.customer_brand` | `id`:uuid, `customer_id`:uuid, `status`:code | brand of a customer created (DEC-058 B-A) |
| `identity.customer_brand.updated` | 1 | `platform_core.product_identity` | `identity.customer_brand` | `id`:uuid, `customer_id`:uuid, `status`:code | brand of a customer updated (DEC-058 B-A) |
| `identity.external_ref.created` | 1 | `platform_core.product_identity` | `identity.external_ref` | `id`:uuid, `target_type`:key, `system`:code | external reference created (DEC-058; the value is not in the payload) |
| `identity.external_ref.ended` | 1 | `platform_core.product_identity` | `identity.external_ref` | `id`:uuid, `target_type`:key, `system`:code | external reference ended (DEC-058; the value is not in the payload) |
| `identity.product.created` | 1 | `platform_core.product_identity` | `identity.product` | `id`:uuid, `product_type_id`:uuid, `status`:code | product created; number = max of type + 1, or buckle + width for belts (DEC-005) |
| `identity.product.status_changed` | 1 | `platform_core.product_identity` | `identity.product` | `id`:uuid, `status`:code | product DRAFT/ACTIVE/RETIRED |
| `identity.product_class.imported` | 1 | `platform_core.product_identity` | `identity.product_class` | `id`:uuid, `level_key`:key, `status`:code, `batch_id`:uuid | product type or category imported from the Planning Sorce sheet (IMP provenance) |
| `identity.product_code.erp_matched` | 1 | `platform_core.product_identity` | `identity.product_code` | `id`:uuid, `status`:code, `erp_status`:code, `batch_id`:uuid | reserved code seen in the Rahkaran import -> ACTIVE / ERP_MATCHED (DEC-005 B1) |
| `identity.product_code.legacy_registered` | 1 | `platform_core.product_identity` | `identity.legacy_code_import` | `batch_id`:uuid, `registered`:count, `linked`:count, `unchanged`:count | legacy 14-digit codes registered RESERVED / ERP_PENDING from the Planning workbook (LEG, B1) |
| `identity.product_code.reserved` | 1 | `platform_core.product_identity` | `identity.product_code` | `id`:uuid, `style_id`:uuid, `rule_revision_id`:uuid, `status`:code, `erp_status`:code | 14-digit code issued RESERVED / ERP_PENDING under the ACTIVE rule (DEC-005 B1) |
| `identity.serial.allocated` | 1 | `platform_core.product_identity` | `identity.serial` | `id`:uuid, `snapshot_version`:count, `status`:code | serial allocated at order confirm with its snapshot v1 (gapless counter, DEC-006) |
| `identity.serial.cancelled` | 1 | `platform_core.product_identity` | `identity.serial` | `id`:uuid, `status`:code | serial cancelled with its line; the number is never re-used (DEC-059) |
| `identity.serial.snapshot_added` | 1 | `platform_core.product_identity` | `identity.serial` | `id`:uuid, `snapshot_version`:count, `order_version`:count | next serial snapshot written by an applied change request (DEC-059) |
| `identity.style.created` | 1 | `platform_core.product_identity` | `identity.style` | `id`:uuid, `product_id`:uuid, `category_id`:uuid, `status`:code | style created; number = count of the product and category + 1 (DEC-005) |
| `identity.style.status_changed` | 1 | `platform_core.product_identity` | `identity.style` | `id`:uuid, `status`:code | style DRAFT/ACTIVE/RETIRED |
| `identity.style_revision.activated` | 1 | `platform_core.product_identity` | `identity.style_revision` | `id`:uuid, `style_id`:uuid, `revision_no`:count, `status`:code | style revision activated |
| `identity.style_revision.created` | 1 | `platform_core.product_identity` | `identity.style_revision` | `id`:uuid, `style_id`:uuid, `revision_no`:count, `status`:code | style revision created |
| `identity.style_revision.status_changed` | 1 | `platform_core.product_identity` | `identity.style_revision` | `id`:uuid, `style_id`:uuid, `revision_no`:count, `status`:code | style revision status changed |
| `material.alias.approved` | 1 | `platform_core.material` | `material.alias` | `id`:uuid, `material_id`:uuid, `status`:code | material alias approved (steward-approved synonym, DEC-076 (a); C-127) |
| `material.alias.proposed` | 1 | `platform_core.material` | `material.alias` | `id`:uuid, `material_id`:uuid, `status`:code | material alias proposed (steward-approved synonym, DEC-076 (a); C-127) |
| `material.alias.rejected` | 1 | `platform_core.material` | `material.alias` | `id`:uuid, `material_id`:uuid, `status`:code | material alias rejected (steward-approved synonym, DEC-076 (a); C-127) |
| `material.item.status_changed` | 1 | `platform_core.material` | `material.item` | `id`:uuid, `status`:code | material master item lifecycle step (IMPORTED_UNVERIFIED / ACTIVE / DISPUTED / RETIRED) |
| `material.uom_conversion.approved` | 1 | `platform_core.material` | `material.uom_conversion` | `id`:uuid, `status`:code, `material_id`:uuid? | unit conversion factor approved (in-group or material-specific, never automatic; INV-04-08) |
| `material.uom_conversion.proposed` | 1 | `platform_core.material` | `material.uom_conversion` | `id`:uuid, `status`:code, `material_id`:uuid? | unit conversion factor proposed (in-group or material-specific, never automatic; INV-04-08) |
| `material.uom_conversion.rejected` | 1 | `platform_core.material` | `material.uom_conversion` | `id`:uuid, `status`:code, `material_id`:uuid? | unit conversion factor rejected (in-group or material-specific, never automatic; INV-04-08) |
| `material.uom_conversion.retired` | 1 | `platform_core.material` | `material.uom_conversion` | `id`:uuid, `status`:code, `material_id`:uuid? | unit conversion factor retired (in-group or material-specific, never automatic; INV-04-08) |
| `platform.config.field.changed` | 1 | `platform_core.params` | `platform.dynamic_field` | `key`:key, `status`:code | dynamic field definition created/changed |
| `platform.config.parameter.defined` | 1 | `platform_core.params` | `platform.parameter_definition` | `key`:key | parameter definition created |
| `platform.config.parameter.proposed` | 1 | `platform_core.params` | `platform.parameter_value` | `id`:uuid, `parameter_key`:key, `status`:code | parameter value proposed |
| `platform.config.parameter.published` | 1 | `platform_core.params` | `platform.parameter_value` | `id`:uuid, `parameter_key`:key, `status`:code | parameter value published |
| `platform.config.parameter.rejected` | 1 | `platform_core.params` | `platform.parameter_value` | `id`:uuid, `parameter_key`:key, `status`:code | parameter value rejected |
| `platform.document.created` | 1 | `platform_core.documents` | `platform.document` | `id`:uuid | document registered |
| `platform.document.object.purged` | 1 | `platform_core.documents` | `platform.stored_object` | `sha256`:sha256 | bytes of a rejected upload purged (DEC-053); hash kept |
| `platform.document.revision.changed` | 1 | `platform_core.documents` | `platform.document_revision` | `id`:uuid, `document_id`:uuid, `status`:code, `scan_status`:code | revision uploaded/scanned/submitted/approved/rejected/superseded |
| `platform.document.updated` | 1 | `platform_core.documents` | `platform.document` | `id`:uuid | document metadata changed |
| `platform.identity.assignment.changed` | 1 | `platform_core.identity` | `platform.role_assignment` | `id`:uuid, `status`:code | role assignment granted/approved/revoked |
| `platform.identity.mfa.enrolled` | 1 | `platform_core.identity` | `platform.mfa_factor` | `id`:uuid, `user_id`:uuid, `status`:code | TOTP factor confirmed |
| `platform.identity.mfa.enrolment_failed` | 1 | `platform_core.identity` | `platform.mfa_factor` | `id`:uuid | wrong enrolment code |
| `platform.identity.mfa.enrolment_started` | 1 | `platform_core.identity` | `platform.mfa_factor` | `id`:uuid, `user_id`:uuid, `status`:code | TOTP enrolment started |
| `platform.identity.mfa.revoked` | 1 | `platform_core.identity` | `platform.mfa_factor` | `id`:uuid, `user_id`:uuid, `status`:code | factor revoked |
| `platform.identity.owner.bootstrapped` | 1 | `platform_core.identity` | `platform.user` | `id`:uuid, `status`:code | console owner bootstrap |
| `platform.identity.owner.recovered` | 1 | `platform_core.identity` | `platform.user` | `id`:uuid, `status`:code | console owner recovery |
| `platform.identity.role.changed` | 1 | `platform_core.identity` | `platform.role` | `id`:uuid, `status`:code | role created/changed/activated/retired |
| `platform.identity.session.activated` | 1 | `platform_core.identity` | `platform.session` | `id`:uuid, `user_id`:uuid, `state`:code | session activated |
| `platform.identity.session.created` | 1 | `platform_core.identity` | `platform.session` | `id`:uuid, `user_id`:uuid, `state`:code | session created |
| `platform.identity.session.expired` | 1 | `platform_core.identity` | `platform.session` | `id`:uuid, `user_id`:uuid, `state`:code | session expired |
| `platform.identity.session.logged_out` | 1 | `platform_core.identity` | `platform.session` | `id`:uuid, `user_id`:uuid, `state`:code | session logged out |
| `platform.identity.session.revoked` | 1 | `platform_core.identity` | `platform.session` | `id`:uuid, `user_id`:uuid, `state`:code | session revoked |
| `platform.identity.session.stepped_up` | 1 | `platform_core.identity` | `platform.session` | `id`:uuid, `user_id`:uuid | MFA step-up recorded on the session |
| `platform.identity.user.created` | 1 | `platform_core.identity` | `platform.user` | `id`:uuid, `status`:code | user created in-app (DEC-003) |
| `platform.identity.user.mfa_reset` | 1 | `platform_core.identity` | `platform.user` | `id`:uuid, `revoked_factors`:count | admin MFA reset (factors revoked, sessions ended) |
| `platform.identity.user.password_reset` | 1 | `platform_core.identity` | `platform.user` | `id`:uuid, `status`:code | admin password reset |
| `platform.identity.user.status_changed` | 1 | `platform_core.identity` | `platform.user` | `id`:uuid, `status`:code | lock/unlock/disable/enable |
| `platform.identity.user.updated` | 1 | `platform_core.identity` | `platform.user` | `id`:uuid, `status`:code | user profile fields changed |
| `platform.integration.batch_applied` | 1 | `platform_core.integration` | `platform.import_batch` | `batch_id`:uuid, `source_code`:key, `applied_count`:count, `conflict_count`:count | batch applied by its owning module's use case in one transaction (counts only) |
| `platform.integration.batch_apply_failed` | 1 | `platform_core.integration` | `platform.import_batch` | `batch_id`:uuid, `source_code`:key, `attempts`:count, `error_code`:code | apply gave up (rolled back, batch stays VALIDATED with its staging rows); error code only |
| `platform.integration.batch_received` | 1 | `platform_core.integration` | `platform.import_batch` | `batch_id`:uuid, `source_code`:key, `sha256`:sha256, `byte_size`:count | file received (hash only, no content) |
| `platform.integration.batch_rejected` | 1 | `platform_core.integration` | `platform.import_batch` | `batch_id`:uuid, `source_code`:key | batch rejected |
| `platform.integration.batch_staged` | 1 | `platform_core.integration` | `platform.import_batch` | `batch_id`:uuid, `source_code`:key, `row_count`:count | rows staged |
| `platform.integration.batch_validated` | 1 | `platform_core.integration` | `platform.import_batch` | `batch_id`:uuid, `source_code`:key, `row_count`:count, `error_row_count`:count | rows validated |
| `platform.integration.compensation_recorded` | 1 | `platform_core.integration` | `platform.compensation_record` | `compensation_id`:uuid, `event_id`:uuid, `consumer`:name, `outcome`:code | compensation recorded for a dead-lettered event |
| `platform.integration.conflict_raised` | 1 | `platform_core.integration` | `platform.conflict_item` | `conflict_id`:uuid, `source_code`:key, `kind`:key, `batch_id`:uuid? | conflict queue item opened |
| `platform.integration.conflict_resolved` | 1 | `platform_core.integration` | `platform.conflict_item` | `conflict_id`:uuid, `source_code`:key, `status`:code | conflict queue item resolved / dismissed |
| `platform.ops.job.changed` | 1 | `platform_core.jobs` | `platform.job_run` | `id`:uuid, `job_type`:key, `state`:code | job run queued/started/cancel requested/finished |
| `platform.org.position.created` | 1 | `platform_core.org` | `platform.position` | `id`:uuid | position created |
| `platform.org.position.updated` | 1 | `platform_core.org` | `platform.position` | `id`:uuid | position changed |
| `platform.org.position_assignment.created` | 1 | `platform_core.org` | `platform.position_assignment` | `id`:uuid | person assigned to a position |
| `platform.org.position_assignment.ended` | 1 | `platform_core.org` | `platform.position_assignment` | `id`:uuid | position assignment ended |
| `platform.org.unit.created` | 1 | `platform_core.org` | `platform.org_unit` | `id`:uuid | org unit created |
| `platform.org.unit.deactivated` | 1 | `platform_core.org` | `platform.org_unit` | `id`:uuid | org unit deactivated |
| `platform.org.unit.moved` | 1 | `platform_core.org` | `platform.org_unit` | `id`:uuid | org unit moved in the tree |
| `platform.org.unit.updated` | 1 | `platform_core.org` | `platform.org_unit` | `id`:uuid | org unit renamed / changed |
| `platform.workflow.approval.approved` | 1 | `platform_core.workflow` | `platform.approval_request` | `id`:uuid, `status`:code, `resource_type`:name, `resource_id`:ref | approval request approved (DEC-032) |
| `platform.workflow.approval.expired` | 1 | `platform_core.workflow` | `platform.approval_request` | `id`:uuid, `status`:code, `resource_type`:name, `resource_id`:ref | approval request expired (DEC-032) |
| `platform.workflow.approval.raised` | 1 | `platform_core.workflow` | `platform.approval_request` | `id`:uuid, `status`:code, `resource_type`:name, `resource_id`:ref | approval request raised (DEC-032) |
| `platform.workflow.approval.rejected` | 1 | `platform_core.workflow` | `platform.approval_request` | `id`:uuid, `status`:code, `resource_type`:name, `resource_id`:ref | approval request rejected (DEC-032) |
| `platform.workflow.approval.superseded` | 1 | `platform_core.workflow` | `platform.approval_request` | `id`:uuid, `status`:code, `resource_type`:name, `resource_id`:ref | approval request superseded (DEC-032) |
| `platform.workflow.approval.withdrawn` | 1 | `platform_core.workflow` | `platform.approval_request` | `id`:uuid, `status`:code, `resource_type`:name, `resource_id`:ref | approval request withdrawn (DEC-032) |
| `platform.workflow.instance.changed` | 1 | `platform_core.workflow` | `platform.workflow_instance` | `id`:uuid, `status`:code | workflow instance started/advanced/finished |
| `platform.workflow.task.changed` | 1 | `platform_core.workflow` | `platform.work_task` | `id`:uuid, `status`:code, `verb`:key | work task state changed (verb = transition) |
| `supply.tool_fabrication.follow_up_added` | 1 | `platform_core.supply` | `supply.follow_up` | `id`:uuid, `fabrication_request_id`:uuid, `kind`:code | supply follow-up note on a fabrication request (text not in the payload) |
| `supply.tool_fabrication.promise_recorded` | 1 | `platform_core.supply` | `supply.promise` | `id`:uuid, `fabrication_request_id`:uuid, `seq`:count | dated supplier promise (contiguous seq, SUP-02) |
| `toolroom.instance.moved` | 1 | `platform_core.toolroom` | `toolroom.instance` | `id`:uuid, `tool_kind`:code, `tool_id`:uuid, `movement_kind`:code, `seq`:count, `condition`:code | tool copy movement: move / issue / return / inspection (contiguous seq, ENG-05) |
| `toolroom.receipt.posted` | 1 | `platform_core.toolroom` | `toolroom.receipt` | `id`:uuid, `fabrication_request_id`:uuid, `tool_kind`:code, `tool_id`:uuid, `received_quantity`:count, `quarantined_quantity`:count | physical receipt of tool copies by the toolroom (DEC-064, ENG-05) |

237 event types. Adding or changing one = edit `events.py` + regenerate the golden and this
table + reviewed commit; a payload change that is not additive-compatible needs a new version with an upcaster from
the previous one (consumers keep accepting N-1 for one release).
