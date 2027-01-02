"""PHASE_11 / 11.4 follow-up over HTTP: REV-1161 (every force-stop attempt is recorded), REV-1163 (malformed
input is no server error) and the switch of the assistant, which belongs to the owner (employer, 2026-12-23
08:14 and 10:41 UTC). Synthetic data only; the provider is the scripted fake one.
"""

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from django.conf import settings
from django.test import Client, override_settings

from platform_core.ai import gateway, runner, tool_policy
from platform_core.ai.models import AiGateway, AiToolPermission
from platform_core.ai.provider import Usage
from platform_core.authz.policy import Caller
from platform_core.engine.context import db_now
from platform_core.engine.errors import AccessDenied
from platform_core.identity.models import Permission, Session, User
from platform_core.jobs import service as jobs
from platform_core.models import AuditEvent, IdempotencyRecord, OutboxEvent

from . import openapi_contract as oc
from . import phase11_ai_world as a
from .phase01_api import code, get, idem, if_match, post, session_client
from .phase11_ai_world import AiWorld, ask, running, say, use
from .phase11_api import (
    BODY,
    MUTATING,
    QUERY,
    WHY,
    call,
    catalogue_rows,
    contract_permissions,
    ok,
    operations,
    param_refs,
    refused,
    role_with,
    url,
)
from .test_phase11_monitoring import PROTECTED, SWEEP, SYS

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.usefixtures("api_db", "clear_cache")]
OPS = operations()
WRITES = [o for o in OPS if o[1] in MUTATING]
FORCE = "/admin/jobs/{job_id}/request-force-cancel"
TOP = "/admin/ai/gateway"
ON = {"provider_key": "syn_provider", "text_retention_days": 90, "reason": "synthetic"}


@pytest.fixture(autouse=True)
def no_rate_limit() -> Iterator[None]:
    with override_settings(
        ALEEKHAN_THROTTLE_RATES=dict.fromkeys(settings.ALEEKHAN_THROTTLE_RATES, "100000/min")
    ):
        yield


@pytest.fixture
def everything() -> Client:
    """A person with every permission of the contract, who is also the owner. Gates stay as delivered."""
    catalogue_rows()
    return session_client(role_with([*contract_permissions(), "identity.customer.read"], a.OWNER))


# ------------------------------------------------------------------------------------ REV-1161: SEC-02
@pytest.mark.parametrize("reason", ["x" * 2_000_000, "\ud800"], ids=["oversized", "refused by the parser"])
def test_rev1161_a_force_stop_attempt_with_a_wrong_body_is_recorded(everything: Client, reason: str) -> None:
    rows = AuditEvent.objects.filter(action="platform.ops.job.force_cancel")
    safe = jobs.start(jobs.enqueue(SYS, job_type=PROTECTED, task_key="syn-backup").pk)
    plain = jobs.start(jobs.enqueue(SYS, job_type=SWEEP, task_key="syn-sweep").pk)
    nobody = session_client(role_with([]))
    wrong = {"reason": reason}
    expected = [
        (everything, safe, 409, "JOB_PROTECTED"),
        (everything, plain, 400, "VALIDATION_FAILED"),  # no usable reason
        (nobody, safe, 403, "ACCESS_DENIED"),
        (nobody, plain, 403, "ACCESS_DENIED"),
    ]
    for n, (c, run, status, top) in enumerate(expected, start=1):
        r = post(c, f"/admin/jobs/{run.pk}/request-force-cancel", wrong, **if_match(run.row_version))
        refused(r, FORCE, "post", status, top)
        assert rows.count() == n
        row = rows.latest("occurred_at")
        assert (row.outcome, row.resource_id) == ("DENIED", str(run.pk))
        assert row.after and row.after["refused_with"] == top
        run.refresh_from_db()
        assert run.state == "RUNNING"


# ------------------------------------------------------------------------------- REV-1163: malformed input
def broken(value: Any) -> Any:
    """The same document with half of a surrogate pair at the end of every text."""
    if isinstance(value, dict):
        return {k: broken(v) for k, v in value.items()}
    if isinstance(value, list):
        return [broken(v) for v in value]
    return value + "\ud800" if isinstance(value, str) else value


def test_rev1163_a_body_that_json_cannot_carry_is_400_everywhere(everything: Client) -> None:
    before = OutboxEvent.objects.count()
    for o in WRITES:
        name = o[2]["operationId"]
        good = BODY.get(name, {})
        bodies = {
            "surrogate value": json.dumps(broken(good) if broken(good) != good else {"x": "\ud800"}),
            "surrogate name": json.dumps({**good, "\ud800": "x"}),
            "infinite number": json.dumps({**good, "x": 1})[:-2] + "1e999}",
            "too deep": '{"x":' + "[" * 20_000 + "]" * 20_000 + "}",
        }
        for what, raw in bodies.items():
            r = call(everything, o, body=raw)
            if name == "requestJobForceCancel":  # an attempt with a wrong body is still an attempt
                assert r.status_code == 404, (name, what, r.content)
                continue
            refused(r, o[0], o[1], 400, "VALIDATION_FAILED")
            assert "\ud800" not in r.content.decode()
    assert OutboxEvent.objects.count() == before
    # refused before a key is claimed, so the corrected request may use the same key
    assert not IdempotencyRecord.objects.exists()


@pytest.mark.parametrize("bad", ["syn%00x", "%00", "a" * 300, "a" * 5000])
def test_rev1163_a_key_in_the_path_that_no_record_can_have(everything: Client, bad: str) -> None:
    seen = 0
    for o in OPS:
        for part in ("field_key", "entity_scope", "queue_key"):
            if f"{{{part}}}" not in o[0]:
                continue
            seen += 1
            ids: dict[str, Any] = {part: bad}
            r = call(everything, o, **ids)
            assert r.status_code in (400, 404), (o[2]["operationId"], part, r.status_code)
            oc_status = {400: "VALIDATION_FAILED", 404: "NOT_FOUND"}[r.status_code]
            assert code(r) == oc_status
    assert seen >= 5 and not IdempotencyRecord.objects.exists()


def test_rev1163_page_size_and_cursor(everything: Client) -> None:
    def token(raw: str) -> str:
        return base64.urlsafe_b64encode(raw.encode()).decode()

    lists = [o for o in OPS if "PageSize" in param_refs(o[0], o[2])]
    assert len(lists) >= 10
    wrong_everywhere: list[dict[str, str]] = [
        {"page_size": "9" * 5000},
        {"page_size": "0" * 5000 + "1"},
        {"cursor": token("p=%00")},
        {"cursor": token("p=a%00b")},
    ]
    # the form of the other kind of cursor: DRF finds no position in it and shows the first page
    wrong_for_key_pages: list[dict[str, str]] = [
        {"cursor": token('["\\u0000", "x"]')},
        {"cursor": token('["\\ud800", "x"]')},
    ]
    for path, _method, op in lists:
        for q in wrong_everywhere + wrong_for_key_pages:
            r = get(everything, url(path), {**QUERY.get(op["operationId"], {}), **q})
            good = (400, 404) if q in wrong_everywhere or path == "/admin/rules" else (200, 400, 404)
            assert r.status_code in good, (op["operationId"], str(q)[:40], r.status_code)


def test_rev1163_the_existing_dynamic_field_paths(everything: Client) -> None:
    """The same faults in PHASE_01, corrected by the shared part."""
    top = "/admin/dynamic-fields"
    for data in ({"field_key": "syn\ud800"}, {"\ud800": 1}):
        r = post(everything, top, data, **idem())
        assert (r.status_code, code(r)) == (400, "VALIDATION_FAILED")
    for bad in ("syn%00x", "a" * 300):
        r = everything.patch(
            f"{oc.BASE_PATH}{top}/{bad}",
            json.dumps({"label_fa": "برچسب", "reason": "synthetic"}),
            content_type="application/json",
            **if_match(1),
        )
        assert r.status_code in (400, 404), (bad[:8], r.status_code)


# ---------------------------------------------------------------------------------- the switch: owner only
@pytest.fixture
def aw(monkeypatch: pytest.MonkeyPatch) -> AiWorld:
    return a.world(monkeypatch)


def stale(who: User) -> Client:
    """Logged in with MFA, but the verification is older than the step-up window."""
    c = session_client(who)
    Session.objects.filter(user=who).update(mfa_verified_at=db_now() - timedelta(hours=1))
    return c


def denied(action: str) -> list[AuditEvent]:
    return list(AuditEvent.objects.filter(action=action, outcome="DENIED").order_by("occurred_at"))


@pytest.mark.parametrize("verb", ["enable", "disable"])
def test_only_the_owner_moves_the_switch_and_a_refusal_is_audited(aw: AiWorld, verb: str) -> None:
    permission, action = f"ai.gateway.{verb}", f"platform.ai_gateway.{verb}"
    holder, it, late = role_with([permission]), role_with([permission], "it_ops"), role_with([permission])
    without = role_with([])
    people = [
        session_client(holder),
        session_client(it),
        session_client(without),
        stale(late),  # told that it is not his, not to verify himself again
    ]
    Permission.objects.filter(action="ai.gateway.enable").update(mfa_step_up=True)  # as in the contract
    data = ON if verb == "enable" else WHY
    path = f"{TOP}/{verb}"
    with running(aw):
        if verb == "enable":
            gateway.disable(aw.owner.caller, reason="synthetic stop")
        before = AiGateway.objects.values().get()
        for n, c in enumerate(people, start=1):
            r = post(c, path, data, **if_match(before["row_version"]))
            refused(r, path, "post", 403, "ACCESS_DENIED")
            rows = denied(action)
            assert len(rows) == n
            assert rows[-1].after == {"refused_with": "ACCESS_DENIED", "state": before["state"]}
        assert [x.actor_id for x in denied(action)] == [holder.pk, it.pk, without.pk, late.pk]
        assert AiGateway.objects.values().get() == before
        assert not IdempotencyRecord.objects.exists()

        # the service refuses and records it too, for a caller that is not the API
        with pytest.raises(AccessDenied):
            if verb == "enable":
                gateway.enable(
                    Caller(it.pk),
                    provider_key="syn_provider",
                    retention_days=90,
                    expected_version=before["row_version"],
                    reason="synthetic",
                )
            else:
                gateway.disable(Caller(it.pk), reason="synthetic")
        assert len(denied(action)) == len(people) + 1

        r = post(session_client(aw.owner.user), path, data, **if_match(before["row_version"]))
        assert ok(r, path)["state"] == ("ON" if verb == "enable" else "SUSPENDED")
        assert len(denied(action)) == len(people) + 1


def test_after_the_automatic_stop_only_the_owner_turns_it_on_again(aw: AiWorld) -> None:
    no = aw.order.order_no
    it = role_with(["ai.gateway.read", "ai.gateway.enable", "ai.gateway.disable"], "it_ops")
    with running(aw, use("order_lookup", order=no), say("x"), usage=Usage(3 * 10**11, 5)):
        ask(aw.seer, f"وضعیت سفارش {no}")
        runner.run_queued()
        r = get(session_client(it), TOP)
        shown = ok(r, TOP, "get")
        assert (shown["state"], shown["stopped_by"]) == ("SUSPENDED", "COST_REPORT")
        # what exists today to notice it: the event, the audit row and the status. No message is sent.
        assert OutboxEvent.objects.filter(event_type="platform.ai_gateway.suspended").count() == 1
        version = if_match(shown["row_version"])
        refused(post(session_client(it), f"{TOP}/enable", ON, **version), f"{TOP}/enable", "post", 403,
                "ACCESS_DENIED")  # fmt: skip
        assert AiGateway.objects.get().state == "SUSPENDED"
        owner = session_client(aw.owner.user)
        assert ok(post(owner, f"{TOP}/enable", ON, **version), f"{TOP}/enable")["state"] == "ON"


def test_only_the_owner_revokes_a_tool(aw: AiWorld) -> None:
    with running(aw):
        row = AiToolPermission.objects.filter(status="ACTIVE").first()
        assert row is not None
        path = f"/admin/ai/tool-permissions/{row.pk}/revoke"
        template = "/admin/ai/tool-permissions/{tool_permission_id}/revoke"
        version = if_match(row.row_version)
        it, without = role_with(["ai.tool_policy.revoke"], "it_ops"), role_with([])
        for n, c in enumerate((session_client(it), stale(it), session_client(without)), start=1):
            refused(post(c, path, WHY, **version), template, "post", 403, "ACCESS_DENIED")
            rows = denied("platform.ai_tool_permission.revoke")
            assert len(rows) == n and rows[-1].resource_id == str(row.pk)
            assert rows[-1].after == {"refused_with": "ACCESS_DENIED", "state": "ACTIVE"}
        assert [x.actor_id for x in rows] == [it.pk, it.pk, without.pk]
        nowhere = f"/admin/ai/tool-permissions/{uuid.uuid4()}/revoke"
        refused(post(session_client(it), nowhere, WHY, **version), template, "post", 403, "ACCESS_DENIED")
        last = denied("platform.ai_tool_permission.revoke")[-1]
        assert last.after == {"refused_with": "ACCESS_DENIED", "state": None}
        with pytest.raises(AccessDenied):  # also for a caller that is not the API
            tool_policy.revoke(Caller(it.pk), row.pk, expected_version=row.row_version, reason="synthetic")
        assert len(denied("platform.ai_tool_permission.revoke")) == 5
        assert not IdempotencyRecord.objects.exists()
        row.refresh_from_db()
        assert row.status == "ACTIVE"
        ok(post(session_client(aw.owner.user), path, WHY, **version), template)
        row.refresh_from_db()
        assert row.status == "REVOKED"


def test_an_owner_without_a_fresh_mfa_may_stop_and_not_start(aw: AiWorld) -> None:
    Permission.objects.filter(action="ai.gateway.enable").update(mfa_step_up=True)  # as in the contract
    with running(aw):
        c, version = stale(aw.owner.user), if_match(AiGateway.objects.get().row_version)
        assert ok(post(c, f"{TOP}/disable", WHY, **idem()), f"{TOP}/disable")["state"] == "SUSPENDED"
        refused(post(c, f"{TOP}/enable", ON, **version), f"{TOP}/enable", "post", 401, "MFA_REQUIRED")
        assert not denied("platform.ai_gateway.enable")  # a step on the way, no refusal
