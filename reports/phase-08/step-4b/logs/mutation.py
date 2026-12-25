# ruff: noqa
# ruff: noqa: S603, S607, T201, E501
"""Mutation check of the API layer of 08.4b: one weakened rule at a time in a copy of the tree (argument 1); the tests
must fail for each. Usage: mutation.py <copy of the tree> [word in the name]; needs PG* and ALEEKHAN_TEST_DB_NAME of a throw-away cluster."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "backend"
A, S = "platform_core/api/phase08/", "platform_core/quality/services/"
MUTATIONS = [
    (
        "a hold of another release",
        A + "release_views.py",
        "partial(blocked.decide_blocked, release_record_id=release_record_id)",
        "blocked.decide_blocked",
    ),
    (
        "material grade ignored instead of refused",
        A + "inspection_views.py",
        'open_rules={"actual_grade_text": R8.GRADE_POLICY_NOT_DECIDED}',
        "open_rules={}",
    ),
    (
        "material grade dropped silently",
        A + "common.py",
        'refuse(reason, field=name, detail="the rule is not decided")',
        "pass",
    ),
    (
        "version of the return not compared",
        A + "release_views.py",
        '            both_kinds.decide_return,\n            "ReturnDispositionRequest",\n            answer,\n            inspection_id,\n',
        '            both_kinds.decide_return,\n            "ReturnDispositionRequest",\n            answer,\n            inspection_id,\n            versioned=False,\n',
    ),
    (
        "quantity of the other kind accepted",
        S + "both_kinds.py",
        "    if other is not None:\n",
        "    if False:\n",
    ),
    ("a lot read as a product", S + "both_kinds.py", "return LOT if", "return PRODUCT if"),
    (
        "merged page loses the tie of the cursor",
        A + "common.py",
        "Q(created_at__lt=at) | Q(created_at=at, pk__lt=pk)",
        "Q(created_at__lt=at, pk__lt=pk)",
    ),
    ("merged page reads one kind", A + "common.py", "for qs in parts:", "for qs in parts[:1]:"),
    (
        "filter by serial leaves the lots",
        S + "product_reads.py",
        "of_products.filter(serial_id=serial_id), of_lots.none()",
        "of_products.filter(serial_id=serial_id), of_lots",
    ),
    (
        "awaiting correction turned round",
        S + "product_reads.py",
        "if awaiting_correction else",
        "if not awaiting_correction else",
    ),
    (
        "disposition ETag of a fixed version",
        A + "release_views.py",
        "return P.disposition(made), out.row_version",
        "return P.disposition(made), 1",
    ),
    (
        "inspector may decide",
        "platform_core/migrations/0808_phase08_matrix_v81.py",
        '"quality.incoming_inspection.decide": (QM,)',
        '"quality.incoming_inspection.decide": (QM, QAI)',
    ),
    (
        "quality manager without the hand-over",
        "platform_core/migrations/0808_phase08_matrix_v81.py",
        "(WO, WM, QM)",
        "(WO, WM)",
    ),
]
P05, P07 = (
    "platform_core/migrations/0805_phase08_product_quality_guards.py",
    "platform_core/migrations/0807_phase08_incoming_inspection.py",
)
API, MATRIX = "test_api_phase08_products.py", "test_phase08_matrix.py"
RET, SCH, RACE, LOT = (
    "test_phase08_product_engine_returns.py",
    "test_phase08_product_schema.py",
    "test_phase08_product_engine_races.py",
    "test_phase08_lot_inspection.py",
)
REVIEW = [  # REV-1360 to 1364; the last value: the test files that run
    (
        "no lock of the shipment line",
        P05,
        "    SELECT pg_advisory_xact_lock(hashtextextended('phase08:shipment_line:' || p_line::text, 0)) WHERE p_line IS NOT NULL",
        "    SELECT NULL::void",
        RACE,
    ),
    (
        "the sum of a line is not looked at",
        P05,
        "    SELECT EXISTS (SELECT 1 FROM sets s WHERE",
        "    SELECT false AND EXISTS (SELECT 1 FROM sets s WHERE",
        RET,
    ),
    (
        "only the sum of all records counts",
        P05,
        "        SELECT ARRAY(SELECT jsonb_object_keys(q.list)) AS keys FROM q\n        UNION SELECT array_agg(key) FROM gross",
        "        SELECT array_agg(key) AS keys FROM gross",
        RET,
    ),
    (
        "another gross number accepted by the engine",
        S + "returns.py",
        "if any(shipped.get(pk, n) != n",
        "if False and any(shipped.get(pk, n) != n",
        RET,
    ),
    (
        "another gross number accepted by the database",
        P05,
        "o.shipped_quantities ->> e.key <> e.value",
        "false",
        SCH,
    ),
    (
        "decided parts of other returns forgotten (engine)",
        S + "returns.py",
        "left[pk] = left.get(pk, 0) - n",
        "pass",
        RET,
    ),
    (
        "decided parts of other returns forgotten (database)",
        P05,
        "WHERE q.shipment_line_id = d.shipment_line_id AND",
        "WHERE o.id = d.id AND",
        SCH,
    ),
    (
        "a decision takes the pieces of an open return (database)",
        P05,
        "    IF public.phase08_line_exceeded(q.shipment_line_id, NULL, NULL, NULL, NULL) THEN",
        "    IF false THEN",
        SCH,
    ),
    (
        "an ended standard still counts",
        P07,
        "    IF i.spec_revision_id IS DISTINCT FROM public.phase08_standard_of_lot(p_lot) THEN",
        "    IF false THEN",
        LOT,
    ),
    (
        "an empty lot is released",
        P07,
        "    IF public.phase08_lot_quantity(p_lot) <= 0 THEN",
        "    IF false THEN",
        LOT,
    ),
    (
        "mark: a standard of a later day counts",
        P07,
        "\n           AND r.effective_from <= statement_timestamp()\n           AND (r.effective_to IS NULL OR (",
        "\n           AND r.effective_from IS NOT NULL\n           AND (r.effective_to IS NULL OR (",
        LOT,
    ),
    (
        "mark: a standard that ended before counts",
        P07,
        "r.effective_to > last.created_at AND r.effective_to > r.effective_from",
        "r.effective_to > r.effective_from",
        LOT,
    ),
    (
        "mark: a standard that never was in force counts",
        P07,
        "r.effective_to > last.created_at AND r.effective_to > r.effective_from",
        "r.effective_to > last.created_at",
        LOT,
    ),
    (
        "the refusal does not name the right",
        S + "returns.py",
        '        raise AccessDenied(f"rework and scrap of goods that never left the factory need the right {right}")',
        "        raise AccessDenied()",
        API,
    ),
]
MUTATIONS = [(*x, f"{API} {MATRIX}" if "migrations" in x[1] else API) for x in MUTATIONS] + REVIEW
MUTATIONS = [x for x in MUTATIONS if len(sys.argv) < 3 or sys.argv[2] in x[0]]
missed = 0
for name, file, old, new, files in MUTATIONS:
    path = ROOT / file
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (name, text.count(old))
    path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        r = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "--create-db" if "migrations" in file else "--reuse-db",
                "-q",
                "-x",
                "--tb=no",
                "--show-capture=no",
                *(f"platform_core/tests/{t}" for t in files.split()),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
    finally:
        path.write_text(text, encoding="utf-8")
    # detected only by a test that FAILED: an ERROR alone can be a broken setup
    last = [x for x in r.stdout.splitlines() if x.startswith("FAILED")]
    ok = r.returncode == 1 and bool(last)
    missed += not ok
    print(
        "detected" if ok else "NOT DETECTED",
        "|",
        name,
        "|",
        (last[0] if last else r.stdout[-900:])[:1000],
        flush=True,
    )
print(f"{len(MUTATIONS) - missed} of {len(MUTATIONS)} detected")
sys.exit(missed)
