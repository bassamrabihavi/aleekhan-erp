"""Used for 10_mutation.log (second engine review): mutation_r2.py <copy of the repository> <database> [pattern of names].
Weakens one rule of REV-1340 to REV-1345 in the COPY, in the services or in migration 0805; the tests must fail.
A change of 0805 needs a new database, so those runs create it."""

# ruff: noqa: E501
import os
import re
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "backend"
core = root / "platform_core"
only = sys.argv[3] if len(sys.argv) > 3 else ""
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2]}
SQL = "migrations/0805_phase08_product_quality_guards.py"
GOODS, BLOCKED, DISP = (
    "quality/services/goods.py",
    "quality/services/blocked.py",
    "quality/services/dispositions.py",
)
MUTANTS = [
    ("1340: a reversal changes nothing for the hold", GOODS, "    if last is not None:\n        later", "    if False:\n        later"),
    ("1340: the version of an open inspection stays", DISP, "        goods.pieces_came_back(c, d.qc_submission_id)\n", ""),
    ("1340: only a submitted inspection is raised", GOODS, 'status__in=("DRAFT", "SUBMITTED")', 'status__in=("SUBMITTED",)'),
    ("1340: the reverser becomes an editor", GOODS, 'update(updated_by=F("updated_by"))', "update(updated_by=c.by)"),
    ("1343: the finder reverses", DISP, "        goods.decided_by_another(c, i)\n        goods.pieces", "        goods.outsider(c, i.pk)\n        goods.pieces"),
    ("1344: a replaced critical entry is not told", "quality/services/product_reads.py", "found = rows.filter(Exists(later), inspection=i", "found = rows.filter(~Exists(later), inspection=i"),
    ("1344: every replaced entry is told", "quality/services/product_reads.py", ', inspection=i, severity="CRITICAL")', ", inspection=i)"),
    ("1345: an earlier clean decision counts", GOODS, "    later = clean.filter(created_at__gt=found.created_at)\n", "    later = clean\n"),
    ("1341 service: the decider ends", BLOCKED, "        if b.decided_by_id == c.by:\n", "        if False:\n"),
    ("1341 service: who ended lifts the hold", "quality/services/holds.py", "        if blocked.filter(product_hold=h, ended_by_id=c.by).exists():", "        if False:"),
    ("1341 service: posted out after the end", BLOCKED, '        if b.state == "ENDED":\n', "        if False:\n"),
    ("1341 service: the hold keeps its version", BLOCKED, 'end_reason=why)\n        c.update(h)\n', "end_reason=why)\n"),
    ("1341 service: the port tells the whole quantity", "quality/services/returns.py", 'b.issued_quantity if b.state == "ENDED" else b.quantity', "b.quantity"),
    ("1341 0805: the ended part still counts as blocked", SQL, "CASE WHEN state = 'ENDED' THEN issued_quantity ELSE quantity END", "quantity"),
    ("1341 0805: the end posts goods", SQL, "            IF NEW.issued_quantity <> OLD.issued_quantity THEN\n", "            IF false THEN\n"),
    ("1341 0805: the inspector ends", SQL, "WHERE id = NEW.release_record_id), NEW.ended_by_id) THEN", "WHERE id = NEW.release_record_id), NULL) THEN"),
    ("1341 0805: who ended lifts the hold", SQL, "WHERE product_hold_id = NEW.id AND ended_by_id = NEW.released_by_id) THEN", "WHERE false) THEN"),
    ("1341 0805: an ended decision opens again", SQL, '("state", "ISSUED", "ENDED")', '("state", "ISSUED")'),
]  # fmt: skip
TESTS = [f"platform_core/tests/{t}.py" for t in ("test_phase08_product_engine_review2", "test_phase08_product_engine_review", "test_phase08_product_engine_returns", "test_phase08_product_schema")]  # fmt: skip


def test(new_database: bool) -> "subprocess.CompletedProcess[str]":
    cmd = [sys.executable, "-m", "pytest", "--create-db" if new_database else "--reuse-db", "-q", "-x", "--tb=no", "--show-capture=no", "-p", "no:cacheprovider"]  # fmt: skip
    return subprocess.run([*cmd, *TESTS], cwd=root, env={**env, "PYTEST_ADDOPTS": ""}, capture_output=True, text=True, check=False)  # noqa: S603  # fmt: skip


survived, fresh = 0, True
for name, file, old, new in [("nothing weakened", GOODS, "", ""), *MUTANTS]:
    if old and not re.search(only, name):
        continue
    path = core / file
    text = path.read_text(encoding="utf-8")
    if old and text.count(old) != 1:
        raise SystemExit(f"{name}: the text occurs {text.count(old)} times")
    if old:
        path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        r = test(fresh or file == SQL)
    finally:
        path.write_text(text, encoding="utf-8")
    fresh = file == SQL
    killed = r.returncode == 1
    survived += bool(old) and not killed
    last = [ln for ln in r.stdout.strip().splitlines() if ln.startswith("FAILED") or " in " in ln]
    print(
        f"{'KILLED' if killed else 'passed'}  {name}: {' | '.join(x.replace('platform_core/tests/', '')[:110] for x in last[-2:])}",
        flush=True,
    )
print(f"{survived} survived")
