#!/usr/bin/env python3
"""Searches the text of a dump (``pg_restore -f``) for the pay values of ``phase10_seed.py``: as digits, and
inside a binary column, which a dump writes in hex, as text or as an integer. Prints counts, never a value.

Exit code 0 only when the search can be trusted and nothing is found: the values are there to be searched for,
and what must be in the dump is found in it (the person of every value, the ciphertext of every pay record).

Usage: phase10_dump_scan.py <dump as SQL> <file of the seed> <file with the ciphertexts in hex, one per line>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def forms(value: str) -> set[bytes]:
    number = int(value)
    return {
        value.encode(),
        value.encode().hex().encode(),
        value.encode("utf-16-le").hex().encode(),
        number.to_bytes(8, "big").hex().encode(),
        number.to_bytes(8, "little").hex().encode(),
    }


def main(dump: str, seed: str, ciphertexts: str) -> int:
    text = Path(dump).read_bytes()
    pay: dict[str, str] = json.loads(Path(seed).read_text(encoding="utf-8"))["pay"]
    cipher = Path(ciphertexts).read_bytes().split()
    must = [member.encode() for member in pay] + cipher
    found = sum(needle in text for needle in must)
    leaked = sum(any(form in text for form in forms(value)) for value in pay.values())
    trusted = len(pay) > 0 and len(cipher) >= len(pay) and found == len(must)
    print(json.dumps({"values": len(pay), "must_be_found": len(must), "found": found, "leaked": leaked}))
    return 0 if trusted and not leaked else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
