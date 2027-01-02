"""What Production reads from phases whose tables do not exist here (07.3 part B): one small port per owner.

Only the material is connected, with our own tables (``materials``, 07.2 part B). Of the others, a read that
decides about goods refuses (``INTERFACE_NOT_CONNECTED``); a fact of the start check is answered with "not
known", which blocks the start (discovery 8.1). The owning phase connects its port when it is integrated;
test doubles exist only in tests.

* :class:`QualityPort` (PHASE_08): the release record behind a receipt, the hold state of a batch or lot, the
  decision behind goods it blocked, and the names of its rights.
* :class:`FinishedGoodsPort` (PHASE_09): the case of a customer return, and the names of its rights
  to receive.
* :class:`MaterialPort` (07.2 part B): is the material of a batch accepted, which lots, and what of it is
  still open.
* :class:`StockCountPort` (PHASE_09): which quantities of the store a person who is counting must not read.
  Without it nothing is hidden.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any, Protocol, cast

from platform_core.authz.policy import Caller

from .refusals import R7, refuse
from .start import Hold


@dataclass(frozen=True)
class QcRelease:
    """The release record of Quality. ``disposition_id``: the RELEASED disposition it belongs to."""

    qc_release_id: uuid.UUID
    disposition_id: uuid.UUID
    qc_submission_id: uuid.UUID
    work_batch_id: uuid.UUID


@dataclass(frozen=True)
class CustomerReturn:
    return_id: uuid.UUID
    serial_id: uuid.UUID
    returned_qty: int


@dataclass(frozen=True)
class QualityRights:
    """Permissions of PHASE_08 that its calls into Production need as well (REV-1005)."""

    decide: str  # apply_quality_disposition; open_returned_goods_rework of a CUSTOMER_RETURN
    reverse: str  # reverse_quality_disposition
    # who hands blocked goods over after the decision (agreed 2026-12-24); empty = nobody may
    hand_over: str = ""


@dataclass(frozen=True)
class GoodsDecision:
    """What Quality decided on goods that were in the store. One decision (``disposition_id``) has several
    rows, exactly one per outcome and source batch: of 4 pieces 2 to rework, 1 scrapped, 1 released are three
    rows. A RELEASED row went back to the store: it opens nothing in Production, nor gives the others room."""

    disposition_id: uuid.UUID
    decided_by: uuid.UUID
    outcome: str  # REWORK, SCRAP or RELEASED
    serial_id: uuid.UUID
    source_work_batch_id: uuid.UUID
    qty: int  # what was decided for this row
    in_force: bool  # of this row: not taken back
    posted: int | None = None  # of goods in the store: the pieces posted out so far; None = all of ``qty``


@dataclass(frozen=True)
class ReceiptRights:
    """Permissions of PHASE_09 that its calls into Production need as well (REV-1005)."""

    receive: str  # apply_fg_receipt
    reverse: str  # reverse_fg_receipt


class QualityPort(Protocol):
    @property
    def rights(self) -> QualityRights: ...

    def qc_release(self, qc_release_id: uuid.UUID) -> QcRelease | None: ...

    def quality_hold_state(
        self,
        caller: Caller,
        *,
        work_batch_id: uuid.UUID | None = None,
        material_lot_id: uuid.UUID | None = None,
    ) -> Hold: ...

    def goods_decision(self, disposition_id: uuid.UUID) -> tuple[GoodsDecision, ...]: ...


class FinishedGoodsPort(Protocol):
    @property
    def receipt_rights(self) -> ReceiptRights: ...

    def customer_return(self, return_id: uuid.UUID) -> CustomerReturn | None: ...


@dataclass(frozen=True)
class MaterialState:
    """Of one batch. ``None``: cannot be read."""

    accepted: bool | None  # counted material to work with
    uncounted: bool  # a delivery of its serial lies there uncounted: a warning, or part of ``accepted``
    lots: Collection[uuid.UUID] | None


@dataclass(frozen=True)
class HiddenGoods:
    """Serials and releases whose quantity in the finished-goods store the caller must not learn now."""

    serial_ids: frozenset[uuid.UUID] = frozenset()
    qc_release_ids: frozenset[uuid.UUID] = frozenset()


class StockCountPort(Protocol):
    """Filled by PHASE_09 (DEC-188): whoever counts a place does not read from the books what lies there."""

    def hidden_goods(
        self, caller: Caller, *, serial_ids: Collection[uuid.UUID], qc_release_ids: Collection[uuid.UUID]
    ) -> HiddenGoods:
        """Of the given ones, those to hide from ``caller``. Asked once per page; it only reads."""
        ...


class MaterialPort(Protocol):
    def states(self, work_batch_ids: Collection[uuid.UUID]) -> Mapping[uuid.UUID, MaterialState]: ...

    def open_returns(self, work_order_id: uuid.UUID) -> bool | None: ...

    def uncounted(self, work_order_id: uuid.UUID) -> bool: ...


class _Own:
    """``materials.OwnMaterial``, loaded at the first question: it builds on modules that ask here."""

    def __getattr__(self, name: str) -> Any:
        from .materials import OwnMaterial

        return getattr(OwnMaterial(), name)


@dataclass(frozen=True)
class Ports:
    quality: QualityPort | None = None
    finished_goods: FinishedGoodsPort | None = None
    material: MaterialPort | None = None
    stock_count: StockCountPort | None = None  # None hides nothing


_connected = Ports(material=cast(MaterialPort, _Own()))


def connect(
    *,
    quality: QualityPort | None = None,
    finished_goods: FinishedGoodsPort | None = None,
    material: MaterialPort | None = None,
    stock_count: StockCountPort | None = None,
) -> None:
    """Called once at start-up by the integration of the owning phase; what is not named stays as it is."""
    global _connected
    given: dict[str, Any] = {
        "quality": quality,
        "finished_goods": finished_goods,
        "material": material,
        "stock_count": stock_count,
    }
    _connected = replace(_connected, **{k: v for k, v in given.items() if v is not None})


@contextmanager
def connected(ports: Ports) -> Iterator[None]:
    """Exactly ``ports`` for the duration of the block (tests)."""
    global _connected
    before, _connected = _connected, ports
    try:
        yield
    finally:
        _connected = before


def quality_rights() -> QualityRights:
    if _connected.quality is None:
        refuse(R7.INTERFACE_NOT_CONNECTED, detail="Quality is not connected")
    return _connected.quality.rights


def receipt_rights() -> ReceiptRights:
    if _connected.finished_goods is None:
        refuse(R7.INTERFACE_NOT_CONNECTED, detail="finished goods (PHASE_09) is not connected")
    return _connected.finished_goods.receipt_rights


def qc_release(qc_release_id: uuid.UUID) -> QcRelease | None:
    if _connected.quality is None:
        refuse(R7.INTERFACE_NOT_CONNECTED, field="qc_release_id", detail="Quality is not connected")
    return _connected.quality.qc_release(qc_release_id)


def goods_decision(disposition_id: uuid.UUID) -> tuple[GoodsDecision, ...]:
    """All rows of the decision behind STORE_BLOCKED or RECEIPT_REVERSED; empty when Quality knows no such
    decision."""
    if _connected.quality is None:
        refuse(R7.INTERFACE_NOT_CONNECTED, field="source_id", detail="Quality is not connected")
    return _connected.quality.goods_decision(disposition_id)


def customer_return(return_id: uuid.UUID) -> CustomerReturn | None:
    if _connected.finished_goods is None:
        refuse(
            R7.INTERFACE_NOT_CONNECTED, field="source_id", detail="finished goods (PHASE_09) is not connected"
        )
    return _connected.finished_goods.customer_return(return_id)


def batch_hold(caller: Caller, work_batch_id: uuid.UUID) -> Hold:
    port = _connected.quality
    return Hold.UNKNOWN if port is None else port.quality_hold_state(caller, work_batch_id=work_batch_id)


def material_states(work_batch_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, MaterialState]:
    """Every batch asked for; nothing is known of one the port does not name, or without a port."""
    port, unknown = _connected.material, MaterialState(None, False, None)
    found = {} if port is None else port.states(work_batch_ids)
    return {b: found.get(b, unknown) for b in work_batch_ids}


def material_accepted(work_batch_id: uuid.UUID) -> bool | None:
    return material_states([work_batch_id])[work_batch_id].accepted


def hidden_goods(
    caller: Caller, *, serial_ids: Collection[uuid.UUID], qc_release_ids: Collection[uuid.UUID]
) -> HiddenGoods:
    """What PHASE_09 hides from a person who is counting; nothing while it is not connected."""
    port = _connected.stock_count
    if port is None:
        return HiddenGoods()
    return port.hidden_goods(caller, serial_ids=serial_ids, qc_release_ids=qc_release_ids)


def open_returns(work_order_id: uuid.UUID) -> bool | None:
    """Is a return of material of the order still open? ``None``: cannot be read."""
    port = _connected.material
    return None if port is None else port.open_returns(work_order_id)


def uncounted_delivery(work_order_id: uuid.UUID) -> bool:
    """Does a delivery of the order still wait to be counted, and does that stop its closing?"""
    port = _connected.material
    return port is None or port.uncounted(work_order_id)


def lot_holds(
    caller: Caller, states: Collection[MaterialState]
) -> Callable[[MaterialState], tuple[Hold, ...]]:
    """The hold state of every lot of a batch, each lot asked once for all ``states``; one UNKNOWN when the
    lots cannot be read."""
    quality = _connected.quality
    lots = sorted({lot for s in states for lot in s.lots or ()})
    known = (
        dict.fromkeys(lots, Hold.UNKNOWN)
        if quality is None
        else {lot: quality.quality_hold_state(caller, material_lot_id=lot) for lot in lots}
    )

    def of(s: MaterialState) -> tuple[Hold, ...]:
        return (Hold.UNKNOWN,) if s.lots is None else tuple(known[lot] for lot in sorted(s.lots))

    return of
