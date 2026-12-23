"""Rahkaran sales issues (حواله): evidence only, they never post stock (FG-02).

The same number again: identical content gives the existing record and changes nothing. Other content is
refused with ``ERP_DOCUMENT_CONFLICT`` **and stops the first record** (state CONFLICT, DEC-148 PROVISIONAL):
nobody knows which entry is right, so it is not matched or shipped any more. It ends in a cancellation; then
the right content is entered. That refusal has to be stored, so it is not raised: see ``Outcome.refusal``."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import replace
from typing import Any, Final

from django.db.models import F, Func, Q, Value

from platform_core.authz.policy import Caller
from platform_core.engine.errors import AleekhanError, NotFound
from platform_core.product_identity.models import Customer, Serial

from .. import inputs
from ..commands import SALES_DOCUMENT, Command, Outcome, run
from ..models import (
    SALES_DOC_NO_MAX,
    DispatchSalesDocument,
    DispatchSalesDocumentLine,
    DispatchShipmentLine,
    SalesDocumentSource,
    SalesDocumentState,
)
from ..refusals import R9, refuse
from ..rules import DocumentContent, DocumentKey, DocumentOutcome, ShipmentState, classify_document

CONFLICT_DETAIL: Final = "the number exists with other content"
SIMILAR_NUMBER: Final = "SIMILAR_NUMBER"
NUMBER_OF_CANCELLED_DOCUMENT: Final = "NUMBER_OF_CANCELLED_DOCUMENT"
_LINE_KEYS: Final = ("line_no", "serial_id", "qty")
_LIVE: Final = ~Q(state=SalesDocumentState.CANCELLED)


def key_of(doc: DispatchSalesDocument) -> DocumentKey:
    return DocumentKey(doc.fiscal_year, doc.document_no)


def look_alikes(docs: Iterable[DispatchSalesDocument]) -> dict[uuid.UUID, dict[uuid.UUID, str]]:
    """Per document the others the user is warned about: a live document of the same customer whose number
    differs only in leading zeros or the year, and a CANCELLED document (of any customer) with exactly this
    number."""
    given = list(docs)
    keys = {d.pk: key_of(d) for d in given}
    rows = DispatchSalesDocument.objects.annotate(
        bare=Func(F("document_no"), Value("0"), function="ltrim")
    ).filter(
        _LIVE
        & Q(customer__in={d.customer_id for d in given}, bare__in={d.document_no.lstrip("0") for d in given})
        | Q(state=SalesDocumentState.CANCELLED, document_no__in={d.document_no for d in given})
    )
    others = [(o, key_of(o)) for o in rows.order_by("-created_at", "pk")]
    out: dict[uuid.UUID, dict[uuid.UUID, str]] = defaultdict(dict)
    for d in given:
        for o, key in others:
            if o.pk == d.pk:
                continue
            if o.state == SalesDocumentState.CANCELLED:
                if key == keys[d.pk]:
                    out[d.pk][o.pk] = NUMBER_OF_CANCELLED_DOCUMENT
            elif o.customer_id == d.customer_id and keys[d.pk].resembles(key):
                out[d.pk][o.pk] = SIMILAR_NUMBER
    return out


def _key(fiscal_year: Any, document_no: Any) -> tuple[DocumentKey, str]:
    raw = inputs.text(document_no, field="document_no", max_len=SALES_DOC_NO_MAX)
    try:
        return DocumentKey.of(inputs.text(fiscal_year, field="fiscal_year", max_len=16), raw), raw
    except ValueError:
        refuse(R9.INVALID, field="document_no", detail="a four-digit year and a number are needed")


def _lines(value: Any) -> list[tuple[int, uuid.UUID, int]]:
    out = [
        (
            inputs.number(row["line_no"], field=f"lines[{i}].line_no"),
            inputs.uid(row["serial_id"], field=f"lines[{i}].serial_id"),
            inputs.number(row["qty"], field=f"lines[{i}].qty"),
        )
        for i, row in enumerate(inputs.rows(value, keys=_LINE_KEYS))
    ]
    if len({no for no, _s, _q in out}) != len(out):
        refuse(R9.INVALID, field="lines", detail="a line number is used twice")
    return sorted(out)


def _content(customer_id: uuid.UUID, lines: Sequence[tuple[int, uuid.UUID, int]]) -> DocumentContent:
    return DocumentContent.of(str(customer_id), [(no, str(serial), qty) for no, serial, qty in lines])


def _repeat(cmd: Command, key: DocumentKey, content: DocumentContent) -> Outcome | None:
    """The answer when this number exists already, else None. The new content has to be checked before: only
    what could have been entered may stop the first document."""
    same_number = DispatchSalesDocument.objects.filter(
        _LIVE, fiscal_year=key.fiscal_year, document_no=key.document_no
    )
    while True:
        pk = same_number.values_list("pk", flat=True).first()
        if pk is None:
            return None
        doc = cmd.lock_all(DispatchSalesDocument, [pk])[pk]
        if doc.state != SalesDocumentState.CANCELLED:
            break
        # cancelled while this command waited for the lock: its number is free or has a new owner
    stored = DispatchSalesDocumentLine.objects.filter(sales_document=doc).values_list(
        "line_no", "serial_id", "qty"
    )
    if (
        classify_document({key: _content(doc.customer_id, list(stored))}, key, content)
        is DocumentOutcome.SAME
    ):
        return Outcome.of(doc, warnings=_warnings(doc), unchanged=True)
    before = doc.state
    if before == SalesDocumentState.CONFLICT:  # stopped already, nothing to write
        refuse(R9.ERP_DOCUMENT_CONFLICT, field="document_no", detail=CONFLICT_DETAIL)
    cmd.step(SALES_DOCUMENT, doc, SalesDocumentState.CONFLICT)
    lines = [{"line_no": no, "serial_id": serial, "qty": qty} for no, serial, qty in sorted(content.lines)]
    refused = {"customer_id": content.customer_id, "lines": lines}
    cmd.record(doc, "conflict", "conflicted", before=before, new={"refused": refused})
    return replace(Outcome.of(doc), refusal=R9.ERP_DOCUMENT_CONFLICT)


def _warnings(doc: DispatchSalesDocument) -> list[str]:
    return sorted(set(look_alikes([doc]).get(doc.pk, {}).values()))


def enter_sales_document(
    caller: Caller,
    *,
    fiscal_year: str,
    document_no: str,
    customer_id: Any,
    lines: list[Any],
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """The caller has to look at ``refusal`` of the answer: with it nothing was entered."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        key, raw = _key(fiscal_year, document_no)
        customer = inputs.uid(customer_id, field="customer_id")
        given = _lines(lines)
        content = _content(customer, given)
        if not Customer.objects.filter(pk=customer).exists():
            raise NotFound()
        owner = dict(
            Serial.objects.filter(pk__in={s for _n, s, _q in given}).values_list("pk", "customer_id")
        )
        for _no, serial, _qty in given:
            if serial not in owner:
                raise NotFound()
            if owner[serial] != customer:
                refuse(R9.DOCUMENT_SERIAL_MISMATCH, field="lines", detail="a serial of another customer")
        known = _repeat(cmd, key, content)
        if known is not None:
            return known
        try:
            doc = cmd.create(
                DispatchSalesDocument,
                source=SalesDocumentSource.MANUAL,
                fiscal_year=key.fiscal_year,
                document_no=key.document_no,
                document_no_raw=raw,
                customer_id=customer,
                entered_by_id=cmd.by,
            )
        except AleekhanError:  # another writer was faster with this number: judge his committed record
            known = _repeat(cmd, key, content)
            if known is None:
                raise
            return known
        for no, serial, qty in given:
            cmd.create(DispatchSalesDocumentLine, sales_document=doc, line_no=no, serial_id=serial, qty=qty)
        cmd.record(doc, "enter", "entered")
        return Outcome.of(doc, warnings=_warnings(doc))

    return run("enterSalesDocument", arguments, work)


def cancel_sales_document(
    caller: Caller,
    sales_document_id: Any,
    *,
    reason: str,
    expected_version: int | None,
    idempotency_key: uuid.UUID | None,
    request_id: uuid.UUID | None = None,
) -> Outcome:
    """Its number becomes free again. Refused while a matched, not cancelled shipment uses it."""
    arguments = dict(locals())

    def work(cmd: Command) -> Outcome:
        why = inputs.reason(reason)
        doc = cmd.versioned(
            DispatchSalesDocument, sales_document_id, expected_version, field="sales_document_id"
        )
        before = doc.state
        in_use = DispatchShipmentLine.objects.filter(document_line__sales_document=doc).exclude(
            shipment__state__in=(ShipmentState.DRAFT, ShipmentState.CANCELLED)
        )
        if before != SalesDocumentState.CANCELLED and in_use.exists():
            refuse(R9.SALES_DOCUMENT_IN_USE, field="sales_document_id")
        cmd.step(SALES_DOCUMENT, doc, SalesDocumentState.CANCELLED, cancel_reason=why)
        cmd.record(doc, "cancel", "cancelled", before=before, reason=why)
        return Outcome.of(doc)

    return run("cancelSalesDocument", arguments, work)
