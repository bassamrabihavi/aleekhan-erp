"""Used for 11_mutation_0805.log (rework 1330): mutation_0805.py <copy of the repository> <database>. Weakens one rule of 0805 in the
COPY and runs the guard migrations again; the named tests must fail (REV-1332, REV-1335)."""

# ruff: noqa: E501
import os
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve() / "backend"
guards = root / "platform_core/migrations/0805_phase08_product_quality_guards.py"
env = {**os.environ, "ALEEKHAN_TEST_DB_NAME": sys.argv[2], "PGDATABASE": sys.argv[2]}
MUTANTS = [
    ("REV-1332 blocked goods beyond the store", "IF NEW.quantity > public.phase08_returnable(r.id, 'GRADE_ERROR', NULL, statement_timestamp()) THEN", "IF false THEN", "inv25 or rev1290_a_record or rev1292"),
    ("REV-1335 defect of blocked goods", "IF NEW.defect_id IS NOT NULL AND NOT EXISTS (\n        SELECT 1 FROM public.quality_defect WHERE id = NEW.defect_id AND status = 'APPROVED' AND applies_to IN ('PRODUCT', 'BOTH')) THEN\n        RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_defect", "IF false THEN\n        RAISE EXCEPTION 'ck_quality_blocked_goods_disposition_defect", "inv25"),
]  # fmt: skip


def migrate(to: str) -> None:
    subprocess.run([sys.executable, "manage.py", "migrate", "platform_core", to, "--noinput"], cwd=root, env=env, check=True, capture_output=True)  # noqa: S603  # fmt: skip


HEAD = "0806_phase08_product_quality_rollback_guard"
text = guards.read_text(encoding="utf-8")
for name, old, new, expr in [("nothing weakened", "", "", "inv25 or rev1290_a_record or rev1292"), *MUTANTS]:
    if old and text.count(old) != 1:
        raise SystemExit(f"{name}: the text occurs {text.count(old)} times")
    migrate("0804_phase08_product_quality")
    guards.write_text(text.replace(old, new) if old else text, encoding="utf-8")
    try:
        migrate(HEAD)
        cmd = [sys.executable, "-m", "pytest", "--reuse-db", "-q", "--tb=no", "--show-capture=no", "-p", "no:cacheprovider"]  # fmt: skip
        r = subprocess.run([*cmd, "platform_core/tests/test_phase08_product_rework.py", "platform_core/tests/test_phase08_product_schema.py", "-k", expr], cwd=root, env=env, capture_output=True, text=True, check=False)  # noqa: S603  # fmt: skip
    finally:
        guards.write_text(text, encoding="utf-8")
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    print(f"{'KILLED' if r.returncode == 1 else 'passed'}  {name}: {last}", flush=True)
migrate("0804_phase08_product_quality")
migrate(HEAD)
