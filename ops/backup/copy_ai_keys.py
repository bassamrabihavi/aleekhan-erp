#!/usr/bin/env python3
"""Copy the key directory of the assistant to its one other place (DEC-137, REV-1231). IT runs it every hour.

    copy_ai_keys.py [--first-run] <key directory> <copy>

Both arguments are mounted volumes; the copy lies on another machine that holds no dump. Standard library
only: no Django, no settings, no database. Run it as root or as the user of the program. Runbook:
``docs/ops/BACKUP_RESTORE.md``, section 12; timer: ``ops/systemd/aleekhan-ai-key-copy.timer``.

* A key leaves the copy only when its ``ai-YYYY-MM.destroyed`` file is in the key directory. A key that has
  just vanished there is what the copy is for: it stays, and the exit code is 1.
* Only a whole key (32 bytes) is copied, and a good key in the copy is never replaced by another one.
* Both directories carry the same ``copy-id`` (a random word, no secret), written once by ``--first-run``.
  Without it, or with another one, nothing is changed: it is the directory of another server, or an empty one.
* The copy also names its server (``copy-machine``, a hash of ``/etc/machine-id``). A test server that was
  filled from the real key directory has the same ``copy-id`` but is another machine: refused (REV-1253). A
  new server that takes over runs ``--first-run`` once; it stops if a key would leave the copy by it
  (REV-1262). A clone that kept the machine id is not recognised.
* One of the two not mounted, or two different good keys of one month: nothing is changed, exit code 1.

Prints counts, and the names of the months with a fault. Never a key or a path.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import sys
from pathlib import Path

KEY_BYTES = 32
ID = "copy-id"  # which copy belongs to which key directory (REV-1243)
SERVER = "copy-machine"  # in the copy only: which server it is of (REV-1253)
MACHINE_ID = Path("/etc/machine-id")
ID_FORM = re.compile(r"[0-9a-f]{32}")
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


def read(path: Path) -> bytes | None:
    """The first bytes of a plain file, ``None`` when there is no such file.
    All else is an ``OSError``: what cannot be read is not the same as what is not there (REV-1242)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("not a plain file")
        return os.read(fd, 2 * KEY_BYTES + 1)
    finally:
        os.close(fd)


def key_of(root: Path, name: str) -> bytes | None:
    """The key, or ``None`` when the file is not there or was read and does not hold one."""
    content = read(root / f"{name}.key")
    return content if content is not None and len(content) == KEY_BYTES else None


def id_of(root: Path) -> str | None:
    content = read(root / ID)
    if content is None:
        return None
    text = content.decode("ascii", "replace").strip()
    if not ID_FORM.fullmatch(text):
        raise Refused("a copy-id file is damaged")
    return text


def this_server() -> str:
    """Not the machine id itself: that is not for other machines (``man machine-id``)."""
    content = read(MACHINE_ID)
    if content is None or not ID_FORM.fullmatch(text := content.decode("ascii", "replace").strip()):
        raise Refused("this machine has no machine id")
    return hashlib.sha256(f"aleekhan ai key copy {text}".encode()).hexdigest()


def server_of(target: Path) -> str:
    return (read(target / SERVER) or b"").decode("ascii", "replace").strip()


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


def compared(source: Path, target: Path) -> tuple[set[str], set[str]]:
    """Months whose good keys are the same on both sides, and months where they differ."""
    same, other = set(), set()
    for name in months(source)[0] & months(target)[0]:
        try:
            here, there = key_of(source, name), key_of(target, name)
        except OSError:  # named by the copy itself
            continue
        if here is not None and there is not None:
            (same if here == there else other).add(name)
    return same, other


def pair(source: Path, target: Path) -> None:
    """``--first-run``: say once, by hand, that this copy belongs to this key directory."""
    server, there = this_server(), id_of(target)
    if there is not None and (there != id_of(source) or server_of(target) == server):
        raise Refused("this copy belongs to a key directory already")
    same, other = compared(source, target)
    if other or (months(target)[0] and not same):
        raise Refused("the copy holds keys of another key directory")
    keys, gone = months(target)
    if months(source)[1] & (keys - gone):  # by the server of this copy it would have been removed (REV-1262)
        raise Refused(
            "a key of the copy is destroyed in this directory: on a test server unmount this copy, "
            "else BACKUP_RESTORE.md, section 12"
        )
    mine = id_of(source)
    if mine is None:
        mine = secrets.token_hex(16)
        put(source, ID, mine.encode())
        # the program and a repair by its user must be able to read it like the keys beside it
        owner = source.stat()
        os.chown(source / ID, owner.st_uid, owner.st_gid)
    put(target, SERVER, server.encode())
    put(target, ID, mine.encode())  # last: an interrupted first run is repeated


def belong_together(source: Path, target: Path) -> None:
    here, there = id_of(source), id_of(target)
    if there is None:
        raise Refused("this copy was never connected to a key directory (--first-run)")
    if here is None:
        raise Refused("the key directory has no copy-id: another directory, or an empty one after a loss")
    if here != there:
        raise Refused("this is the copy of another key directory")
    if server_of(target) != this_server():
        raise Refused(
            "this is the copy of another server. On a test server: unmount this copy, do not connect it. "
            "For a new server that takes over: BACKUP_RESTORE.md, section 12"
        )


def copy(source: Path, target: Path) -> dict[str, object]:
    belong_together(source, target)
    out: dict[str, int] = {"copied": 0, "unchanged": 0, "removed": 0}
    if other := compared(source, target)[1]:  # before anything is removed
        return {**out, "faults": dict.fromkeys(sorted(other), "ANOTHER_KEY_IN_THE_COPY")}
    keys, gone = months(source)
    faults: dict[str, str] = {}

    def attempt(name: str, step: str) -> None:
        if step == "remove":
            out["removed"] += remove(target, name) > 0
            return
        try:
            key = key_of(source, name)
        except OSError:
            key = None
        if key is None:
            if (source / f"{name}.destroyed").exists():  # destroyed while this ran: the next run removes it
                return
            faults[name] = "DAMAGED_ON_THE_SERVER"
        elif (target / f"{name}.destroyed").exists():
            faults[name] = "DESTROYED_IN_THE_COPY"
        else:
            try:
                there = key_of(target, name)
            except OSError:
                faults[name] = "UNREADABLE_IN_THE_COPY"
                return
            if there == key:
                out["unchanged"] += 1
            elif there is not None:  # changed while this ran
                faults[name] = "ANOTHER_KEY_IN_THE_COPY"
            else:  # not there, or read and no whole key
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
    first = argv[:1] == ["--first-run"]
    places = argv[first:]
    if len(places) != 2 or places[0].startswith("-"):
        print("usage: copy_ai_keys.py [--first-run] <key directory> <copy>", file=sys.stderr)
        return 2
    try:
        source, target = volume(places[0], "the key directory"), volume(places[1], "the copy")
        if source.samefile(target):
            raise Refused("both directories are the same")
        if first:
            pair(source, target)
        done = copy(source, target)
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
