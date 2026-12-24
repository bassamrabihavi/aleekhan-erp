"""Used for 10_mutation.log (rework 1330): mutation_phase08_engine.py <copy of the repository> <database> [part of a name].
Weakens one rule of the product engine in the COPY; the named tests must fail. The tests
name the field of a refusal since REV-1320, so a rule of the engine is told from the database rule behind it."""

# ruff: noqa: E501
import os
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "backend"
CORE = root / "platform_core"
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2], "PGDATABASE": sys.argv[2]}
E, R, C = (f"test_phase08_product_engine{x}.py" for x in ("", "_returns", "_conservation"))
V = "test_phase08_product_engine_review.py"
S = "quality/services/"
MUTANTS = [
    ("REV-1330 submission ends the hold", S + "goods.py", "Exists(stands), qc_submission_id=submission_id, status=\"DECIDED\")", "qc_submission_id=submission_id, status__in=(\"SUBMITTED\", \"DECIDED\"))", V, "rev1330"),
    ("REV-1330 held pieces do not count", S + "goods.py", "return bool(held) or not clean.exists()", "return not clean.exists()", V, "rev1330"),
    ("REV-1330 a replaced entry ends the hold", S + "goods.py", "only a decision confirms the replacement.\"\"\"\n    return QualityInspectionDefect.objects.filter(severity=DefectSeverity.CRITICAL)", "only a decision confirms the replacement.\"\"\"\n    return live_criticals()", V, "rev1330"),
    ("REV-1330 the finder decides on the other inspection", S + "goods.py", "    if i.qc_submission_id is not None:\n        for other", "    if False:\n        for other", V, "rev1330"),
    ("REV-1331 return without the inspection version", S + "returns.py", "i = c.versioned(QualityInspection, i.pk, inspection_version)", "i = c.lock(QualityInspection, i.pk)", V, "rev1331"),
    ("REV-1331 blocked goods without the hold version", S + "blocked.py", "h = c.versioned(QualityProductHold, pk, expected_version)", "h = c.lock(QualityProductHold, pk)", V, "rev1331"),
    ("REV-1331 a decision leaves the hold version", S + "blocked.py", "        c.update(h)\n", "", V, "rev1331"),
    ("REV-1331 the case does not follow", S + "ncr.py", '    if case.state != "OPEN":\n        c.update(case)', "    return", V, "rev1331"),
    ("REV-1332 more than the store", S + "blocked.py", "if qty > goods.in_store(r.pk):", "if False:", V, "rev1332"),
    ("REV-1333 a critical inspection is cancelled", S + "inspections.py", "goods.critical_ever(i.pk)", "False", V, "rev1333 or rev1330"),
    ("REV-1335 defect of blocked goods", S + "goods.py", 'if d.status != "APPROVED":', "if False:", V, "rev1335"),
    ("REV-1335 correction by the inspector", S + "goods.py", "    outsider(c, r.inspection_id)\n    submitted", "    submitted", V, "rev1335"),
    ("REV-1336 closed case", S + "goods.py", "case.state == NcrState.CLOSED or ", "", V, "rev1336"),
    ("REV-1336 other serial", S + "goods.py", " or case.serial_id not in (None, serial_id)", "", V, "rev1336"),
    ("REV-1337 who submitted decides", S + "goods.py", "    if submitted.exists():\n", "    if False:\n", V, "rev1337"),
    ("REV-1338 403 instead of UNKNOWN", S + "holds.py", "except (NotFound, AccessDenied)", "except NotFound", V, "rev1338"),
    ("port: decision of a wrong quantity", S + "returns.py", "b.kind, r.serial_id, r.work_batch_id, b.quantity, True", "b.kind, r.serial_id, r.work_batch_id, b.issued_quantity, True", V, "production_reads"),
    ("wrong grade sent as a customer return", S + "returns.py", '    ReturnOrigin.GRADE_ERROR: "STORE_BLOCKED",\n', "", R, "wrong_grade"),
]  # fmt: skip
only = sys.argv[3] if len(sys.argv) > 3 else ""
survived = []
for name, file, old, new, tests, expr in MUTANTS:
    if only not in name:
        continue
    path = CORE / file
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        print(f"NOT APPLIED {name}: the text occurs {text.count(old)} times", flush=True)
        continue
    path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "--reuse-db",
            "-q",
            "--tb=no",
            "--show-capture=no",
            "-p",
            "no:cacheprovider",
        ]
        r = subprocess.run(  # noqa: S603
            [*cmd, f"platform_core/tests/{tests}", "-k", expr],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        path.write_text(text, encoding="utf-8")
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    if r.returncode not in (0, 1) or (
        "deselected" not in last and "passed" not in last and "failed" not in last
    ):
        raise SystemExit(f"{name}: no test ran: {last}")
    verdict = "KILLED" if r.returncode == 1 else "survived"
    if r.returncode == 0:
        survived.append(name)
    print(f"{verdict:9} {name}: {last}", flush=True)
print(f"survived: {len(survived)} {survived}")
