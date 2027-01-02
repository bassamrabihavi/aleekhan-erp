"""PHASE_11 / 11.8: two texts that had gone stale twice (REV-1281, REV-1283, REV-1286)."""

from __future__ import annotations

import re
from importlib import import_module
from pathlib import Path

from platform_core import migrations
from platform_core.engine import rules
from platform_core.rules import gates

ROOT = Path(__file__).resolve().parents[3]


def test_no_approved_decision_is_called_provisional() -> None:
    """REV-1281: what is behind a gate is described as it was decided."""
    seen = 0
    for ref, text in gates.IMPLEMENTED_OPTION.items():
        label = rules.APPROVED_RULE_DECISIONS.get(gates.decision_of(ref) or "", "")
        if label.startswith("APPROVED"):
            seen += 1
            assert not re.search(r"provisional|DEC-068|as a default|موقت", text, re.IGNORECASE), ref
    assert seen == len(gates.IMPLEMENTED_OPTION) >= 7


def test_the_rollback_runbook_names_the_parent_of_the_first_migration() -> None:
    """REV-1283: an older number would take back an approved migration too. Also holds after renumbering."""
    [first] = Path(migrations.__path__[0]).glob("*_phase11_schema.py")
    [(_app, parent)] = import_module(f"platform_core.migrations.{first.stem}").Migration.dependencies
    runbook = (ROOT / "docs" / "ops" / "ROLLBACK.md").read_text(encoding="utf-8")
    section = re.search(r"^## 3g\. .*?(?=^## )", runbook, re.DOTALL | re.MULTILINE)
    assert section, "section 3g is missing"
    named = re.findall(r"migrate platform_core (\w+)", section.group())
    assert named and set(named) == {parent}
