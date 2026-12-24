"""Used for the mutation log of 08.3e: mutation.py <copy of the repository> <existing test database> [pattern].
Weakens one rule of this step in the COPY, or in the functions of the test database (0805 / 0807, put back after each
run); the named test files must fail."""

# ruff: noqa: E501, S603
import os
import re
import subprocess
import sys
from pathlib import Path

import psycopg

root = Path(sys.argv[1]).resolve() / "backend"
core = root / "platform_core"
only = sys.argv[3] if len(sys.argv) > 3 else ""
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2]}
G5 = "migrations/0805_phase08_product_quality_guards.py"
G7 = "migrations/0807_phase08_incoming_inspection.py"
LOTS, RET, PROD = "quality/services/lots.py", "quality/services/returns.py", "production/interfaces.py"
L = "test_phase08_lot_inspection.py test_phase08_ncr_required.py"
R = "test_phase08_product_engine_returns.py test_phase08_product_schema.py"
MUTANTS = [
    (
        "hold page: an open inspection does not stop it (REV-1350)",
        LOTS,
        "        if newest is not None and newest.status in OPEN:\n",
        "        if False:\n",
        L,
    ),
    (
        "hold page: any draft of an empty lot, also for a release",
        LOTS,
        "empty = rejects and newest",
        "empty = newest",
        L,
    ),
    ("hold page: a draft of a lot that is not empty (REV-1355)", LOTS, " and _empty(material_lot_id)", "", L),
    (
        "hold page: an empty lot is never rejected past its draft (REV-1355)",
        LOTS,
        "            if not empty:\n",
        "            if True:\n",
        L,
    ),
    (
        "hold page: the inspector rejects (REV-1354)",
        LOTS,
        "if rejects and newest is not None and _worked_on(",
        "if False and _worked_on(",
        L,
    ),
    (
        "hold page: no open case is asked",
        LOTS,
        "if why is None and _critical_seen(",
        "if False and _critical_seen(",
        L,
    ),
    (
        "cancel: a critical draft of a rejected lot stays for ever",
        LOTS,
        'if lot.quality_status != "REJECTED" and critical',
        "if critical",
        L,
    ),
    (
        "text: an interim rule in the name of the employer (REV-1356)",
        LOTS,
        '"interim rule: the inspection does not cover',
        '"DEC-151: the inspection does not cover',
        L,
    ),
    (
        "DEC-156: no written result is asked",
        LOTS,
        "        return inputs.text(value, field, high, low=3)\n",
        "        return inputs.optional_text(value, field, high, low=3)\n",
        L,
    ),
    (
        "DEC-156: a text beside a standard is accepted",
        LOTS,
        '    if value is not None:\n        refuse(R8.INVALID, field=field, detail="only for an',
        '    if False:\n        refuse(R8.INVALID, field=field, detail="only for an',
        L,
    ),
    (
        "DEC-156: a reason without a release",
        LOTS,
        "        elif without_standard_reason is not None:\n",
        "        elif False:\n",
        L,
    ),
    (
        "return: more than shipped (engine)",
        RET,
        "        if left[p.record_id] < 0:\n",
        "        if False:\n",
        R,
    ),
    ("return: the list may miss", RET, "    if own_reference != (shipped is None):\n", "    if False:\n", R),
    (
        "return: a record of another return is listed",
        RET,
        "            if not set(shipped) <= {",
        "            if False and {",
        R,
    ),
    (
        "return: more counted than shipped (engine)",
        RET,
        "            if counted > sum(shipped.values()):\n",
        "            if False:\n",
        R,
    ),
    (
        "return: the list is not part of the content",
        RET,
        '    content["shipped_quantities"] = shipped\n',
        "",
        R,
    ),
    (
        "port: the posted quantity is not answered (REV-1357)",
        RET,
        "posted=b.issued_quantity",
        "posted=None",
        R,
    ),
    (
        "Production: the posted quantity is no limit (REV-1357)",
        PROD,
        "min(decision.qty, decision.posted)",
        "decision.qty",
        R + " test_phase07_interfaces.py",
    ),
    (
        "0807: a rejected hold and a released lot (REV-1352)",
        G7,
        "AND status = 'LOT_REJECTED') THEN",
        "AND false) THEN",
        L,
    ),
    (
        "0807: a hold is rejected past an open inspection",
        G7,
        "    IF i.status = 'SUBMITTED' OR (i.status = 'DRAFT'",
        "    IF false AND (i.status = 'DRAFT'",
        L,
    ),
    (
        "0807: the inspector rejects (REV-1354)",
        G7,
        "    IF public.phase08_worked_on_lot_inspection(i.id, NEW.released_by_id) THEN",
        "    IF false THEN",
        L,
    ),
    (
        "0807: a defect larger than the lot (REV-1358)",
        G7,
        "AND d.quantity > NEW.lot_quantity",
        "AND false",
        L,
    ),
    (
        "0807: a replaced defect counts too",
        G7,
        "d.quantity > NEW.lot_quantity\n                      AND NOT EXISTS (SELECT 1 FROM public.quality_lot_defect WHERE supersedes_id = d.id)",
        "d.quantity > NEW.lot_quantity",
        L,
    ),
    (
        "0807: a critical draft is cancelled",
        G7,
        "AND l.quality_status <> 'REJECTED' AND EXISTS (",
        "AND false AND EXISTS (",
        L,
    ),
    (
        "0807: a standard that came later is not used",
        G7,
        "        IF public.phase08_standard_of_lot(p_lot) IS NOT NULL THEN",
        "        IF false THEN",
        L,
    ),
    (
        "0807: the mark never goes away",
        G7,
        "WHERE last.spec_revision_id IS NULL AND NOT EXISTS (",
        "WHERE last.spec_revision_id IS NULL OR NOT EXISTS (",
        L,
    ),
    (
        "0807: a remnant has no mark",
        G7,
        "FROM public.warehouse_material_lot l JOIN up ON l.id = up.parent\n",
        "FROM public.warehouse_material_lot l JOIN up ON l.id = up.parent WHERE false\n",
        L,
    ),
    (
        "0805: more than shipped",
        G5,
        "    IF d.shipped_quantities IS NOT NULL AND NEW.quantity + (",
        "    IF false AND NEW.quantity + (",
        R,
    ),
    (
        "0805: only one part is compared",
        G5,
        "WHERE return_disposition_id = d.id AND original_release_record_id = NEW.original_release_record_id)\n        > coalesce",
        "WHERE false)\n        > coalesce",
        R,
    ),
    (
        "0805: any list is accepted",
        G5,
        "THEN e.value::int > r.quantity ELSE true END",
        "THEN false ELSE false END",
        R,
    ),
    (
        "0805: more counted than shipped",
        G5,
        "        IF NEW.counted_quantity > (SELECT coalesce(sum(e.value::int), 0)",
        "        IF false AND 0 > (SELECT coalesce(sum(e.value::int), 0)",
        R,
    ),
]


def function_around(text: str, at: int) -> str:
    start = text.rindex("CREATE FUNCTION ", 0, at)
    end = text.index("$fn$;", at) + len("$fn$;")
    return text[start:end].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)


def apply(sql: str) -> None:
    with psycopg.connect(dbname=sys.argv[2], autocommit=True) as db:
        db.execute(sql)  # type: ignore[arg-type]


def test(files: str) -> "subprocess.CompletedProcess[str]":
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "--reuse-db",
        "-q",
        "-x",
        "--tb=no",
        "--show-capture=no",
        "-p",
        "no:cacheprovider",
    ]
    return subprocess.run(
        [*cmd, *(f"platform_core/tests/{f}" for f in files.split())],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


survived = 0
for name, file, old, new, files in [("nothing weakened", LOTS, "", "", f"{L} {R}"), *MUTANTS]:
    if not re.search(only, name):
        continue
    path = core / file
    text = path.read_text(encoding="utf-8")
    if old and text.count(old) != 1:
        raise SystemExit(f"{name}: the text occurs {text.count(old)} times")
    in_db = file in (G5, G7)
    right = function_around(text, text.index(old)) if in_db else ""
    try:
        if in_db:
            apply(right.replace(old, new))
        else:
            path.write_text(text.replace(old, new) if old else text, encoding="utf-8")
        r = test(files)
    finally:
        if in_db:
            apply(right)
        else:
            path.write_text(text, encoding="utf-8")
    killed = r.returncode == 1
    survived += bool(old) and not killed
    last = [ln for ln in r.stdout.strip().splitlines() if ln.startswith("FAILED") or " in " in ln]
    print(
        f"{'KILLED' if killed else 'passed'}  {name}: {' | '.join(x.replace('platform_core/tests/', '')[:120] for x in last[-2:])}",
        flush=True,
    )
print(f"{survived} survived")
