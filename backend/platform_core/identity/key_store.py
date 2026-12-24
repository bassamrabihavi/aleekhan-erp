"""Keys that can be destroyed: one file per key in a directory outside the database (DEC-137, step 11.7).

The assistant uses it for its keys of a month (``ai/text_keys.py``). The data keys of the server
(``identity/crypto.py``: MFA, stored files) are not here and cannot be destroyed by the program.

* ``<name>.key``        32 random bytes, mode 0600, in ``settings.ALEEKHAN_AI_KEY_DIR`` (mode 0700, owned by
  the user the program runs as);
* ``<name>.destroyed``  empty; the key of this name existed and never comes back;
* ``.<name>.*.tmp``     a key that is being written; a crash can leave one. Destroying removes it too.

A key appears under its name only when it is complete and on disk (hard link of a finished file, which also
never replaces an existing one). Files are read every time, so no process keeps a destroyed key. A directory
that is missing, not writable or open to others is refused: nothing is stored without a key.
No message, log line or exception of this module holds a key or the path.
"""

from __future__ import annotations

import os
import re
import secrets
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from django.conf import settings

from platform_core.engine.errors import DependencyUnavailable

KEY_BYTES: Final = 32
KEY, GONE, TEMP = ".key", ".destroyed", ".tmp"
_FILE = re.compile(r"\.?([a-z0-9-]{1,64})(?:\.key|\.destroyed|\.[0-9a-f]{16}\.tmp)")
_POSIX: Final = os.name == "posix"  # owner and mode mean nothing elsewhere (a developer's Windows machine)


class KeyStoreUnusable(DependencyUnavailable):
    """The directory, or a file in it, cannot be used. A fault of the server, not of one text."""


class KeyDamaged(KeyStoreUnusable):
    """The file of this key does not hold a key. The other keys of the directory can be used."""


class KeyMissing(DependencyUnavailable):
    """This key does not exist, or it was destroyed: what it sealed stays closed for good."""


@contextmanager
def _io(what: str) -> Iterator[None]:
    try:
        yield
    except OSError:  # its text holds the path
        raise KeyStoreUnusable(f"the key store cannot be used: {what}") from None


def _private(found: os.stat_result) -> bool:
    return not _POSIX or (found.st_uid == os.geteuid() and not stat.S_IMODE(found.st_mode) & 0o077)


def configured() -> bool:
    return bool(getattr(settings, "ALEEKHAN_AI_KEY_DIR", ""))


def directory() -> Path:
    """The directory, after every check. Reading needs the same as writing: a half usable store is a fault."""
    name = str(getattr(settings, "ALEEKHAN_AI_KEY_DIR", "") or "")
    if not name:
        raise KeyStoreUnusable("no directory for the keys of the assistant is configured")
    path = Path(name)
    with _io("directory"):
        found = path.lstat()
    if not stat.S_ISDIR(found.st_mode) or not _private(found):
        raise KeyStoreUnusable("the key directory must belong to the program and be closed to others (0700)")
    if stat.S_IMODE(found.st_mode) & 0o700 != 0o700 or not os.access(path, os.R_OK | os.W_OK | os.X_OK):
        raise KeyStoreUnusable("the key directory is not writable")
    documents = str(getattr(settings, "ALEEKHAN_DOCUMENT_STORAGE_ROOT", "") or "")
    if documents and path.resolve().is_relative_to(Path(documents).resolve()):
        raise KeyStoreUnusable("the key directory must not be inside the stored files (same backup)")
    return path


def _sync(root: Path) -> None:
    if _POSIX:
        fd = os.open(root, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _write(path: Path, content: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())


def destroyed(name: str) -> bool:
    root = directory()
    with _io("marker"):
        return (root / f"{name}{GONE}").exists()


def read(name: str) -> bytes:
    root = directory()
    if destroyed(name):  # also when an old copy of the directory brought the file back
        raise KeyMissing("the key of this text was destroyed")
    with _io("key file"):
        try:
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
            fd = os.open(root / f"{name}{KEY}", flags)
        except FileNotFoundError:
            raise KeyMissing("the key of this text does not exist") from None
        with os.fdopen(fd, "rb") as f:
            found = os.fstat(f.fileno())
            content = f.read(KEY_BYTES + 1)
    if not stat.S_ISREG(found.st_mode) or not _private(found):
        raise KeyStoreUnusable("a key file is open to others or belongs to another user")
    if len(content) != KEY_BYTES:
        raise KeyDamaged("a key file is damaged")
    return content


def create(name: str) -> bytes:
    """The key of this name. Of several creators the first one wins, and all of them get its key."""
    root = directory()
    if destroyed(name):
        raise KeyMissing("the key of this name was destroyed and is never made again")
    temp = root / f".{name}.{secrets.token_hex(8)}{TEMP}"
    with _io("new key"):
        try:
            _write(temp, secrets.token_bytes(KEY_BYTES))
            try:
                os.link(temp, root / f"{name}{KEY}")
            except FileExistsError:
                pass
        finally:
            temp.unlink(missing_ok=True)
        _sync(root)
    return read(name)


def _files(name: str, root: Path) -> list[Path]:
    """Everything that may hold the key: the file, and what a crash of :func:`create` left."""
    return [p for p in (root / f"{name}{KEY}", *root.glob(f".{name}.*{TEMP}")) if p.is_file()]


def holds(name: str) -> bool:
    root = directory()
    with _io("key file"):
        return bool(_files(name, root))


def names() -> list[str]:
    """Every name with a file, destroyed ones included."""
    root = directory()
    with _io("list"):
        found = (_FILE.fullmatch(p.name) for p in root.iterdir())
        return sorted({m.group(1) for m in found if m})


def destroy(name: str) -> bool:
    """Marker first, then the files: after a crash at any point the key is never used or made again, and the
    next call finishes. ``True`` when this call removed something. Removing a file does not overwrite its
    blocks on the disk (``docs/ops/BACKUP_RESTORE.md``, section 12)."""
    root = directory()
    with _io("destruction"):
        try:
            _write(root / f"{name}{GONE}", b"")
        except FileExistsError:
            pass
        _sync(root)
        files = _files(name, root)
        for path in files:
            path.unlink(missing_ok=True)
        _sync(root)
    return bool(files)
