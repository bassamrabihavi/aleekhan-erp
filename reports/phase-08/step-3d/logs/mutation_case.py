"""Used for the mutation log of 08.3d: mutation_case.py <copy of the repository> <database> [pattern of names].
Weakens one part of the compulsory case in the COPY, in the services or in 0805 / 0807 (then applied again);
test_phase08_ncr_required.py must fail."""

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
G5 = "migrations/0805_phase08_product_quality_guards.py"
GOODS, DISP, RET, BLK = (f"quality/services/{n}.py" for n in ("goods", "dispositions", "returns", "blocked"))
MUTANTS = [
    ("no change", LOTS, "", ""),
    (
        "service: a closed case counts",
        GOODS,
        "    of = QualityNcr.objects.filter(**subject).exclude(state=NcrState.CLOSED)\n",
        "    of = QualityNcr.objects.filter(**subject)\n",
    ),
    (
        "service: a case of other goods counts",
        GOODS,
        "    of = QualityNcr.objects.filter(**subject).exclude(",
        "    of = QualityNcr.objects.exclude(",
    ),
    (
        "service: no case is asked at all",
        GOODS,
        "    if ncr_id is None or not of.filter(pk=ncr_id).exists():\n",
        "    if False:\n",
    ),
    (
        "decision: the finding is not looked at",
        DISP,
        "            if critical or goods.critical_code(ln.defect):\n",
        "            if goods.critical_code(ln.defect):\n",
    ),
    (
        "decision: the named code is not looked at",
        DISP,
        "            if critical or goods.critical_code(ln.defect):\n",
        "            if critical:\n",
    ),
    ("return: the finding is not looked at", RET, "if goods.critical_seen(i) or any(", "if any("),
    (
        "return: the named code is not looked at",
        RET,
        "if goods.critical_seen(i) or any(goods.critical_code(p.defect) for p in wanted):",
        "if goods.critical_seen(i):",
    ),
    ("return: the case is not stored", RET, "            ncr_id=case,\n", "            ncr_id=None,\n"),
    (
        "blocked goods: no case is asked",
        BLK,
        "        if goods.critical_code(defect):\n",
        "        if False:\n",
    ),
    ("lot: no case is asked", LOTS, "        if _critical_seen(of_lot):\n", "        if False:\n"),
    (
        "lot: a case of another lot is named",
        LOTS,
        "named.state == NcrState.CLOSED or named.material_lot_id != of_lot",
        "False",
    ),
    (
        "hold page: rejected or released without a case",
        LOTS,
        '        if not cases:\n            return "NCR_REQUIRED"\n',
        "",
    ),
    (
        "hold page: one of several cases is taken",
        LOTS,
        'return "NCR_NOT_NAMED" if i is not None and len(cases) > 1 else None',
        "return None",
    ),
    (
        "hold page: the case is not recorded",
        LOTS,
        "            case = cases[0] if cases else None\n",
        "            case = None\n",
    ),
    ("0805: a closed case counts", G5, " AND state <> 'CLOSED' AND (serial_id", " AND (serial_id"),
    (
        "0805: a case of other goods counts",
        G5,
        " AND (serial_id = p_serial OR material_lot_id = p_lot))",
        ")",
    ),
    (
        "0805: only this inspection",
        G5,
        "ON o.id = i.id OR o.qc_submission_id = i.qc_submission_id",
        "ON o.id = i.id",
    ),
    (
        "0805: the line",
        G5,
        "    IF (public.phase08_critical_seen(d.inspection_id) OR public.phase08_critical_code(NEW.defect_id))\n",
        "    IF false\n",
    ),
    (
        "0805: the code of the line",
        G5,
        "(public.phase08_critical_seen(d.inspection_id) OR public.phase08_critical_code(NEW.defect_id))",
        "public.phase08_critical_seen(d.inspection_id)",
    ),
    (
        "0805: the return",
        G5,
        "    IF public.phase08_critical_seen(NEW.inspection_id) AND NOT",
        "    IF false AND NOT",
    ),
    (
        "0805: the code of a part",
        G5,
        "    IF public.phase08_critical_code(NEW.defect_id) AND NOT public.phase08_case_covers(d.ncr_id",
        "    IF false AND NOT public.phase08_case_covers(d.ncr_id",
    ),
    (
        "0805: blocked goods",
        G5,
        "    IF public.phase08_critical_code(NEW.defect_id) AND NOT public.phase08_case_covers(NEW.ncr_id, r.",
        "    IF false AND NOT public.phase08_case_covers(NEW.ncr_id, r.",
    ),
    (
        "0807: the lot",
        SQL,
        "        IF public.phase08_lot_critical_seen(NEW.material_lot_id) AND NOT",
        "        IF false AND NOT",
    ),
    (
        "0807: a rejection of the hold",
        SQL,
        "    IF public.phase08_lot_critical_seen(NEW.lot_id) AND NOT",
        "    IF false AND NOT",
    ),
    ("0807: also before the last release", SQL, "AND disposition = 'RELEASE'))", "AND false))"),
    ("0807: the case is written at any time", SQL, '    "ncr_id": "DECIDED",\n', ""),
]


def migrate(to: str) -> None:
    subprocess.run([sys.executable, "manage.py", "migrate", "platform_core", to, "--noinput"], cwd=root, env=env, check=True, capture_output=True)  # noqa: S603  # fmt: skip


def test() -> "subprocess.CompletedProcess[str]":
    cmd = [sys.executable, "-m", "pytest", "--reuse-db", "-q", "-x", "--tb=no", "--show-capture=no", "-p", "no:cacheprovider"]  # fmt: skip
    return subprocess.run([*cmd, "platform_core/tests/test_phase08_ncr_required.py"], cwd=root, env=env, capture_output=True, text=True, check=False)  # noqa: S603  # fmt: skip


BEFORE, HEAD = "0804_phase08_product_quality", "0807_phase08_incoming_inspection"
survived = 0
for name, file, old, new in [("nothing weakened", SQL, "", ""), *MUTANTS]:
    if not re.search(only, name):
        continue
    path = core / file
    text = path.read_text(encoding="utf-8")
    if old and text.count(old) != 1:
        raise SystemExit(f"{name}: the text occurs {text.count(old)} times")
    if file in (SQL, G5):
        migrate(BEFORE)
    if old:
        path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        if file in (SQL, G5):
            migrate(HEAD)
        r = test()
    finally:
        path.write_text(text, encoding="utf-8")
        if file in (SQL, G5):  # the reverse reads the same function names in every version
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
