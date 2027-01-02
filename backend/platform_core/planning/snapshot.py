"""Frozen input snapshot of a solver run (PHASE_05 / 05.3; TC05, INV-05-15, INV-05-18, INV-05-10, INV-05-11,
INV-05-17, INV-05-19; DEC-085 / DEC-088 / DEC-089 / DEC-091 / DEC-014 (a) APPROVED; DEC-088 values and the
DEC-014 limit / freeze period OPEN).

:func:`build_snapshot` reads everything a run needs and returns plain JSON (ids as text, times as whole
minutes relative to ``horizon_from``, windows half-open ``[s, e)``); :func:`snapshot_hash` is the SHA-256 of
its canonical JSON. The run stores both; ``applyScenarioRun`` rebuilds the snapshot with the stored ``as_of``
and refuses when the hash differs (``INPUT_SNAPSHOT_STALE``). Nothing is invented:

* **demand** (C-194): ``planning_demand_v`` (CONFIRMED lines of released orders, the quantity still owed),
  limited to the scenario's scope rows when it has any; serials with frozen operations of the COMMITTED
  version are always in, with the quantity still owed. One that owes nothing any more (delivered, 09.6)
  keeps its frozen operations and gets no other one, no due date and no new commitment (REV-1942).
  A serial that still owes pieces but whose open work cannot be planned (no released route, no standard, no
  line, nobody for it) names the reason as before and stays in with its frozen operations only, without a
  commitment (``carried_only``, REV-1948); without a frozen operation it is not in the run at all.
* **operations** (INV-05-18): only from the OPC revision pinned by the serial's RELEASED technical package
  (else ``OPC_NOT_RELEASED``, the serial is not scheduled); optional operations are not scheduled;
  FINISH_START
  dependencies of that revision.
* **durations** (TIME-01): only from the PUBLISHED standard of the exact scope (``find_published``); in a
  WHAT_IF_UNVERIFIED scenario an APPROVED planning estimate may stand in (labelled); otherwise
  ``NO_APPROVED_STANDARD`` and the serial is not scheduled - never 0, never an average. Elapsed minutes: a
  machine operation lasts its machine minutes (setup + per unit x quantity), a person operation its person
  minutes, a WAIT operation its calendar minutes; whole minutes rounded **up**, at least 1. The persons /
  machines named by the OPC are held for the whole operation (crew-size effect on elapsed time is not decided:
  TECHNICAL DEFAULT, listed in the 05.3 report).
* **resources**: persons = roster entries with an ACTIVE shift assignment (calendar + crew of the
  assignment, minus RECORDED absences); skills = APPROVED TRAINED validities covering the whole horizon (a
  LEARNER is never a substitute, INV-05-10); machines = not RETIRED, of the required class, homed on the line
  (or ``shared``), capacity = the home line calendar minus downtime (INV-05-11), ``slots_approved`` parallel
  slots (NULL = 1, C-179). TOOL_KIND / RACK requirements are not modelled in PHASE_05: the serial lists
  ``TOOL_PROMISE`` as unverified (INV-05-19, C-167) and no TOOL / RACK allocation is ever written.
* **calendars** (DEC-013 (a)): committable kinds read APPROVED revisions only (no approved revision ->
  no window + ``CALENDAR_NOT_APPROVED``); WHAT_IF kinds may fall back to a DRAFT / SUBMITTED revision,
  labelled ``CALENDAR_UNAPPROVED_USED`` (never committable anyway).
* **transfers** (DEC-091 (a)): PROPOSED / APPROVED transfers of the scenario move the named persons /
  machines from the donor line to the receiver line inside the transfer period.
* **frozen operations** (INV-05-04 / -17): instances of the COMMITTED version marked ``frozen`` or starting
  before ``as_of`` + the freeze horizon (TECHNICAL DEFAULT 0 minutes until DEC-088 values exist) are fixed
  exactly as they are in that version: times, resources, quantity, minutes and standard. Whether the
  standard is still published and the route still has the operation is not asked (REV-1948); one that the
  released route does not have comes before the first open operations of the serial. A frozen operation
  stays in every later version, also when it is long past. ``applyScenarioRun`` refuses a run that moved
  one (``FROZEN_OPERATION_MOVED``).
* **FastTrack** (DEC-014 (a)): REQUESTED / APPROVED requests prioritise their serial **only in WHAT_IF runs**;
  in committable runs they are ignored with ``FASTTRACK_RULE_NOT_APPROVED`` (no approved cap / freeze values).
* **rule set** (DEC-088 (a)): :func:`current_rule_set` - TECHNICAL_DEFAULT until the employer's values are
  approved (no ``planning.solver.*`` parameter exists yet): such a run is never eligible for a FIRM
  commitment.
"""

from __future__ import annotations

import datetime as dt
import math
import uuid
from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal
from typing import Any, Final

from django.db import connection

from platform_core.commercial.models import CustomerOrderLine
from platform_core.engineering.models import PackageStatus, TechnicalPackage
from platform_core.engineering.opc_models import (
    OpcDependency,
    OpcOperation,
    OpcResourceRequirement,
    OperationKind,
    ResourceClass,
)
from platform_core.engineering.time_models import StandardBasis, StandardStatus, TimeStandard
from platform_core.engineering.time_standards import find_published
from platform_core.maintenance.models import Machine, MachineStatus
from platform_core.product_identity.models import Product, Style
from platform_core.resources.models import LineInstance, LineProductType, LineStatus
from platform_core.workforce.models import (
    AssignmentStatus,
    MemberStatus,
    ShiftAssignment,
    SkillLevel,
    SkillStatus,
    SkillValidity,
)

from . import calendar_windows as cw
from .capacity import absence_cuts, calendar_span, downtime_cuts, load_calendars
from .common import ALWAYS_UNVERIFIED_IN_PHASE05
from .models import (
    COMMITTABLE,
    FASTTRACK_OPEN,
    CapacityScenario,
    CommittedAllocation,
    EstimateStatus,
    FastTrackRequest,
    OperationInstance,
    PlanningEstimate,
    ResourceTransfer,
    ResourceTransferMachine,
    ResourceTransferMember,
    ScenarioKind,
    ScenarioOrderLine,
    ScheduleStatus,
    ScheduleVersion,
    Severity,
    TimeSource,
    TransferStatus,
)
from .p5common import canonical_json, dec_text, sha256_of
from .refusals import Violation

# 2: the quantity of every operation, frozen ones keep theirs (REV-1942); 3: frozen operations as committed,
# ``carried_only`` (REV-1948)
SNAPSHOT_VERSION: Final = 3
MAX_HORIZON_DAYS: Final = 92  # TECHNICAL DEFAULT (model size), not a business number
TECHNICAL_DEFAULT_RULE_SET: Final[dict[str, Any]] = {
    # DEC-088 (a): lexicographic order of the objective (serials in work come before it, see ``solver``);
    # the values (time limit, freeze horizon, FastTrack
    # cap / ageing) are the employer's - until approved these TECHNICAL DEFAULTS are labelled on every
    # run and a
    # run under them is never eligible for a FIRM commitment (DEC-085 (a)).
    "version": "technical-default-05.3",
    "status": "TECHNICAL_DEFAULT",
    "objective": ["UNSCHEDULED", "FASTTRACK_LATE", "LATE_SERIALS", "LATENESS_MIN", "MOVES", "END_MIN"],
    "freeze_minutes": 0,
    "default_time_limit_seconds": 30,
    "max_time_limit_seconds": 300,
}
_DEMAND_SQL: Final = (
    "SELECT order_line_id, customer_id, serial_id, product_id, style_id, style_revision_id, quantity, "
    "uom_code, requested_due_date FROM public.planning_demand_v"
)


def current_rule_set() -> dict[str, Any]:
    """The rule set a new run uses. Owner-approved values do not exist (DEC-088 values pending): always the
    labelled TECHNICAL DEFAULT. A later reviewed change reads the approved ``planning.solver.*``
    parameters."""
    return dict(TECHNICAL_DEFAULT_RULE_SET)


def snapshot_hash(snapshot: dict[str, Any]) -> str:
    return sha256_of(snapshot)


def to_min(t: dt.datetime, h0: dt.datetime) -> int:
    return math.floor((t - h0).total_seconds() / 60)


def to_min_up(t: dt.datetime, h0: dt.datetime) -> int:
    return math.ceil((t - h0).total_seconds() / 60)


def frozen_times(snap: dict[str, Any]) -> dict[str, tuple[dt.datetime, dt.datetime]]:
    """Operation key -> the exact start and end of a frozen operation. Its minutes in the snapshot are rounded
    outwards when its version and this horizon differ by seconds (a version older than the whole-minute rule,
    REV-1959), so the minutes are for the search only and what is written is this."""
    return {
        f"{f['serial_id']}:{f['opc_operation_id']}": (
            dt.datetime.fromisoformat(f["start_at"]),
            dt.datetime.fromisoformat(f["end_at"]),
        )
        for f in snap["frozen"]
    }


def _win_min(ws: Iterable[cw.Window], h0: dt.datetime) -> list[list[int]]:
    """Windows as whole minutes: start rounded up, end rounded down (capacity is never added)."""
    out = []
    for s, e in cw.merge(ws):
        a = math.ceil((s - h0).total_seconds() / 60)
        b = math.floor((e - h0).total_seconds() / 60)
        if a < b:
            out.append([a, b])
    return out


def _cut_min(ws: list[list[int]], lo: int, hi: int) -> tuple[list[list[int]], list[list[int]]]:
    """Split minute windows into (outside [lo, hi), inside [lo, hi))."""
    keep, moved = [], []
    for a, b in ws:
        if b <= lo or hi <= a:
            keep.append([a, b])
            continue
        if a < lo:
            keep.append([a, lo])
        if hi < b:
            keep.append([hi, b])
        moved.append([max(a, lo), min(b, hi)])
    return keep, moved


def _minutes_needed(per_unit: Decimal | None, setup: Decimal | None, qty: Decimal) -> Decimal | None:
    if per_unit is None:
        return None
    return (setup or Decimal(0)) + per_unit * qty


def _elapsed(m: Decimal) -> int:
    return max(1, math.ceil(m))


def demand_rows() -> list[dict[str, Any]]:
    """Released firm demand (``planning_demand_v``) rows."""
    with connection.cursor() as cur:
        cur.execute(_DEMAND_SQL)
        cols = [c[0] for c in cur.description or ()]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]


def _pieces_left(order_line_ids: list[str]) -> dict[uuid.UUID, int]:
    """How many pieces of each line have left the factory and are not owed again, as in the demand."""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT l.id, f.in_transit + f.delivered FROM public.commercial_customer_order_line l,"
            " LATERAL public.phase09_serial_facts(l.serial_id) f WHERE l.id = ANY(%s::uuid[])",
            [order_line_ids],
        )
        return {row[0]: int(row[1]) for row in cur.fetchall()}


class _Builder:
    def __init__(self, scenario: CapacityScenario, as_of: dt.datetime) -> None:
        self.sc = scenario
        self.as_of = as_of
        self.h0 = scenario.horizon_from
        self.h1 = scenario.horizon_to
        self.horizon = to_min(self.h1, self.h0)
        self.committable = scenario.kind in COMMITTABLE
        self.what_if = not self.committable
        self.rule_set = current_rule_set()
        self.violations: list[dict[str, Any]] = []
        self.calendar_revisions: dict[str, str] = {}
        self.first_day = cw.local_day(self.h0)
        self.last_day = cw.local_day(self.h1 - dt.timedelta(microseconds=1))

    # ------------------------------------------------------------------------------------- helpers
    def violate(self, code: Violation, severity: str, ref_kind: str = "", ref_id: str = "") -> None:
        row = {
            "code": code.value,
            "severity": severity,
            "ref_kind": ref_kind or None,
            "ref_id": ref_id or None,
        }
        if row not in self.violations:
            self.violations.append(row)

    def _span(self, defs: list[cw.CalendarDef], ref: str, crew: str | None = None) -> list[cw.Window]:
        span = calendar_span(defs, self.first_day, self.last_day, crew)
        for rid, status in span.revisions.items():
            self.calendar_revisions[rid] = status
            if status != "APPROVED":
                self.violate(Violation.CALENDAR_UNAPPROVED_USED, Severity.WARNING, "calendar_revision", rid)
        if span.uncovered_days:
            self.violate(
                Violation.CALENDAR_NOT_APPROVED,
                Severity.HARD if self.committable else Severity.WARNING,
                "calendar",
                ref,
            )
        if span.short_days:
            self.violate(Violation.CALENDAR_SHORT_DAY_UNSPECIFIED, Severity.WARNING, "calendar", ref)
        return cw.clip(span.windows, self.h0, self.h1)

    # ------------------------------------------------------------------------------------- build
    def build(self) -> dict[str, Any]:
        sc = self.sc
        committed = ScheduleVersion.objects.filter(status=ScheduleStatus.COMMITTED).first()
        frozen, base = self._committed_plan(committed)
        demand = {str(r["order_line_id"]): r for r in demand_rows()}
        scope = {
            str(x)
            for x in ScenarioOrderLine.objects.filter(scenario=sc).values_list("order_line_id", flat=True)
        }
        wanted = sorted(set(demand) & scope) if scope else sorted(demand)
        frozen_lines = {f["order_line_id"] for f in frozen} - set(wanted)
        rows = [demand[k] for k in (*wanted, *sorted(frozen_lines & set(demand)))]
        rows += self._extra_rows(sorted(frozen_lines - set(demand)))
        open_ft = {
            str(s)
            for s in FastTrackRequest.objects.filter(status__in=FASTTRACK_OPEN).values_list(
                "serial_id", flat=True
            )
        }
        transfers = self._transfers()
        serials, ops = [], []
        line_ids: set[str] = set()
        for row in sorted(rows, key=lambda r: str(r["serial_id"])):
            s, s_ops = self._serial(row, frozen, base, open_ft)
            if s is None:
                continue
            serials.append(s)
            ops.extend(s_ops)
            line_ids.update(s["lines"])
        for t in transfers:
            line_ids.update((t["from_line"], t["to_line"]))
        lines = self._lines(line_ids)
        persons = self._persons(line_ids, transfers)
        machines = self._machines(line_ids, transfers)
        serials, ops = self._check_candidates(serials, ops, persons, machines)
        if self.rule_set["status"] != "APPROVED":
            self.violate(
                Violation.RULE_SET_TECHNICAL_DEFAULT, Severity.WARNING, "rule_set", self.rule_set["version"]
            )
        return {
            "snapshot_version": SNAPSHOT_VERSION,
            "as_of": self.as_of.astimezone(dt.UTC).isoformat(),
            "scenario_id": str(sc.pk),
            "kind": sc.kind,
            "horizon_from": self.h0.astimezone(dt.UTC).isoformat(),
            "horizon_to": self.h1.astimezone(dt.UTC).isoformat(),
            "horizon_minutes": self.horizon,
            "release_minute": max(
                0, min(self.horizon, math.ceil((self.as_of - self.h0).total_seconds() / 60))
            ),
            "rule_set": self.rule_set,
            "base_schedule_version_id": str(committed.pk) if committed else None,
            "calendar_revisions": dict(sorted(self.calendar_revisions.items())),
            "lines": lines,
            "persons": persons,
            "machines": machines,
            "serials": serials,
            "operations": ops,
            "frozen": frozen,
            "transfers": transfers,
            "violations": sorted(
                self.violations, key=lambda v: (v["code"], v["ref_kind"] or "", v["ref_id"] or "")
            ),
        }

    def _extra_rows(self, order_line_ids: list[str]) -> list[dict[str, Any]]:
        """Lines with frozen operations that are no demand now (delivered, held), with what they still owe."""
        left = _pieces_left(order_line_ids)
        out = []
        for ln in CustomerOrderLine.objects.filter(pk__in=order_line_ids).select_related("order", "style"):
            out.append(
                {
                    "order_line_id": ln.pk,
                    "customer_id": ln.order.customer_id,
                    "serial_id": ln.serial_id,
                    "product_id": ln.style.product_id,
                    "style_id": ln.style_id,
                    "style_revision_id": ln.style_revision_id,
                    "quantity": ln.quantity - left[ln.pk],
                    "uom_code": ln.uom_id,
                    "requested_due_date": ln.requested_due_date,
                }
            )
        return out

    def _committed_plan(
        self, committed: ScheduleVersion | None
    ) -> tuple[list[dict[str, Any]], dict[tuple[str, str], int]]:
        if committed is None:
            return [], {}
        freeze_until = self.as_of + dt.timedelta(minutes=int(self.rule_set["freeze_minutes"]))
        frozen: list[dict[str, Any]] = []
        base: dict[tuple[str, str], int] = {}
        insts = list(
            OperationInstance.objects.filter(schedule_version=committed).order_by(
                "serial_id", "start_at", "id"
            )
        )
        allocs: dict[uuid.UUID, list[CommittedAllocation]] = defaultdict(list)
        for a in CommittedAllocation.objects.filter(schedule_version=committed).order_by(
            "resource_kind", "resource_id", "slot_no"
        ):
            allocs[a.operation_instance_id].append(a)
        for i in insts:
            key = (str(i.serial_id), str(i.opc_operation_id))
            base[key] = to_min(i.start_at, self.h0)
            if not (i.frozen or i.start_at < freeze_until):
                continue
            frozen.append(
                {
                    "instance_id": str(i.pk),
                    "serial_id": str(i.serial_id),
                    "order_line_id": str(i.order_line_id),
                    "opc_operation_id": str(i.opc_operation_id),
                    "line_id": str(i.line_id) if i.line_id else None,
                    "quantity": str(i.quantity),
                    "start_at": i.start_at.astimezone(dt.UTC).isoformat(),
                    "end_at": i.end_at.astimezone(dt.UTC).isoformat(),
                    "start": to_min(i.start_at, self.h0),
                    "end": to_min_up(i.end_at, self.h0),
                    "time_standard_id": str(i.time_standard_id) if i.time_standard_id else None,
                    "person_minutes": self._planned_minutes(a.person_min for a in allocs.get(i.pk, [])),
                    "machine_minutes": self._planned_minutes(a.machine_min for a in allocs.get(i.pk, [])),
                    "resources": [
                        [a.resource_kind, str(a.resource_id), a.slot_no] for a in allocs.get(i.pk, [])
                    ],
                }
            )
        return frozen, base

    @staticmethod
    def _planned_minutes(values: Iterable[Decimal | None]) -> str | None:
        """Every allocation of an operation holds the minutes of the whole operation."""
        return dec_text(next((v for v in values if v is not None), None))

    def _transfers(self) -> list[dict[str, Any]]:
        out = []
        rows = ResourceTransfer.objects.filter(
            scenario=self.sc, status__in=(TransferStatus.PROPOSED, TransferStatus.APPROVED)
        ).order_by("start_at", "id")
        for t in rows:
            out.append(
                {
                    "id": str(t.pk),
                    "from_line": str(t.from_line_id),
                    "to_line": str(t.to_line_id),
                    "start": max(0, to_min(t.start_at, self.h0)),
                    "end": min(self.horizon, to_min(t.end_at, self.h0)),
                    "members": sorted(
                        str(m)
                        for m in ResourceTransferMember.objects.filter(transfer=t).values_list(
                            "member_id", flat=True
                        )
                    ),
                    "machines": sorted(
                        str(m)
                        for m in ResourceTransferMachine.objects.filter(transfer=t).values_list(
                            "machine_id", flat=True
                        )
                    ),
                    "moved_person_minutes": 0,
                    "moved_machine_slot_minutes": 0,
                }
            )
        return out

    def _eligible_lines(self, product_id: Any, style_id: Any) -> list[str]:
        product = Product.objects.get(pk=product_id)
        style = Style.objects.get(pk=style_id)
        classes = {product.product_type_id, style.category_id}
        return sorted(
            {
                str(x)
                for x in LineProductType.objects.filter(
                    product_class_id__in=classes, line__status=LineStatus.ACTIVE
                ).values_list("line_id", flat=True)
            }
        )

    def _serial(
        self,
        row: dict[str, Any],
        frozen: list[dict[str, Any]],
        base: dict[tuple[str, str], int],
        open_ft: set[str],
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        sid = str(row["serial_id"])
        owed = Decimal(row["quantity"])
        mine = [f for f in frozen if f["serial_id"] == sid]
        unverified = list(ALWAYS_UNVERIFIED_IN_PHASE05)
        fixed = self._fixed_ops(sid, mine, base, unverified)
        lines = sorted({f["line_id"] for f in mine if f["line_id"]})
        pkg_id, open_ops, firm_ok = None, None, True
        if owed > 0:
            pkg_id, lines, open_ops, firm_ok = self._open_work(row, mine, base, lines, unverified)
        if open_ops is None and not fixed:
            return None, []
        carried_only = open_ops is None  # nothing but what is fixed already
        ft = sid in open_ft and not carried_only
        if ft and not self.what_if:
            self.violate(Violation.FASTTRACK_RULE_NOT_APPROVED, Severity.WARNING, "serial", sid)
        elif ft:
            self.violate(Violation.FASTTRACK_SIMULATED, Severity.WARNING, "serial", sid)
        due = None if carried_only else row["requested_due_date"]  # a delivered serial is not late
        due_min = None
        if due is not None:
            end_of_day = dt.datetime.combine(due + dt.timedelta(days=1), dt.time(0), tzinfo=cw.TEHRAN)
            due_min = to_min(end_of_day.astimezone(dt.UTC), self.h0)
        return (
            {
                "serial_id": sid,
                "order_line_id": str(row["order_line_id"]),
                "style_revision_id": str(row["style_revision_id"]),
                "package_id": pkg_id,
                "quantity": str(row["quantity"]),
                "uom": row["uom_code"],
                "due": due_min,
                "lines": lines,
                "fast_track": ft and self.what_if,
                "unverified": unverified,
                "firm_ok": firm_ok and self._standards_published(mine),
                "pinned_line": bool(mine),
                "carried_only": carried_only,
            },
            [*fixed, *(open_ops or [])],
        )

    @staticmethod
    def _standards_published(mine: list[dict[str, Any]]) -> bool:
        """DEC-085 (a): FIRM needs a PUBLISHED standard for every operation, the frozen ones too,
        and a measured one that is not flagged for re-study (DEC-011 items 7 / 8)."""
        used = {f["time_standard_id"] for f in mine}
        found = TimeStandard.objects.filter(
            pk__in=used - {None},
            status=StandardStatus.PUBLISHED,
            basis=StandardBasis.MEASURED,
            revalidation_required=False,
        ).count()
        return None not in used and found == len(used)

    def _requirements(
        self, op_ids: Iterable[Any], unverified: list[str]
    ) -> dict[uuid.UUID, list[tuple[str, str, int]]]:
        """Skills and machine classes per operation; a tool / rack makes the serial's plan unverified."""
        reqs: dict[uuid.UUID, list[tuple[str, str, int]]] = defaultdict(list)
        for r in OpcResourceRequirement.objects.filter(operation_id__in=list(op_ids)).order_by("id"):
            kind = ResourceClass.objects.filter(pk=r.resource_class_id).values_list("kind", flat=True).first()
            if kind in ("SKILL", "MACHINE_CLASS"):
                reqs[r.operation_id].append((str(kind), str(r.resource_class_id), max(1, int(r.quantity))))
                continue
            if "TOOL_PROMISE" not in unverified:  # TOOL_KIND / RACK: not modelled in PHASE_05 (INV-05-19)
                unverified.append("TOOL_PROMISE")
            self.violate(
                Violation.TOOL_CAPACITY_NOT_MODELLED, Severity.WARNING, "opc_operation", str(r.operation_id)
            )
        return reqs

    def _fixed_ops(
        self,
        sid: str,
        mine: list[dict[str, Any]],
        base: dict[tuple[str, str], int],
        unverified: list[str],
    ) -> list[dict[str, Any]]:
        """The frozen operations of a serial as the committed version has them (REV-1948): nothing of them is
        looked up again, neither in the released route nor among the published standards."""
        ids = [f["opc_operation_id"] for f in mine]
        kinds = {str(k): v for k, v in OpcOperation.objects.filter(pk__in=ids).values_list("pk", "op_kind")}
        self._requirements(ids, unverified)
        return [
            {
                "key": f"{sid}:{f['opc_operation_id']}",
                "serial_id": sid,
                "opc_operation_id": f["opc_operation_id"],
                "op_kind": kinds[f["opc_operation_id"]],
                "quantity": dec_text(Decimal(f["quantity"])),
                "duration": f["end"] - f["start"],
                "person_minutes": f["person_minutes"],
                "machine_minutes": f["machine_minutes"],
                "skills": [],
                "free_persons": 0,
                "machine_classes": [],
                "preds": [],
                "time_source": TimeSource.PUBLISHED_STANDARD,  # a committed version has no estimate
                "time_standard_id": f["time_standard_id"],
                "estimate_id": None,
                "frozen": f["instance_id"],
                "fixed": [f["start"], f["end"]],
                "fixed_resources": f["resources"],
                "base_start": base.get((sid, f["opc_operation_id"])),
            }
            for f in sorted(mine, key=lambda f: (f["start"], f["opc_operation_id"]))
        ]

    def _open_work(
        self,
        row: dict[str, Any],
        mine: list[dict[str, Any]],
        base: dict[tuple[str, str], int],
        pinned: list[str],
        unverified: list[str],
    ) -> tuple[str | None, list[str], list[dict[str, Any]] | None, bool]:
        """What is still to be planned of a serial that owes pieces: package, lines, operations of the
        released route that are not frozen, and whether all are timed by a standard. Operations ``None`` = it
        cannot be planned; the violation says why."""
        sid, sr_id, owed = str(row["serial_id"]), row["style_revision_id"], Decimal(row["quantity"])
        pkg = (
            TechnicalPackage.objects.filter(style_revision_id=sr_id, status=PackageStatus.RELEASED)
            .order_by("-revision_no")
            .first()
        )
        if pkg is None or pkg.released_opc_revision_id is None:
            self.violate(Violation.OPC_NOT_RELEASED, Severity.HARD, "serial", sid)
            return None, pinned, None, True
        lines = pinned or self._eligible_lines(row["product_id"], row["style_id"])
        if not lines:
            self.violate(Violation.NO_ELIGIBLE_LINE, Severity.HARD, "serial", sid)
            return str(pkg.pk), [], None, True
        frozen_ids = {f["opc_operation_id"] for f in mine}
        ops_rows = list(
            OpcOperation.objects.filter(
                opc_revision_id=pkg.released_opc_revision_id, optional=False
            ).order_by("seq_label", "id")
        )
        if not ops_rows:
            self.violate(Violation.OPC_NOT_RELEASED, Severity.HARD, "serial", sid)
            return str(pkg.pk), lines, None, True
        op_ids = {o.pk for o in ops_rows}
        off_route = sorted(f"{sid}:{x}" for x in frozen_ids - {str(x) for x in op_ids})
        fixed_keys = {f"{sid}:{x}" for x in frozen_ids}
        ops_rows = [o for o in ops_rows if str(o.pk) not in frozen_ids]
        preds: dict[str, list[str]] = defaultdict(list)
        for d in OpcDependency.objects.filter(opc_revision_id=pkg.released_opc_revision_id):
            if d.predecessor_id in op_ids and d.successor_id in op_ids:
                preds[str(d.successor_id)].append(f"{sid}:{d.predecessor_id}")
        reqs = self._requirements([o.pk for o in ops_rows], unverified)
        out_ops: list[dict[str, Any]] = []
        blocked = False
        firm_ok = True
        for o in ops_rows:
            before = preds.get(str(o.pk), [])
            if fixed_keys.issuperset(before):  # a first open operation: nothing fixed comes after it
                before = [*before, *off_route]
            skills: list[str | None] = []
            mclasses: list[str] = []
            for kind, cls, q in reqs.get(o.pk, []):
                if kind == "SKILL":
                    skills.extend([cls] * q)
                else:
                    mclasses.extend([cls] * q)
            free = max(0, int(o.min_persons) - len(skills))
            persons: list[str | None] = [*skills, *([None] * free)]
            if o.op_kind == OperationKind.WAIT:
                persons, mclasses = [], []
            if o.op_kind != OperationKind.WAIT and not persons and not mclasses:
                self.violate(Violation.OPERATION_WITHOUT_RESOURCE, Severity.HARD, "opc_operation", str(o.pk))
                blocked = True
            std = find_published(style_revision_id=sr_id, opc_operation_id=o.pk)
            source, std_id, est_id = TimeSource.PUBLISHED_STANDARD, None, None
            values: tuple[Decimal | None, ...]
            if std is not None:
                std_id = str(std.pk)
                # DEC-011 items 7 / 8: an estimate «تخمین» or a standard flagged for re-study is used,
                # labelled, but never makes the serial's commitment FIRM
                if std.basis == StandardBasis.ESTIMATE:
                    firm_ok = False
                    self.violate(
                        Violation.TIME_STANDARD_IS_ESTIMATE, Severity.WARNING, "time_standard", std_id
                    )
                if std.revalidation_required:
                    firm_ok = False
                    self.violate(
                        Violation.TIME_STANDARD_RESTUDY_REQUIRED, Severity.WARNING, "time_standard", std_id
                    )
                values = (
                    std.std_person_min_per_unit,
                    std.std_machine_min_per_unit,
                    std.setup_person_min_per_batch,
                    std.setup_machine_min_per_batch,
                    std.wait_calendar_min,
                )
            else:
                est = (
                    PlanningEstimate.objects.filter(
                        scenario=self.sc,
                        opc_operation=o,
                        style_revision_id=sr_id,
                        status=EstimateStatus.APPROVED,
                    ).first()
                    if self.sc.kind == ScenarioKind.WHAT_IF_UNVERIFIED
                    else None
                )
                if est is None:
                    self.violate(
                        Violation.NO_APPROVED_STANDARD,
                        Severity.HARD if self.committable else Severity.WARNING,
                        "opc_operation",
                        str(o.pk),
                    )
                    blocked = True
                    continue
                source, est_id, firm_ok = TimeSource.PLANNING_ESTIMATE, str(est.pk), False
                self.violate(
                    Violation.PLANNING_ESTIMATE_USED, Severity.WARNING, "planning_estimate", str(est.pk)
                )
                values = (
                    est.person_min_per_unit,
                    est.machine_min_per_unit,
                    est.setup_person_min_per_batch,
                    est.setup_machine_min_per_batch,
                    est.wait_calendar_min,
                )
            p_min, m_min, sp, sm, wait = values
            person_minutes = _minutes_needed(p_min, sp, owed) if persons else None
            machine_minutes = _minutes_needed(m_min, sm, owed) if mclasses else None
            if o.op_kind == OperationKind.WAIT:
                needed = wait
            elif mclasses and machine_minutes is not None:
                needed = machine_minutes
            elif persons:
                needed = person_minutes
            else:
                needed = machine_minutes
            if needed is None or (persons and person_minutes is None and not mclasses):
                self.violate(
                    Violation.NO_APPROVED_STANDARD,
                    Severity.HARD if self.committable else Severity.WARNING,
                    "opc_operation",
                    str(o.pk),
                )
                blocked = True
                continue
            out_ops.append(
                {
                    "key": f"{sid}:{o.pk}",
                    "serial_id": sid,
                    "opc_operation_id": str(o.pk),
                    "op_kind": o.op_kind,
                    "quantity": dec_text(owed),
                    "duration": _elapsed(needed),
                    "person_minutes": dec_text(person_minutes),
                    "machine_minutes": dec_text(machine_minutes),
                    "skills": sorted(s for s in persons if s is not None),
                    "free_persons": sum(1 for s in persons if s is None),
                    "machine_classes": sorted(mclasses),
                    "preds": sorted(before),
                    "time_source": source,
                    "time_standard_id": std_id,
                    "estimate_id": est_id,
                    "frozen": None,
                    "fixed": None,
                    "fixed_resources": [],
                    "base_start": base.get((sid, str(o.pk))),
                }
            )
        return str(pkg.pk), lines, None if blocked else out_ops, firm_ok

    def _lines(self, line_ids: set[str]) -> list[dict[str, Any]]:
        out = []
        lines = list(LineInstance.objects.filter(pk__in=list(line_ids)).order_by("id"))
        cals = load_calendars(
            {ln.calendar_id for ln in lines if ln.calendar_id},
            self.first_day,
            self.last_day,
            approved_only=self.committable,
        )
        for ln in lines:
            if ln.calendar_id is None:
                self.violate(Violation.NO_CALENDAR, Severity.HARD, "line", str(ln.pk))
                ws: list[cw.Window] = []
            else:
                ws = self._span(cals.get(str(ln.calendar_id), []), str(ln.calendar_id))
            out.append(
                {
                    "id": str(ln.pk),
                    "calendar_id": str(ln.calendar_id) if ln.calendar_id else None,
                    "windows": _win_min(ws, self.h0),
                }
            )
        return out

    def _persons(self, line_ids: set[str], transfers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        moved = {m for t in transfers for m in t["members"]}
        rows = list(
            ShiftAssignment.objects.filter(
                status=AssignmentStatus.ACTIVE,
                member__status=MemberStatus.ACTIVE,
                valid_from__lte=self.last_day,
            )
            .exclude(valid_to__isnull=False, valid_to__lte=self.first_day)
            .order_by("member_id", "valid_from", "id")
        )
        rows = [a for a in rows if str(a.line_id) in line_ids or str(a.member_id) in moved]
        cals = load_calendars(
            {a.calendar_id for a in rows}, self.first_day, self.last_day, approved_only=self.committable
        )
        absences = absence_cuts({a.member_id for a in rows})
        skills: dict[str, list[str]] = defaultdict(list)
        for v in SkillValidity.objects.filter(
            member_id__in={a.member_id for a in rows},
            status=SkillStatus.APPROVED,
            skill_status=SkillLevel.TRAINED,
            valid_from__lte=self.first_day,
        ).exclude(valid_to__isnull=False, valid_to__lte=self.last_day):
            skills[str(v.member_id)].append(str(v.resource_class_id))
        by_member: dict[str, dict[str, list[list[int]]]] = defaultdict(lambda: defaultdict(list))
        for a in rows:
            first = max(self.first_day, a.valid_from)
            last = min(self.last_day, a.valid_to - dt.timedelta(days=1)) if a.valid_to else self.last_day
            span = calendar_span(cals.get(str(a.calendar_id), []), first, last, a.crew_code)
            for rid, status in span.revisions.items():
                self.calendar_revisions[rid] = status
                if status != "APPROVED":
                    self.violate(
                        Violation.CALENDAR_UNAPPROVED_USED, Severity.WARNING, "calendar_revision", rid
                    )
            if span.uncovered_days:
                self.violate(
                    Violation.CALENDAR_NOT_APPROVED,
                    Severity.HARD if self.committable else Severity.WARNING,
                    "calendar",
                    str(a.calendar_id),
                )
            ws = cw.subtract(cw.clip(span.windows, self.h0, self.h1), absences.get(str(a.member_id), []))
            by_member[str(a.member_id)][str(a.line_id)].extend(_win_min(ws, self.h0))
        out = []
        for mid in sorted(by_member):
            per_line = {k: sorted(v) for k, v in by_member[mid].items()}
            per_line = self._apply_transfers(mid, per_line, transfers, "members")
            out.append({"id": mid, "skills": sorted(set(skills.get(mid, []))), "windows": per_line})
        return out

    def _apply_transfers(
        self,
        rid: str,
        per_line: dict[str, list[list[int]]],
        transfers: list[dict[str, Any]],
        field: str,
        slots: int = 1,
    ) -> dict[str, list[list[int]]]:
        """Move the resource's windows inside each transfer period from the donor to the receiver line; the
        moved minutes are added to the transfer (donor loses exactly what the receiver gains, INV-05-09)."""
        for t in transfers:
            if rid not in t[field] or t["from_line"] not in per_line:
                continue
            keep, moved = _cut_min(per_line[t["from_line"]], t["start"], t["end"])
            per_line[t["from_line"]] = keep
            per_line[t["to_line"]] = sorted(per_line.get(t["to_line"], []) + moved)
            minutes = sum(b - a for a, b in moved)
            if field == "members":
                t["moved_person_minutes"] += minutes
            else:
                t["moved_machine_slot_minutes"] += minutes * slots
        return {k: v for k, v in sorted(per_line.items()) if v}

    def _machines(self, line_ids: set[str], transfers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        moved = {m for t in transfers for m in t["machines"]}
        rows = [
            m
            for m in Machine.objects.exclude(status=MachineStatus.RETIRED).order_by("id")
            if m.home_line_id is not None
            and (str(m.home_line_id) in line_ids or m.shared or str(m.pk) in moved)
        ]
        homes = list(LineInstance.objects.filter(pk__in={m.home_line_id for m in rows}))
        cals = load_calendars(
            {ln.calendar_id for ln in homes if ln.calendar_id},
            self.first_day,
            self.last_day,
            approved_only=self.committable,
        )
        home_ws: dict[str, list[cw.Window]] = {}
        for ln in homes:
            home_ws[str(ln.pk)] = (
                self._span(cals.get(str(ln.calendar_id), []), str(ln.calendar_id)) if ln.calendar_id else []
            )
        downs = downtime_cuts([m.pk for m in rows], self.h1)
        out = []
        for m in rows:
            ws = cw.subtract(home_ws.get(str(m.home_line_id), []), downs.get(str(m.pk), []))
            per_line = {str(m.home_line_id): _win_min(ws, self.h0)}
            per_line = self._apply_transfers(
                str(m.pk), per_line, transfers, "machines", slots=int(m.slots_approved or 1)
            )
            out.append(
                {
                    "id": str(m.pk),
                    "class_id": str(m.resource_class_id),
                    "slots": int(m.slots_approved or 1),
                    "shared": bool(m.shared),
                    "home_line": str(m.home_line_id),
                    "windows": per_line,
                }
            )
        return out

    def _check_candidates(
        self,
        serials: list[dict[str, Any]],
        ops: list[dict[str, Any]],
        persons: list[dict[str, Any]],
        machines: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """A serial whose operation has no candidate at all is not scheduled (HARD, named owner); what is
        frozen of it stays (REV-1948)."""
        dropped: set[str] = set()
        by_serial = {s["serial_id"]: s for s in serials}
        for o in ops:
            if o["fixed"] is not None:
                continue
            lines = set(by_serial[o["serial_id"]]["lines"])
            for cls in o["skills"]:
                if not any(cls in p["skills"] and lines & set(p["windows"]) for p in persons):
                    self.violate(Violation.SKILL_NOT_AVAILABLE, Severity.HARD, "resource_class", cls)
                    dropped.add(o["serial_id"])
            if o["free_persons"] and sum(1 for p in persons if lines & set(p["windows"])) < o[
                "free_persons"
            ] + len(o["skills"]):
                self.violate(
                    Violation.SKILL_NOT_AVAILABLE, Severity.HARD, "opc_operation", o["opc_operation_id"]
                )
                dropped.add(o["serial_id"])
            for cls in o["machine_classes"]:
                if not any(
                    m["class_id"] == cls and (m["shared"] or lines & set(m["windows"])) for m in machines
                ):
                    self.violate(Violation.MACHINE_NOT_AVAILABLE, Severity.HARD, "resource_class", cls)
                    dropped.add(o["serial_id"])
        for sid in sorted(dropped):
            self.violate(Violation.CAPACITY_INSUFFICIENT, Severity.HARD, "serial", sid)
        ops = [o for o in ops if o["serial_id"] not in dropped or o["fixed"] is not None]
        kept = {o["serial_id"] for o in ops}
        out = []
        for s in serials:
            if s["serial_id"] in dropped:
                s = {**s, "due": None, "fast_track": False, "carried_only": True}
            if s["serial_id"] in kept:
                out.append(s)
        return out, ops


def build_snapshot(scenario: CapacityScenario, *, as_of: dt.datetime) -> dict[str, Any]:
    return _Builder(scenario, as_of).build()


def snapshot_json(snapshot: dict[str, Any]) -> str:
    return canonical_json(snapshot)
