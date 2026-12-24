#!/usr/bin/env python3
"""Copy the key directory of the assistant to its one other place (DEC-137, REV-1231). IT runs it every hour.

    copy_ai_keys.py <key directory> <copy>

Both arguments are mounted volumes; the copy lies on another machine that holds no dump. Standard library
only: no Django, no settings, no database. Run it as root or as the user of the program. Runbook:
``docs/ops/BACKUP_RESTORE.md``, section 12; timer: ``ops/systemd/aleekhan-ai-key-copy.timer``.

* A key leaves the copy only when its ``ai-YYYY-MM.destroyed`` file is in the key directory. A key that has
  just vanished there is what the copy is for: it stays, and the exit code is 1.
* Only a whole key (32 bytes) is copied, and a good key in the copy is never replaced by another one.
* An empty directory, or one of the two not mounted: nothing is changed, exit code 1.

Prints counts, and the names of the months with a fault. Never a key or a path.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import stat
import sys
from pathlib import Path

KEY_BYTES = 32
FILE = re.compile(r"(ai-\d{4}-(?:0[1-9]|1[0-2]))\.(key|destroyed)")


class Refused(Exception):
    """Nothing was changed."""


def volume(name: str, what: str) -> Path:
    path = Path(name)
    if path.is_symlink() or not path.is_dir() or not os.path.ismount(path):
        raise Refused(f"{what} is not mounted")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise Refused(f"{what} is open to others (0700 is needed)")
    return path


def months(root: Path) -> tuple[set[str], set[str]]:
    """Names with a key file, and names with the marker of a destroyed key."""
    found = [m for m in (FILE.fullmatch(p.name) for p in root.iterdir()) if m]
    return ({m[1] for m in found if m[2] == "key"}, {m[1] for m in found if m[2] == "destroyed"})


def key_of(root: Path, name: str) -> bytes | None:
    """The key, or ``None`` when the file does not hold one (or is no plain file)."""
    try:
        fd = os.open(root / f"{name}.key", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        content = os.read(fd, KEY_BYTES + 1)
    finally:
        os.close(fd)
    return content if len(content) == KEY_BYTES else None


def sync(root: Path) -> None:
    fd = os.open(root, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def put(root: Path, file: str, content: bytes) -> None:
    """Whole or not at all: written beside, on disk, then named."""
    temp = root / f".{file}.{secrets.token_hex(8)}.tmp"
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, root / file)
    finally:
        temp.unlink(missing_ok=True)
    sync(root)


def remove(root: Path, name: str) -> int:
    """Marker first, as the program does it: an interrupted removal is finished by the next run."""
    if not (root / f"{name}.destroyed").exists():
        put(root, f"{name}.destroyed", b"")
    files = [p for p in (root / f"{name}.key", *root.glob(f".{name}.key.*.tmp")) if os.path.lexists(p)]
    for path in files:
        path.unlink(missing_ok=True)
    sync(root)
    return len(files)


def copy(source: Path, target: Path) -> dict[str, object]:
    keys, gone = months(source)
    if not keys | gone:
        raise Refused("the key directory is empty")
    if source.samefile(target):
        raise Refused("both directories are the same")
    out: dict[str, int] = {"copied": 0, "unchanged": 0, "removed": 0}
    faults: dict[str, str] = {}

    def attempt(name: str, step: str) -> None:
        if step == "remove":
            out["removed"] += remove(target, name) > 0
            return
        key = key_of(source, name)
        if key is None:
            if (source / f"{name}.destroyed").exists():  # destroyed while this ran: the next run removes it
                return
            faults[name] = "DAMAGED_ON_THE_SERVER"
        elif (target / f"{name}.destroyed").exists():
            faults[name] = "DESTROYED_IN_THE_COPY"
        elif (there := key_of(target, name)) == key:
            out["unchanged"] += 1
        elif there is not None:
            faults[name] = "ANOTHER_KEY_IN_THE_COPY"
        else:
            put(target, f"{name}.key", key)
            out["copied"] += 1

    # destructions first; one month that makes trouble does not hold up the others
    for name, step in [*((n, "remove") for n in sorted(gone)), *((n, "copy") for n in sorted(keys - gone))]:
        try:
            attempt(name, step)
        except OSError:
            faults[name] = "NOT_WRITTEN"
    there, there_gone = months(target)
    for name in sorted((there | there_gone) - keys - months(source)[1]):
        faults[name] = "MISSING_ON_THE_SERVER"  # kept: this is what the copy is for
    return {**out, "faults": faults}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: copy_ai_keys.py <key directory> <copy>", file=sys.stderr)
        return 2
    try:
        done = copy(volume(argv[0], "the key directory"), volume(argv[1], "the copy"))
    except Refused as exc:
        print(f"NOT copied: {exc}", file=sys.stderr)
        return 1
    except OSError:  # its text holds the path
        print("NOT copied: a directory cannot be read or written", file=sys.stderr)
        return 1
    print(json.dumps(done, sort_keys=True))
    return 1 if done["faults"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
