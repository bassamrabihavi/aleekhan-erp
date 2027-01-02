"""PHASE_09 / 09.6d (WORK-AHEAD): past work of a machine that is out of use stays in the plan (REV-1951, reversible).
TEMPORARY NAME, see ``0900_phase09_dispatch_core``. INV-05-04, INV-05-17, C-179;
docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 41.

A frozen operation is copied from the COMMITTED version into every run and into the version made from it. The
guards of 0047 check its machine again each time: once the machine was RETIRED, or had fewer approved slots
than the operation used, no run could be stored any more. Both guards now let a row pass that only repeats:

* ``phase05_allocation_guard`` (run): the run took its start from a version (``base_schedule_version_id`` of its
  input snapshot, which never changes after the insert), lists the operation as frozen (``frozen``) and the new
  row has the serial, operation, machine, slot and times of the allocation there;
* ``phase05_committed_allocation_guard`` (version): the same, with the run that the version is made from.

Every other use of such a machine is refused as before, with the same message. The base version may have been
superseded in the meantime: the apply supersedes it before it writes, and an outdated run is refused there.
The repetition is only looked up for a machine that is out of use; other rows cost one indexed read more.

Reverse: both texts of 0047, byte for byte. It is **not refused** when such rows exist: the guards run on new
rows only, the stored ones stay valid and readable. New runs fail then as they did before 0910, with nothing
written, until it is applied again.
Frozen data: this file must not import application code (only the frozen texts of earlier migrations).
"""

import re
from importlib import import_module

from django.db import migrations

_p05 = import_module("platform_core.migrations.0047_phase05_db_guards")


def _text(name: str) -> str:
    """The frozen text of one function of 0047, as CREATE OR REPLACE."""
    found = re.search(rf"CREATE (FUNCTION {name}\(.*?\n\$fn\$;)", _p05.FUNCTIONS_SQL, re.DOTALL)
    if found is None:
        raise RuntimeError(f"{name} is not in 0047")
    return "CREATE OR REPLACE " + found[1]


def _replace(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise RuntimeError(f"expected once in the text of 0047: {old}")
    return text.replace(old, new)


REPEATS_SQL = """
-- Does this use of a machine only repeat a frozen one of the version that the run started from?
CREATE FUNCTION phase09_repeats_frozen_use(
    p_run uuid, p_serial uuid, p_operation uuid, p_machine uuid, p_slot integer, p_start timestamptz,
    p_end timestamptz
) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (
        SELECT 1
          FROM public.planning_scenario_run r
          JOIN public.planning_operation_instance oi
            ON oi.schedule_version_id = (r.input_snapshot ->> 'base_schedule_version_id')::uuid
           AND oi.serial_id = p_serial AND oi.opc_operation_id = p_operation
          JOIN public.planning_committed_allocation a ON a.operation_instance_id = oi.id
         WHERE r.id = p_run
           AND r.input_snapshot -> 'frozen' @> jsonb_build_array(jsonb_build_object('instance_id', oi.id::text))
           AND a.resource_kind = 'MACHINE' AND a.resource_id = p_machine AND a.slot_no = p_slot
           AND a.start_at = p_start AND a.end_at = p_end);
$fn$;

CREATE FUNCTION phase09_machine_out_of_use(p_machine uuid, p_slot integer) RETURNS boolean
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT EXISTS (SELECT 1 FROM public.maintenance_machine
                    WHERE id = p_machine AND (status = 'RETIRED' OR p_slot > coalesce(slots_approved, 1)));
$fn$;
"""
REPEATS_REVERSE_SQL = """
DROP FUNCTION phase09_repeats_frozen_use(uuid, uuid, uuid, uuid, integer, timestamptz, timestamptz);
DROP FUNCTION phase09_machine_out_of_use(uuid, integer);
"""
_CHECK = "    PERFORM public.phase05_allocation_resource_check("
_RUN = """    IF NEW.resource_kind = 'MACHINE' AND public.phase09_machine_out_of_use(NEW.resource_id, NEW.slot_no)
       AND public.phase09_repeats_frozen_use(NEW.run_id, NEW.serial_id, NEW.opc_operation_id, NEW.resource_id,
                                             NEW.slot_no, NEW.start_at, NEW.end_at) THEN
        RETURN NEW;  -- REV-1951: work that is planned already stays, also on a machine that is out of use
    END IF;
"""
_VERSION = """    IF NEW.resource_kind = 'MACHINE' AND public.phase09_machine_out_of_use(NEW.resource_id, NEW.slot_no)
       AND EXISTS (
        SELECT 1 FROM public.planning_operation_instance oi
          JOIN public.planning_schedule_version v ON v.id = oi.schedule_version_id
         WHERE oi.id = NEW.operation_instance_id
           AND public.phase09_repeats_frozen_use(v.source_run_id, oi.serial_id, oi.opc_operation_id, NEW.resource_id,
                                                 NEW.slot_no, NEW.start_at, NEW.end_at)) THEN
        RETURN NEW;  -- REV-1951: as in phase05_allocation_guard
    END IF;
"""
BEFORE = {n: _text(n) for n in ("phase05_allocation_guard", "phase05_committed_allocation_guard")}
AFTER = {
    "phase05_allocation_guard": _replace(BEFORE["phase05_allocation_guard"], _CHECK, _RUN + _CHECK),
    "phase05_committed_allocation_guard": _replace(
        BEFORE["phase05_committed_allocation_guard"], _CHECK, _VERSION + _CHECK
    ),
}


class Migration(migrations.Migration):
    dependencies = [("platform_core", "0909_phase09_delivery_status")]
    operations = [
        migrations.RunSQL(sql=REPEATS_SQL, reverse_sql=REPEATS_REVERSE_SQL),
        *(migrations.RunSQL(sql=AFTER[name], reverse_sql=BEFORE[name]) for name in BEFORE),
    ]
