# ruff: noqa
"""Mutation check of 08.4d: one weakened rule at a time in a copy of the tree (argument 1; argument 2: a word in its name); a test must FAIL for each
(an ERROR alone would be a broken mutation). Needs PG* and ALEEKHAN_TEST_DB_NAME of a throw-away cluster."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) / "backend"
S, A, API = "platform_core/quality/services/", "platform_core/api/phase08/", "test_api_phase08_products.py"
ASK = "        require_permission(caller, warehouse.HOLD_READ)\n"
MUTATIONS = [
    (
        "measurement of a lot without the right",
        S + "lots.py",
        ASK + "        i = _draft(c, inspection_id, versioned=False)\n        if",
        "        i = _draft(c, inspection_id, versioned=False)\n        if",
        API,
    ),
    (
        "defect of a lot without the right",
        S + "lots.py",
        ASK + "        i = _draft(c, inspection_id, versioned=False)\n        d = ",
        "        i = _draft(c, inspection_id, versioned=False)\n        d = ",
        API,
    ),
    ("file of a lot without the right", S + "lots.py", ASK + "        memo", "        memo", API),
    (
        "replaced critical entries not shown",
        A + "product_serializers.py",
        "_ids(replaced.get(i.pk, ()))",
        "_ids(())",
        API,
    ),
    (
        "replaced critical entries of lots not shown",
        S + "product_reads.py",
        "(QualityLotDefect, lot_ids))",
        "(QualityLotDefect, ()))",
        API,
    ),
    (
        "submissions with held pieces forgotten",
        S + "product_reads.py",
        '"undecided + held"',
        '"undecided"',
        API,
    ),
    (
        "cancelled inspection of a return accepted",
        S + "both_kinds.py",
        'if i.status == "CANCELLED":',
        "if False:",
        API,
    ),
    (
        "written result of products dropped",
        S + "both_kinds.py",
        "if written_result is not None:\n        refuse",
        "if False:\n        refuse",
        API,
    ),
    (
        "cursor after the last full page",
        A + "common.py",
        "if len(found) > size else None",
        "if len(found) >= size else None",
        API,
    ),
    (
        "proposals carry the decision",
        "platform_core/migrations/0808_phase08_matrix_v81.py",
        "DECISION if action in SETTLED else PROPOSAL",
        "DECISION",
        "test_phase08_matrix.py",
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
                    f"platform_core/tests/{test}",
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
