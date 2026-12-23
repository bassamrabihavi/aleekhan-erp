"""``/analytics``: the metric dictionary, the query of stored values and their lineage (PHASE_10 / 10.4, page
35) over the 10.3 engine. Storing a snapshot is no operation: the jobs of 10.6 do it. The lists of approved
sources and dimensions are empty (P10-D5, P10-D7), so no definition can be proposed yet."""

from __future__ import annotations

import uuid

from rest_framework.request import Request
from rest_framework.response import Response

from platform_core.analytics import metrics

from .bodies import PHASE10_BODIES
from .common import Phase10View, decode_number, encode_number, listing, page_size, read_body, write


class MetricsView(Phase10View):
    required_action = metrics.READ
    write_action = metrics.MANAGE

    def get(self, request: Request) -> Response:
        caller = self.caller()
        return listing(self, lambda after, limit: metrics.list_metrics(caller, after=after, limit=limit))

    def post(self, request: Request) -> Response:
        return write(self, "proposeMetricRevision")


class DecideMetricView(Phase10View):
    required_action = metrics.APPROVE

    def post(self, request: Request, metric_revision_id: uuid.UUID) -> Response:
        return write(self, "decideMetricRevision", metric_revision_id)


class PublishMetricView(Phase10View):
    required_action = metrics.APPROVE

    def post(self, request: Request, metric_revision_id: uuid.UUID) -> Response:
        return write(self, "publishMetricRevision", metric_revision_id)


class RetireMetricView(Phase10View):
    required_action = metrics.APPROVE

    def post(self, request: Request, metric_revision_id: uuid.UUID) -> Response:
        return write(self, "retireMetricRevision", metric_revision_id)


class MetricQueryView(Phase10View):
    """A read: no ``Idempotency-Key``, nothing is calculated or stored."""

    required_action = metrics.READ
    idempotent = False

    def post(self, request: Request) -> Response:
        body = read_body(request, PHASE10_BODIES["MetricQueryRequest"])
        return Response({"items": metrics.query_metric(self.caller(), **body)})


class MetricLineageView(Phase10View):
    required_action = metrics.READ

    def get(self, request: Request, snapshot_id: uuid.UUID) -> Response:
        size = page_size(request)
        after = decode_number(request.query_params.get("cursor"))
        answer = metrics.get_lineage(self.caller(), snapshot_id, after=after, limit=size)
        last = answer.pop("next_cursor")
        answer["page"] = {
            "page_size": size,
            "next_cursor": None if last is None else encode_number(int(last)),
        }
        return Response(answer)
