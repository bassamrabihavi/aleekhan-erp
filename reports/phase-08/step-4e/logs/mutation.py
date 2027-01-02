# ruff: noqa
"""Mutation check of 08.4e: one weakened rule at a time in a copy of the tree (argument 1; argument 2: a word in its name); a test must FAIL for each
(an ERROR alone would be a broken mutation). Needs PG* and ALEEKHAN_TEST_DB_NAME of a throw-away cluster."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "backend"
M7 = "platform_core/migrations/0807_phase08_incoming_inspection.py"
M9 = "platform_core/migrations/0809_phase08_count_raises_released_lot.py"
STD, COUNT = "platform_core/quality/services/standards.py", "test_phase08_count_raises_lot.py"
MUTATIONS = [
    (
        "parents do not count",
        M7,
        "JOIN up ON l.id = up.parent\n    )\n    SELECT EXISTS (SELECT 1 FROM up WHERE",
        "JOIN up ON l.id = up.parent AND false\n    )\n    SELECT EXISTS (SELECT 1 FROM up WHERE",
        COUNT,
    ),
    (
        "only the direct parent counts",
        M7,
        "SELECT l.id, l.parent_lot_id, l.quality_status FROM",
        "SELECT l.id, NULL::uuid, l.quality_status FROM",
        COUNT,
    ),
    (
        "the release looks at the lot alone",
        M7,
        "IF NOT public.phase08_lot_under_inspection(p_lot) THEN",
        "IF (SELECT parent_lot_id FROM public.warehouse_material_lot WHERE id = p_lot) IS NOT NULL OR NOT public.phase08_lot_under_inspection(p_lot) THEN",
        COUNT,
    ),
    ("every lot is held", M9, "       AND public.phase08_lot_under_inspection(l.id)\n", "", COUNT),
    (
        "standard of another kind of product",
        STD,
        "scope = Q(spec__product_class__isnull=True) | Q(spec__product_class_id=kind)\n    return",
        "scope = Q()\n    return",
        "test_phase08_product_engine.py",
    ),
    (
        "standard of another customer",
        STD,
        "_in_force(scope, spec__customer_id=serial.customer_id, spec__subject",
        "_in_force(scope, spec__subject",
        "test_phase08_product_engine.py",
    ),
    (
        "the count holds nothing",
        "platform_core/warehouse/postings.py",
        "            holds.hold_raised_lots(uow, caller, c.pk)\n",
        "",
        "test_api_phase08_products.py -k over_http",
    ),
]


def main() -> int:
    bad = 0
    for name, file, old, new, test in MUTATIONS:
        if len(sys.argv) > 2 and sys.argv[2] not in name:
            continue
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
                    *f"platform_core/tests/{test}".split(),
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
