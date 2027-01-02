# ruff: noqa
"""Mutation check of 08.4g: one weakened rule at a time in a copy of the tree (argument 1; argument 2: a word in its name); a test must FAIL for each
(an ERROR alone would be a broken mutation). Needs PG* and ALEEKHAN_TEST_DB_NAME of a throw-away cluster."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "backend"
M7 = "platform_core/migrations/0807_phase08_incoming_inspection.py"
TEST = "test_phase08_count_raises_lot.py"
MUTATIONS = [
    (
        "the inspection of a parent does not count",
        M7,
        "WHERE material_lot_id = up.id AND status <> 'CANCELLED'))",
        "WHERE material_lot_id = p_lot AND status <> 'CANCELLED'))",
        TEST,
    ),
    (
        "the quarantine of a parent does not count",
        M7,
        "WHERE lot_id = up.id AND kind = 'INCOMING_QUARANTINE')",
        "WHERE lot_id = p_lot AND kind = 'INCOMING_QUARANTINE')",
        TEST,
    ),
    (
        "a cancelled inspection counts",
        M7,
        "WHERE material_lot_id = up.id AND status <> 'CANCELLED'))",
        "WHERE material_lot_id = up.id))",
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
