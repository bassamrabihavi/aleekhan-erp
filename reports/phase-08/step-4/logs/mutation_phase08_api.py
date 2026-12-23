"""Used for 09_mutation.log: mutation_phase08_api.py <copy of the repository>. Breaks one rule in the COPY at
a time and expects the 08.4 tests to fail (needs PG* and ALEEKHAN_TEST_DB_NAME; every file is restored)."""

import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
API, ENG = "backend/platform_core/api/phase08/", "backend/platform_core/quality/services/"
STALE = "model._default_manager.get(pk=ids[0]).row_version if if_match(view) else 0"
MUTANTS = [
    ("wrong read permission", API + "standard_views.py", '"quality.spec.read"', '"quality.grade.read"'),
    ("wrong approval permission", API + "case_views.py", "quality.ncr.approve_action", "quality.ncr.manage"),
    ("If-Match not passed on", API + "common.py", '": if_match(view)}', f'": {STALE}' + "}"),
    (
        "later field ignored",
        API + "common.py",
        "if data.pop(name, None) is not None:",
        "if data.pop(name, 0) == 1:",
    ),
    ("filter dropped", API + "common.py", "qs.filter(**given)", "qs"),
    ("list ignores the scope", ENG + "reads.py", "return rows.none()", "return rows"),
    ("list ignores the owner", ENG + "reads.py", "rows.filter(**{read.owner: caller.user_id})", "rows"),
    (
        "record scope not checked",
        ENG + "reads.py",
        "    require_record(caller,",
        "    RecordScope() or (caller,",
    ),
    ("material with a customer", ENG + "standards.py", "elif customer_id is not None:", "elif False:"),
]
TESTS = [f"platform_core/tests/test_api_phase08_{x}.py" for x in ("contract", "flows")]
PYTEST = [sys.executable, "-m", "pytest", "-q", "-x", "--reuse-db", "--show-capture=no", "--tb=no", *TESTS]


def failed() -> list[str]:
    run = subprocess.run(PYTEST, cwd=root / "backend", capture_output=True, text=True)  # noqa: S603
    out = run.stdout
    assert "passed" in out or "failed" in out, out
    return [x for x in out.splitlines() if x.startswith("FAILED")]


assert not failed(), "the tests must pass before a rule is broken"
missed = 0
for name, rel, old, new in MUTANTS:
    path = root / rel
    text = path.read_text(encoding="utf-8")
    assert old in text, name
    path.write_text(text.replace(old, new), encoding="utf-8")
    try:
        bad = failed()
    finally:
        path.write_text(text, encoding="utf-8")
    missed += not bad
    print("DETECTED" if bad else "MISSED", "|", name, "|", bad[0].split("::")[-1] if bad else "", flush=True)
print(f"{len(MUTANTS) - missed} of {len(MUTANTS)} detected")
sys.exit(bool(missed))
