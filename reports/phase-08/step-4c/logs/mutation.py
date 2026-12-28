# ruff: noqa
"""Mutation check of 08.4c: one weakened rule at a time in a copy of the tree (argument 1); a test must FAIL for each
(an ERROR alone would be a broken mutation). Needs PG* and ALEEKHAN_TEST_DB_NAME of a throw-away cluster."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "backend"
M9 = "platform_core/migrations/0809_phase08_count_raises_released_lot.py"
COUNT, API = "test_phase08_count_raises_lot.py", "test_api_phase08_products.py"
ENG, RET = "test_phase08_product_engine.py", "test_phase08_product_engine_returns.py"
MUTATIONS = [
    (
        "places are not added up",
        M9,
        "HAVING sum(CASE e.kind WHEN 'COUNT_ADJUSTMENT_IN' THEN e.qty ELSE -e.qty END) > 0",
        "HAVING bool_or(e.kind = 'COUNT_ADJUSTMENT_IN')",
        COUNT,
    ),
    (
        "a lowering count holds too",
        M9,
        "THEN e.qty ELSE -e.qty END) > 0",
        "THEN e.qty ELSE -e.qty END) <> 0",
        COUNT,
    ),
    ("quarantine of the past forgotten", M9, "kind = 'INCOMING_QUARANTINE'", "kind = 'NONE'", COUNT),
    (
        "interim rule 7 ignored",
        M9,
        "AND (EXISTS (SELECT 1 FROM public.warehouse_quality_hold",
        "AND (true OR EXISTS (SELECT 1 FROM public.warehouse_quality_hold",
        COUNT,
    ),
    (
        "inspections of the past forgotten",
        M9,
        "WHERE material_lot_id = l.id AND status <> 'CANCELLED'",
        "WHERE false",
        COUNT,
    ),
    ("database trigger silent", M9, "    IF NEW.lot_id IN (", "    IF false AND NEW.lot_id IN (", COUNT),
    (
        "count approval forgets the hold",
        "platform_core/warehouse/postings.py",
        "            holds.hold_raised_lots(uow, caller, c.pk)\n        record6(",
        "        record6(",
        COUNT,
    ),
    (
        "opening count forgets the hold",
        "platform_core/warehouse/postings.py",
        "        holds.hold_raised_lots(uow, caller, c.pk)\n        out_lots",
        "        out_lots",
        COUNT,
    ),
    (
        "Quality not connected is ignored",
        "platform_core/warehouse/holds.py",
        '        refuse(R6.LOT_INSPECTION_REQUIRED, field="count", detail="Quality is not connected")',
        "        return",
        COUNT,
    ),
    (
        "reservations stay active",
        "platform_core/warehouse/holds.py",
        "suspended_at__isnull=True\n        ):",
        "suspended_at__isnull=True, pk=None\n        ):",
        COUNT,
    ),
    (
        "inspection without the standard in force",
        "platform_core/quality/services/inspections.py",
        "elif standards.product_standard_in_force(",
        "elif False and standards.product_standard_in_force(",
        ENG,
    ),
    (
        "the same for a return",
        "platform_core/quality/services/inspections.py",
        "elif standards.product_standard_in_force(",
        "elif False and standards.product_standard_in_force(",
        RET,
    ),
    (
        "an ended standard still counts",
        "platform_core/quality/services/standards.py",
        "    return _in_force(scope, spec__customer_id=serial.customer_id, spec__subject=SubjectKind.PRODUCT).exists()",
        "    return QualitySpecRevision.objects.filter(scope, spec__customer_id=serial.customer_id).exists()",
        ENG,
    ),
    (
        "files of a reversal without their decision",
        "platform_core/quality/services/files.py",
        "filter(disposition_reversal__disposition_id=record_id)",
        "filter(disposition_reversal__isnull=False)",
        API,
    ),
    (
        "files of another kind of record",
        "platform_core/api/phase08/release_views.py",
        'file_content(self, "product_hold", product_hold_id,',
        'file_content(self, "release_record", product_hold_id,',
        API,
    ),
]


def main() -> int:
    bad = 0
    for name, file, old, new, test in MUTATIONS:
        path = ROOT / file
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            print(f"BROKEN   {name}: found {text.count(old)} times", flush=True)
            bad += 1
            continue
        path.write_text(text.replace(old, new), encoding="utf-8")
        try:
            run = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "--create-db",
                    "-q",
                    "--tb=no",
                    "--show-capture=no",
                    f"platform_core/tests/{test}",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
        finally:
            path.write_text(text, encoding="utf-8")
        failed = re.findall(r"^FAILED \S+::(\S+)", run.stdout, re.M)
        print(
            f"{'DETECTED' if failed else 'SURVIVED'} {name}: {', '.join(failed[:3])} | {run.stdout.strip().splitlines()[-1]}",
            flush=True,
        )
        bad += not failed
    print(f"{len(MUTATIONS)} mutations, {bad} not detected or broken")
    return bool(bad)


sys.exit(main())
