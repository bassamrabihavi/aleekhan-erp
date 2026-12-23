"""How every dispatch command of part A runs (09.3, work-ahead). A service hands ``dict(locals())`` and its
work to :func:`run`:

1. permission of the operation (403), record scope (404), fresh MFA where the permission asks for it (401);
2. one transaction: audit chain lock, then the idempotency claim over **all** arguments (other arguments under
   the same key: 422), row locks, ``If-Match`` (428 / 412), rules, writes, audit rows, outbox events and the
   stored answer. A refused command writes nothing and does not use up its key;
3. a repeat that changes nothing (:attr:`Outcome.unchanged`) stores only its answer.

``engine.commands.execute`` is not used: it commits its claim before the work and keeps refusals for replay,
so a shipment refused for quantity would stay refused after the quantity became free. The key is stored under
a derived id, because the API layer keeps the same HTTP key for its own response in the same table.

**Lock order:** shipment, order lines, sales documents, document lines; rows of one kind in id order
(:data:`LOCK_RANK` refuses a step backwards). READ COMMITTED: after a lock wait the newest committed row is
read.

**Every UPDATE names its person** (REV-0948): :meth:`Command.update` is the only place that writes one.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Final

from django.db import IntegrityError, models, transaction

from platform_core.authz.policy import Caller
from platform_core.commercial.models import CustomerOrderLine
from platform_core.engine.dbrules import db_rules, rule_name
from platform_core.engine.errors import (
    EngineContractError,
    IdempotencyKeyRequired,
    NotFound,
    PreconditionRequired,
)
from platform_core.engine.idempotency import BeginResult, StoredResponse, begin, complete, request_hash
from platform_core.engine.state import StateMachine
from platform_core.engine.uow import NothingToDo, UnitOfWork, unit_of_work_or_nothing
from platform_core.engineering.common import record
from platform_core.product_identity.usecase import authorize, check_version

from . import inputs
from .models import (
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipment,
    FgLocation,
    SalesDocumentState,
)
from .refusals import R9, error, refuse
from .rules import SHIPMENT_MACHINE, ShipmentState

# operation (contract operationId) -> permission (contract x-aleekhan-permission)
PERMISSION: Final[Mapping[str, str]] = {
    "createFgLocation": "fg.location.manage",
    "updateFgLocation": "fg.location.manage",
    "listFgLocations": "fg.stock.read",
    "enterSalesDocument": "dispatch.document.enter",
    "cancelSalesDocument": "dispatch.document.enter",
    "getSalesDocument": "dispatch.shipment.read",
    "listSalesDocuments": "dispatch.shipment.read",
    "createShipment": "dispatch.shipment.plan",
    "updateShipment": "dispatch.shipment.plan",
    "matchShipmentDocument": "dispatch.shipment.match_document",
    "reopenShipmentDraft": "dispatch.shipment.plan",
    "cancelShipment": "dispatch.shipment.plan",
    "getShipment": "dispatch.shipment.read",
    "listShipments": "dispatch.shipment.read",
    "listOpenCommitments": "dispatch.shipment.read",
    "checkShipmentEligibility": "dispatch.shipment.read",
}
LOCK_RANK: Final[Mapping[type[models.Model], int]] = {
    FgLocation: 5,
    DispatchShipment: 10,
    CustomerOrderLine: 20,
    DispatchSalesDocument: 30,
    DispatchSalesDocumentLine: 40,
}
_KEY_NAMESPACE: Final = uuid.UUID("3d0c7f5e-52c1-5b0e-8a7b-09030903aa01")
_NOT_PAYLOAD: Final = ("caller", "idempotency_key", "request_id")

# rule name of a 09.2 guard -> reason. Any other named rule goes through ``engine.dbrules`` (400 / 409).
DB_RULES: Final[Mapping[str, R9]] = {
    "uq_fg_location_code": R9.CODE_ALREADY_EXISTS,
    "uq_dispatch_sales_document_key": R9.ERP_DOCUMENT_CONFLICT,
    "ck_dispatch_sales_document_line_customer": R9.DOCUMENT_SERIAL_MISMATCH,
    "ck_dispatch_sales_document_in_use": R9.SALES_DOCUMENT_IN_USE,
    "ck_dispatch_sales_document_matched_by_other": R9.APPROVER_IS_MAKER,
    "ck_dispatch_shipment_line_draft_only": R9.STATE_NOT_ALLOWED,
    "ck_dispatch_shipment_line_serial_of_order_line": R9.INVALID,
    "ck_dispatch_shipment_line_customer": R9.INVALID,
    "ck_dispatch_shipment_line_order_line_live": R9.SERIAL_NOT_SHIPPABLE,
    "ck_dispatch_shipment_line_within_order": R9.SHIP_EXCEEDS_ORDER,
    "ck_dispatch_shipment_has_lines": R9.ERP_DOCUMENT_REQUIRED,
    "ck_dispatch_shipment_every_line_documented": R9.ERP_DOCUMENT_REQUIRED,
    "ck_dispatch_shipment_document_fits": R9.DOCUMENT_SERIAL_MISMATCH,
    "ck_dispatch_shipment_document_usable": R9.SALES_DOCUMENT_NOT_VALID,
    "ck_dispatch_shipment_matched_by_other": R9.APPROVER_IS_MAKER,
    "ck_dispatch_shipment_document_quantity": R9.DOCUMENT_QTY_EXCEEDED,
    "ck_dispatch_shipment_pick_not_provable": R9.STATE_NOT_ALLOWED,
}

# ------------------------------------------------------------------------------------------- machines
LOCATION: Final = StateMachine(
    "fg.location", frozenset({"ACTIVE", "RETIRED"}), {"ACTIVE": frozenset({"RETIRED"})}
)
_D = SalesDocumentState
# MATCHED is written by the database with the first match; CONFLICT by an entry with other content (DEC-148).
SALES_DOCUMENT: Final = StateMachine(
    "dispatch.sales_document",
    frozenset(_D.values),
    {
        _D.ENTERED: frozenset({_D.MATCHED, _D.CONFLICT, _D.CANCELLED}),
        _D.MATCHED: frozenset({_D.CONFLICT, _D.CANCELLED}),
        _D.CONFLICT: frozenset({_D.CANCELLED}),
    },
)
# Part B opens the other states. Until then they are refused here too: going back from PICKED frees picks
# first.
PART_A_STATES: Final = frozenset(
    {ShipmentState.DRAFT, ShipmentState.DOCUMENT_MATCHED, ShipmentState.CANCELLED}
)


def edge(machine: StateMachine, src: str, dst: str) -> None:
    open_here = machine is not SHIPMENT_MACHINE or {src, dst} <= PART_A_STATES
    if not (open_here and machine.can(src, dst)):
        refuse(R9.STATE_NOT_ALLOWED, field="state", detail=f"{machine.name}: {src} -> {dst} is not allowed")


@contextmanager
def db_guard() -> Iterator[None]:
    """Run writes in a savepoint; a refusal by a database guard becomes its reason, never a 500."""
    try:
        with transaction.atomic():
            yield
    except IntegrityError as exc:
        reason = DB_RULES.get(rule_name(exc) or "")
        if reason is not None:
            raise error(reason, detail="refused by the database guard") from None
        with db_rules():
            raise


# ------------------------------------------------------------------------------------------- answer
@dataclass(frozen=True)
class Outcome:
    """The stored answer of a command: ids, states, version and warning codes. The API reads the record after
    it."""

    id: uuid.UUID
    state: str
    row_version: int
    warnings: tuple[str, ...] = ()
    unchanged: bool = False  # the identical record existed already (contract: 200 instead of 201)
    refusal: R9 | None = (
        None  # refused, and the refusal itself wrote something (DEC-148); the caller shows it
    )
    replayed: bool = False

    def as_body(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "state": self.state,
            "row_version": self.row_version,
            "warnings": list(self.warnings),
            "unchanged": self.unchanged,
            "refusal": self.refusal.value if self.refusal else None,
        }

    @classmethod
    def of(cls, obj: Any, *, warnings: Iterable[str] = (), unchanged: bool = False) -> Outcome:
        return cls(obj.pk, str(_state_of(obj)), int(obj.row_version), tuple(warnings), unchanged)

    @classmethod
    def replay(cls, body: Mapping[str, Any]) -> Outcome:
        refusal = R9(body["refusal"]) if body.get("refusal") else None
        given = {**body, "id": uuid.UUID(body["id"]), "warnings": tuple(body["warnings"]), "refusal": refusal}
        return cls(**given, replayed=True)


def _state_of(obj: Any) -> str:
    return str(obj.state if hasattr(obj, "state") else obj.status)


def canonical(value: Any) -> Any:
    """JSON form of an argument for the payload hash."""
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, str) and inputs.storable(value):
        return str(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {canonical(str(k)): canonical(v) for k, v in value.items()}
    if isinstance(value, list):
        return [canonical(v) for v in value]
    refuse(R9.INVALID, detail="unsupported argument type or text")


# ------------------------------------------------------------------------------------------- command
class Command:
    """One running command: the caller, his unit of work and the locks taken so far."""

    def __init__(self, caller: Caller, uow: UnitOfWork, operation: str) -> None:
        self.caller, self.uow, self.operation = caller, uow, operation
        self._rank = 0

    @property
    def by(self) -> uuid.UUID:
        return self.caller.user_id

    # --- locks
    def lock_all[M: models.Model](self, model: type[M], pks: Iterable[Any]) -> dict[Any, M]:
        """Lock rows of one kind in id order; 404 when one does not exist."""
        wanted = set(pks)
        rank = LOCK_RANK[model]
        if rank < self._rank:
            raise EngineContractError(f"{self.operation}: {model.__name__} is locked too late (lock order)")
        self._rank = rank
        rows = model._default_manager.select_for_update(no_key=True).filter(pk__in=wanted).order_by("pk")
        found = {row.pk: row for row in rows}
        if len(found) != len(wanted):
            raise NotFound()
        return found

    def versioned[M: models.Model](self, model: type[M], pk: Any, expected: int | None, *, field: str) -> M:
        """Lock the row and compare the ``If-Match`` version (428 / 412)."""
        if expected is None:
            raise PreconditionRequired("the row version (If-Match) is required")
        if isinstance(expected, bool) or not isinstance(expected, int):
            refuse(R9.INVALID, field="expected_version")
        key = inputs.uid(pk, field=field)
        obj = self.lock_all(model, [key])[key]
        check_version(obj, expected)
        return obj

    # --- writes
    def create[M: models.Model](self, model: type[M], **values: Any) -> M:
        with db_guard():
            obj = model._default_manager.create(**values, created_by_id=self.by, updated_by_id=self.by)
        obj.refresh_from_db()
        return obj

    def update(self, obj: Any, **values: Any) -> None:
        """One UPDATE that names its person; the trigger raises ``row_version``."""
        with db_guard():
            type(obj)._default_manager.filter(pk=obj.pk).update(**values, updated_by_id=self.by)
        obj.refresh_from_db()

    def step(self, machine: StateMachine, obj: Any, target: str, **values: Any) -> None:
        """One state change with the columns of that step."""
        edge(machine, _state_of(obj), target)
        self.update(obj, **{"state" if hasattr(obj, "state") else "status": target}, **values)

    def record(
        self,
        obj: Any,
        verb: str,
        event: str,
        *,
        before: str | None = None,
        reason: str = "",
        old: Mapping[str, Any] | None = None,
        new: Mapping[str, Any] | None = None,
    ) -> None:
        """Audit row ``<resource>.<verb>`` and outbox event ``<resource>.<event>``: ids and states. The audit
        row, never the event, also keeps ``old`` and ``new``: the content that the tables forget (REV-0950,
        REV-0957)."""
        resource, payload = _describe(obj)
        record(
            self.uow,
            action=f"{resource}.{verb}",
            resource_type=resource,
            obj=obj,
            event=f"{resource}.{event}",
            payload=payload,
            before={"state": before, **(old or {})} if before is not None else None,
            after={"state": _state_of(obj), **(new or {})},
            reason=reason,
        )


def _describe(obj: Any) -> tuple[str, dict[str, Any]]:
    if isinstance(obj, FgLocation):
        return "fg.location", {"id": str(obj.pk), "kind": obj.kind, "status": obj.status}
    payload = {"id": str(obj.pk), "customer_id": str(obj.customer_id), "state": obj.state}
    return ("dispatch.shipment" if isinstance(obj, DispatchShipment) else "dispatch.sales_document"), payload


def run(operation: str, arguments: Mapping[str, Any], work: Callable[[Command], Outcome]) -> Outcome:
    """Run one command (module docstring). ``arguments`` = ``dict(locals())`` of the service, taken first."""
    caller: Caller = arguments["caller"]
    authorize(caller, PERMISSION[operation])
    key: uuid.UUID | None = arguments["idempotency_key"]
    if key is None:
        raise IdempotencyKeyRequired()
    if not isinstance(key, uuid.UUID):
        refuse(R9.INVALID, field="idempotency_key")
    endpoint = f"dispatch:{operation}"
    payload = {k: canonical(v) for k, v in arguments.items() if k not in _NOT_PAYLOAD}
    req_hash = request_hash("POST", endpoint, payload)

    def claim() -> BeginResult:
        return begin(
            actor_id=caller.user_id,
            key=uuid.uuid5(_KEY_NAMESPACE, str(key)),
            method="POST",
            endpoint=endpoint,
            req_hash=req_hash,
        )

    outcome: Outcome | None = None
    with unit_of_work_or_nothing(caller.context(arguments["request_id"])) as uow:
        started = claim()
        if started.replay is not None:
            outcome = Outcome.replay(started.replay.body)
            raise NothingToDo
        assert started.claim is not None
        outcome = work(Command(caller, uow, operation))
        if outcome.unchanged:
            raise NothingToDo
        complete(started.claim, StoredResponse(200, outcome.as_body()))
    assert outcome is not None
    if outcome.unchanged and not outcome.replayed:
        # nothing was written, so there is no audit row and no event; only the answer is kept for its key
        with transaction.atomic():
            started = claim()
            if started.claim is None:  # the same request on another connection was faster
                assert started.replay is not None
                return Outcome.replay(started.replay.body)
            complete(started.claim, StoredResponse(200, outcome.as_body()))
    return outcome
