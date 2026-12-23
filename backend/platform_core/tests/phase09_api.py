"""HTTP side of the synthetic PHASE_09 world (09.4 part A; not a test module): real sessions, real requests,
every response checked against ``docs/api/planned/phase-09.yaml``. The permissions exist only through the test
seed."""

from __future__ import annotations

import uuid
from typing import Any, Final

from django.db.models import Model
from django.test import Client

from platform_core.devtools import phase09_factories as f9
from platform_core.devtools.phase02_engine import Who
from platform_core.dispatch.commands import PERMISSION
from platform_core.dispatch.models import DispatchShipment
from platform_core.models import AuditEvent, OutboxEvent

from . import openapi_contract as oc
from .phase01_api import body, get, idem, if_match, patch, post, session_client
from .phase09_world import NOTE, YEAR, World, pairs, rows
from .test_api_contract_planned_phase09 import ops

# operation -> (path of the contract, method)
WHERE: Final = {op["operationId"]: (p, m) for p, m, op in ops()}
READS: Final = sorted(o for o in PERMISSION if WHERE[o][1] == "get")
WRITES: Final = sorted(o for o in PERMISSION if WHERE[o][1] != "get")
ON_A_RECORD: Final = sorted(o for o in WRITES if "{" in WHERE[o][0])
REASONS: Final[dict[str, str]] = oc.phase09_fragment()["x-aleekhan-fragment"]["refusal_reasons"]

# planned roles of the contract, written down a second time: co, wo, wm = the people of ``World``
MAY: Final[dict[str, set[str]]] = {
    **{o: {"co", "wo", "wm", "both"} for o in READS},
    "createFgLocation": {"wm"},
    "updateFgLocation": {"wm"},
    "enterSalesDocument": {"co", "both"},
    "cancelSalesDocument": {"co", "both"},
    "createShipment": {"co", "wo", "both"},
    "updateShipment": {"co", "wo", "both"},
    "matchShipmentDocument": {"wo", "both"},
    "reopenShipmentDraft": {"co", "wo", "both"},
    "cancelShipment": {"co", "wo", "both"},
}


def cl(who: Who, **kw: Any) -> Client:
    return session_client(who.user, **kw)


def url(operation: str, record: Any = None) -> str:
    path = WHERE[operation][0]
    if "{" not in path:
        return path
    before, _, rest = path.partition("{")
    return before + str(record.pk if isinstance(record, Model) else record) + rest.partition("}")[2]


def call(c: Client, operation: str, record: Any = None, data: Any = None, **headers: Any) -> Any:
    """One request. A write gets a new key and, on a record, its version, unless ``headers`` has them."""
    method, where = WHERE[operation][1], url(operation, record)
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
    if "row_version" in out:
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


def requests(w: World, ln: Any) -> dict[str, tuple[Any, Any]]:
    """operation -> (record, body or query) of one request that would succeed. ``ln`` needs 6 free pieces."""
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
