"""Unit tests for tools/licence_check.py (no network)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import licence_check as lc

POLICY = {
    "allowed": ["MIT", "BSD-3-Clause", "Apache-2.0", "0BSD"],
    "aliases": {"Apache 2.0": "Apache-2.0"},
    "reviewed": {
        "pypi:driver": {"licence": "LGPL-3.0-only", "reason": "unmodified library", "recorded_in": "05.7"}
    },
}


class LicenceCheckTests(unittest.TestCase):
    def test_expression_alternatives(self) -> None:
        self.assertEqual(lc._ids("MIT"), [["MIT"]])
        self.assertEqual(lc._ids("Apache-2.0 OR BSD-3-Clause"), [["Apache-2.0"], ["BSD-3-Clause"]])
        self.assertEqual(
            lc._ids("MIT AND (0BSD OR GPL-3.0-only)"), [["MIT", "0BSD"], ["MIT", "GPL-3.0-only"]]
        )

    def test_permissive_and_aliases_pass(self) -> None:
        self.assertEqual(lc.verdict("pypi:a", "MIT", POLICY), "PASS")
        self.assertEqual(lc.verdict("pypi:a", "Apache 2.0", POLICY), "PASS")
        self.assertEqual(lc.verdict("pypi:a", "BSD-3-Clause AND 0BSD AND MIT", POLICY), "PASS")
        self.assertEqual(lc.verdict("pypi:a", "GPL-3.0-only OR MIT", POLICY), "PASS")

    def test_copyleft_or_unknown_fails_unless_reviewed_with_the_same_licence(self) -> None:
        self.assertEqual(lc.verdict("pypi:a", "GPL-3.0-only", POLICY), "FAIL")
        self.assertEqual(lc.verdict("pypi:a", "MIT AND GPL-3.0-only", POLICY), "FAIL")
        self.assertEqual(lc.verdict("pypi:a", "", POLICY), "FAIL")
        self.assertEqual(lc.verdict("pypi:driver", "LGPL-3.0-only", POLICY), "REVIEWED")
        # a licence change of a reviewed package is a new finding, never silently accepted
        self.assertEqual(lc.verdict("pypi:driver", "AGPL-3.0-only", POLICY), "FAIL")

    def test_npm_production_entries_only(self) -> None:
        lock = {
            "packages": {
                "": {"name": "root"},
                "node_modules/react": {"version": "19.3.1", "license": "MIT"},
                "node_modules/eslint": {"version": "9", "license": "MIT", "dev": True},
                "node_modules/x": {"version": "1", "license": "MIT", "devOptional": True},
            }
        }
        self.assertEqual(lc.npm_packages(lock), [("react", "19.3.1", "MIT")])

    def test_repository_policy_has_no_failure(self) -> None:
        rows = lc.check(lc.load_policy())
        self.assertTrue(rows)
        self.assertEqual([r["package"] for r in rows if r["verdict"] == "FAIL"], [])
        solver = {r["package"]: r["licence"] for r in rows}
        for pkg in ("pypi:ortools", "pypi:protobuf", "pypi:pandas", "pypi:absl-py", "pypi:immutabledict"):
            self.assertIn(pkg, solver)


if __name__ == "__main__":
    unittest.main()
