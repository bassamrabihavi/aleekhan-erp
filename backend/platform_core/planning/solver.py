"""Finite-capacity scheduler on a run snapshot (PHASE_05 / 05.3; ADR-001 "OR-Tools only for capacity
decisions"; Gate (a) / (b) / (d); INV-05-05, INV-05-06, INV-05-10, INV-05-17, INV-05-18; TC08, TC14).

Pure: the input is the JSON snapshot of :mod:`planning.snapshot`, the output plain values - no database. The
model (OR-Tools CP-SAT, pinned 9.15.6755):

* every serial is either scheduled completely on one eligible line or not at all (no split, DEC-092 (a));
* every operation of a scheduled serial gets one interval ``[start, start + duration)`` inside the horizon,
  after the run's release minute and after all its FINISH_START predecessors (INV-05-18); a WAIT operation
  starts when its last predecessor ends (calendar time, no resource);
* every non-WAIT operation lies inside one working window of its line, and each person / machine slot it uses
  holds it inside one of that resource's windows **on that line** (calendar, absences, downtime, transfers
  already applied by the snapshot) - one NoOverlap per resource and line;
* person units: one distinct person per required SKILL unit (APPROVED TRAINED skill, INV-05-10) and per free
  unit (``min_persons``); machine units: one distinct (machine, approved slot) per required machine-class
  unit;
* **no person and no machine slot ever holds two overlapping intervals** (NoOverlap per person and per
  machine slot, including the frozen operations of the committed schedule as fixed intervals; Gate (a));
* frozen operations keep their start, end, line and resources (INV-05-17) and are in every plan. "Scheduled"
  means the open operations of a serial: one in work whose open operations do not fit is left out, and only
  its frozen operations stay (REV-1952).

**Started serials come first** (REV-1956; so since 05.3, when a serial with frozen work was forced into the
plan): as many serials with frozen and open operations as fit together are planned, whatever it costs the
serials that have not started, and also when they are late. Only then the objective decides, also which
of them when not all fit. This is a step before the objective and not one more weight, so the largest model
that fits into :data:`_MAX_OBJECTIVE` is the same as without it. A serial with frozen
operations only does not count.

Objective (DEC-088 (a) order, TECHNICAL DEFAULT weights so each level dominates the next): unscheduled
serials, late FastTrack serials (WHAT_IF only), late serials, total lateness minutes, operations moved against
the committed schedule, sum of serial end minutes (compact plans). Weights that would overflow the model are
refused (``MODEL_TOO_LARGE``) instead of silently changing the order.

Reproducibility: one search worker and a fixed seed (same snapshot + same OR-Tools build -> same plan); a
time limit (``max_time_in_seconds``, for both steps together) and, for tests, a deterministic limit.
Cancellation: the search runs in a helper thread and the caller's ``should_stop`` is polled; a stop
request calls ``StopSearch`` and the result is marked ``stopped`` (the caller discards it - INV-05-06).

:func:`check_plan` is the **independent checker** (Gate a, TC08): it re-verifies a result from the snapshot
alone (overlaps, windows, precedence, units, skills) without trusting the model.
"""

from __future__ import annotations

import itertools
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any, Final

from ortools.sat.python import cp_model

SEED: Final = 5303  # fixed (reproducible); a TECHNICAL DEFAULT, not a business number
_MAX_OBJECTIVE: Final = 10**17  # fits numeric(24,6) of the run row and int64


class ModelTooLarge(Exception):
    """The lexicographic weights would overflow the 64-bit objective (run FAILED ``MODEL_TOO_LARGE``)."""


@dataclass(frozen=True)
class SolveParams:
    time_limit_s: float
    deterministic_limit: float | None = None
    seed: int = SEED
    workers: int = 1
    poll_s: float = 0.2


@dataclass
class OpResult:
    key: str
    serial_id: str
    start: int
    end: int
    line: str | None
    persons: list[str] = field(default_factory=list)
    machines: list[tuple[str, int]] = field(default_factory=list)
    fixed: bool = False


@dataclass
class SolveResult:
    cp_status: str  # OPTIMAL / FEASIBLE / INFEASIBLE / UNKNOWN / MODEL_INVALID
    stopped: bool = False
    objective: float | None = None
    bound: float | None = None
    wall_s: float = 0.0
    ops: dict[str, OpResult] = field(default_factory=dict)
    scheduled: list[str] = field(default_factory=list)
    unscheduled: list[str] = field(default_factory=list)
    serial_end: dict[str, int] = field(default_factory=dict)
    late_minutes: dict[str, int] = field(default_factory=dict)

    @property
    def has_plan(self) -> bool:
        return self.cp_status in ("OPTIMAL", "FEASIBLE") and not self.stopped


def map_status(result: SolveResult) -> tuple[str, str]:
    """(solver_status, stop_reason) of the run (TC14: a limit never reports OPTIMAL)."""
    if result.stopped:
        return result.cp_status, "CANCELLED"
    if result.cp_status == "OPTIMAL":
        return "OPTIMAL", "COMPLETED"
    if result.cp_status == "INFEASIBLE":
        return "INFEASIBLE", "COMPLETED"
    if result.cp_status in ("FEASIBLE", "UNKNOWN"):
        return result.cp_status, "TIME_LIMIT"
    return "MODEL_INVALID", "ERROR"


def relative_gap(result: SolveResult) -> float | None:
    if result.objective is None or result.bound is None:
        return None
    return abs(result.objective - result.bound) / max(1.0, abs(result.objective))


def closed(windows: list[list[int]], lo: int, hi: int) -> list[tuple[int, int]]:
    """Complement of ``windows`` inside ``[lo, hi)`` (the times a resource is NOT available)."""
    out: list[tuple[int, int]] = []
    cur = lo
    for a, b in sorted(windows):
        if b <= cur:
            continue
        if a > cur:
            out.append((cur, min(a, hi)))
        cur = max(cur, b)
        if cur >= hi:
            break
    if cur < hi:
        out.append((cur, hi))
    return [(a, b) for a, b in out if a < b]


def _weights(levels: list[int]) -> list[int]:
    """``levels`` = max value of each objective term, lowest priority first -> dominating weights."""
    weights: list[int] = []
    total = 0
    for mx in levels:
        w = total + 1
        weights.append(w)
        total += w * mx
        if total >= _MAX_OBJECTIVE:
            raise ModelTooLarge()
    return weights


def frozen_uses(snap: dict[str, Any]) -> dict[tuple[str, ...], list[tuple[int, int]]]:
    """When each person and machine slot is taken by frozen work. Two frozen uses never overlap in the
    committed version (EXCLUDE of 0047), but their minutes may share one when that version has seconds
    (REV-1959): such uses are one block here, and nothing else gets into the shared minute. A larger
    overlap would be damaged data: it stays two uses, for the checker to report (REV-1966)."""
    found: dict[tuple[str, ...], list[tuple[int, int]]] = defaultdict(list)
    for f in snap["frozen"]:
        for kind, rid, slot in f["resources"]:
            res = ("PERSON", rid) if kind == "PERSON" else ("MACHINE", rid, str(slot))
            found[res].append((int(f["start"]), int(f["end"])))
    out: dict[tuple[str, ...], list[tuple[int, int]]] = {}
    for key, uses in found.items():
        blocks: list[tuple[int, int]] = []
        for a, b in sorted(uses):
            if blocks and 0 < blocks[-1][1] - a <= 1:
                blocks[-1] = (blocks[-1][0], max(b, blocks[-1][1]))
            else:
                blocks.append((a, b))
        out[key] = blocks
    return out


class _Model:
    def __init__(self, snap: dict[str, Any]) -> None:
        self.snap = snap
        self.m = cp_model.CpModel()
        self.H = int(snap["horizon_minutes"])
        self.rel = int(snap["release_minute"])
        self.serials = {s["serial_id"]: s for s in snap["serials"]}
        self.ops = {o["key"]: o for o in snap["operations"]}
        self.ops_by_serial: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for o in snap["operations"]:
            self.ops_by_serial[o["serial_id"]].append(o)
        self.line_win = {ln["id"]: ln["windows"] for ln in snap["lines"]}
        self.persons = {p["id"]: p for p in snap["persons"]}
        self.machines = {m["id"]: m for m in snap["machines"]}
        self.max_dur = max([int(o["duration"]) for o in snap["operations"]] or [1])
        self.top = self.H + self.max_dur
        self._closed_cache: dict[tuple[str, ...], list[cp_model.IntervalVar]] = {}
        self.present: dict[str, cp_model.IntVar] = {}
        self.on: dict[tuple[str, str], cp_model.IntVar] = {}
        self.start: dict[str, cp_model.IntVar] = {}
        self.end: dict[str, cp_model.IntVar] = {}
        self.person_use: dict[tuple[str, str], cp_model.IntVar] = {}
        self.slot_use: dict[tuple[str, str, int], cp_model.IntVar] = {}
        self.res_intervals: dict[tuple[str, ...], list[cp_model.IntervalVar]] = defaultdict(list)
        self.serial_end: dict[str, cp_model.IntVar] = {}
        self.tard: dict[str, cp_model.IntVar] = {}
        self.late: dict[str, cp_model.IntVar] = {}
        self.moves: list[cp_model.IntVar] = []

    def _closed_ivs(self, key: tuple[str, ...], windows: list[list[int]]) -> list[cp_model.IntervalVar]:
        if key not in self._closed_cache:
            lo, hi = min(0, self.rel) - 1, self.top + 1
            self._closed_cache[key] = [
                self.m.new_fixed_size_interval_var(a, b - a, f"closed_{'_'.join(key)}_{a}")
                for a, b in closed(windows, lo, hi)
            ]
        return self._closed_cache[key]

    def _machine_windows(self, mid: str, line: str) -> list[list[int]] | None:
        mc = self.machines[mid]
        if line in mc["windows"]:
            return list(mc["windows"][line])
        if mc["shared"] and mc["home_line"] in mc["windows"]:
            return list(mc["windows"][mc["home_line"]])
        return None

    def _has_open_work(self, sid: str) -> bool:
        ops = self.ops_by_serial[sid]
        return not ops or any(o["fixed"] is None for o in ops)

    def _model_end(self, o: dict[str, Any]) -> cp_model.IntVar | int:
        """Fixed work may lie days before or after this horizon: the model only needs the order."""
        if o["fixed"] is None:
            return self.end[o["key"]]
        return max(-self.top, min(self.top, int(o["fixed"][1])))

    def started(self) -> set[str]:
        """Serials in work: some of their operations are fixed and some are still open."""
        return {
            sid
            for sid, ops in self.ops_by_serial.items()
            if any(o["fixed"] is None for o in ops) and any(o["fixed"] is not None for o in ops)
        }

    def build(self, *, only_count: bool = False) -> None:
        """``only_count``: the objective is the number of serials left out, nothing else."""
        m = self.m
        for sid, s in self.serials.items():
            p = m.new_bool_var(f"present_{sid}")
            self.present[sid] = p
            ons = []
            for ln in s["lines"]:
                v = m.new_bool_var(f"on_{sid}_{ln}")
                self.on[(sid, ln)] = v
                ons.append(v)
            if self._has_open_work(sid):  # ``present`` = its open work is planned; fixed work is always there
                m.add(sum(ons) == p)
            else:
                m.add(p == 1)
        for key, o in self.ops.items():  # pass 1: every operation's start / end (predecessors may come later)
            self._vars(key, o)
        for key, o in self.ops.items():  # pass 2: precedence, windows, resources
            self._op(key, o)
        # resources of frozen operations are fixed (even if the serial dropped out)
        for res, uses in frozen_uses(self.snap).items():
            for a, b in uses:
                self.res_intervals[res].append(m.new_fixed_size_interval_var(a, b - a, f"frz_{res[1]}"))
        for ivs in self.res_intervals.values():  # Gate (a): one resource, one interval at a time
            m.add_no_overlap(ivs)
        if only_count:
            m.minimize(sum(1 - p for p in self.present.values()))
        else:
            self._objective()

    def _vars(self, key: str, o: dict[str, Any]) -> None:
        m = self.m
        if o["fixed"] is not None:
            self.start[key] = m.new_constant(int(o["fixed"][0]))
            self.end[key] = m.new_constant(int(o["fixed"][1]))
            return
        st = m.new_int_var(self.rel, self.H, f"s_{key}")
        en = m.new_int_var(self.rel, self.top, f"e_{key}")
        m.add(en == st + int(o["duration"]))
        m.add(en <= self.H).only_enforce_if(self.present[o["serial_id"]])
        self.start[key], self.end[key] = st, en

    def _op(self, key: str, o: dict[str, Any]) -> None:
        m = self.m
        sid = o["serial_id"]
        s = self.serials[sid]
        present = self.present[sid]
        dur = int(o["duration"])
        if o["fixed"] is not None:
            return
        st, en = self.start[key], self.end[key]
        for pk in o["preds"]:
            if pk in self.ops:
                m.add(self.end[pk] <= st).only_enforce_if(present)
        if o["base_start"] is not None:
            mv = m.new_bool_var(f"mv_{key}")
            m.add(st == int(o["base_start"])).only_enforce_if(mv.Not())
            self.moves.append(mv)
        if o["op_kind"] == "WAIT":
            pred_ends = [self._model_end(self.ops[pk]) for pk in o["preds"] if pk in self.ops]
            if pred_ends:  # not before the release: the work before it may be long past (REV-1948)
                mx = m.new_int_var(self.rel, self.top, f"wmax_{key}")
                m.add_max_equality(mx, [*pred_ends, self.rel])
                m.add(st == mx).only_enforce_if(present)
            else:
                m.add(st == self.rel).only_enforce_if(present)
            return
        for ln in s["lines"]:
            iv = m.new_optional_interval_var(st, dur, en, self.on[(sid, ln)], f"ln_{key}_{ln}")
            m.add_no_overlap([iv, *self._closed_ivs(("L", ln), self.line_win.get(ln, []))])
        units: list[str | None] = [*o["skills"], *([None] * int(o["free_persons"]))]
        chosen_by_person: dict[str, list[cp_model.IntVar]] = defaultdict(list)
        for u, cls in enumerate(units):
            cands = [
                pid
                for pid, p in sorted(self.persons.items())
                if (cls is None or cls in p["skills"]) and set(p["windows"]) & set(s["lines"])
            ]
            xs = []
            for pid in cands:
                x = m.new_bool_var(f"x_{key}_{u}_{pid}")
                xs.append(x)
                chosen_by_person[pid].append(x)
            m.add(sum(xs) == present)
        for pid, xs in chosen_by_person.items():
            a = m.new_bool_var(f"a_{key}_{pid}")
            m.add(sum(xs) == a)  # a person fills at most one unit of an operation
            self.person_use[(key, pid)] = a
            self.res_intervals[("PERSON", pid)].append(
                m.new_optional_interval_var(st, dur, en, a, f"p_{key}_{pid}")
            )
            for ln in s["lines"]:
                on = self.on[(sid, ln)]
                ws = self.persons[pid]["windows"].get(ln)
                if ws is None:
                    m.add_bool_or([a.Not(), on.Not()])
                    continue
                z = m.new_bool_var(f"z_{key}_{pid}_{ln}")
                m.add_bool_and([a, on]).only_enforce_if(z)
                m.add_bool_or([a.Not(), on.Not()]).only_enforce_if(z.Not())
                iz = m.new_optional_interval_var(st, dur, en, z, f"pz_{key}_{pid}_{ln}")
                m.add_no_overlap([iz, *self._closed_ivs(("P", pid, ln), ws)])
        chosen_by_slot: dict[tuple[str, int], list[cp_model.IntVar]] = defaultdict(list)
        for u, cls in enumerate(o["machine_classes"]):
            ys = []
            for mid, mc in sorted(self.machines.items()):
                if mc["class_id"] != cls or not any(
                    self._machine_windows(mid, ln) is not None for ln in s["lines"]
                ):
                    continue
                for k in range(1, int(mc["slots"]) + 1):
                    y = m.new_bool_var(f"y_{key}_{u}_{mid}_{k}")
                    ys.append(y)
                    chosen_by_slot[(mid, k)].append(y)
            m.add(sum(ys) == present)
        for (mid, k), ys in chosen_by_slot.items():
            b = m.new_bool_var(f"b_{key}_{mid}_{k}")
            m.add(sum(ys) == b)
            self.slot_use[(key, mid, k)] = b
            self.res_intervals[("MACHINE", mid, str(k))].append(
                m.new_optional_interval_var(st, dur, en, b, f"m_{key}_{mid}_{k}")
            )
            for ln in s["lines"]:
                on = self.on[(sid, ln)]
                ws = self._machine_windows(mid, ln)
                if ws is None:
                    m.add_bool_or([b.Not(), on.Not()])
                    continue
                z = m.new_bool_var(f"mz_{key}_{mid}_{k}_{ln}")
                m.add_bool_and([b, on]).only_enforce_if(z)
                m.add_bool_or([b.Not(), on.Not()]).only_enforce_if(z.Not())
                iz = m.new_optional_interval_var(st, dur, en, z, f"mzi_{key}_{mid}_{k}_{ln}")
                m.add_no_overlap([iz, *self._closed_ivs(("M", mid, ln), ws)])

    def _objective(self) -> None:
        m = self.m
        unscheduled, ft_late, late_terms, tard_terms, ends = [], [], [], [], []
        for sid, s in self.serials.items():
            present = self.present[sid]
            ends_s = [self._model_end(o) for o in self.ops_by_serial[sid]]
            e = m.new_int_var(-self.top, self.top, f"se_{sid}")
            m.add_max_equality(e, ends_s)
            self.serial_end[sid] = e
            unscheduled.append(1 - present)
            ends.append(e)
            if s["due"] is not None:
                t = m.new_int_var(0, 2 * self.top + abs(int(s["due"])), f"t_{sid}")
                m.add(t >= e - int(s["due"])).only_enforce_if(present)
                lt = m.new_bool_var(f"late_{sid}")
                m.add(t == 0).only_enforce_if(lt.Not())
                self.tard[sid], self.late[sid] = t, lt
                tard_terms.append(t)
                late_terms.append(lt)
                if s["fast_track"]:
                    ft_late.append(lt)
        n_s, span = len(self.serials), 2 * self.top + 1
        due_span = max([abs(int(s["due"])) for s in self.serials.values() if s["due"] is not None] or [0])
        w_end, w_mv, w_tard, w_late, w_ft, w_uns = _weights(
            [n_s * span, len(self.moves), n_s * (span + due_span), n_s, n_s, n_s]
        )
        m.minimize(
            w_uns * sum(unscheduled)
            + w_ft * sum(ft_late)
            + w_late * sum(late_terms)
            + w_tard * sum(tard_terms)
            + w_mv * sum(self.moves)
            + w_end * sum(ends)
        )


_STATUS = {
    cp_model.OPTIMAL: "OPTIMAL",
    cp_model.FEASIBLE: "FEASIBLE",
    cp_model.INFEASIBLE: "INFEASIBLE",
    cp_model.UNKNOWN: "UNKNOWN",
    cp_model.MODEL_INVALID: "MODEL_INVALID",
}


def _search(
    model: _Model, params: SolveParams, should_stop: Callable[[], bool] | None
) -> tuple[cp_model.CpSolver, str, bool]:
    """One search in a helper thread: (solver, status, stopped)."""
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(params.time_limit_s)
    if params.deterministic_limit is not None:
        solver.parameters.max_deterministic_time = float(params.deterministic_limit)
    solver.parameters.num_workers = params.workers
    solver.parameters.random_seed = params.seed
    out: dict[str, Any] = {}

    def run() -> None:
        try:
            out["status"] = solver.solve(model.m)
        except BaseException as exc:  # pragma: no cover - surfaced below
            out["error"] = exc

    stopped = False
    worker = threading.Thread(target=run, name="capacity-solve", daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(params.poll_s)
        if worker.is_alive() and should_stop is not None and not stopped and should_stop():
            solver.stop_search()
            stopped = True
    if "error" in out:
        raise out["error"]
    return solver, _STATUS.get(out["status"], "UNKNOWN"), stopped


@dataclass
class _Started:
    """Answer of the first step: so many started serials can be planned together. ``gap`` = how far the
    number may be from the best one (0 = proven)."""

    planned: int
    gap: float
    stopped: bool
    deterministic_time: float


def _most_started(
    snap: dict[str, Any], started: set[str], params: SolveParams, should_stop: Callable[[], bool] | None
) -> _Started:
    """First step: the largest number of started serials whose open work fits. Serials that have not started
    can always be left out, so they are not even in this model; all frozen work is."""
    model = _Model(
        {
            **snap,
            "serials": [s for s in snap["serials"] if s["serial_id"] in started],
            "operations": [o for o in snap["operations"] if o["serial_id"] in started],
        }
    )
    model.build(only_count=True)
    solver, status, stopped = _search(model, params, should_stop)
    used = float(solver.deterministic_time)
    if status not in ("OPTIMAL", "FEASIBLE"):  # nothing found in time: no promise, and nothing is proven
        return _Started(0, 1.0, stopped, used)
    out, best = round(solver.objective_value), max(0.0, float(solver.best_objective_bound))
    gap = 0.0 if status == "OPTIMAL" else (out - best) / max(1, out)
    return _Started(len(started) - out, gap, stopped, used)


def solve(
    snap: dict[str, Any],
    params: SolveParams,
    *,
    should_stop: Callable[[], bool] | None = None,
) -> SolveResult:
    """Build and solve; ``should_stop`` is polled every ``poll_s`` from the calling thread (DB access stays
    on the caller's connection); a True answer stops the search (result ``stopped``).

    Two steps when serials have started (REV-1956): :func:`_most_started`, with at most half of the time, then
    the whole model with at least that number of them. OPTIMAL only when both steps are proven; otherwise the
    bound is taken down so far that the gap of the run is not smaller than the one of the first step."""
    if not snap["serials"]:
        return SolveResult(cp_status="OPTIMAL", objective=0.0, bound=0.0)
    model = _Model(snap)
    model.build()
    if should_stop is not None and should_stop():
        return SolveResult(cp_status="UNKNOWN", stopped=True)
    t0 = time.monotonic()
    first = _Started(0, 0.0, False, 0.0)
    started = model.started()
    if started:
        half = replace(
            params,
            time_limit_s=params.time_limit_s / 2,
            deterministic_limit=None
            if params.deterministic_limit is None
            else params.deterministic_limit / 2,
        )
        first = _most_started(snap, started, half, should_stop)
        if first.stopped:
            return SolveResult(cp_status="UNKNOWN", stopped=True, wall_s=time.monotonic() - t0)
        model.m.add(sum(model.present[sid] for sid in sorted(started)) >= first.planned)
        params = replace(
            params,
            time_limit_s=max(0.0, params.time_limit_s - (time.monotonic() - t0)),
            deterministic_limit=None
            if params.deterministic_limit is None
            else max(0.0, params.deterministic_limit - first.deterministic_time),
        )
    solver, status, stopped = _search(model, params, should_stop)
    if status == "OPTIMAL" and first.gap > 0:
        status = "FEASIBLE"
    res = SolveResult(cp_status=status, stopped=stopped, wall_s=time.monotonic() - t0)
    if status not in ("OPTIMAL", "FEASIBLE"):
        return res
    res.objective = float(solver.objective_value)
    res.bound = (
        min(float(solver.best_objective_bound), res.objective - first.gap * max(1.0, abs(res.objective)))
        if first.gap > 0
        else float(solver.best_objective_bound)
    )
    _extract(model, solver, res)
    return res


def _extract(model: _Model, solver: cp_model.CpSolver, res: SolveResult) -> None:
    frozen = {f["instance_id"]: f for f in model.snap["frozen"]}
    for sid, s in sorted(model.serials.items()):
        planned = solver.boolean_value(model.present[sid])
        (res.scheduled if planned else res.unscheduled).append(sid)
        line = next((ln for ln in s["lines"] if solver.boolean_value(model.on[(sid, ln)])), None)
        for o in model.ops_by_serial[sid]:
            key = o["key"]
            if o["fixed"] is not None:
                f = frozen[o["frozen"]]
                res.ops[key] = OpResult(
                    key,
                    sid,
                    int(f["start"]),
                    int(f["end"]),
                    f["line_id"],
                    persons=[r for k, r, _ in f["resources"] if k == "PERSON"],
                    machines=[(r, int(n)) for k, r, n in f["resources"] if k == "MACHINE"],
                    fixed=True,
                )
                continue
            if not planned:  # REV-1952: its open work is left out as a whole, what is fixed stays
                continue
            r = OpResult(
                key, sid, int(solver.value(model.start[key])), int(solver.value(model.end[key])), line
            )
            r.persons = sorted(
                pid for (k, pid), a in model.person_use.items() if k == key and solver.boolean_value(a)
            )
            r.machines = sorted(
                (mid, n) for (k, mid, n), b in model.slot_use.items() if k == key and solver.boolean_value(b)
            )
            res.ops[key] = r
        if not planned:  # no date follows from fixed work alone
            continue
        res.serial_end[sid] = max(res.ops[o["key"]].end for o in model.ops_by_serial[sid])
        if s["due"] is not None and res.serial_end[sid] > int(s["due"]):
            res.late_minutes[sid] = res.serial_end[sid] - int(s["due"])


# ---------------------------------------------------------------------------------------- independent checker
def _inside(a: int, b: int, windows: list[list[int]]) -> bool:
    return any(x <= a and b <= y for x, y in windows)


def check_plan(snap: dict[str, Any], res: SolveResult) -> list[str]:
    """Defects of a result, re-derived from the snapshot only (empty = the plan is valid)."""
    defects: list[str] = []
    H, rel = int(snap["horizon_minutes"]), int(snap["release_minute"])
    ops = {o["key"]: o for o in snap["operations"]}
    serials = {s["serial_id"]: s for s in snap["serials"]}
    persons = {p["id"]: p for p in snap["persons"]}
    machines = {m["id"]: m for m in snap["machines"]}
    lines = {ln["id"]: ln["windows"] for ln in snap["lines"]}
    busy: dict[tuple[str, ...], list[tuple[int, int, str]]] = defaultdict(list)
    for res_key, uses in frozen_uses(snap).items():
        busy[res_key] += [(a, b, f"frozen:{a}") for a, b in uses]
    for key, r in res.ops.items():
        o = ops[key]
        s = serials[o["serial_id"]]
        if r.fixed:
            continue
        if r.end - r.start != int(o["duration"]):
            defects.append(f"DURATION:{key}")
        if r.start < rel or r.end > H:
            defects.append(f"HORIZON:{key}")
        if r.line not in s["lines"]:
            defects.append(f"LINE:{key}")
        for pk in o["preds"]:
            if pk in res.ops and res.ops[pk].end > r.start:
                defects.append(f"PRECEDENCE:{pk}->{key}")
        if o["op_kind"] == "WAIT":
            continue
        if not _inside(r.start, r.end, lines.get(r.line or "", [])):
            defects.append(f"LINE_WINDOW:{key}")
        need = len(o["skills"]) + int(o["free_persons"])
        if len(r.persons) != need or len(set(r.persons)) != need:
            defects.append(f"PERSON_UNITS:{key}")
        free = list(r.persons)
        for cls in o["skills"]:
            match = next((pid for pid in free if cls in persons.get(pid, {}).get("skills", [])), None)
            if match is None:
                defects.append(f"SKILL:{key}:{cls}")
            else:
                free.remove(match)
        for pid in r.persons:
            if not _inside(r.start, r.end, persons.get(pid, {}).get("windows", {}).get(r.line or "", [])):
                defects.append(f"PERSON_WINDOW:{key}:{pid}")
            busy[("PERSON", pid)].append((r.start, r.end, key))
        if sorted(machines[mid]["class_id"] for mid, _ in r.machines if mid in machines) != sorted(
            o["machine_classes"]
        ) or len(set(r.machines)) != len(r.machines):
            defects.append(f"MACHINE_UNITS:{key}")
        for mid, slot in r.machines:
            mc = machines.get(mid)
            if mc is None or not 1 <= slot <= int(mc["slots"]):
                defects.append(f"MACHINE_SLOT:{key}:{mid}")
                continue
            ws = mc["windows"].get(r.line or "")
            if ws is None and mc["shared"]:
                ws = mc["windows"].get(mc["home_line"])
            if not _inside(r.start, r.end, ws or []):
                defects.append(f"MACHINE_WINDOW:{key}:{mid}")
            busy[("MACHINE", mid, str(slot))].append((r.start, r.end, key))
    by_serial: dict[str, list[str]] = defaultdict(list)
    for o in snap["operations"]:
        by_serial[o["serial_id"]].append(o["key"])
    for sid in res.scheduled:  # no partial plan: a scheduled serial has every operation
        defects.extend(f"MISSING:{k}" for k in by_serial[sid] if k not in res.ops)
    for sid in res.unscheduled:  # its fixed work stays, and only that
        for o in snap["operations"]:
            if o["serial_id"] == sid and (o["key"] in res.ops) != (o["fixed"] is not None):
                defects.append(f"PARTIAL:{o['key']}")
    for busy_key, ivs in busy.items():  # Gate (a): zero overlap per person / machine slot
        ivs.sort()
        for (_a1, b1, k1), (a2, _b2, k2) in itertools.pairwise(ivs):
            if a2 < b1:  # sorted by start: an overlap always shows between neighbours
                defects.append(f"OVERLAP:{'/'.join(busy_key)}:{k1}:{k2}")
    return defects
