"""PHASE_06 / 06.6 (PHASE_08 thread request): a decision on an import-profile revision changes only the decision.

0052 freezes the content of an ``integration_import_profile_revision`` once it has left PROPOSED
(``trg_integration_import_profile_revision_d_frozen`` -> ``phase03_frozen_content``). That trigger looks at the OLD
state only, so a single UPDATE that moves a PROPOSED revision to APPROVED (or REJECTED) and at the same time
rewrites ``sheet_name`` / ``header_row`` / ``header_mappings`` / ``unit_declarations`` / ``change_reason`` passed:
the approver could approve content nobody proposed. ``decide_profile_revision`` never does this; the guard makes
the database refuse it for every writer.

New trigger ``trg_integration_import_profile_revision_d_decision_only`` (BEFORE UPDATE, fires after the 0052
``c_lifecycle`` and before ``d_frozen`` by name): when ``status`` changes, every column other than ``status``,
``decided_by_id``, ``decided_at``, ``decision_reason``, ``updated_at``, ``updated_by_id`` and ``row_version`` must
stay the same, else ``ck_integration_import_profile_revision_decision_only`` (restrict_violation). Edits of a
PROPOSED revision without a status change stay allowed (0052 rule unchanged).

Reverse drops the trigger and its function (no data, no schema change); it restores the 0052 behaviour exactly.
"""

from django.db import migrations

DECISION_COLUMNS = (
    "status",
    "decided_by_id",
    "decided_at",
    "decision_reason",
    "updated_at",
    "updated_by_id",
    "row_version",
)

FORWARD = f"""
CREATE FUNCTION phase06_profile_revision_decision_only() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    decision_cols text[] := ARRAY[{", ".join(f"'{c}'" for c in DECISION_COLUMNS)}];
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status
       AND (to_jsonb(NEW) - decision_cols) IS DISTINCT FROM (to_jsonb(OLD) - decision_cols) THEN
        RAISE EXCEPTION 'ck_integration_import_profile_revision_decision_only: a status change of an import-profile revision changes only the decision (status, decided_by, decided_at, decision_reason), never its content'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER trg_integration_import_profile_revision_d_decision_only BEFORE UPDATE
    ON public.integration_import_profile_revision
    FOR EACH ROW EXECUTE FUNCTION phase06_profile_revision_decision_only();
"""

REVERSE = """
DROP TRIGGER IF EXISTS trg_integration_import_profile_revision_d_decision_only
    ON public.integration_import_profile_revision;
DROP FUNCTION IF EXISTS phase06_profile_revision_decision_only();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0058_phase06_integration"),
    ]

    operations = [migrations.RunSQL(sql=FORWARD, reverse_sql=REVERSE)]
