"""Used for 10_mutation.log (08.3c): mutation_lot_inspection.py <copy of the repository> <database> [pattern of names].
Weakens one rule of DEC-151 in the COPY, in the services or in migration 0807 (which is then applied again);
the tests of the lot inspection must fail."""

# ruff: noqa: E501
import os
import re
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "backend"
core = root / "platform_core"
only = sys.argv[3] if len(sys.argv) > 3 else ""
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2], "PGDATABASE": sys.argv[2]}
SQL = "migrations/0807_phase08_incoming_inspection.py"
LOTS, HOLDS = "quality/services/lots.py", "warehouse/holds.py"
MUTANTS = [
    ("warehouse: the answer of Quality is ignored", HOLDS, "    if why is not None:\n", "    if False:\n"),
    ("warehouse: the inspector may release", HOLDS, 'if why == "RELEASED_BY_INSPECTOR":', "if False:"),
    ("warehouse: the version of the hold is not compared", "warehouse/reads.py", "    check_version(h, expected_version)\n", ""),
    ("service: who inspected decides", LOTS, "        if _worked_on(i.pk, c.by):\n", "        if False:\n"),
    ("service: a release is not checked", LOTS, "            if why is not None:\n", "            if False:\n"),
    ("service: the named hold is not compared", LOTS, "lot_id, hold_id, person)\n    return None", "lot_id, None, person)\n    return None"),
    ("service: a hold of another lot", LOTS, "        if hold.lot.material_lot_id != of_lot:\n", "        if False:\n"),
    ("service: a critical draft is cancelled", LOTS, 'if QualityLotDefect.objects.filter(inspection=i, severity="CRITICAL").exists():', "if False:"),
    ("service: any standard may be named", LOTS, "if named is not None and (standard is None or named != standard.pk):", "if False:"),
    ("service: rejected while an inspection is written", LOTS, "        if i.status == InspectionStatus.DRAFT:\n            return", "        if False:\n            return"),
    ("service: rejected by the inspector", LOTS, 'return "RELEASED_BY_INSPECTOR" if _worked_on(i.pk, person) else None', "return None"),
    ("service: the release does not record the decision", LOTS, "            if i is None:\n                return None, False\n", "            return None, False\n"),
    ("service: a material standard without content", "quality/services/standards.py", "        if not QualitySpecCharacteristic.objects.filter(spec_revision=r).exists():\n", "        if False:\n"),
    ("0807: no inspection at all", SQL, "        RETURN 'INSPECTION_MISSING';", "        RETURN NULL;"),
    ("0807: a draft is enough", SQL, "    IF i.status = 'DRAFT' THEN\n        RETURN", "    IF false THEN\n        RETURN"),
    ("0807: an undecided inspection is enough", SQL, "    IF i.status = 'SUBMITTED' AND p_decided THEN", "    IF false THEN"),
    ("0807: the result does not count", SQL, "    IF i.status = 'DECIDED' AND i.disposition <> 'RELEASE' THEN", "    IF false THEN"),
    ("0807: the inspector lifts the hold", SQL, "IF p_person IS NULL OR public.phase08_worked_on_lot_inspection(i.id, p_person) OR EXISTS (", "IF p_person IS NULL OR EXISTS ("),
    ("0807: the finder of a critical defect releases later", SQL, "           AND public.phase08_worked_on_lot_inspection(x.id, p_person)) THEN", "           AND false) THEN"),
    ("0807: a critical defect does not hold the lot", SQL, "        RETURN 'CRITICAL_DEFECT';", "        NULL;"),
    ("0807: a later hold is covered", SQL, "IF (p_hold IS NOT NULL AND NOT p_hold = ANY (i.covered_holds)) OR ", "IF "),
    ("0807: the lot may grow", SQL, " OR public.phase08_lot_quantity(p_lot) > i.lot_quantity THEN", " THEN"),
    ("0807: no standard needed", SQL, "        RETURN 'NO_APPROVED_SPEC';", "        NULL;"),
    ("0807: values may be missing", SQL, "        RETURN 'MEASUREMENTS_INCOMPLETE';", "        NULL;"),
    ("0807: values may lie outside", SQL, "        RETURN 'MEASUREMENT_OUTSIDE_LIMITS';", "        NULL;"),
    ("0807: an inspected lot is free without quarantine", SQL, "\n       AND NOT EXISTS (SELECT 1 FROM public.quality_lot_inspection WHERE material_lot_id = p_lot AND status <> 'CANCELLED') THEN", " THEN"),
    ("0807: the hold trigger", SQL, "NEW.released_by_id, true);\n    IF why IS NOT NULL THEN", "NEW.released_by_id, true);\n    IF false THEN"),
    ("0807: the lot trigger", SQL, "NEW.updated_by_id, true);\n        IF why IS NOT NULL THEN", "NEW.updated_by_id, true);\n        IF false THEN"),
    ("0807: a remnant of a closed lot starts released", SQL, "        IF NEW.parent_lot_id IS NOT NULL AND NOT EXISTS (", "        IF false AND NOT EXISTS ("),
    ("0807: decided and not carried out", SQL, "    IF hold_now IS DISTINCT FROM (CASE", "    IF false AND hold_now IS DISTINCT FROM (CASE"),
    ("0807: decided by the inspector", SQL, "        IF public.phase08_worked_on_lot_inspection(NEW.id, NEW.decided_by_id) THEN", "        IF false THEN"),
    ("0807: a critical inspection is cancelled", SQL, "    ELSIF NEW.status = 'CANCELLED' AND EXISTS (", "    ELSIF false AND EXISTS ("),
    ("0807: more inspected than there is", SQL, "NEW.inspected_quantity > NEW.lot_quantity THEN", "false THEN"),
    ("0807: another standard, or none", SQL, "        IF NEW.spec_revision_id IS DISTINCT FROM standard THEN", "        IF false THEN"),
    ("0807: judged against the limits", SQL, "    IF NEW.judgement <> judged THEN", "    IF false THEN"),
]  # fmt: skip


def migrate(to: str) -> None:
    subprocess.run([sys.executable, "manage.py", "migrate", "platform_core", to, "--noinput"], cwd=root, env=env, check=True, capture_output=True)  # noqa: S603  # fmt: skip


def test() -> "subprocess.CompletedProcess[str]":
    cmd = [sys.executable, "-m", "pytest", "--reuse-db", "-q", "-x", "--tb=no", "--show-capture=no", "-p", "no:cacheprovider"]  # fmt: skip
    return subprocess.run([*cmd, "platform_core/tests/test_phase08_lot_inspection.py"], cwd=root, env=env, capture_output=True, text=True, check=False)  # noqa: S603  # fmt: skip


BEFORE, HEAD = "0806_phase08_product_quality_rollback_guard", "0807_phase08_incoming_inspection"
survived = 0
for name, file, old, new in [("nothing weakened", SQL, "", ""), *MUTANTS]:
    if not re.search(only, name):
        continue
    path = core / file
    text = path.read_text(encoding="utf-8")
    if old and text.count(old) != 1:
        raise SystemExit(f"{name}: the text occurs {text.count(old)} times")
    if file == SQL:
        migrate(BEFORE)
    if old:
        path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        if file == SQL:
            migrate(HEAD)
        r = test()
    finally:
        path.write_text(text, encoding="utf-8")
        if file == SQL:  # the reverse reads the same function names in every version
            migrate(BEFORE)
            migrate(HEAD)
    killed = r.returncode == 1
    survived += bool(old) and not killed
    last = [ln for ln in r.stdout.strip().splitlines() if ln.startswith("FAILED") or " in " in ln]
    print(
        f"{'KILLED' if killed else 'passed'}  {name}: {' | '.join(x.replace('platform_core/tests/', '')[:110] for x in last[-2:])}",
        flush=True,
    )
print(f"{survived} survived")
