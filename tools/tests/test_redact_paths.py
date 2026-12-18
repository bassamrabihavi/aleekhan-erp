"""Unit tests for tools/redact_paths.py (REV-0502, REV-0485, REV-0473). Synthetic account names only."""

import sys
import tempfile
import unittest
import unittest.mock
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import redact_paths as rp

NAME = "Syn.User"
HOST = "SYN-WORKSTATION-07"


class RedactTests(unittest.TestCase):
    def test_account_after_hyphen_in_temp_paths_is_redacted(self) -> None:  # REV-0487
        posix = rp.redact("/tmp/pytest-of-synuser/pytest-3/x", ["synuser"], [])  # noqa: S108 (evidence text, not a file)
        self.assertNotIn("synuser", posix)
        self.assertIn("pytest-of-<user>", posix)
        win = rp.redact(r"C:\\Temp\\pytest-of-synuser\\pytest-1", ["synuser"], [])
        self.assertNotIn("synuser", win)

    def test_home_paths_are_replaced(self) -> None:
        cases = {
            r"C:\Users\Syn.User\AppData\Local\x.log": r"~\AppData\Local\x.log",
            "C:/Users/Syn.User/AppData/x": "~/AppData/x",
            r'{"p": "C:\\Users\\Syn.User\\x"}': r'{"p": "~\\x"}',
            "/c/Users/Syn.User/AppData/node": "~/AppData/node",
            "/mnt/c/Users/Syn.User/x": "~/x",
            r"C:\Users\SYNUSE~1.USR\AppData\Local\Temp": r"~\AppData\Local\Temp",
            "/home/synuser/aleekhan": "~/aleekhan",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(rp.redact(raw, [NAME], []), expected)

    def test_account_name_is_replaced_and_other_text_kept(self) -> None:
        out = rp.redact("owner syn.user wrote F:/aleekhan/repo/file.txt", [NAME], [])
        self.assertEqual(out, "owner <user> wrote F:/aleekhan/repo/file.txt")

    def test_short_names_are_ignored(self) -> None:
        self.assertEqual(rp.redact("ab cd", [], []), "ab cd")

    def test_junit_hostname_attribute_is_redacted(self) -> None:
        """REV-0103: pytest junit xml records the workstation host name; evidence is public (DEC-046)."""
        xml = '<testsuite name="pytest" errors="0" hostname="ANY-OTHER-HOST" tests="3">'
        self.assertEqual(
            rp.redact(xml, [], []), '<testsuite name="pytest" errors="0" hostname="host-redacted" tests="3">'
        )

    def test_host_name_is_redacted_as_a_whole_word_only(self) -> None:
        out = rp.redact(f"run on {HOST.lower()} ({HOST}.corp.local); kept: X{HOST}Y", [], [HOST])
        self.assertEqual(out, f"run on <host> (<host>.corp.local); kept: X{HOST}Y")

    def test_in_place_rewrites_junit_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pytest.xml"
            p.write_text(f'<testsuite hostname="{HOST}" timestamp="2026-11-04T00:00:00"/>', encoding="utf-8")
            self.assertEqual(rp.main(["--in-place", str(p), str(Path(tmp) / "missing.xml")]), 0)
            self.assertEqual(
                p.read_text(encoding="utf-8"),
                '<testsuite hostname="host-redacted" timestamp="2026-11-04T00:00:00"/>',
            )

    def test_in_place_junit_xml_stays_well_formed(self) -> None:
        """REV-0485: host / account names in a junit file become XML-safe tokens; the file parses."""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "pytest-unit.xml"
            p.write_text(
                '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" '
                f'hostname="{HOST}" tests="1"><testcase classname="t" name="x" file="/home/synuser/r/t.py">'
                f"<system-out>run by {NAME} on {HOST} in C:\\Users\\{NAME}\\repo</system-out>"
                "</testcase></testsuite></testsuites>",
                encoding="utf-8",
            )
            with (
                unittest.mock.patch.object(rp, "_account_names", return_value=[NAME]),
                unittest.mock.patch.object(rp, "_host_names", return_value=[HOST]),
            ):
                self.assertEqual(rp.main(["--in-place", str(p)]), 0)
            out = p.read_text(encoding="utf-8")
            root = ET.fromstring(out.encode("utf-8"))  # noqa: S314 - own test file; ParseError if not well-formed
            suite = root.find("testsuite")
            assert suite is not None
            self.assertEqual(suite.get("hostname"), "host-redacted")
            self.assertNotIn(HOST.lower(), out.lower())
            self.assertNotIn(NAME.lower(), out.lower())
            self.assertNotIn("synuser", out)
            self.assertIn("user-redacted", out)

    def test_plain_text_keeps_angle_tokens(self) -> None:
        self.assertEqual(rp.redact(f"on {HOST}", [NAME], [HOST]), "on <host>")

    def test_generic_account_root_is_not_rewritten_in_words(self) -> None:
        """REV-0473: running as "root" must not rewrite evidence keys; only the home path is replaced."""
        raw = '{"storage_root": "/root/.cache/x", "root_node": 1, "api": "/api/v1/bom/root/", "word": "root"}'
        self.assertEqual(
            rp.redact(raw, ["root"], []),
            '{"storage_root": "~/.cache/x", "root_node": 1, "api": "/api/v1/bom/root/", "word": "root"}',
        )
        with (
            unittest.mock.patch.dict("os.environ", {"USER": "root", "USERNAME": ""}),
            unittest.mock.patch.object(rp.getpass, "getuser", return_value="root"),
        ):
            self.assertEqual(rp._account_names(), [])

    def test_account_name_is_a_whole_word_only(self) -> None:
        self.assertEqual(
            rp.redact("synuser synuser_cache xsynuser", ["synuser"], []), "<user> synuser_cache xsynuser"
        )


if __name__ == "__main__":
    unittest.main()
