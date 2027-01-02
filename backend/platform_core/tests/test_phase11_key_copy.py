"""REV-1231, 1242, 1243, 1253, 1262: the hourly copy of the keys (``ops/backup/copy_ai_keys.py``).
Real directories and invented keys; only whether a directory is a mount is answered by the test."""

from __future__ import annotations

import hashlib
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
ID = b"0123456789abcdef" * 2
OWN = {"copy-id", "copy-machine"}  # files that belong to the pairing, not to the keys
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
            (d / "copy-id").write_bytes(ID)  # as after --first-run
        self.machine = tmp / "machine-id"
        monkeypatch.setattr(self.script, "MACHINE_ID", self.machine)
        self.on("a" * 32)
        (self.copy / "copy-machine").write_text(self.script.this_server())
        monkeypatch.setattr(self.script.os.path, "ismount", lambda p: str(p) in self.mounted)

    def on(self, machine_id: str) -> None:
        self.machine.write_text(machine_id + "\n")

    def put(self, *files: str, where: Path | None = None) -> None:
        for name in files:
            ref, kind = name.split(".")
            (where or self.here).joinpath(name).write_bytes(KEY[ref] if kind == "key" else b"")

    def run(self, code: int = 0, *options: str) -> dict[str, Any]:
        assert self.script.main([*options, str(self.here), str(self.copy)]) == code
        out, err = self.capsys.readouterr()
        assert str(self.here) not in out + err and not any(k.decode() in out + err for k in KEY.values())
        result: dict[str, Any] = json.loads(out) if out else {"refused": err.strip()}
        return result

    def copied(self) -> dict[str, bytes]:
        return {p.name: p.read_bytes() for p in self.copy.iterdir() if p.name not in OWN}

    def ids(self) -> list[bytes | None]:
        files = [d / "copy-id" for d in (self.here, self.copy)]
        return [f.read_bytes() if f.exists() else None for f in files]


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
    for p in pair.here.glob("ai-*"):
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


def test_a_destroyed_key_is_not_copied_and_a_damaged_copy_is_repaired(pair: Pair) -> None:
    pair.put(f"{A}.key", f"{B}.key")
    pair.put(f"{A}.destroyed", where=pair.copy)
    before = pair.copied()
    assert pair.run(1)["faults"] == {A: "DESTROYED_IN_THE_COPY"}
    assert pair.copied() == {**before, f"{B}.key": KEY[B]}
    pair.put(f"{A}.destroyed")  # an old copy of the directory brought the key back beside its marker
    (pair.copy / f"{B}.key").write_bytes(b"\x01")  # read, and no whole key: replaced
    assert pair.run()["copied"] == 1
    assert pair.copied() == {f"{A}.destroyed": b"", f"{B}.key": KEY[B]}


def test_two_different_keys_of_a_month_stop_everything(pair: Pair) -> None:
    """REV-1243: before anything is removed."""
    pair.put(f"{A}.destroyed", f"{B}.key")
    pair.put(f"{A}.key", where=pair.copy)
    (pair.copy / f"{B}.key").write_bytes(KEY[C])
    before = pair.copied()
    assert pair.run(1) == {
        "copied": 0,
        "unchanged": 0,
        "removed": 0,
        "faults": {B: "ANOTHER_KEY_IN_THE_COPY"},
    }
    assert pair.copied() == before


@pytest.mark.parametrize("fault", ["refused", "folder", "link"])
def test_a_file_in_the_copy_that_cannot_be_read_is_not_replaced(
    pair: Pair, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """REV-1242: unreadable is not absent. The mode does not stop root, so the refusal is made by the test."""
    pair.put(f"{A}.key", f"{B}.key", f"{C}.destroyed")
    pair.put(f"{C}.key", where=pair.copy)
    file, real = pair.copy / f"{A}.key", os.open
    if fault == "folder":
        file.mkdir()
    elif fault == "link":
        file.symlink_to(pair.copy / "elsewhere")
    else:
        file.write_bytes(KEY[C])

        def refusing(path: Any, *rest: Any, **more: Any) -> int:
            if path == file:
                raise PermissionError(13, "refused")
            return real(path, *rest, **more)

        monkeypatch.setattr(pair.script.os, "open", refusing)
    done = pair.run(1)
    assert done == {"copied": 1, "unchanged": 0, "removed": 1, "faults": {A: "UNREADABLE_IN_THE_COPY"}}
    monkeypatch.undo()
    if fault == "refused":
        assert file.read_bytes() == KEY[C]
    else:
        assert file.is_dir() if fault == "folder" else file.is_symlink()


def test_a_directory_of_another_server_changes_nothing(pair: Pair) -> None:
    """REV-1243, the case of the reviewer: its marker would remove the good key of that month."""
    pair.put(f"{B}.key")
    pair.run()
    pair.put(f"{A}.destroyed", f"{C}.key", where=pair.copy)
    before = pair.copied()
    (pair.here / f"{B}.key").unlink()
    pair.put(f"{C}.destroyed", f"{A}.key")
    for wrong in (b"f" * 32, None, b"", b"no id"):  # another server; without one; damaged
        (pair.here / "copy-id").unlink(missing_ok=True)
        if wrong is not None:
            (pair.here / "copy-id").write_bytes(wrong)
        assert "NOT copied" in pair.run(1)["refused"] and pair.copied() == before
    assert "NOT copied" in pair.run(1, "--first-run")["refused"] and pair.copied() == before
    for d in (pair.here, pair.copy):  # two damaged ids are equal and say nothing
        (d / "copy-id").write_bytes(b"")
    assert "damaged" in pair.run(1)["refused"] and pair.copied() == before


def test_the_first_run_connects_both_once(pair: Pair) -> None:
    for d in (pair.here, pair.copy):
        (d / "copy-id").unlink()
    pair.put(f"{A}.key")
    assert "--first-run" in pair.run(1)["refused"] and pair.copied() == {}
    assert pair.run(0, "--first-run")["copied"] == 1
    here, there = pair.ids()
    assert here == there and here is not None and len(here) == 32 and here not in KEY.values()
    assert "already" in pair.run(1, "--first-run")["refused"]
    # the copy is lost: a new volume is connected to the same key directory
    for p in pair.copy.iterdir():
        p.unlink()
    assert pair.run(0, "--first-run")["copied"] == 1 and pair.ids() == [here, here]


def test_a_test_server_with_the_real_keys_changes_nothing(pair: Pair) -> None:
    """REV-1253: filled from the real key directory, so with its ``copy-id``; a key is destroyed there and
    then the real copy is mounted."""
    pair.put(f"{A}.key", f"{B}.key")
    pair.run()
    before = pair.copied()
    pair.on("b" * 32)
    (pair.here / f"{A}.key").unlink()
    pair.put(f"{A}.destroyed")
    told = pair.run(1)["refused"]
    assert "another server" in told and "BACKUP_RESTORE.md" in told and pair.copied() == before
    assert "--first-run" not in told  # REV-1262: here that is the dangerous step, and it stops
    name = (pair.copy / "copy-machine").read_text()
    assert "is destroyed in this directory" in pair.run(1, "--first-run")["refused"]
    assert pair.copied() == before and (pair.copy / "copy-machine").read_text() == name
    (pair.copy / "copy-machine").unlink()  # the name of the server is lost: not taken as right
    assert "another server" in pair.run(1)["refused"] and pair.copied() == before
    for wrong in ("", "uninitialized"):
        pair.on(wrong)
        assert "machine id" in pair.run(1)["refused"] and pair.copied() == before


def test_a_new_server_takes_the_copy_over_by_hand(pair: Pair) -> None:
    pair.put(f"{A}.key", f"{B}.key")
    pair.run()
    pair.on("b" * 32)
    pair.run(1)
    (pair.here / f"{B}.key").write_bytes(KEY[C])  # not the same keys: not taken over
    assert "another key directory" in pair.run(1, "--first-run")["refused"]
    pair.put(f"{B}.key")
    assert pair.run(0, "--first-run")["unchanged"] == 2 and pair.run()["unchanged"] == 2
    name = (pair.copy / "copy-machine").read_text()
    assert re.fullmatch(r"[0-9a-f]{64}", name) and name != hashlib.sha256(b"b" * 32).hexdigest()
    assert not (pair.here / "copy-machine").exists()  # else a copied key directory would bring it along
    pair.on("a" * 32)  # the old one must not come back unnoticed
    assert "another server" in pair.run(1)["refused"]
    (pair.here / "copy-id").write_bytes(b"f" * 32)  # the copy of somebody else, with the same keys or not
    assert "already" in pair.run(1, "--first-run")["refused"] and pair.ids() == [b"f" * 32, ID]


def test_a_first_run_removes_no_key(pair: Pair) -> None:
    """REV-1262, also for a copy whose ``copy-id`` is lost. A removal that the copy has begun itself is no
    obstacle; that is also how a person confirms it (runbook)."""
    pair.put(f"{A}.key", f"{B}.key")
    pair.run()
    (pair.here / f"{A}.key").unlink()
    pair.put(f"{A}.destroyed")
    (pair.copy / "copy-id").unlink()
    before = pair.copied()
    assert "is destroyed in this directory" in pair.run(1, "--first-run")["refused"]
    assert pair.copied() == before and pair.ids()[1] is None
    pair.put(f"{A}.destroyed", where=pair.copy)
    assert pair.run(0, "--first-run")["removed"] == 1
    assert pair.copied() == {f"{A}.destroyed": b"", f"{B}.key": KEY[B]}


@pytest.mark.parametrize("there", ["none", "same", "other", "different", "mixed"])
def test_the_first_run_takes_no_copy_of_somebody_else(pair: Pair, there: str) -> None:
    (pair.copy / "copy-id").unlink()
    pair.put(f"{A}.key")
    held = {"none": [], "same": [f"{A}.key", f"{B}.key"], "mixed": [f"{A}.key"]}
    pair.put(*held.get(there, [f"{B}.key"]), where=pair.copy)
    if there == "mixed":  # one month the same, another one not
        pair.put(f"{C}.key")
        (pair.copy / f"{C}.key").write_bytes(KEY[A])
    if there == "different":
        (pair.copy / f"{A}.key").write_bytes(KEY[C])
    before = pair.copied()
    if there in ("other", "different", "mixed"):
        assert "another key directory" in pair.run(1, "--first-run")["refused"]
        assert pair.copied() == before and pair.ids()[1] is None
    else:  # a key that is only in the copy stays, and is named
        faults = pair.run(int(there == "same"), "--first-run")["faults"]
        assert faults == ({B: "MISSING_ON_THE_SERVER"} if there == "same" else {})


def test_an_idle_server_is_no_fault(pair: Pair) -> None:
    """Before the first text, and when the very first and only key is destroyed: no key is common then."""
    assert pair.run() == {"copied": 0, "unchanged": 0, "removed": 0, "faults": {}}
    pair.put(f"{A}.key")
    pair.run()
    (pair.here / f"{A}.key").unlink()
    pair.put(f"{A}.destroyed")
    assert pair.run()["removed"] == 1 and pair.copied() == {f"{A}.destroyed": b""}
    assert pair.run() == {"copied": 0, "unchanged": 0, "removed": 0, "faults": {}}


@pytest.mark.parametrize("fault", ["empty", "other files", "here", "copy", "open here", "open copy", "same"])
def test_nothing_changes_without_two_right_volumes(pair: Pair, fault: str) -> None:
    pair.put(f"{A}.key", f"{B}.destroyed")
    pair.put(f"{B}.key", where=pair.copy)
    before, target = pair.copied(), pair.copy
    if fault in ("empty", "other files"):
        for p in pair.here.iterdir():
            p.unlink()
        if fault == "other files":
            (pair.here / "lost+found").mkdir()
            (pair.here / "ai-notes.txt").touch()
    elif fault in ("here", "copy"):
        pair.mounted.discard(str(pair.here if fault == "here" else pair.copy))
    elif fault == "same":
        pair.copy = pair.here
    else:
        (pair.here if fault == "open here" else pair.copy).chmod(0o750)
    kept = sorted(p.name for p in pair.here.iterdir())
    for options in ((), ("--first-run",)):
        assert "NOT copied" in pair.run(1, *options)["refused"]
    pair.copy = target
    assert pair.copied() == before and sorted(p.name for p in pair.here.iterdir()) == kept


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
