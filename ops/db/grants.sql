-- Privileges after migrations (PHASE_00 / 00.7, docs/ops/DB_ROLES.md). Idempotent; run as the OWNER role
-- (or a superuser) after EVERY `manage.py migrate`:
--   psql -v ON_ERROR_STOP=1 -v app=<app_role> -v ro=<readonly_role> -d <database> -f ops/db/grants.sql

\set ON_ERROR_STOP 1

-- runtime DML on every table / sequence (covers objects created before default privileges existed)
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO :"app";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO :"app";
REVOKE TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM :"app";

-- append-only evidence: INSERT + SELECT only (defence in depth on top of the DB triggers of 0002/0005)
REVOKE UPDATE, DELETE ON platform_audit_event FROM :"app";
REVOKE UPDATE, DELETE ON platform_compensation_record FROM :"app";
REVOKE UPDATE ON platform_inbox_event FROM :"app";

-- PHASE_01 / 01.2 (docs/db/ERD.md "PHASE_01 privileges"). Defence in depth on top of the 0008 triggers.
-- append-only evidence / history: never updated or deleted by the runtime role
REVOKE UPDATE, DELETE ON platform_password_history FROM :"app";
REVOKE UPDATE, DELETE ON platform_workflow_step_event FROM :"app";
REVOKE UPDATE, DELETE ON platform_audit_integrity_run FROM :"app";
-- login events: no UPDATE; DELETE only for the retention purge (trigger refuses rows inside DEC-032's 2 years)
REVOKE UPDATE ON platform_login_attempt FROM :"app";
-- history tables are written only by the SECURITY DEFINER history triggers (owner), never directly
REVOKE INSERT, UPDATE, DELETE ON platform_org_unit_history FROM :"app";
REVOKE INSERT, UPDATE, DELETE ON platform_position_history FROM :"app";
-- closing columns only (trigger), never deleted
REVOKE DELETE ON platform_break_glass_usage FROM :"app";
REVOKE DELETE ON platform_stored_object FROM :"app";
-- no hard delete of identity, role, assignment, org, workflow, document, job or parameter rows (status / validity
-- ends instead; DATA_TABLE PHASE_01 conventions)
REVOKE DELETE ON platform_user, platform_credential, platform_mfa_factor, platform_role, platform_role_assignment,
    platform_org_unit_type, platform_org_unit, platform_position, platform_position_assignment,
    platform_approval_request, platform_work_task, platform_workflow_instance, platform_job_run,
    platform_document, platform_document_revision, platform_parameter_definition, platform_parameter_value,
    platform_dynamic_field_definition FROM :"app";
-- reviewed catalogues: written only by migrations (permission matrix, upload allow-list, job types, workflow
-- definitions)
REVOKE INSERT, UPDATE, DELETE ON platform_permission, platform_upload_type, platform_job_definition,
    platform_workflow_definition FROM :"app";
-- the runtime role calls the parameter lookup from SECURITY INVOKER triggers (default privileges revoke EXECUTE)
GRANT EXECUTE ON FUNCTION platform_param_value(text), platform_param_int(text), platform_holds_owner_admin(uuid),
    platform_position_peak_primary(uuid, uuid, timestamptz, timestamptz) TO :"app";
-- 01.3 rework (migration 0012, REV-0113): effective value at an instant (called by platform_param_value)
GRANT EXECUTE ON FUNCTION platform_param_value_at(text, timestamptz) TO :"app";

-- PHASE_02 / 02.2 (docs/db/ERD.md section 7). Defence in depth on top of the 0020 triggers.
-- no hard delete of any Identity / Commercial row (status ends instead; numbers and lines are never re-used)
REVOKE DELETE ON identity_customer, identity_customer_brand, identity_product_class, identity_product,
    identity_style, identity_style_revision, identity_code_rule_revision, identity_code_rule_golden_case,
    identity_product_code, identity_serial_counter, identity_serial, identity_external_ref_type,
    identity_external_ref, identity_historical_order_record, commercial_customer_order,
    commercial_customer_order_line, commercial_order_change_request FROM :"app";
-- append-only history: serial snapshots and order versions are never updated or deleted
REVOKE UPDATE, DELETE ON identity_serial_snapshot, commercial_customer_order_version FROM :"app";
-- reviewed catalogues written only by migrations (DEC-058 units and order types; the DEC-006 counter row is seeded
-- by 0021 and only moved (UPDATE) by the allocation at runtime)
REVOKE INSERT, UPDATE, DELETE ON identity_unit_of_measure, commercial_order_type FROM :"app";
REVOKE INSERT ON identity_serial_counter FROM :"app";
-- PHASE_02 / 02.4 (migration 0025): technical number counters (CU-/SO-/CR-<jalali year>-<n>) only move forward;
-- the app inserts a year row (starts at 1) and updates it by +1 (guard trigger), never deletes or resets it
REVOKE DELETE ON platform_number_counter FROM :"app";

-- PHASE_03 / 03.2 (docs/db/ERD.md section 8). Defence in depth on top of the 0031 triggers.
-- no hard delete of any Engineering / toolroom row (status ends instead; history is evidence)
REVOKE DELETE ON engineering_dxf_artifact, engineering_dxf_extraction_run, engineering_die_candidate,
    engineering_die, engineering_die_revision, engineering_die_compatibility, engineering_die_code_rule_revision,
    engineering_die_code, engineering_die_tracker_entry, engineering_die_tracker_link, engineering_cliche,
    engineering_cliche_revision, engineering_cliche_conflict, engineering_jig, engineering_jig_revision,
    engineering_skiving_plan, engineering_skiving_revision, engineering_change_request,
    engineering_technical_package, engineering_tool_fabrication_request, toolroom_location,
    toolroom_tool_instance FROM :"app";
-- append-only evidence: variants, supply follow-ups / promises (SUP-02), toolroom receipts / movements /
-- inspections (DEC-064), Commercial artwork decisions (C-88)
REVOKE UPDATE, DELETE ON engineering_cliche_conflict_variant, supply_fabrication_follow_up,
    supply_supplier_promise, toolroom_tool_receipt, toolroom_tool_movement, toolroom_tool_inspection,
    commercial_cliche_artwork_approval FROM :"app";

-- PHASE_04 / 04.2 (docs/db/ERD.md section 9). Defence in depth on top of the 0040 triggers.
-- no hard delete of any material master, catalogue, revision, import, study, observation, standard, policy or
-- production sheet row (status ends instead). The children of a BOM / OPC revision (nodes, lines, operations,
-- dependencies, resource requirements) keep DELETE: they are edited while the revision is DRAFT and the 0040
-- trigger refuses every change after that.
REVOKE DELETE ON material_uom, material_uom_conversion, material_item, material_alias,
    engineering_material_role, engineering_colour, engineering_finish, engineering_print_type,
    engineering_waste_rule, engineering_waste_rule_revision, engineering_bom_import, engineering_bom_revision,
    engineering_resource_class, engineering_operation_template, engineering_opc_revision,
    engineering_time_policy, engineering_time_study, engineering_time_observation, engineering_time_standard,
    engineering_production_sheet FROM :"app";
-- PHASE_04 / 04.6 (migration 0045, checked in 04.7): an engineering decision on a legacy BOM column map is never
-- hard-deleted (no-delete trigger; PROPOSED -> CONFIRMED | REJECTED is final)
REVOKE DELETE ON engineering_bom_import_column_map FROM :"app";
-- append-only evidence: corrections of raw time observations (TC/02 "no tampering with raw data", INV-04-11)
REVOKE UPDATE, DELETE ON engineering_time_observation_correction FROM :"app";

-- PHASE_05 / 05.2 (migrations 0046-0049). Defence in depth on top of the 0047 triggers.
-- no hard delete of any line, calendar, calendar revision, roster member, skill validity, absence, shift
-- assignment, machine, downtime, program, program version, scenario, estimate, run, transfer, schedule version,
-- commitment or FastTrack request (status ends instead). The children of a DRAFT calendar revision / program
-- version / PROPOSED transfer, the line product types and the allocations of a RUNNING run keep DELETE: the 0047
-- triggers refuse every other change.
REVOKE DELETE ON resource_line, resource_calendar, resource_calendar_revision, workforce_member,
    workforce_skill_validity, workforce_planned_absence, workforce_shift_assignment, maintenance_machine,
    maintenance_downtime, planning_program, planning_program_version, planning_capacity_scenario,
    planning_estimate, planning_scenario_run, planning_resource_transfer, planning_schedule_version,
    planning_commitment, planning_fasttrack_request FROM :"app";
-- append-only: forecast-consumption ledger (INV-05-01), solver violations, committed operation instances and
-- allocations (a new schedule version supersedes, never edits)
REVOKE UPDATE, DELETE ON planning_forecast_consumption, planning_constraint_violation,
    planning_operation_instance, planning_committed_allocation FROM :"app";
-- PHASE_05 / 05.6 (migration 0050, checked in 05.7): the planning input signals are append-only staging (one
-- row per delivered / dead-lettered upstream event) and a repair need is never hard-deleted (OPEN ->
-- RESOLVED | DISMISSED is final; touch / terminal / immutable / lifecycle triggers)
REVOKE UPDATE, DELETE ON planning_input_signal FROM :"app";
REVOKE DELETE ON planning_repair_need FROM :"app";

-- PHASE_06 / 06.2 (migrations 0051-0053). Defence in depth on top of the 0052 triggers.
-- no hard delete of any location, lot, balance, quality hold, separation (+ lines), reservation, cycle count
-- (+ lines), source snapshot, GAP case, supplier, requisition, supply order (+ lines), import profile (+ revisions)
-- or reconciliation (+ findings): status / validity ends instead
REVOKE DELETE ON warehouse_location, warehouse_material_lot, warehouse_lot_balance, warehouse_quality_hold,
    warehouse_separation, warehouse_separation_line, warehouse_reservation, warehouse_cycle_count,
    warehouse_cycle_count_line, warehouse_source_snapshot, warehouse_gap_case, supply_supplier,
    supply_purchase_requisition, supply_order, supply_order_line, integration_import_profile,
    integration_import_profile_revision, integration_reconciliation, integration_reconciliation_finding FROM :"app";
-- append-only: stock ledger (INV-06-01, corrections are REVERSAL entries), receipts, imported raw cells and
-- snapshot lines (WH-05), GAP receipt allocations, ETA revisions, requirement runs and rows
REVOKE UPDATE, DELETE ON warehouse_stock_ledger, warehouse_receipt, integration_source_cell,
    warehouse_source_snapshot_line, warehouse_gap_receipt_allocation, supply_eta_revision, supply_requirement_run,
    supply_requirement_row FROM :"app";
-- PHASE_06 / 06.6 (migration 0058, gap found and closed in 06.7): the warehouse input signals are append-only
-- staging (one row per delivered / dead-lettered upstream event) and an input need is never hard-deleted
-- (OPEN -> RESOLVED | DISMISSED is final; touch / terminal / immutable / lifecycle triggers)
REVOKE UPDATE, DELETE ON warehouse_input_signal FROM :"app";
REVOKE DELETE ON warehouse_input_need FROM :"app";

-- PHASE_07 / 07.2 part A (phase07_schema, phase07_db_guards). Defence in depth on top of the triggers.
-- no hard delete of an order, batch, operation, balance, request, bundle, activity, shift, station, device, downtime,
-- maintenance order or instrument; a receipt, label and handover count is only closed once
REVOKE DELETE ON maintenance_instrument, maintenance_order, maintenance_spare_part_need, production_activity,
    production_activity_participant, production_batch_operation, production_batch_transfer,
    production_bundle, production_downtime, production_line_split_request, production_offline_conflict,
    production_reason_code, production_replacement_request, production_rework_order,
    production_shift_handover, production_shift_instance, production_shift_presence, production_station,
    production_terminal_device, production_wip_balance, production_work_batch, production_work_order,
    production_fg_receipt, production_shift_handover_line, production_bundle_label FROM :"app";
-- append-only: posting, quantity ledger, links, QC history, request lines, targets, offline events, calibration
REVOKE UPDATE, DELETE ON maintenance_calibration_record, maintenance_calibration_certificate, maintenance_posting, production_batch_link, production_line_split_request_operation,
    production_line_split_request_share, production_offline_event, production_posting, production_work_order_separate_pair,
    production_qc_disposition_entry, production_qc_disposition_reversal, production_qc_submission,
    production_quantity_ledger, production_quantity_ledger_withdrawal,
    production_replacement_request_allowance, production_replacement_request_scrap,
    production_shift_target_revision FROM :"app";
-- PHASE_08 / 08.2 (work-ahead, quality core). Defence in depth on top of the phase08_* triggers.
-- no hard delete of any grade, defect code, sampling plan / standard (+ revisions), case, action, defect report or
-- permit (status ends instead). The rows of a DRAFT revision and the defects of an OPEN case keep DELETE: the
-- triggers refuse every other change.
REVOKE DELETE ON quality_grade, quality_defect, quality_sample_plan, quality_sample_plan_revision, quality_spec,
    quality_spec_revision, quality_ncr, quality_capa_action, quality_defect_report, quality_deviation_permit
    FROM :"app";
-- append-only evidence: files, effectiveness checks, permit approvals
REVOKE UPDATE, DELETE ON quality_ncr_evidence, quality_capa_check, quality_defect_report_evidence,
    quality_deviation_permit_approval FROM :"app";
-- the history of a case is written only by the SECURITY DEFINER trigger (owner), never directly
REVOKE INSERT, UPDATE, DELETE ON quality_ncr_transition FROM :"app";
-- PHASE_08 / 08.2b (work-ahead): an inspection, release record, hold, return or decision on blocked goods ends by its
-- state, never by a delete
REVOKE DELETE ON quality_inspection, quality_release_record, quality_product_hold, quality_return_notice,
    quality_return_reinspection, quality_blocked_goods_disposition FROM :"app";
-- values, defects, grades, decisions, reversals, the use of a permit and files are append-only
REVOKE UPDATE, DELETE ON quality_measurement, quality_inspection_defect, quality_grade_result, quality_disposition,
    quality_disposition_line, quality_disposition_reversal, quality_deviation_permit_use,
    quality_return_notice_record, quality_return_disposition, quality_return_disposition_part,
    quality_product_evidence FROM :"app";
-- 08.3c: inspection of a material lot (DEC-151)
REVOKE DELETE ON quality_lot_inspection FROM :"app";
REVOKE UPDATE, DELETE ON quality_lot_measurement, quality_lot_defect, quality_lot_evidence FROM :"app";

-- PHASE_09 / 09.2 part A (work-ahead, dispatch core). Defence in depth on top of the phase09_* triggers.
-- no hard delete (status ends instead). Only the lines of a DRAFT shipment keep DELETE: the triggers refuse every other
-- change.
REVOKE DELETE ON fg_location, dispatch_sales_document, dispatch_sales_document_line, dispatch_shipment FROM :"app";
-- PHASE_09 / 09.2 part B1 (work-ahead, stock of finished goods): a receipt, discrepancy, count or balance is never deleted.
-- The balance keeps INSERT and UPDATE, because the ledger trigger writes it with the rights of the app; every direct
-- write is refused by its guard.
REVOKE DELETE ON fg_receipt, fg_receipt_discrepancy, fg_count, fg_count_line, fg_stock_balance FROM :"app";
-- append-only: the stock ledger (INV-09-01)
REVOKE UPDATE, DELETE ON fg_stock_ledger FROM :"app";
-- 09.2 part B2: picks are freed, proofs superseded and returns closed, never deleted; the outcomes of a return and the
-- history of a serial never change.
REVOKE DELETE ON dispatch_pick, dispatch_delivery_proof, dispatch_return FROM :"app";
REVOKE UPDATE, DELETE ON dispatch_return_outcome, dispatch_serial_closeout FROM :"app";

-- migration bookkeeping and the schema contract are owned by the deploy step, never written at runtime
REVOKE INSERT, UPDATE, DELETE ON django_migrations FROM :"app";
REVOKE INSERT, UPDATE, DELETE ON platform_schema_meta FROM :"app";

-- read-only role
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"ro";
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON ALL TABLES IN SCHEMA public FROM :"ro";
