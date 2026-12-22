#!/usr/bin/env python3
"""Licence check of the shipped dependencies (PHASE_05 / 05.7). Standard library only; no network.

Inputs:

* the Python runtime lock ``backend/requirements.lock`` (every pinned package; the licence is read from the
  installed distribution metadata of the current interpreter - ``tools/lock_runtime.py --check`` proves the
  venv equals the lock): ``License-Expression`` (PEP 639), else a short ``License`` field, else the
  ``License ::`` trove classifiers;
* the frontend production dependencies of ``frontend/package-lock.json`` (entries without ``dev`` /
  ``devOptional``; the ``license`` field of the lock).

Policy: ``tools/licence_policy.json``. Every SPDX id of an expression (``AND`` / ``OR`` / parentheses) must
be in ``allowed`` (an ``OR`` expression passes when one branch passes); otherwise the package must be listed
under ``reviewed`` with the same licence string, a reason and the step that recorded it - else the check
FAILS (a copyleft or unknown licence never passes silently). Prints one line per package and exits 1 on any
FAIL. ``--json <file>`` writes the full table (package, version, licence, source, verdict).

    python tools/licence_check.py [--json out.json]
"""

from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "backend" / "requirements.lock"
NPM_LOCK = ROOT / "frontend" / "package-lock.json"
POLICY = Path(__file__).resolve().parent / "licence_policy.json"
_ENTRY = re.compile(r"([A-Za-z0-9_.-]+)==([^\s;]+)\s*(?:;\s*(.+))?")
_CLASSIFIER = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: BSD License": "BSD",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
    "License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "License :: OSI Approved :: GNU General Public License v3 (GPLv3)": "GPL-3.0-only",
}


def load_policy(path: Path = POLICY) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def python_packages(lock_text: str) -> list[tuple[str, str]]:
    out = []
    for raw in lock_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _ENTRY.fullmatch(line)
        if not m:
            raise ValueError(f"unexpected lock line: {line!r}")
        out.append((m.group(1), m.group(2)))
    return out


def python_licence(name: str) -> str:
    """The licence string declared by the installed distribution ("" when none is declared)."""
    meta = md.metadata(name)
    expr = (meta.get("License-Expression") or "").strip()
    if expr:
        return expr
    text = (meta.get("License") or "").strip()
    if text and len(text) <= 64 and "\n" not in text:
        return text
    mapped = sorted({_CLASSIFIER[c] for c in (meta.get_all("Classifier") or []) if c in _CLASSIFIER})
    return " OR ".join(mapped)


def npm_packages(lock: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for key, entry in sorted(lock.get("packages", {}).items()):
        if not key or entry.get("dev") or entry.get("devOptional"):
            continue
        out.append(
            (key.removeprefix("node_modules/"), str(entry.get("version", "")), str(entry.get("license", "")))
        )
    return out


def _ids(expr: str) -> list[list[str]]:
    """``A AND (B OR C)`` -> alternatives of conjunctions: [[A, B], [A, C]] (small expressions only)."""
    tokens = re.findall(r"\(|\)|AND|OR|[^\s()]+(?:\s+[^\s()]+)*?(?=\s+(?:AND|OR)\b|\s*\)|\s*$)", expr.strip())
    tokens = [t.strip() for t in tokens if t.strip()]

    def parse(pos: int) -> tuple[list[list[str]], int]:
        alts: list[list[str]] = [[]]
        op = "AND"
        while pos < len(tokens):
            t = tokens[pos]
            if t == ")":
                return alts, pos + 1
            if t in ("AND", "OR"):
                op = t
                pos += 1
                continue
            if t == "(":
                sub, pos = parse(pos + 1)
            else:
                sub, pos = [[t]], pos + 1
            if op == "OR":
                alts = alts + sub
            else:
                alts = [a + s for a in alts for s in sub]
        return alts, pos

    result, _ = parse(0)
    return [a for a in result if a]


def verdict(key: str, licence: str, policy: dict[str, Any]) -> str:
    allowed = set(policy["allowed"])
    aliases: dict[str, str] = policy.get("aliases", {})
    if licence.strip():
        alts = _ids(licence)
        if alts and any(all(aliases.get(x, x) in allowed for x in alt) for alt in alts):
            return "PASS"
    reviewed = policy.get("reviewed", {}).get(key)
    if (
        reviewed
        and reviewed.get("licence") == licence
        and reviewed.get("reason")
        and reviewed.get("recorded_in")
    ):
        return "REVIEWED"
    return "FAIL"


def check(policy: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for name, version in python_packages(LOCK.read_text(encoding="utf-8")):
        try:
            installed = md.version(name)
            lic = python_licence(name)
        except md.PackageNotFoundError:
            installed, lic = "", ""
        key = f"pypi:{name.lower()}"
        v = verdict(key, lic, policy)
        if installed != version:
            v = "FAIL"  # the venv does not match the lock: the licence read may be of another version
        rows.append({"package": key, "version": version, "licence": lic, "source": "metadata", "verdict": v})
    if NPM_LOCK.exists():
        for name, version, lic in npm_packages(json.loads(NPM_LOCK.read_text(encoding="utf-8"))):
            key = f"npm:{name}"
            rows.append(
                {
                    "package": key,
                    "version": version,
                    "licence": lic,
                    "source": "package-lock",
                    "verdict": verdict(key, lic, policy),
                }
            )
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)
    rows = check(load_policy())
    for r in rows:
        print(f"{r['verdict']:<8} {r['package']}=={r['version']}  [{r['licence'] or 'NOT DECLARED'}]")
    failed = [r for r in rows if r["verdict"] == "FAIL"]
    reviewed = [r for r in rows if r["verdict"] == "REVIEWED"]
    passed = len(rows) - len(failed) - len(reviewed)
    print(f"licence check: packages={len(rows)} pass={passed} reviewed={len(reviewed)} fail={len(failed)}")
    if args.json:
        args.json.write_text(
            json.dumps({"packages": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
