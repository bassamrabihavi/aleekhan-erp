"""Used for 11_mutation_0805.log: mutation_0805.py <copy of the repository> <database>. Weakens one rule of 0805 in the
COPY and runs the guard migrations again; the named tests must fail (REV-1320, REV-1322)."""

# ruff: noqa: E501
import os
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "backend"
guards = root / "platform_core/migrations/0805_phase08_product_quality_guards.py"
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2], "PGDATABASE": sys.argv[2]}
MUTANTS = [
    ("REV-1320 taken back by Production already", "IF EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal p WHERE", "IF false AND EXISTS (SELECT 1 FROM public.production_qc_disposition_reversal p WHERE", "rev1320"),
    ("REV-1322 source of the booking", "GROUP BY 1, 2) b USING (outcome, source)", "GROUP BY 1, 2) b USING (outcome)", "rev1322"),
    ("REV-1322 submission of the booking", "WHERE disposition_id = NEW.id AND qc_submission_id = NEW.qc_submission_id GROUP BY", "WHERE disposition_id = NEW.id GROUP BY", "rev1322"),
]  # fmt: skip


def migrate(to: str) -> None:
    subprocess.run([sys.executable, "manage.py", "migrate", "platform_core", to, "--noinput"], cwd=root, env=env, check=True, capture_output=True)  # noqa: S603  # fmt: skip


HEAD = "0806_phase08_product_quality_rollback_guard"
text = guards.read_text(encoding="utf-8")
for name, old, new, expr in [("nothing weakened", "", "", "rev1320 or rev1322"), *MUTANTS]:
    if old and text.count(old) != 1:
        raise SystemExit(f"{name}: the text occurs {text.count(old)} times")
    migrate("0804_phase08_product_quality")
    guards.write_text(text.replace(old, new) if old else text, encoding="utf-8")
    try:
        migrate(HEAD)
        cmd = [sys.executable, "-m", "pytest", "--reuse-db", "-q", "--tb=no", "--show-capture=no", "-p", "no:cacheprovider"]  # fmt: skip
        r = subprocess.run([*cmd, "platform_core/tests/test_phase08_product_rework.py", "-k", expr], cwd=root, env=env, capture_output=True, text=True, check=False)  # noqa: S603  # fmt: skip
    finally:
        guards.write_text(text, encoding="utf-8")
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    print(f"{'KILLED' if r.returncode == 1 else 'passed'}  {name}: {last}", flush=True)
migrate("0804_phase08_product_quality")
migrate(HEAD)
