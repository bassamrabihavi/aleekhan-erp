# ruff: noqa
"""Mutation check of 08.4f: one weakened rule at a time in a copy of the tree (argument 1; argument 2: a word in its name); a test must FAIL for each
(an ERROR alone would be a broken mutation). Needs PG* and ALEEKHAN_TEST_DB_NAME of a throw-away cluster."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "backend"
M5 = "platform_core/migrations/0805_phase08_product_quality_guards.py"
BLOCKED, PORTS = "platform_core/quality/services/blocked.py", "platform_core/quality/ports.py"
TEST = "test_phase08_store_port.py"
MUTATIONS = [
    (
        "the store is not asked before a decision",
        BLOCKED,
        "if free is not None and qty > free:",
        "if False:",
        TEST,
    ),
    (
        "the store is not asked before the end",
        BLOCKED,
        "if not ports.blocked_pieces_gone(b.pk):",
        "if False:",
        TEST,
    ),
    (
        "without the store the pieces count as gone",
        PORTS,
        "    if _store is None:\n        refuse(",
        "    if _store is None:\n        return True\n        refuse(",
        TEST,
    ),
    (
        "a notice without a count is no wrong grade",
        M5,
        "coalesce(q.origin, 'GRADE_ERROR') = 'GRADE_ERROR')",
        "q.origin = 'GRADE_ERROR')",
        TEST,
    ),
    (
        "a receipt that goes back is a wrong grade",
        M5,
        "n.ended_at IS NULL AND n.receipt_id IS NULL\n",
        "n.ended_at IS NULL\n",
        TEST,
    ),
    (
        "every open return keeps the hold",
        M5,
        "\n                      AND coalesce(q.origin, 'GRADE_ERROR') = 'GRADE_ERROR')",
        ")",
        TEST,
    ),
    (
        "the database does not refuse",
        M5,
        "NEW.status = 'RELEASED' AND public.phase08_wrong_grade_open(NEW.release_record_id)",
        "false",
        TEST,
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
