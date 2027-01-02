"""HTTP side of the synthetic PHASE_09 world (09.4; not a test module): real sessions, real requests,
every response checked against ``docs/api/planned/phase-09.yaml``. The permissions exist only through the test
seed."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Model
from django.test import Client

from platform_core.api.phase09.common import plain
from platform_core.devtools import phase08_product_factories as p8
from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase02_engine import Who
from platform_core.dispatch.commands import ACTION
from platform_core.dispatch.models import DispatchShipment
from platform_core.dispatch.services import counts
from platform_core.dispatch.stock_models import FgCount, FgReceipt, FgReceiptDiscrepancy
from platform_core.engine.context import db_now
from platform_core.models import AuditEvent, OutboxEvent

from . import openapi_contract as oc
from .phase01_api import body, get, idem, if_match, patch, post, session_client
from .phase09_delivery_world import Depot
from .phase09_world import NOTE, YEAR, World, pairs, rows
from .test_api_contract_planned_phase09 import ops

# operation -> (path of the contract, method)
WHERE: Final = {op["operationId"]: (p, m) for p, m, op in ops()}
READS: Final = sorted(o for o in ACTION if WHERE[o][1] == "get")
WRITES: Final = sorted(o for o in ACTION if WHERE[o][1] != "get")
ON_A_RECORD: Final = sorted(o for o in WRITES if "{" in WHERE[o][0])
REASONS: Final[dict[str, str]] = oc.phase09_fragment()["x-aleekhan-fragment"]["refusal_reasons"]

# planned roles of the contract, written down a second time: co, wo, wm, both = the people of ``Shop``
_STORE: Final = {"wo", "both"}
MAY: Final[dict[str, set[str]]] = {
    **{o: {"co", "wo", "wm", "both"} for o in READS},
    "createFgLocation": {"wm"},
    "updateFgLocation": {"wm"},
    "enterSalesDocument": {"co", "both"},
    "cancelSalesDocument": {"co", "both"},
    "createShipment": {"co", *_STORE},
    "updateShipment": {"co", *_STORE},
    "matchShipmentDocument": _STORE,
    "reopenShipmentDraft": {"co", *_STORE},
    "cancelShipment": {"co", *_STORE},
    "postFgReceipt": _STORE,
    "matchReceiptDocument": _STORE,
    "resolveFgDiscrepancy": {"wm"},
    "moveFgStock": _STORE,
    "issueBlockedStock": _STORE,  # with quality.blocked_goods.hand_over of PHASE_08 (0808)
    "listFgCountGoods": _STORE,
    "startFgCount": _STORE,
    "recordFgCountLine": _STORE,
    "submitFgCount": _STORE,
    "cancelFgCount": _STORE,
    "approveFgCount": {"wm"},
    "rejectFgCount": {"wm"},
    "pickShipment": _STORE,
    "dispatchShipment": _STORE,
    "confirmCustomerReceipt": {"co", *_STORE},
    "correctCustomerReceipt": {"wm"},
    "reconcileShipment": {"wm"},
    "returnFgReceipt": {"wm"},
    "returnWronglyGradedStock": {"wm"},
    "authorizeReturn": {"co", "both"},
    "receiveReturn": _STORE,
    "closeReturn": _STORE,
    "cancelReturn": {"co", "both"},
}
# answers of these have a ``row_version`` that is not the version of the answer
NO_ETAG: Final = {"getSerialCloseout"}


def cl(who: Who, **kw: Any) -> Client:
    return session_client(who.user, **kw)


def doer(w: Any, operation: str) -> Who:
    """Somebody who may do it and had no hand in the records of :func:`everything`."""
    names = MAY[operation]
    who: Who = getattr(w, next(n for n in ("both", "wm") if n in names))
    return who


def url(operation: str, record: Any = None) -> str:
    path = WHERE[operation][0]
    if "{" not in path:
        return path
    before, _, rest = path.partition("{")
    return before + str(record.pk if isinstance(record, Model) else record) + rest.partition("}")[2]


def call(c: Client, operation: str, record: Any = None, data: Any = None, **headers: Any) -> Any:
    """One request. A write gets a new key and, on a record, its version, unless ``headers`` has them."""
    method, where, data = WHERE[operation][1], url(operation, record), plain(data)
    if method == "get":
        return get(c, where, data, **headers)
    if "HTTP_IDEMPOTENCY_KEY" not in headers:
        headers |= idem()
    if isinstance(record, Model) and "HTTP_IF_MATCH" not in headers:
        current = type(record)._default_manager.get(pk=record.pk).row_version  # type: ignore[attr-defined]
        headers["HTTP_IF_MATCH"] = if_match(current)["HTTP_IF_MATCH"]
    return (post if method == "post" else patch)(c, where, data if data is not None else {}, **headers)


def check(r: Any, operation: str) -> Any:
    oc.validate_response(*WHERE[operation], r, oc.spec_with_phase09())
    return body(r)


def ok(r: Any, operation: str, status: int = 200) -> dict[str, Any]:
    assert r.status_code == status, (operation, r.status_code, r.content[:800])
    out: dict[str, Any] = check(r, operation)
    assert r.get("Cache-Control") == "no-store" or WHERE[operation][1] != "get"
    if "row_version" in out and operation not in NO_ETAG:
        assert r["ETag"] == f'"{out["row_version"]}"', operation
    return out


def refused(r: Any, operation: str, status: int, code: str, *reasons: str) -> dict[str, Any]:
    assert r.status_code == status, (operation, r.status_code, r.content[:800])
    out: dict[str, Any] = check(r, operation)
    assert out["code"] == code and "ETag" not in r, out
    if reasons:
        assert [e["code"] for e in out["errors"]] == list(reasons), out
        assert all(REASONS[x] == code for x in reasons)
    return out


class Unchanged:
    """The requests inside write no record of dispatch and no audit row or event about one. (Their keys may be
    kept, and opening a session has an audit row of its own.)"""

    def __enter__(self) -> None:
        self.before = self._rows()

    def __exit__(self, kind: Any, *_: Any) -> None:
        if kind is None:
            assert self._rows() == self.before

    @staticmethod
    def _rows() -> Any:
        ours = r"^(fg|dispatch)\."
        about = AuditEvent.objects.filter(resource_type__regex=ours).count()
        return rows()[:-1], about, OutboxEvent.objects.filter(event_type__regex=ours).count()


def document(ln: Any, qty: int = 10, *, no: str | None = None) -> dict[str, Any]:
    return {
        "fiscal_year": YEAR,
        "document_no": no or f"SYN-{uuid.uuid4().hex[:8]}",
        "customer_id": str(ln.order.customer_id),
        "lines": [{"line_no": 1, "serial_id": str(ln.serial_id), "qty": qty}],
    }


def plan(ln: Any, qty: int = 3, **more: Any) -> dict[str, Any]:
    lines = [{"serial_id": str(ln.serial_id), "qty": qty}]
    return {"customer_id": str(ln.order.customer_id), "lines": lines, **more}


def match(sh: DispatchShipment, *document_lines: Any) -> dict[str, Any]:
    return {"lines": [{k: str(v) for k, v in p.items()} for p in pairs(sh, *document_lines)]}


def matched(w: World, ln: Any, qty: int = 1, dl: Any = None) -> DispatchShipment:
    return f9.match(f9.shipment_for(ln, qty), [dl or f9.document_for(ln)])


Requests = dict[str, tuple[Any, Any]]


def requests(w: World, ln: Any) -> Requests:
    """The operations on locations, documents and plans: operation -> (record, body or query) of one request
    that would succeed. ``ln`` needs 6 free pieces."""
    dl, sh = f9.document_for(ln), f9.shipment_for(ln, 1)
    return {
        "listFgLocations": (None, None),
        "createFgLocation": (
            None,
            {"code": f"SYN-{uuid.uuid4().hex[:6]}", "name_fa": NOTE, "kind": "STORAGE"},
        ),
        "updateFgLocation": (f9.location(), {"status": "RETIRED"}),
        "listOpenCommitments": (None, None),
        "listSalesDocuments": (None, None),
        "enterSalesDocument": (None, document(ln)),
        "getSalesDocument": (dl.sales_document, None),
        "cancelSalesDocument": (f9.document_for(ln).sales_document, {"reason": NOTE}),
        "listShipments": (None, None),
        "createShipment": (None, plan(ln, 1)),
        "getShipment": (sh, None),
        "updateShipment": (f9.shipment_for(ln, 1), {"planned_date": "2030-01-01"}),
        "matchShipmentDocument": (sh, match(sh, dl)),
        "reopenShipmentDraft": (matched(w, ln), {"reason": NOTE}),
        "cancelShipment": (f9.shipment_for(ln, 1), {"reason": NOTE}),
        "checkShipmentEligibility": (sh, None),
    }


def delivered(w: Depot, dl: Any) -> DispatchShipment:
    sh = w.gone(1, dl)
    w.deliver(sh, 1)
    return sh


def store_requests(w: Depot, starter: Who | None = None) -> Requests:
    """All other operations, in the same form. Every one has a record of its own, so their order is free.
    ``starter`` started the count that is cancelled: nobody else may cancel it."""
    begun = w.call(counts.start_count, starter or doer(w, "cancelFgCount"), location_id=f9.location().pk)
    dl = w.document(w.ln, 10)
    receipt = FgReceipt.objects.get()
    wrong, graded, blocked, short, fresh = (w.release(n) for n in (1, 1, 1, 2, 1))
    for rec in (wrong, graded, blocked):
        w.receive(1, rec=rec, loc=w.b)
    w.receive(1, rec=short, loc=w.b, final=True)
    p8.hold(graded)
    decided = p8.blocked(p8.hold(blocked), 1)
    empty = {"serial_id": w.rec.serial_id, "qc_release_id": w.rec.pk, "counted_qty": 0}

    def counted(*, submit: bool) -> FgCount:
        """Nothing is where nothing should be, so the approval posts nothing."""
        c = w.count(f9.location())
        w.call(counts.record_count_line, w.wo2, c, **empty)
        c.refresh_from_db()
        if submit:
            w.call(counts.submit_count, w.wo2, c)
        return c

    matched_one, picked, gone = w.plan(1, dl), w.pick(w.plan(1, dl)), w.gone(1, dl)
    corrected, known, accepted = (delivered(w, dl) for _ in range(3))
    asked, counted_in, dropped = (w.back(delivered(w, dl), 1) for _ in range(3))
    w.count_in(counted_in, 1)
    outcomes = w.judged(counted_in, ("SCRAP", 1, w.rec))
    return {
        "getFgSummary": (None, None),
        "listReceivableReleases": (None, None),
        "listFgReceipts": (None, None),
        "getFgReceipt": (receipt, None),
        "listFgDiscrepancies": (None, None),
        "listFgStock": (None, None),
        "listFgLedger": (None, None),
        "listFgCounts": (None, None),
        "getFgCount": (counted(submit=True), None),
        "getDispatchSummary": (None, None),
        "listReturns": (None, None),
        "getReturn": (asked, None),
        "getSerialCloseout": (w.rec.serial_id, None),
        "postFgReceipt": (None, w.receipt(1, rec=fresh)),
        "matchReceiptDocument": (receipt, {"erp_document_ref": "SYN-FG-1"}),
        "resolveFgDiscrepancy": (
            FgReceiptDiscrepancy.objects.get(qc_release=short),
            {"resolution": "CONFIRMED_MISSING", "reason": NOTE},
        ),
        "moveFgStock": (None, w.moving(1, w.a, w.b)),
        "issueBlockedStock": (None, {"qc_disposition_id": decided.pk, "location_id": w.b.pk, "qty": 1}),
        "startFgCount": (None, {"location_id": w.a.pk}),
        "listFgCountGoods": (w.count(f9.location()), None),
        "recordFgCountLine": (w.count(f9.location()), empty),
        "submitFgCount": (counted(submit=False), None),
        "cancelFgCount": (FgCount.objects.get(pk=begun.id), {"reason": NOTE}),
        "approveFgCount": (counted(submit=True), {"reason": NOTE}),
        "rejectFgCount": (counted(submit=True), {"reason": NOTE}),
        "returnFgReceipt": (FgReceipt.objects.get(qc_release=wrong), {"reason": NOTE}),
        "returnWronglyGradedStock": (None, {"qc_release_id": graded.pk, "reason": NOTE}),
        "pickShipment": (matched_one, {"lines": w.goods_for(matched_one)}),
        "dispatchShipment": (picked, {"left_at": db_now()}),
        "confirmCustomerReceipt": (gone, w.said(gone, 1)),
        "correctCustomerReceipt": (corrected, {**w.said(corrected, 0, 0, 1), "reason": NOTE}),
        "reconcileShipment": (known, None),
        "authorizeReturn": (None, w.asked(accepted, 1)),
        "receiveReturn": (asked, {"counted_qty": 1, "location_id": w.q.pk}),
        "closeReturn": (counted_in, {"outcomes": outcomes}),
        "cancelReturn": (dropped, {"reason": NOTE}),
    }


def everything(w: Depot, starter: Who | None = None) -> Requests:
    """One request of every operation of the contract."""
    (ln,) = f9.order_lines()
    return {**requests(w, ln), **store_requests(w, starter)}
