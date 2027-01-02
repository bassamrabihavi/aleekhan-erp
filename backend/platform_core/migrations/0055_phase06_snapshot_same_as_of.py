"""PHASE_06 / 06.3 rework R1 (REV-0634): DEC-016 option (c) as written in control/decisions/DEC-094_PHASE06_PACKET.md
("two files with the same date are flagged") - a second Rahkaran export with the **same** ``as_of`` as the current
ACCOUNTED snapshot may be accounted (it supersedes the current one and the engine flags it, ``snapshots.
snapshot_flags`` / ``SAME_AS_OF``) instead of being refused; a strictly OLDER export is still refused
(``ck_warehouse_source_snapshot_not_older`` / SNAPSHOT_OLDER_THAN_CURRENT). Accounting stays gated by DEC-016 (409
RULE_NOT_APPROVED) in the engine, so nothing changes in production until the employer decides DEC-016.

Only the body of ``phase06_snapshot_guard()`` (0052) changes: ``as_of >= NEW.as_of`` -> ``as_of > NEW.as_of`` and
the successor check ``nx.as_of > NEW.as_of`` -> ``nx.as_of >= NEW.as_of``. Reverse restores the 0052 body
verbatim (frozen copy below; this file imports no application code). No table, column or row changes.
"""

from django.db import migrations

FORWARD_SQL = r"""
CREATE OR REPLACE FUNCTION phase06_snapshot_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    bt record;
    nx record;
BEGIN
    SELECT b.source_id, b.status, b.actor_id, s.code INTO bt
      FROM public.platform_import_batch b JOIN public.platform_integration_source s ON s.id = b.source_id
     WHERE b.id = NEW.import_batch_id FOR SHARE OF b;
    IF TG_OP = 'INSERT' THEN
        IF bt.source_id IS DISTINCT FROM NEW.source_id OR bt.code IS DISTINCT FROM 'rahkaran_excel' THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_rahkaran_batch: a snapshot is one batch of the Rahkaran stock source (rahkaran_excel)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'ACCOUNTED' AND OLD.status <> 'ACCOUNTED' THEN
        IF bt.status NOT IN ('VALIDATED', 'APPLIED') THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_batch_validated: only a snapshot of a VALIDATED batch is accounted (batch is %)', bt.status
                USING ERRCODE = 'check_violation';
        END IF;
        IF bt.actor_id IS NOT NULL AND bt.actor_id = NEW.accounted_by_id THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_accounted_not_uploader: the uploader does not account his own snapshot (maker != checker)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.warehouse_source_snapshot
                    WHERE source_id = NEW.source_id AND id <> NEW.id AND status IN ('ACCOUNTED', 'SUPERSEDED')
                      AND as_of > NEW.as_of) THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_not_older: SNAPSHOT_OLDER_THAN_CURRENT - an accounted snapshot is not older than any earlier one (same as_of allowed and flagged, DEC-016 (c))'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.status = 'SUPERSEDED' AND OLD.status <> 'SUPERSEDED' THEN
        SELECT source_id, as_of, status INTO nx FROM public.warehouse_source_snapshot WHERE id = NEW.superseded_by_id;
        IF nx.source_id IS DISTINCT FROM NEW.source_id OR nx.status <> 'STAGED' OR NOT (nx.as_of >= NEW.as_of) THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_superseded_by_newer: a snapshot is superseded by a newer or same-date STAGED snapshot of its source (accounted next)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
"""

REVERSE_SQL = r"""
CREATE OR REPLACE FUNCTION phase06_snapshot_guard() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    bt record;
    nx record;
BEGIN
    SELECT b.source_id, b.status, b.actor_id, s.code INTO bt
      FROM public.platform_import_batch b JOIN public.platform_integration_source s ON s.id = b.source_id
     WHERE b.id = NEW.import_batch_id FOR SHARE OF b;
    IF TG_OP = 'INSERT' THEN
        IF bt.source_id IS DISTINCT FROM NEW.source_id OR bt.code IS DISTINCT FROM 'rahkaran_excel' THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_rahkaran_batch: a snapshot is one batch of the Rahkaran stock source (rahkaran_excel)'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.status = 'ACCOUNTED' AND OLD.status <> 'ACCOUNTED' THEN
        IF bt.status NOT IN ('VALIDATED', 'APPLIED') THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_batch_validated: only a snapshot of a VALIDATED batch is accounted (batch is %)', bt.status
                USING ERRCODE = 'check_violation';
        END IF;
        IF bt.actor_id IS NOT NULL AND bt.actor_id = NEW.accounted_by_id THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_accounted_not_uploader: the uploader does not account his own snapshot (maker != checker)'
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM public.warehouse_source_snapshot
                    WHERE source_id = NEW.source_id AND id <> NEW.id AND status IN ('ACCOUNTED', 'SUPERSEDED')
                      AND as_of >= NEW.as_of) THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_not_older: SNAPSHOT_OLDER_THAN_CURRENT - an accounted snapshot is newer than every earlier one'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.status = 'SUPERSEDED' AND OLD.status <> 'SUPERSEDED' THEN
        SELECT source_id, as_of, status INTO nx FROM public.warehouse_source_snapshot WHERE id = NEW.superseded_by_id;
        IF nx.source_id IS DISTINCT FROM NEW.source_id OR nx.status <> 'STAGED' OR NOT (nx.as_of > NEW.as_of) THEN
            RAISE EXCEPTION 'ck_warehouse_source_snapshot_superseded_by_newer: a snapshot is superseded by a newer STAGED snapshot of its source (accounted next)'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$fn$;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0054_dec094_matrix_v60"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
