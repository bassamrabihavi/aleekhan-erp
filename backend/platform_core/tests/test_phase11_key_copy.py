"""REV-1231: the hourly copy of the key directory (``ops/backup/copy_ai_keys.py``). Real directories and
invented keys; only the question whether a directory is a mount is answered by the test."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import stat
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
A, B, C = "ai-2026-11", "ai-2026-12", "ai-2027-01"
KEY = {A: b"\x0a" * 32, B: b"\x0b" * 32, C: b"\x0c" * 32}


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("copy_ai_keys", ROOT / "ops/backup/copy_ai_keys.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Pair:
    def __init__(
        self, tmp: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self.script, self.capsys = _load(), capsys
        self.here, self.copy = tmp / "keys", tmp / "copy"
        self.mounted = {str(self.here), str(self.copy)}
        for d in (self.here, self.copy):
            d.mkdir(mode=0o700)
        monkeypatch.setattr(self.script.os.path, "ismount", lambda p: str(p) in self.mounted)

    def put(self, *files: str, where: Path | None = None) -> None:
        for name in files:
            ref, kind = name.split(".")
            (where or self.here).joinpath(name).write_bytes(KEY[ref] if kind == "key" else b"")

    def run(self, code: int = 0) -> dict[str, Any]:
        assert self.script.main([str(self.here), str(self.copy)]) == code
        out, err = self.capsys.readouterr()
        assert str(self.here) not in out + err and not any(k.decode() in out + err for k in KEY.values())
        result: dict[str, Any] = json.loads(out) if out else {"refused": err.strip()}
        return result

    def copied(self) -> dict[str, bytes]:
        return {p.name: p.read_bytes() for p in self.copy.iterdir()}


@pytest.fixture
def pair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Pair:
    return Pair(tmp_path, monkeypatch, capsys)


def test_keys_and_destructions_reach_the_copy(pair: Pair) -> None:
    pair.put(f"{A}.key", f"{B}.key")
    assert pair.run() == {"copied": 2, "unchanged": 0, "removed": 0, "faults": {}}
    assert pair.copied() == {f"{A}.key": KEY[A], f"{B}.key": KEY[B]}
    assert stat.S_IMODE((pair.copy / f"{A}.key").stat().st_mode) == 0o600
    (pair.here / f"{A}.key").unlink()
    pair.put(f"{A}.destroyed")
    (pair.copy / f".{A}.key.0011223344556677.tmp").write_bytes(KEY[A])  # what a crash of the copy left
    assert pair.run() == {"copied": 0, "unchanged": 1, "removed": 1, "faults": {}}
    assert pair.copied() == {f"{A}.destroyed": b"", f"{B}.key": KEY[B]}
    assert pair.run()["removed"] == 0
    (pair.here / f"{B}.key").unlink()  # the last one: only markers are left (REV-1226)
    pair.put(f"{B}.destroyed")
    assert pair.run()["removed"] == 1 and set(pair.copied()) == {f"{A}.destroyed", f"{B}.destroyed"}


@pytest.mark.parametrize("fault", ["missing", "short", "long", "folder", "link"])
def test_a_key_that_is_lost_or_damaged_here_stays_in_the_copy(pair: Pair, fault: str) -> None:
    """The case of the reviewer: another file is there, so the directory looks right."""
    pair.put(f"{A}.destroyed", f"{B}.key", f"{C}.key")
    pair.run()
    file = pair.here / f"{C}.key"
    file.unlink()
    if fault == "folder":
        file.mkdir()
    elif fault == "link":
        file.symlink_to(pair.here / f"{B}.key")
    elif fault != "missing":
        file.write_bytes(b"\x01" * (5 if fault == "short" else 33))
    done = pair.run(1)
    assert done["faults"] == {C: "MISSING_ON_THE_SERVER" if fault == "missing" else "DAMAGED_ON_THE_SERVER"}
    assert pair.copied()[f"{C}.key"] == KEY[C] and done["unchanged"] == 1


def test_a_directory_that_is_being_filled_again_loses_nothing(pair: Pair) -> None:
    pair.put(f"{A}.destroyed", f"{B}.key", f"{C}.key")
    pair.run()
    before = pair.copied()
    for p in pair.here.iterdir():
        p.unlink()
    pair.put(f"{B}.key")
    done = pair.run(1)
    assert pair.copied() == before
    assert done["faults"] == {A: "MISSING_ON_THE_SERVER", C: "MISSING_ON_THE_SERVER"}


def test_a_fault_of_one_month_does_not_hold_up_a_destruction(pair: Pair) -> None:
    pair.put(f"{A}.key", f"{B}.key", f"{C}.key")
    pair.run()
    (pair.here / f"{A}.key").write_bytes(b"")
    (pair.here / f"{B}.key").unlink()
    pair.put(f"{B}.destroyed")
    assert pair.run(1)["removed"] == 1
    assert set(pair.copied()) == {f"{A}.key", f"{B}.destroyed", f"{C}.key"}


def test_neither_a_destroyed_key_nor_another_one_is_copied(pair: Pair) -> None:
    pair.put(f"{A}.key", f"{B}.key")
    pair.put(f"{A}.destroyed", where=pair.copy)
    (pair.copy / f"{B}.key").write_bytes(KEY[C])
    before = pair.copied()
    assert pair.run(1)["faults"] == {A: "DESTROYED_IN_THE_COPY", B: "ANOTHER_KEY_IN_THE_COPY"}
    assert pair.copied() == before
    pair.put(f"{A}.destroyed")  # an old copy of the directory brought the key back beside its marker
    (pair.copy / f"{B}.key").write_bytes(b"\x01")  # a damaged file in the copy is replaced by a whole key
    assert pair.run()["copied"] == 1
    assert pair.copied() == {f"{A}.destroyed": b"", f"{B}.key": KEY[B]}


@pytest.mark.parametrize("fault", ["empty", "other files", "here", "copy", "open here", "open copy", "same"])
def test_nothing_changes_without_two_right_volumes(pair: Pair, fault: str) -> None:
    pair.put(f"{A}.key", f"{B}.destroyed")
    pair.put(f"{B}.key", where=pair.copy)
    if fault in ("empty", "other files"):
        for p in pair.here.iterdir():
            p.unlink()
        if fault == "other files":
            (pair.here / "lost+found").mkdir()
            (pair.here / "ai-notes.txt").touch()
    elif fault in ("here", "copy"):
        pair.mounted.discard(str(pair.here if fault == "here" else pair.copy))
    elif fault == "same":
        pair.copy, keep = pair.here, pair.copy
    else:
        (pair.here if fault == "open here" else pair.copy).chmod(0o750)
    before = pair.copied()
    assert "NOT copied" in pair.run(1)["refused"] and pair.copied() == before
    if fault == "same":
        assert (keep / f"{B}.key").exists()


def test_a_write_that_breaks_leaves_the_old_state(pair: Pair, monkeypatch: pytest.MonkeyPatch) -> None:
    pair.put(f"{A}.key", f"{B}.key")
    real = os.replace

    def broken(src: Any, dst: Any) -> None:
        if A in str(dst):
            raise OSError(28, str(dst))
        real(src, dst)

    monkeypatch.setattr(pair.script.os, "replace", broken)
    assert pair.run(1)["faults"] == {A: "NOT_WRITTEN"}
    assert pair.copied() == {f"{B}.key": KEY[B]}  # no part of the other one


def test_the_runbook_and_the_unit_use_this_script() -> None:
    """The document names the script, the mount in one chain, and stopping the timers before a repair."""
    text = (ROOT / "docs/ops/BACKUP_RESTORE.md").read_text(encoding="utf-8")
    blocks = [b.split("```")[0] for b in text.split("```bash")[1:]]
    [copy] = [b for b in blocks if "copy_ai_keys.py" in b]
    unit = (ROOT / "ops/systemd/aleekhan-ai-key-copy.service").read_text(encoding="utf-8")
    [command] = re.findall(r"^ExecStart=/usr/bin/(python3 .+)$", unit, re.M)
    assert command in copy and (ROOT / "ops/systemd/aleekhan-ai-key-copy.timer").exists()
    assert not any(re.search(r"^\s*rsync ", b, re.M) for b in blocks)
    [mount] = [b for b in blocks if "mount /var/lib/aleekhan/ai-keys" in b]
    lines = [x.strip() for x in mount.strip().splitlines() if not x.strip().startswith("#")]
    assert len(lines) == 4 and all(x.endswith("&&") for x in lines[:-1])
    stop = "systemctl stop aleekhan-ai-key-copy.timer aleekhan-ai-retention.timer"
    assert text.index(stop) < text.index("| Found | Do |")
