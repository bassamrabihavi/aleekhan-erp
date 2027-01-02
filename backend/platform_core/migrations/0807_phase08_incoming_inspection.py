"""PHASE_08 / 08.3c (WORK-AHEAD, the phase is not formally started): inspection of a material lot, and the rule that no
lot leaves the quarantine without one (N8-4 = DEC-151 APPROVED, option a, employer card 2026-12-24 08:13 UTC). Temporary
number, see ``0800_phase08_quality_core``. Schema generated from ``platform_core/quality/lot_models.py``. Seeds nothing.

**This is the last migration of PHASE_08 now (before: 0806).** A migration of a later phase that depends on 0806 needs a
merge or a new dependency.

1. **Inspection** (4 tables). It names the one standard of the material (employer, 2026-12-23 04:32 UTC) that is in force
   when it starts; numbered per lot; content only while DRAFT; cancelled only while DRAFT and never with a critical
   finding (DEC-149). At the submission the database writes how much lay in the lot and which holds it covers.
   Nobody decides on an inspection he worked on (DEC-143).
2. **Release** (``phase08_lot_release_refusal``, the one place of this rule, read by the services too): a hold of a lot
   that is or was in quarantine is lifted only when the newest inspection of that very lot is DECIDED for release,
   covers this hold and all that lies in the lot, which is not empty (*), names the standard that is in force now, if it
   names one (*), has a value for every characteristic and none outside its limits (*),
   and has no critical finding; and by a person who worked neither on it nor on an inspection of the lot that found a
   critical defect. Without a standard of the material the inspector writes the result down and the decider gives a
   reason; the lot carries the mark "without standard" until its standard is in force
   (``phase08_lot_without_standard``; DEC-156 APPROVED by the employer, 2026-12-30).
   Triggers on ``warehouse_quality_hold`` and ``warehouse_material_lot`` (PHASE_06 agreed) keep it for every writer.
   After a critical finding no decision on the lot (release, keep, reject, also from the hold page of the warehouse) is
   recorded until a case (NCR) of this lot is opened; the decision names it (DEC-153, employer card 2026-12-24
   11:33 UTC, option (a)).
   While an inspection is open the hold is not ended past it: the decision on the inspection does that. The one
   exception is a draft of a lot that became empty, which can be neither submitted nor (critical finding) cancelled:
   another person rejects the lot, then the draft is cancelled. Who worked on the newest inspection rejects nothing (*).
3. A lot that never was in quarantine is not touched by this rule, unless somebody inspected it. A remnant starts RELEASED
   only when its parent is, and it is under the rule when the lot that it was cut from is (``phase08_lot_under_inspection``,
   at any depth; PROVISIONAL, part of DEC-162): a hold on it is lifted by an inspection of the remnant itself.

(*) INTERIM: a cautious choice of this step, not an employer decision (integration notes, section 34).

Lock order: hold, lot, inspection. Reverse: refused (``PHASE08_LOT_INSPECTION_ROLLBACK_REFUSED``) while a row exists.
Frozen data: this file must not import application code (only the frozen helpers of migration 0040).
"""

import uuid
from importlib import import_module
from typing import Any

import django.contrib.postgres.fields
import django.db.models.deletion
import django.db.models.functions.datetime
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models

_p04 = import_module("platform_core.migrations.0040_phase04_db_guards")

NO_DELETE = ("quality_lot_inspection",)
APPEND_ONLY = ("quality_lot_measurement", "quality_lot_defect", "quality_lot_evidence")
LOT_TABLES = (*NO_DELETE, *APPEND_ONLY)
_INS = "quality_lot_inspection"
_EDGES = (">DRAFT", "DRAFT>SUBMITTED", "SUBMITTED>DECIDED", "DRAFT>CANCELLED")
_IMMUTABLE = ("id", "inspection_no", "material_lot_id", "sequence_no", "spec_revision_id", "created_by_id")
_STEPS = {  # column -> the state whose step writes it
    "inspected_by_id": "SUBMITTED",
    "submitted_at": "SUBMITTED",
    "lot_quantity": "SUBMITTED",
    "covered_holds": "SUBMITTED",
    "written_result": "SUBMITTED",
    "disposition": "DECIDED",
    "quality_hold_id": "DECIDED",
    "ncr_id": "DECIDED",
    "decision_note": "DECIDED",
    "without_standard_reason": "DECIDED",
    "decided_by_id": "DECIDED",
    "decided_at": "DECIDED",
    "cancelled_by_id": "CANCELLED",
    "cancelled_at": "CANCELLED",
    "cancel_reason": "CANCELLED",
}
_VOL = ("updated_at", "updated_by_id", "row_version")


def _generic_sql() -> tuple[str, str]:
    fwd, rev = [], []

    def add(name: str, table: str, when: str, call: str) -> None:
        fwd.append(f"CREATE TRIGGER {name} {when} ON public.{table} FOR EACH ROW EXECUTE FUNCTION {call};")
        rev.append(f"DROP TRIGGER IF EXISTS {name} ON public.{table};")

    def args(*values: str) -> str:
        return ", ".join(f"'{v}'" for v in values)

    t = _INS
    pairs = [v for item in _STEPS.items() for v in item]
    add(f"trg_{t}_touch", t, "BEFORE UPDATE", "platform_touch_row()")
    add(f"trg_{t}_no_delete", t, "BEFORE DELETE", "platform_reject_mutation()")
    ended = args("status", "DECIDED", "CANCELLED")
    add(f"trg_{t}_a_terminal", t, "BEFORE UPDATE", f"platform_reject_terminal_update({ended})")
    add(f"trg_{t}_b_immutable", t, "BEFORE UPDATE", f"platform_immutable_columns({args(*_IMMUTABLE)})")
    states = args("status", *_EDGES)
    add(f"trg_{t}_c_lifecycle", t, "BEFORE INSERT OR UPDATE", f"phase03_state_guard({states})")
    frozen = args("status", "DRAFT", "status", *_STEPS, *_VOL)
    add(f"trg_{t}_d_frozen", t, "BEFORE UPDATE", f"phase08_frozen_content({frozen})")
    add(f"trg_{t}_d_step_columns", t, "BEFORE UPDATE", f"phase08_set_on_transition({args('status', *pairs)})")
    add(f"trg_{t}_e_editors", t, "BEFORE INSERT OR UPDATE", "phase08_editors('status', 'DRAFT', '')")
    for t in APPEND_ONLY:
        add(f"trg_{t}_append_only", t, "BEFORE UPDATE OR DELETE", "platform_reject_mutation()")
    t = "quality_lot_evidence"
    add(f"trg_{t}_f_clean_file", t, "BEFORE INSERT", "phase08_clean_file('document_revision_id')")
    return "\n".join(fwd), "\n".join(reversed(rev))


GENERIC_FWD, GENERIC_REV = _generic_sql()

FUNCTIONS_SQL = r"""
-- ------------------------------------------------------------------------------------------ reads
CREATE FUNCTION phase08_worked_on_lot_inspection(p_inspection uuid, p_person uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_lot_inspection WHERE id = p_inspection
                    AND (p_person IN (created_by_id, inspected_by_id) OR p_person = ANY (content_editors)))
        OR EXISTS (SELECT 1 FROM public.quality_lot_measurement WHERE inspection_id = p_inspection AND recorded_by_id = p_person)
        OR EXISTS (SELECT 1 FROM public.quality_lot_defect WHERE inspection_id = p_inspection AND recorded_by_id = p_person)
        OR EXISTS (SELECT 1 FROM public.quality_lot_evidence WHERE inspection_id = p_inspection AND added_by_id = p_person)
$fn$;

CREATE FUNCTION phase08_lot_quantity(p_lot uuid) RETURNS numeric
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT coalesce(sum(on_hand_qty), 0) FROM public.warehouse_lot_balance WHERE lot_id = p_lot
$fn$;

-- A critical finding of the lot, also a replaced one (INTERIM), since the last decision that released it (0805: case_covers).
CREATE FUNCTION phase08_lot_critical_seen(p_lot uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.quality_lot_inspection i JOIN public.quality_lot_defect f ON f.inspection_id = i.id
                    WHERE i.material_lot_id = p_lot AND i.status <> 'CANCELLED' AND f.severity = 'CRITICAL' AND i.sequence_no > (
                          SELECT coalesce(max(sequence_no), 0) FROM public.quality_lot_inspection WHERE material_lot_id = p_lot AND disposition = 'RELEASE'))
$fn$;

-- The approved standard of the material of the lot that is in force now, or NULL.
CREATE FUNCTION phase08_standard_of_lot(p_lot uuid) RETURNS uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT r.id FROM public.quality_spec_revision r JOIN public.quality_spec s ON s.id = r.spec_id
      JOIN public.warehouse_material_lot l ON l.material_id = s.material_id
     WHERE l.id = p_lot AND s.subject = 'MATERIAL' AND r.status = 'APPROVED'
       AND r.effective_from <= statement_timestamp() AND (r.effective_to IS NULL OR r.effective_to > statement_timestamp())
$fn$;

-- The mark "without standard" (DEC-156): the last release of the lot, or for a remnant without one that of
-- its nearest parent, was decided without a standard, and no approved standard of the material came into force since
-- that inspection was started. Once gone it stays away, also when that standard ends later (*).
CREATE FUNCTION phase08_lot_without_standard(p_lot uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE up(id, parent, depth) AS (
        SELECT id, parent_lot_id, 0 FROM public.warehouse_material_lot WHERE id = p_lot
        UNION ALL
        SELECT l.id, l.parent_lot_id, up.depth + 1 FROM public.warehouse_material_lot l JOIN up ON l.id = up.parent
    ), last AS (
        SELECT i.spec_revision_id, i.created_at, i.material_lot_id FROM up
          JOIN public.quality_lot_inspection i ON i.material_lot_id = up.id AND i.disposition = 'RELEASE'
         ORDER BY up.depth, i.sequence_no DESC LIMIT 1
    )
    SELECT EXISTS (SELECT 1 FROM last WHERE last.spec_revision_id IS NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_spec_revision r JOIN public.quality_spec s ON s.id = r.spec_id
          JOIN public.warehouse_material_lot l ON l.material_id = s.material_id
         WHERE l.id = last.material_lot_id AND s.subject = 'MATERIAL'  -- effective_from is set by the approval only
           AND r.effective_from <= statement_timestamp()
           AND (r.effective_to IS NULL OR (r.effective_to > last.created_at AND r.effective_to > r.effective_from))))
$fn$;

-- Is the lot under the rule of DEC-151: it, or a lot that it was cut from, is or was in quarantine or was inspected?
-- INTERIM rule 7: every other lot is free. The parents count by PROVISIONAL choice, part of DEC-162 (REV-1380). A parent that
-- was ever held or rejected counts too: what stopped with it is inspected before it is free again (DEC-170 APPROVED).
CREATE FUNCTION phase08_lot_under_inspection(p_lot uuid) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE up(id, parent, quality_status) AS (
        SELECT id, parent_lot_id, quality_status FROM public.warehouse_material_lot WHERE id = p_lot
        UNION
        SELECT l.id, l.parent_lot_id, l.quality_status FROM public.warehouse_material_lot l JOIN up ON l.id = up.parent
    )
    SELECT EXISTS (SELECT 1 FROM up WHERE quality_status = 'QUARANTINE'
        OR EXISTS (SELECT 1 FROM public.warehouse_quality_hold WHERE lot_id = up.id AND (kind = 'INCOMING_QUARANTINE' OR up.id <> p_lot))
        OR EXISTS (SELECT 1 FROM public.quality_lot_inspection WHERE material_lot_id = up.id AND status <> 'CANCELLED'))
$fn$;

-- When a lot that this one was cut from was last put on hold or rejected, or NULL (DEC-170).
CREATE FUNCTION phase08_lot_stopped_at(p_lot uuid) RETURNS timestamptz
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    WITH RECURSIVE up(id) AS (
        SELECT parent_lot_id FROM public.warehouse_material_lot WHERE id = p_lot
        UNION
        SELECT l.parent_lot_id FROM public.warehouse_material_lot l JOIN up ON l.id = up.id
    )
    SELECT max(greatest(h.applied_at, CASE WHEN h.status = 'LOT_REJECTED' THEN h.released_at END))
      FROM up JOIN public.warehouse_quality_hold h ON h.lot_id = up.id
$fn$;

-- DEC-151. Why this person may not lift this hold of the lot (p_hold NULL: any); NULL = he may. p_decided: the decision must stand already (the triggers); the services ask before
-- they write it, then a submitted inspection is enough.
CREATE FUNCTION phase08_lot_release_refusal(p_lot uuid, p_hold uuid, p_person uuid, p_decided boolean) RETURNS text
LANGUAGE plpgsql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    i record;
BEGIN
    IF NOT public.phase08_lot_under_inspection(p_lot) THEN
        RETURN NULL;
    END IF;
    SELECT * INTO i FROM public.quality_lot_inspection
     WHERE material_lot_id = p_lot AND status <> 'CANCELLED' ORDER BY sequence_no DESC LIMIT 1;
    IF NOT FOUND THEN
        RETURN 'INSPECTION_MISSING';
    END IF;
    IF i.status = 'DRAFT' THEN
        RETURN 'INSPECTION_NOT_SUBMITTED';
    END IF;
    IF i.status = 'SUBMITTED' AND p_decided THEN
        RETURN 'INSPECTION_NOT_DECIDED';
    END IF;
    IF i.status = 'DECIDED' AND i.disposition <> 'RELEASE' THEN
        RETURN 'INSPECTION_KEEPS_HOLD';
    END IF;
    IF p_person IS NULL OR public.phase08_worked_on_lot_inspection(i.id, p_person) OR EXISTS (
        SELECT 1 FROM public.quality_lot_inspection x WHERE x.material_lot_id = p_lot AND x.status <> 'CANCELLED'
           AND EXISTS (SELECT 1 FROM public.quality_lot_defect WHERE inspection_id = x.id AND severity = 'CRITICAL')
           AND public.phase08_worked_on_lot_inspection(x.id, p_person)) THEN
        RETURN 'RELEASED_BY_INSPECTOR';
    END IF;
    IF EXISTS (SELECT 1 FROM public.quality_lot_defect d WHERE d.inspection_id = i.id AND d.severity = 'CRITICAL'
                  AND NOT EXISTS (SELECT 1 FROM public.quality_lot_defect WHERE supersedes_id = d.id)) THEN
        RETURN 'CRITICAL_DEFECT';
    END IF;
    IF public.phase08_lot_stopped_at(p_lot) > i.submitted_at THEN  -- DEC-170: inspected and decided again after the stop
        RETURN 'PARENT_STOPPED_LATER';
    END IF;
    IF (p_hold IS NOT NULL AND NOT p_hold = ANY (i.covered_holds)) OR public.phase08_lot_quantity(p_lot) > i.lot_quantity THEN
        RETURN 'INSPECTION_OUTDATED';
    END IF;
    IF public.phase08_lot_quantity(p_lot) <= 0 THEN  -- INTERIM (REV-1364)
        RETURN 'LOT_EMPTY';
    END IF;
    IF i.spec_revision_id IS NULL THEN  -- DEC-156; the CHECKs demand the written result and the reason
        IF public.phase08_standard_of_lot(p_lot) IS NOT NULL THEN
            RETURN 'STANDARD_CAME_LATER';
        END IF;
        RETURN NULL;
    END IF;
    IF i.spec_revision_id IS DISTINCT FROM public.phase08_standard_of_lot(p_lot) THEN  -- INTERIM (REV-1361)
        RETURN 'STANDARD_ENDED';
    END IF;
    IF EXISTS (SELECT 1 FROM public.quality_spec_characteristic c WHERE c.spec_revision_id = i.spec_revision_id
                  AND NOT EXISTS (SELECT 1 FROM public.quality_lot_measurement WHERE inspection_id = i.id AND characteristic_id = c.id)) THEN
        RETURN 'MEASUREMENTS_INCOMPLETE';
    END IF;
    IF EXISTS (SELECT 1 FROM public.quality_lot_measurement m WHERE m.inspection_id = i.id AND m.judgement = 'OUTSIDE'
                  AND NOT EXISTS (SELECT 1 FROM public.quality_lot_measurement WHERE supersedes_id = m.id)) THEN
        RETURN 'MEASUREMENT_OUTSIDE_LIMITS';
    END IF;
    RETURN NULL;
END;
$fn$;

-- ------------------------------------------------------------------------------------------ inspection
CREATE FUNCTION phase08_lot_inspection_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    l record;
    standard uuid;
    held uuid[];
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    SELECT material_id, quality_status INTO l FROM public.warehouse_material_lot WHERE id = NEW.material_lot_id FOR NO KEY UPDATE;
    SELECT array_agg(id ORDER BY id) INTO held FROM public.warehouse_quality_hold WHERE lot_id = NEW.material_lot_id AND status = 'ACTIVE';
    IF NEW.status <> 'CANCELLED' AND held IS NULL THEN
        RAISE EXCEPTION 'ck_quality_lot_inspection_lot_held: a lot is inspected and decided on while a hold of it is ACTIVE'
            USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.sequence_no <> 1 + (SELECT coalesce(max(sequence_no), 0) FROM public.quality_lot_inspection WHERE material_lot_id = NEW.material_lot_id) THEN
            RAISE EXCEPTION 'ck_quality_lot_inspection_next_number: the inspections of a lot are numbered without a gap'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT r.id INTO standard FROM public.quality_spec_revision r JOIN public.quality_spec s ON s.id = r.spec_id
         WHERE s.subject = 'MATERIAL' AND s.material_id = l.material_id AND r.status = 'APPROVED'
           AND r.effective_from <= statement_timestamp() AND (r.effective_to IS NULL OR r.effective_to > statement_timestamp())
           FOR SHARE OF r;
        IF NEW.spec_revision_id IS DISTINCT FROM standard THEN
            RAISE EXCEPTION 'ck_quality_lot_inspection_standard: the standard is the APPROVED one of this material that is in force now, or none when there is none'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.status = 'SUBMITTED' THEN
        NEW.covered_holds := held;
        NEW.lot_quantity := public.phase08_lot_quantity(NEW.material_lot_id);
        IF NEW.inspected_quantity IS NULL OR NEW.inspected_quantity > NEW.lot_quantity THEN
            RAISE EXCEPTION 'ck_quality_lot_inspection_quantity: the inspected quantity is recorded and is at most what lies in the lot'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.quality_lot_defect d WHERE d.inspection_id = NEW.id AND d.quantity > NEW.lot_quantity
                      AND NOT EXISTS (SELECT 1 FROM public.quality_lot_defect WHERE supersedes_id = d.id)) THEN
            RAISE EXCEPTION 'ck_quality_lot_inspection_defect_quantity: no defect is larger than what lies in the lot'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.status = 'DECIDED' THEN
        IF public.phase08_worked_on_lot_inspection(NEW.id, NEW.decided_by_id) THEN
            RAISE EXCEPTION 'ck_quality_lot_inspection_decided_by_outsider: nobody decides on an inspection he worked on (DEC-143)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF NOT NEW.quality_hold_id = ANY (held) THEN
            RAISE EXCEPTION 'ck_quality_lot_inspection_hold: the decision names an ACTIVE hold of this lot'
                USING ERRCODE = 'check_violation';
        END IF;
        IF public.phase08_lot_critical_seen(NEW.material_lot_id) AND NOT public.phase08_case_covers(NEW.ncr_id, NULL, NEW.material_lot_id) THEN
            RAISE EXCEPTION 'ck_quality_lot_inspection_case: after a critical defect the decision names an open case of this lot (DEC-153)'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.status = 'CANCELLED' AND l.quality_status <> 'REJECTED' AND EXISTS (SELECT 1 FROM public.quality_lot_defect WHERE inspection_id = NEW.id AND severity = 'CRITICAL') THEN
        RAISE EXCEPTION 'ck_quality_lot_inspection_critical_stays: an inspection that found a critical defect is not cancelled before the lot is rejected (DEC-149)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_lot_inspection_guard BEFORE INSERT OR UPDATE ON public.quality_lot_inspection
    FOR EACH ROW EXECUTE FUNCTION phase08_lot_inspection_guard();

-- at commit: PHASE_06 has done what the decision says
CREATE FUNCTION phase08_lot_inspection_complete() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    hold_now text;
BEGIN
    IF NEW.status <> 'DECIDED' OR NEW.disposition = 'KEEP_ON_HOLD' THEN
        RETURN NULL;
    END IF;
    SELECT status INTO hold_now FROM public.warehouse_quality_hold WHERE id = NEW.quality_hold_id;
    IF hold_now IS DISTINCT FROM (CASE NEW.disposition WHEN 'RELEASE' THEN 'RELEASED' ELSE 'LOT_REJECTED' END) THEN
        RAISE EXCEPTION 'ck_quality_lot_inspection_carried_out: the hold follows the decision in the same transaction (it is %)', hold_now
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$fn$;
CREATE CONSTRAINT TRIGGER trg_quality_lot_inspection_complete AFTER INSERT OR UPDATE ON public.quality_lot_inspection
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION phase08_lot_inspection_complete();

CREATE FUNCTION phase08_lot_measurement_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    i record;
    c record;
    judged text;
BEGIN
    SELECT status, spec_revision_id INTO i FROM public.quality_lot_inspection WHERE id = NEW.inspection_id FOR SHARE;
    IF i.status IS DISTINCT FROM 'DRAFT' THEN
        RAISE EXCEPTION 'ck_quality_lot_measurement_draft_only: values are recorded while the inspection is DRAFT (it is %)', i.status
            USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO c FROM public.quality_spec_characteristic WHERE id = NEW.characteristic_id AND spec_revision_id = i.spec_revision_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'ck_quality_lot_measurement_characteristic: the characteristic belongs to the standard of the inspection'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (c.kind = 'MEASURED') <> (NEW.value IS NOT NULL) OR NEW.uom IS DISTINCT FROM c.uom THEN
        RAISE EXCEPTION 'ck_quality_lot_measurement_kind_unit: a % characteristic in % gets that kind of result in that unit', c.kind, c.uom
            USING ERRCODE = 'check_violation';
    END IF;
    judged := CASE WHEN c.kind = 'VISUAL' THEN CASE NEW.visual_result WHEN 'CONFORMING' THEN 'WITHIN' ELSE 'OUTSIDE' END
                   WHEN c.lower IS NULL AND c.upper IS NULL THEN 'NOT_JUDGED'
                   WHEN NEW.value < c.lower OR NEW.value > c.upper THEN 'OUTSIDE' ELSE 'WITHIN' END;
    -- NOT_JUDGED only where the standard gives no limit (REV-1297)
    IF NEW.judgement <> judged THEN
        RAISE EXCEPTION 'ck_quality_lot_measurement_judgement: the judgement follows the limits of the standard (%)', judged
            USING ERRCODE = 'check_violation';
    END IF;
    IF (NEW.instrument_calibration = 'NOT_REQUIRED' AND c.instrument_required) OR (
        NEW.instrument_calibration NOT IN ('NOT_REQUIRED', 'NOT_VERIFIED') AND NEW.instrument_calibration <>
            public.phase08_calibration_state(NEW.instrument_id, (statement_timestamp() AT TIME ZONE 'Asia/Tehran')::date)) THEN
        RAISE EXCEPTION 'ck_quality_lot_measurement_calibration_true: the calibration state is the one of the register, or NOT_VERIFIED (P08-INV-14)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.supersedes_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_lot_measurement WHERE id = NEW.supersedes_id AND inspection_id = NEW.inspection_id
           AND characteristic_id = NEW.characteristic_id AND sample_no = NEW.sample_no) THEN
        RAISE EXCEPTION 'ck_quality_lot_measurement_supersedes_same: a value replaces one of the same inspection, characteristic and piece'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_lot_measurement_guard BEFORE INSERT ON public.quality_lot_measurement
    FOR EACH ROW EXECUTE FUNCTION phase08_lot_measurement_guard();

CREATE FUNCTION phase08_lot_defect_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.quality_lot_inspection WHERE id = NEW.inspection_id AND status = 'DRAFT' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_quality_lot_defect_draft_only: defects are recorded while the inspection is DRAFT'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.quality_defect
                    WHERE id = NEW.defect_id AND status = 'APPROVED' AND applies_to IN ('MATERIAL', 'BOTH') AND severity = NEW.severity) THEN
        RAISE EXCEPTION 'ck_quality_lot_defect_code: an APPROVED defect code for materials, with its own severity (N8-2)'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.supersedes_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_lot_defect WHERE id = NEW.supersedes_id AND inspection_id = NEW.inspection_id) THEN
        RAISE EXCEPTION 'ck_quality_lot_defect_supersedes_same: a row replaces one of the same inspection'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_lot_defect_guard BEFORE INSERT ON public.quality_lot_defect
    FOR EACH ROW EXECUTE FUNCTION phase08_lot_defect_guard();

CREATE FUNCTION phase08_lot_evidence_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.quality_lot_inspection WHERE id = NEW.inspection_id AND status = 'DRAFT' FOR SHARE) THEN
        RAISE EXCEPTION 'ck_quality_lot_evidence_draft_only: files are added to an inspection while it is DRAFT'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.lot_defect_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.quality_lot_defect WHERE id = NEW.lot_defect_id AND inspection_id = NEW.inspection_id) THEN
        RAISE EXCEPTION 'ck_quality_lot_evidence_same_inspection: the defect belongs to the same inspection'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_quality_lot_evidence_guard BEFORE INSERT ON public.quality_lot_evidence
    FOR EACH ROW EXECUTE FUNCTION phase08_lot_evidence_guard();

-- ------------------------------------------------------------------------------------------ PHASE_06 tables (DEC-151)
CREATE FUNCTION phase08_quality_hold_inspected() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    why text;
BEGIN
    PERFORM 1 FROM public.warehouse_material_lot WHERE id = NEW.lot_id FOR NO KEY UPDATE;
    why := public.phase08_lot_release_refusal(NEW.lot_id, NEW.id, NEW.released_by_id, true);
    IF why IS NOT NULL THEN
        RAISE EXCEPTION 'ck_warehouse_quality_hold_inspected: no release without a decided inspection of this lot that allows it (%)', why
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_quality_hold_p08_inspected BEFORE UPDATE ON public.warehouse_quality_hold
    FOR EACH ROW WHEN (OLD.status = 'ACTIVE' AND NEW.status = 'RELEASED') EXECUTE FUNCTION phase08_quality_hold_inspected();

CREATE FUNCTION phase08_quality_hold_case() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    i record;
BEGIN
    PERFORM 1 FROM public.warehouse_material_lot WHERE id = NEW.lot_id FOR NO KEY UPDATE;
    SELECT id, status INTO i FROM public.quality_lot_inspection
     WHERE material_lot_id = NEW.lot_id AND status <> 'CANCELLED' ORDER BY sequence_no DESC LIMIT 1;
    IF i.status = 'SUBMITTED' OR (i.status = 'DRAFT' AND public.phase08_lot_quantity(NEW.lot_id) > 0) THEN
        RAISE EXCEPTION 'ck_warehouse_quality_hold_inspection_waits: an inspection of this lot is open (%); its decision ends the hold', i.status
            USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_worked_on_lot_inspection(i.id, NEW.released_by_id) THEN
        RAISE EXCEPTION 'ck_warehouse_quality_hold_rejected_by_other: who worked on the newest inspection of the lot does not reject it'
            USING ERRCODE = 'check_violation';
    END IF;
    IF public.phase08_lot_critical_seen(NEW.lot_id) AND NOT EXISTS (
        SELECT 1 FROM public.quality_ncr WHERE material_lot_id = NEW.lot_id AND state <> 'CLOSED') THEN
        RAISE EXCEPTION 'ck_warehouse_quality_hold_case: after a critical defect a lot is rejected only with an open case of this lot (DEC-153)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_quality_hold_p08_case BEFORE UPDATE ON public.warehouse_quality_hold
    FOR EACH ROW WHEN (OLD.status = 'ACTIVE' AND NEW.status = 'LOT_REJECTED') EXECUTE FUNCTION phase08_quality_hold_case();

CREATE FUNCTION phase08_material_lot_inspected() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    why text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.parent_lot_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM public.warehouse_material_lot WHERE id = NEW.parent_lot_id AND quality_status = 'RELEASED' FOR SHARE) THEN
            RAISE EXCEPTION 'ck_warehouse_material_lot_remnant_of_released: a remnant starts RELEASED only when its parent lot is'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.quality_status <> 'RELEASED' THEN
        IF EXISTS (SELECT 1 FROM public.warehouse_quality_hold WHERE lot_id = NEW.id AND status = 'LOT_REJECTED') THEN
            RAISE EXCEPTION 'ck_warehouse_material_lot_rejected_hold: a hold of this lot ended with its rejection'
                USING ERRCODE = 'check_violation';
        END IF;
        why := public.phase08_lot_release_refusal(NEW.id, NULL, NEW.updated_by_id, true);
        IF why IS NOT NULL THEN
            RAISE EXCEPTION 'ck_warehouse_material_lot_inspected: no release without a decided inspection of this lot that allows it (%)', why
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_warehouse_material_lot_p08_inspected BEFORE INSERT OR UPDATE ON public.warehouse_material_lot
    FOR EACH ROW WHEN (NEW.quality_status = 'RELEASED') EXECUTE FUNCTION phase08_material_lot_inspected();
"""


def _reverse_functions() -> str:
    """Every trigger and function of FUNCTIONS_SQL, dropped in the opposite order."""
    drops = []
    for line in FUNCTIONS_SQL.splitlines():
        words = line.split()
        if line.startswith("CREATE FUNCTION"):
            name = words[2].split("(")[0]
            args = line.split("(", 1)[1].split(")")[0]
            types = [a.split()[1] for a in args.split(", ") if a and not a.startswith("OUT ")]
            drops.append(f"DROP FUNCTION IF EXISTS {name}({', '.join(types)});")
        elif line.startswith(("CREATE TRIGGER", "CREATE CONSTRAINT TRIGGER")):
            name = words[words.index("TRIGGER") + 1]
            drops.append(f"DROP TRIGGER IF EXISTS {name} ON {words[words.index('ON') + 1]};")
    return "\n".join(reversed(drops))


def rename_forward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(LOT_TABLES)])
        for conname, table, contype, cols, _comment in cur.fetchall():
            if conname.startswith(("fk_", "uq_")):
                continue
            new = _p04._conventional("fk" if contype == "f" else "uq", table, list(cols))
            cur.execute(
                f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(new)}"
            )
            cur.execute(
                f"COMMENT ON CONSTRAINT {_p04._q(new)} ON public.{_p04._q(table)} "
                f"IS {_p04._lit(_p04.COMMENT_PREFIX + conname)}"
            )


def rename_backward(apps: Any, schema_editor: Any) -> None:
    with schema_editor.connection.cursor() as cur:
        cur.execute(_p04.CONSTRAINTS_SQL, [list(LOT_TABLES)])
        for conname, table, _contype, _cols, comment in cur.fetchall():
            if comment and comment.startswith(_p04.COMMENT_PREFIX):
                old = comment.removeprefix(_p04.COMMENT_PREFIX)
                cur.execute(f"COMMENT ON CONSTRAINT {_p04._q(conname)} ON public.{_p04._q(table)} IS NULL")
                cur.execute(
                    f"ALTER TABLE public.{_p04._q(table)} RENAME CONSTRAINT {_p04._q(conname)} TO {_p04._q(old)}"
                )


def forward(apps: Any, schema_editor: Any) -> None:
    """Nothing to seed."""


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of a rollback: refused while any inspection exists (its rows belong to it)."""
    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM public.quality_lot_inspection)")
        if cur.fetchone()[0]:
            raise RuntimeError(
                "PHASE08_LOT_INSPECTION_ROLLBACK_REFUSED: quality_lot_inspection holds rows (reversing would drop them)"
            )


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0806_phase08_product_quality_rollback_guard"),
    ]

    operations = [
        migrations.CreateModel(
            name="QualityLotInspection",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "updated_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                ("row_version", models.BigIntegerField(db_default=1)),
                (
                    "content_editors",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.UUIDField(),
                        db_default=models.Value(
                            [],
                            django.contrib.postgres.fields.ArrayField(
                                base_field=models.UUIDField(), size=None
                            ),
                        ),
                        size=None,
                    ),
                ),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("inspection_no", models.CharField(max_length=32)),
                ("sequence_no", models.IntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Being recorded"),
                            ("SUBMITTED", "Finished by the inspector (content frozen)"),
                            ("DECIDED", "Decided by another person"),
                            ("CANCELLED", "Cancelled with a reason"),
                        ],
                        db_default="DRAFT",
                        max_length=10,
                    ),
                ),
                (
                    "inspected_quantity",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                (
                    "lot_quantity",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                (
                    "covered_holds",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.UUIDField(), blank=True, null=True, size=None
                    ),
                ),
                ("note", models.CharField(blank=True, max_length=1000, null=True)),
                ("written_result", models.CharField(blank=True, max_length=2000, null=True)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "disposition",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("RELEASE", "Released"),
                            ("KEEP_ON_HOLD", "Stays on hold"),
                            ("REJECT_LOT", "Rejected"),
                        ],
                        max_length=12,
                        null=True,
                    ),
                ),
                (
                    "decision_note",
                    models.CharField(blank=True, max_length=500, null=True),
                ),
                (
                    "without_standard_reason",
                    models.CharField(blank=True, max_length=500, null=True),
                ),
                ("decided_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                (
                    "cancel_reason",
                    models.CharField(blank=True, max_length=500, null=True),
                ),
                (
                    "cancelled_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "decided_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "inspected_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "material_lot",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.materiallot",
                    ),
                ),
                (
                    "ncr",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityncr",
                    ),
                ),
                (
                    "quality_hold",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityhold",
                    ),
                ),
                (
                    "spec_revision",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspecrevision",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
            ],
            options={
                "db_table": "quality_lot_inspection",
                "indexes": [
                    models.Index(fields=["status", "created_at"], name="ix_qlins_list"),
                    models.Index(fields=["spec_revision"], name="ix_qlins_spec_revision"),
                    models.Index(fields=["quality_hold"], name="ix_qlins_quality_hold"),
                    models.Index(fields=["ncr"], name="ix_qlins_ncr"),
                    models.Index(fields=["inspected_by"], name="ix_qlins_inspected_by"),
                    models.Index(fields=["decided_by"], name="ix_qlins_decided_by"),
                    models.Index(fields=["cancelled_by"], name="ix_qlins_cancelled_by"),
                    models.Index(fields=["created_by"], name="ix_qlins_created_by"),
                    models.Index(fields=["updated_by"], name="ix_qlins_updated_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("inspection_no",), name="uq_quality_lot_inspection_no"),
                    models.UniqueConstraint(
                        fields=("material_lot", "sequence_no"),
                        name="uq_quality_lot_inspection_sequence",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status__in", ["DRAFT", "SUBMITTED"])),
                        fields=("material_lot",),
                        name="uq_quality_lot_inspection_one_open",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("inspection_no", ""), _negated=True),
                            (
                                "inspection_no",
                                django.db.models.functions.text.Trim("inspection_no"),
                            ),
                        ),
                        name="ck_quality_lot_inspection_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("created_by__isnull", False)),
                        name="ck_quality_lot_inspection_starter",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("sequence_no__gte", 1)),
                        name="ck_quality_lot_inspection_sequence_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["DRAFT", "SUBMITTED", "DECIDED", "CANCELLED"])),
                        name="ck_quality_lot_inspection_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("inspected_quantity__isnull", True),
                            ("inspected_quantity__gt", 0),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_inspected_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("note__isnull", True),
                            models.Q(
                                models.Q(("note", ""), _negated=True),
                                ("note", django.db.models.functions.text.Trim("note")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status__in", ["CANCELLED", "DRAFT"]),
                                ("covered_holds__isnull", True),
                                ("inspected_by__isnull", True),
                                ("lot_quantity__isnull", True),
                                ("submitted_at__isnull", True),
                            ),
                            models.Q(
                                ("status__in", ["SUBMITTED", "DECIDED"]),
                                ("covered_holds__isnull", False),
                                ("inspected_by__isnull", False),
                                ("inspected_quantity__isnull", False),
                                ("lot_quantity__isnull", False),
                                ("submitted_at__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_submitted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                models.Q(
                                    ("spec_revision__isnull", False),
                                    ("status__in", ["DRAFT", "CANCELLED"]),
                                    _connector="OR",
                                ),
                                ("written_result__isnull", True),
                            ),
                            models.Q(
                                ("spec_revision__isnull", True),
                                ("status__in", ["SUBMITTED", "DECIDED"]),
                                ("written_result__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_written_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("written_result__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("written_result"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("written_result"),
                                    2000,
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_written_result_text",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("spec_revision__isnull", True),
                                ("disposition__isnull", False),
                                ("without_standard_reason__isnull", False),
                                ("disposition", "RELEASE"),
                            ),
                            models.Q(
                                ("without_standard_reason__isnull", True),
                                models.Q(
                                    ("spec_revision__isnull", False),
                                    ("disposition__isnull", True),
                                    models.Q(("disposition", "RELEASE"), _negated=True),
                                    _connector="OR",
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_without_standard",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("without_standard_reason__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("without_standard_reason"),
                                    3,
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("without_standard_reason"),
                                    500,
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_without_standard_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "DECIDED"),
                                ("decided_at__isnull", False),
                                ("decided_by__isnull", False),
                                ("decision_note__isnull", False),
                                ("disposition__isnull", False),
                                ("quality_hold__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status", "DECIDED"), _negated=True),
                                ("decided_at__isnull", True),
                                ("decided_by__isnull", True),
                                ("decision_note__isnull", True),
                                ("disposition__isnull", True),
                                ("quality_hold__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_decided",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("disposition__isnull", True),
                            ("disposition__in", ["RELEASE", "KEEP_ON_HOLD", "REJECT_LOT"]),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_disposition",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("ncr__isnull", True), ("status", "DECIDED"), _connector="OR"),
                        name="ck_quality_lot_inspection_ncr",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decision_note__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("decision_note"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("decision_note"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_decision_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("decided_by__isnull", True),
                            models.Q(("decided_by", models.F("inspected_by")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_decided_by_other",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("status", "CANCELLED"),
                                ("cancel_reason__isnull", False),
                                ("cancelled_at__isnull", False),
                                ("cancelled_by__isnull", False),
                            ),
                            models.Q(
                                models.Q(("status", "CANCELLED"), _negated=True),
                                ("cancel_reason__isnull", True),
                                ("cancelled_at__isnull", True),
                                ("cancelled_by__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_cancelled",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("cancel_reason__isnull", True),
                            models.Q(
                                django.db.models.lookups.GreaterThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 3
                                ),
                                django.db.models.lookups.LessThanOrEqual(
                                    django.db.models.functions.text.Length("cancel_reason"), 500
                                ),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_inspection_cancel_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("row_version__gte", 1)),
                        name="ck_quality_lot_inspection_row_version_pos",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityLotDefect",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "severity",
                    models.CharField(
                        choices=[
                            ("CRITICAL", "Critical"),
                            ("MAJOR", "Major"),
                            ("MINOR", "Minor"),
                        ],
                        max_length=8,
                    ),
                ),
                ("quantity", models.DecimalField(decimal_places=6, max_digits=24)),
                ("note", models.CharField(blank=True, max_length=1000, null=True)),
                (
                    "recorded_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "defect",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitydefect",
                    ),
                ),
                (
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "supersedes",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitylotdefect",
                    ),
                ),
            ],
            options={
                "db_table": "quality_lot_defect",
                "indexes": [
                    models.Index(fields=["defect"], name="ix_qldef_defect"),
                    models.Index(fields=["recorded_by"], name="ix_qldef_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("supersedes",), name="uq_quality_lot_defect_one_successor"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("severity__in", ["CRITICAL", "MAJOR", "MINOR"])),
                        name="ck_quality_lot_defect_severity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("quantity__gt", 0)),
                        name="ck_quality_lot_defect_quantity",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("note__isnull", True),
                            models.Q(
                                models.Q(("note", ""), _negated=True),
                                ("note", django.db.models.functions.text.Trim("note")),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_defect_note",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("supersedes__isnull", True),
                            models.Q(("supersedes", models.F("id")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_defect_not_itself",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="qualitylotdefect",
            name="inspection",
            field=models.ForeignKey(
                db_index=False,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="platform_core.qualitylotinspection",
            ),
        ),
        migrations.AddIndex(
            model_name="qualitylotdefect",
            index=models.Index(fields=["inspection"], name="ix_qldef_inspection"),
        ),
        migrations.CreateModel(
            name="QualityLotEvidence",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "added_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "added_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "document_revision",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.documentrevision",
                    ),
                ),
                (
                    "lot_defect",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitylotdefect",
                    ),
                ),
                (
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitylotinspection",
                    ),
                ),
            ],
            options={
                "db_table": "quality_lot_evidence",
                "indexes": [
                    models.Index(fields=["lot_defect"], name="ix_qlevi_lot_defect"),
                    models.Index(fields=["document_revision"], name="ix_qlevi_document_revision"),
                    models.Index(fields=["added_by"], name="ix_qlevi_added_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("inspection", "lot_defect", "document_revision"),
                        name="uq_quality_lot_evidence_document",
                        nulls_distinct=False,
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="QualityLotMeasurement",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("sample_no", models.IntegerField()),
                (
                    "value",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=24, null=True),
                ),
                (
                    "visual_result",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("CONFORMING", "Conforming"),
                            ("NON_CONFORMING", "Not conforming"),
                        ],
                        max_length=16,
                        null=True,
                    ),
                ),
                ("uom", models.CharField(blank=True, max_length=16, null=True)),
                (
                    "instrument_calibration",
                    models.CharField(
                        choices=[
                            ("VALID", "Valid"),
                            ("EXPIRED", "Expired"),
                            ("NEVER_CALIBRATED", "Never calibrated"),
                            ("FAILED", "Failed"),
                            ("NOT_VERIFIED", "Not checked"),
                            ("NOT_REQUIRED", "No instrument needed"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "judgement",
                    models.CharField(
                        choices=[
                            ("WITHIN", "Within the limits"),
                            ("OUTSIDE", "Outside the limits"),
                            ("NOT_JUDGED", "Not judged"),
                        ],
                        max_length=12,
                    ),
                ),
                (
                    "recorded_at",
                    models.DateTimeField(db_default=django.db.models.functions.datetime.Now()),
                ),
                (
                    "characteristic",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualityspeccharacteristic",
                    ),
                ),
                (
                    "inspection",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitylotinspection",
                    ),
                ),
                (
                    "instrument",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.measuringinstrument",
                    ),
                ),
                (
                    "recorded_by",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.user",
                    ),
                ),
                (
                    "supersedes",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="platform_core.qualitylotmeasurement",
                    ),
                ),
            ],
            options={
                "db_table": "quality_lot_measurement",
                "indexes": [
                    models.Index(fields=["characteristic"], name="ix_qlmea_characteristic"),
                    models.Index(fields=["instrument"], name="ix_qlmea_instrument"),
                    models.Index(fields=["recorded_by"], name="ix_qlmea_recorded_by"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("supersedes__isnull", True)),
                        fields=("inspection", "characteristic", "sample_no"),
                        name="uq_quality_lot_measurement_first",
                    ),
                    models.UniqueConstraint(
                        fields=("supersedes",), name="uq_quality_lot_measurement_one_successor"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("sample_no__gte", 1)),
                        name="ck_quality_lot_measurement_sample_no",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("value__isnull", False), ("visual_result__isnull", True)),
                            models.Q(("value__isnull", True), ("visual_result__isnull", False)),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_measurement_one_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("visual_result__isnull", True),
                            ("visual_result__in", ["CONFORMING", "NON_CONFORMING"]),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_measurement_visual_result",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "instrument_calibration__in",
                                [
                                    "VALID",
                                    "EXPIRED",
                                    "NEVER_CALIBRATED",
                                    "FAILED",
                                    "NOT_VERIFIED",
                                    "NOT_REQUIRED",
                                ],
                            )
                        ),
                        name="ck_quality_lot_measurement_instrument_calibration",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("judgement__in", ["WITHIN", "OUTSIDE", "NOT_JUDGED"])),
                        name="ck_quality_lot_measurement_judgement",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("instrument_calibration", "NOT_VERIFIED"),
                            models.Q(
                                ("instrument_calibration", "NOT_REQUIRED"),
                                ("instrument__isnull", True),
                            ),
                            models.Q(
                                models.Q(("instrument_calibration", "NOT_REQUIRED"), _negated=True),
                                ("instrument__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_measurement_calibration_named",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("supersedes__isnull", True),
                            models.Q(("supersedes", models.F("id")), _negated=True),
                            _connector="OR",
                        ),
                        name="ck_quality_lot_measurement_not_itself",
                    ),
                ],
            },
        ),
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=_reverse_functions()),
        migrations.RunSQL(sql=GENERIC_FWD, reverse_sql=GENERIC_REV),
        migrations.RunPython(rename_forward, rename_backward),
        migrations.RunPython(forward, refuse_while_used),
    ]
