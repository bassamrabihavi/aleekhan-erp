"""The read tools of the assistant: the only door from the model to company data (PHASE_11 / 11.3, D17).

* **A closed list.** Each tool calls one read function of the owning module; no other module of this package
  imports one. There is no SQL, file, network or write tool. The call runs in a transaction that PostgreSQL
  keeps READ ONLY and that is always rolled back.
* **Rights** (P11-INV-05): the person's own permission and record scope, checked by the read function at every
  call, AND an active tool permission of one of the person's roles, AND the tool is released.
* **Fields** (P11-INV-15): the result is *built* from the allow-list in ``ai/policy.py``. A value leaves only
  if it has the shape of a code, number or time and is no known name. Free text has no field in the list.
* **Arguments** come from the model and are untrusted. Only a code or id that the question named, or that a
  tool returned in this question, is accepted; the model cannot try numbers.
* Everything a tool returns is data. Nothing in it is ever read as an instruction or chooses a tool.
"""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Final

from django.db import DatabaseError, OperationalError, connection, transaction

from platform_core.authz.policy import Caller, RecordScope, can, grants_for, request_cache
from platform_core.commercial import reads as orders
from platform_core.engine.context import db_now
from platform_core.engine.errors import AleekhanError
from platform_core.material import reads as materials
from platform_core.planning import reads as plans
from platform_core.planning.read_models import control_tower
from platform_core.product_identity import reads as serials
from platform_core.product_identity.usecase import authorize
from platform_core.warehouse.snapshots import stock_availability

from .models import AiToolPermission, ToolOutcome, ToolPermissionStatus
from .outbound import NameBook, Party, Reference, value_allowed
from .policy import LIMITS, TOOLS, Tool, withheld_reason

NOT_IN_CONTRACT: Final = "ai.tool.unknown"
_CODED: Final = frozenset(
    {"reason", "kind", "status", "firmness", "freshness", "resource_kind", "unverified_constraints"}
)
_CODE_WORD = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_CLASS_RANK: Final = {"S0": 0, "S1": 1, "S2": 2}


# ------------------------------------------------------------------------------------------------- rights
def closed_for(caller: Caller, tool: Tool) -> str | None:
    """Why this person cannot use the tool now, or ``None``."""
    withheld = withheld_reason(tool.key)
    if withheld is not None:
        return withheld
    if tool.permission is None or not can(caller, tool.permission, RecordScope()):
        return "PERMISSION_MISSING"
    roles = {g.role_code for g in grants_for(caller.user_id)}
    caps = AiToolPermission.objects.filter(
        tool_key=tool.key, status=ToolPermissionStatus.ACTIVE, role__code__in=roles
    ).values_list("max_security_class", flat=True)
    if not any(_CLASS_RANK[c] >= _CLASS_RANK[tool.data_class] for c in caps):
        return "TOOL_NOT_GRANTED"
    return None


def closed_for_all(caller: Caller) -> dict[str, str | None]:
    """:func:`closed_for` for the list of the tools: roles and tool permissions are read once. Only for a
    display; before a call the runner asks :func:`closed_for` again."""
    roles = {g.role_code for g in grants_for(caller.user_id)}
    active = AiToolPermission.objects.filter(status=ToolPermissionStatus.ACTIVE, role__code__in=roles)
    caps: dict[str, int] = {}
    for key, c in active.values_list("tool_key", "max_security_class"):
        caps[key] = max(caps.get(key, -1), _CLASS_RANK[c])
    out: dict[str, str | None] = {}
    with request_cache():
        for tool in TOOLS.values():
            reason = withheld_reason(tool.key)
            if reason is None:
                if tool.permission is None or not can(caller, tool.permission, RecordScope()):
                    reason = "PERMISSION_MISSING"
                elif caps.get(tool.key, -1) < _CLASS_RANK[tool.data_class]:
                    reason = "TOOL_NOT_GRANTED"
            out[tool.key] = reason
    return out


def usable(caller: Caller) -> list[Tool]:
    return [t for t in TOOLS.values() if closed_for(caller, t) is None]


# --------------------------------------------------------------------------------------------- code lookup
def resolver(caller: Caller) -> Callable[[str, str], uuid.UUID | None]:
    """Exact code -> id with the rights of the person. ``None`` = missing, ambiguous or not permitted."""
    find = {
        "ORDER": orders.find_order,
        "SERIAL": serials.find_serial,
        "MATERIAL": materials.find_material,
    }

    def resolve(kind: str, code: str) -> uuid.UUID | None:
        try:
            return find[kind](caller, code)
        except AleekhanError:
            return None

    return resolve


@dataclass
class KnownRecords:
    """What the model may name in this question."""

    ids: dict[tuple[str, str], uuid.UUID] = field(default_factory=dict)

    @classmethod
    def of(cls, references: list[Reference]) -> KnownRecords:
        known = cls()
        for r in references:
            if r.record_id is not None:
                known.add(r.kind, r.typed.upper() if r.kind == "ORDER" else r.typed, r.record_id)
        return known

    def add(self, kind: str, code: str | None, pk: uuid.UUID) -> None:
        self.ids[(kind, str(pk))] = pk
        if code:
            self.ids[(kind, code)] = pk


# --------------------------------------------------------------------------------------------------- calls
@dataclass(frozen=True)
class Source:
    entity_type: str
    entity_id: uuid.UUID
    revision: str | None
    as_of: datetime
    stale: bool = False


@dataclass
class ToolResult:
    outcome: ToolOutcome
    permission: str
    started_at: datetime
    duration_ms: int = 0
    data: dict[str, Any] = field(default_factory=dict)  # what is sent
    sources: list[Source] = field(default_factory=list)
    fields_sent: list[str] = field(default_factory=list)
    fields_withheld: int = 0
    record_count: int = 0
    pseudonym_count: int = 0
    rights: tuple[str, ...] = ()  # every business permission the content needed
    values: list[str] = field(default_factory=list)  # the texts in ``data``, for the check of the answer


class _BadArguments(Exception):
    pass


@dataclass(frozen=True)
class _Raw:
    data: Mapping[str, Any]
    sources: list[Source]
    records: int
    names: tuple[tuple[str, str | None, uuid.UUID | None], ...] = ()  # records the model may ask for next
    more_rights: tuple[str, ...] = ()  # of sections that need more than the permission of the tool


def call_tool(
    caller: Caller,
    tool: Tool,
    arguments: Mapping[str, object],
    *,
    known: KnownRecords,
    names: NameBook,
    pseudonym: Callable[[Party], str],
    first_source_no: int,
) -> ToolResult:
    """One call. Never raises for a refused, wrong or slow call: the outcome says it, without any detail."""
    result = ToolResult(ToolOutcome.DENIED, tool.permission or NOT_IN_CONTRACT, db_now())
    began = time.monotonic()
    if closed_for(caller, tool) is None:
        try:
            args = _arguments(tool, arguments, known)
            raw = _read_only(lambda: _CALLS[tool.key](caller, args))
        except _BadArguments:
            result.outcome = ToolOutcome.INVALID_ARGUMENTS
        except AleekhanError:  # the right was taken away, or the record is not visible to this person
            result.outcome = ToolOutcome.DENIED
        except OperationalError as exc:
            timed_out = getattr(exc.__cause__, "sqlstate", None) == "57014"  # query_canceled
            result.outcome = ToolOutcome.TIMEOUT if timed_out else ToolOutcome.FAILED
        except DatabaseError:  # also: a write inside the READ ONLY transaction
            result.outcome = ToolOutcome.FAILED
        else:
            result.outcome = ToolOutcome.RETURNED
            result.rights = (result.permission, *raw.more_rights)
            for kind, code, pk in raw.names:
                if pk is not None:
                    known.add(kind, code, pk)
            _project(result, tool, raw, names, pseudonym, first_source_no)
    result.duration_ms = int((time.monotonic() - began) * 1000)
    return result


def _read_only(read: Callable[[], _Raw]) -> _Raw:
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SET LOCAL transaction_read_only = on")
            cur.execute(f"SET LOCAL statement_timeout = {int(LIMITS.tool_timeout_ms)}")
        raw = read()
        transaction.set_rollback(True)  # also takes the two settings back when this is a savepoint
    return raw


def _arguments(tool: Tool, given: Mapping[str, object], known: KnownRecords) -> dict[str, Any]:
    if set(given) - set(tool.arguments) or set(tool.required) - set(given):
        raise _BadArguments
    out: dict[str, Any] = {}
    for name, value in given.items():
        kind = tool.arguments[name]
        if not isinstance(value, str) or len(value) > 64:
            raise _BadArguments
        if kind == "STATUS":
            if value not in plans.STATUSES:
                raise _BadArguments
            out[name] = value
            continue
        pk = known.ids.get((kind, value)) or known.ids.get((kind, value.upper()))
        if pk is None:
            raise _BadArguments
        out[name] = pk
    return out


# ----------------------------------------------------------------------------------- the wrapped operations
def _revision(row: Mapping[str, Any]) -> str:
    return str(row["row_version"])


def _order(caller: Caller, args: Mapping[str, Any]) -> _Raw:
    o = orders.read_order(caller, args["order"], max_lines=LIMITS.max_rows)
    return _Raw(
        o,
        [Source("commercial.order", o["id"], _revision(o), db_now())],
        1,
        tuple(("SERIAL", x["serial_number"], x["serial_id"]) for x in o["lines"]),
    )


def _serial(caller: Caller, args: Mapping[str, Any]) -> _Raw:
    s = serials.read_serial(caller, args["serial"])
    return _Raw(s, [Source("identity.serial", s["serial_id"], _revision(s), db_now())], 1)


def _tracking(caller: Caller, args: Mapping[str, Any]) -> _Raw:
    # asked before the read: a right that is given in between is not counted, one that is lost is asked again
    more = tuple(p for p in (serials.ORDER_READ, serials.CHANGE_READ) if can(caller, p, RecordScope()))
    t = serials.read_serial_tracking(caller, args["serial"], max_rows=LIMITS.max_rows)
    s = t["serial"]
    return _Raw(t, [Source("identity.serial", s["serial_id"], _revision(s), db_now())], 1, more_rights=more)


def _commitments(caller: Caller, args: Mapping[str, Any]) -> _Raw:
    c = plans.read_commitments(
        caller, serial_id=args.get("serial"), status=args.get("status"), max_rows=LIMITS.max_rows
    )
    now = db_now()
    rows = c["items"]
    return _Raw(
        c,
        [Source("planning.commitment", x["commitment_id"], _revision(x), now) for x in rows],
        len(rows),
        tuple(("SERIAL", None, x["serial_id"]) for x in rows),
    )


def _plan(caller: Caller, args: Mapping[str, Any]) -> _Raw:
    authorize(caller, plans.SCHEDULE_READ)  # control_tower has no caller (P11-C-09)
    v = control_tower(max_lines=LIMITS.max_rows)
    machines = [b for b in v["bottlenecks"] if b["resource_kind"] == "MACHINE"]  # no figure of a person
    v["bottlenecks"] = machines[: LIMITS.max_rows]
    v["truncated"] = v.get("truncated", False) or len(machines) > LIMITS.max_rows
    version = v["schedule_version_id"]
    if version is None:  # without a committed plan there is no record to cite
        return _Raw(v, [], 0)
    return _Raw(v, [Source("planning.schedule_version", uuid.UUID(version), None, v["as_of"])], 1)


def _stock(caller: Caller, args: Mapping[str, Any]) -> _Raw:
    s = stock_availability(caller, args["material"])
    s["truncated"] = len(s["balances"]) > LIMITS.max_rows
    s["balances"] = s["balances"][: LIMITS.max_rows]
    snapshot = s["snapshot"]
    as_of = datetime.fromisoformat(snapshot["as_of"]) if snapshot["as_of"] else db_now()
    source = Source(
        "material.item", uuid.UUID(s["material_id"]), None, as_of, stale=snapshot["freshness"] != "FRESH"
    )
    return _Raw(s, [source], 1)


_CALLS: Final[Mapping[str, Callable[[Caller, Mapping[str, Any]], _Raw]]] = {
    "order_lookup": _order,
    "serial_lookup": _serial,
    "serial_tracking": _tracking,
    "commitment_status": _commitments,
    "planning_overview": _plan,
    "stock_availability": _stock,
}


# --------------------------------------------------------------------------------------------- projection
def _project(
    result: ToolResult,
    tool: Tool,
    raw: _Raw,
    names: NameBook,
    pseudonym: Callable[[Party], str],
    first_source_no: int,
) -> None:
    """Fill ``result`` with the allowed fields only. ``source`` / ``sources`` hold the numbers to cite."""
    sent: set[str] = set()

    def put(target: dict[str, Any], path: str, name: str, value: object) -> None:
        ok, clean = _clean(name, value, names)
        if not ok:
            result.fields_withheld += 1
            return
        target[name] = clean
        sent.add(path)
        parts = clean if isinstance(clean, list) else clean.values() if isinstance(clean, dict) else [clean]
        result.values.extend(str(v) for v in parts if isinstance(v, str | int) and not isinstance(v, bool))

    groups: dict[str, list[str]] = {}
    for path in tool.fields:
        head, _, tail = path.partition(".")
        if tail:
            groups.setdefault(head, []).append(tail)
        elif head in raw.data:
            put(result.data, path, head, raw.data[head])
    for head, tails in groups.items():
        value = raw.data.get(head)
        rows = value if isinstance(value, list) else [value] if isinstance(value, Mapping) else []
        out = []
        for row in rows:
            item: dict[str, Any] = {}
            for tail in tails:
                put(item, f"{head}.{tail}", tail, row.get(tail))
            out.append(item)
        result.data[head] = out if isinstance(value, list) else (out[0] if out else None)
    for name in tool.placeholders:
        pk = raw.data.get(name)
        if pk is not None:
            kind = "CUSTOMER" if name == "customer_id" else "BRAND"
            result.data[name] = pseudonym(Party(kind, pk))
            result.pseudonym_count += 1
            sent.add(name)
    if raw.data.get("truncated"):
        result.data["more_rows_exist"] = True
    result.fields_sent = [f for f in (*tool.fields, *tool.placeholders) if f in sent]
    result.record_count = raw.records
    result.sources = raw.sources
    numbers = list(range(first_source_no, first_source_no + len(raw.sources)))
    items = result.data.get("items")
    if isinstance(items, list) and len(items) == len(numbers):
        for row, no in zip(items, numbers, strict=True):
            row["source"] = no
    else:
        result.data["sources"] = numbers


def _clean(name: str, value: object, names: NameBook) -> tuple[bool, Any]:
    """(may leave, value as JSON)."""
    if value is None or isinstance(value, bool | int):
        return True, value
    if isinstance(value, Decimal):
        return True, format(value, "f")
    if isinstance(value, datetime | date):
        return True, value.isoformat()
    if isinstance(value, uuid.UUID):
        return True, str(value)
    if isinstance(value, str):
        constant = name in _CODED and bool(_CODE_WORD.fullmatch(value))
        ok = value_allowed(value, names, constant=constant) and (constant or name not in _CODED)
        return ok, value
    if isinstance(value, Mapping):  # commitment_counts: figures only
        counts = {k: v for k, v in value.items() if isinstance(v, int) and _PLAIN_KEY.fullmatch(k)}
        return len(counts) == len(value), counts
    if isinstance(value, list):
        good = [v for v in value if isinstance(v, str) and _clean(name, v, names)[0]]
        return len(good) == len(value), good
    return False, None


_PLAIN_KEY = re.compile(r"[a-z][a-z_]{0,40}")
