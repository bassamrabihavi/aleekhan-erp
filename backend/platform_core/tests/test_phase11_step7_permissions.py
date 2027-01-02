"""PHASE_11 / 11.7: who may do what, for every role and every operation, and never more through the assistant.
Synthetic data only («محیط آزمایشی — داده ساختگی»).

1. As delivered: every role of the system on every operation of the phase; only the four permissions of
   earlier phases open anything (DEC-134 is OPEN).
2. The **proposed** table of discovery section 9, read from the document, granted for the test only: every
   role on every operation is refused unless the table names it. This checks the enforcement, it approves no
   grant.
3. The assistant: for every role and every released tool the tool answers only where the page of the same data
   answers that person, and sends no value the page does not show him.
4. A right for one unit does not open a tool that reads the whole factory.
5. Forms: random layouts and random rights; a layout only narrows (P11-R-13); the rights are asked once per
   class, not once per field.
"""

from __future__ import annotations

import json
import random
import re
import uuid
from dataclasses import replace
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from platform_core.ai import tools
from platform_core.ai.outbound import NameBook
from platform_core.ai.policy import LIMITS, NOT_APPROVED, TOOLS
from platform_core.devtools import phase05_factories as f5
from platform_core.devtools import phase06_factories as f6
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.engine_fixtures import caller, give_role, person
from platform_core.devtools.phase01_factories import org_unit
from platform_core.devtools.phase02_engine import Who, holder
from platform_core.devtools.phase05_engine import seed_phase05
from platform_core.identity.models import Role, RolePermission
from platform_core.jobs.service import HOUSEKEEPING_TYPES
from platform_core.params import form_fields, layouts
from platform_core.planning.models import Commitment
from platform_core.planning.read_models import control_tower

from . import openapi_contract as oc
from . import phase11_ai_world as a
from . import phase11_world as w
from .phase01_api import get, idem, post, session_client
from .phase11_api import call, catalogue_rows, contract_permissions, operations, proposed, refused, role_with

OPS = operations()
SECTION_9 = oc.REPO_ROOT / "docs" / "discovery" / "PHASE_11_DISCOVERY.md"
SHORT = {"OA": "owner_admin", "IT": "it_ops", "AUD": "security_auditor", "CFGA": "config_approver",
         "MGT": "management_viewer"}  # fmt: skip
NEW_ROLES = ("RED", "AIU")  # proposed in the same table; they do not exist
db = pytest.mark.django_db


def _permission(op: dict[str, Any]) -> str:
    return str(op["x-aleekhan-permission"])


def _delivered_roles() -> list[str]:
    return sorted(Role.objects.filter(status="ACTIVE").values_list("code", flat=True))


# ------------------------------------------------------------------------------------------ 1. as delivered
@db
@pytest.mark.usefixtures("clear_cache")
def test_as_delivered_no_role_reaches_a_new_operation() -> None:
    codes = _delivered_roles()
    assert len(codes) >= 20 and set(SHORT.values()) <= set(codes)
    held: dict[str, set[str]] = {}
    for role, action in RolePermission.objects.values_list("role__code", "permission_id"):
        held.setdefault(role, set()).add(action)
    opened = set()
    for role in codes:
        cache.clear()
        c = session_client(holder(role).user)
        for o in OPS:
            status = call(c, o).status_code
            allowed = _permission(o[2]) in held.get(role, set())
            assert (status == 403) is (not allowed), (role, o[2]["operationId"], status)
            if allowed:
                opened.add(_permission(o[2]))
    assert opened == set(contract_permissions()) - proposed()


# ------------------------------------------------------------------------------------------ 2. the proposal
def _table() -> dict[str, set[str]]:
    """Permission -> proposed roles, from section 9 of the discovery."""
    text = SECTION_9.read_text(encoding="utf-8")
    section = text[text.index("## 9. Proposed permissions") : text.index("## 10. ")]
    out: dict[str, set[str]] = {}
    for line in section.splitlines():
        cells = [x.strip() for x in line.strip("|").split("|")]
        keys = re.findall(r"`([a-z_.]+)`", cells[0]) if len(cells) == 3 else []
        if not keys:
            continue
        told = cells[2]
        if told.startswith("nobody"):
            holders: set[str] = set()
        elif told.startswith("ALL"):
            holders = {"ALL"}
        else:  # the answer of the employer is before the first bracket or full stop
            holders = set(re.findall(r"\b(?:OA|IT|AUD|CFGA|MGT|RED|AIU)\b", re.split(r"[(.]", told)[0]))
            if "CFGA **and OA**" in told:
                holders = {"CFGA", "OA"}
        full = ""
        for key in keys:  # «`.publish`» stands for the same beginning as the key before it
            full = f"{full.rpartition('.')[0]}{key}" if key.startswith(".") else key
            out[full] = set(holders)
    out["platform.rule.simulate"].add("CFGA")  # «simulate also CFGA»
    return out


# more than the permission: the right of the module that owns the form, or the role the employer named
ALSO_NEEDS = {"getEffectiveFormLayout", "getDynamicFieldValues", "updateDynamicFieldValues"}


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("api_db", "clear_cache")
def test_the_proposed_table_opens_what_it_names_and_nothing_else() -> None:
    table = _table()
    assert set(table) == proposed(), set(table) ^ proposed()
    catalogue_rows()
    people: dict[str, Any] = {}
    for short, code in SHORT.items():
        w.grant(code, *(k for k, holders in table.items() if holders & {short, "ALL"}))
        people[short] = holder(code).user
    for short in NEW_ROLES:
        people[short] = role_with(k for k, holders in table.items() if holders & {short, "ALL"})
    w.grant("employee", *(k for k, holders in table.items() if holders == {"ALL"}))
    people["employee"] = holder("employee").user
    refusals = passes = 0
    for short, who in people.items():
        c = session_client(who)
        for o in OPS:
            action, name = _permission(o[2]), o[2]["operationId"]
            if action not in table:
                continue
            cache.clear()
            r = call(c, o)
            if not table[action] & {short, "ALL"}:
                refused(r, o[0], o[1], 403, "ACCESS_DENIED")
                refusals += 1
            elif name not in ALSO_NEEDS:
                assert r.status_code not in (401, 403) and r.status_code < 500, (short, name, r.content)
                passes += 1
    assert refusals > passes > 40


# ------------------------------------------------------------------------------------------ 3. the assistant
def _scalars(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set().union(*(_scalars(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(_scalars(v) for v in value))
    return {json.dumps(value, ensure_ascii=False, default=str).strip('"').replace("+00:00", "Z")}


class _Records:
    """One order, its serial in a committed plan, one material with stock; per tool its page and arguments."""

    def __init__(self) -> None:
        seed_phase05(label="tools", signals=False)
        self.lot, _where, _entry = f6.received_lot("10")
        c = Commitment.objects.select_related("order_line__order").order_by("serial_id")[0]
        order, sid, mid = c.order_line.order, str(c.serial_id), str(self.lot.material_id)
        self.known = tools.KnownRecords()
        for kind, code, pk in (("ORDER", "O", order.pk), ("SERIAL", "S", c.serial_id),
                               ("MATERIAL", "M", self.lot.material_id)):  # fmt: skip
            self.known.add(kind, code, pk)
        self.calls: dict[str, tuple[dict[str, str], str, dict[str, str]]] = {
            "order_lookup": ({"order": "O"}, f"/commercial/customer-orders/{order.pk}", {}),
            "serial_lookup": ({"serial": "S"}, f"/identity/serials/{sid}", {}),
            "serial_tracking": ({"serial": "S"}, f"/identity/serials/{sid}/tracking", {}),
            "commitment_status": ({"serial": "S"}, "/planning/commitments", {"serial_id": sid}),
            "planning_overview": ({}, "/planning/control-tower", {}),
            "stock_availability": ({"material": "M"}, "/warehouse/availability", {"material_id": mid}),
        }

    def ask(self, who: Any, key: str) -> tools.ToolResult:
        names, args = NameBook(), self.calls[key][0]
        return tools.call_tool(caller(who), TOOLS[key], args, known=self.known, names=names,
                               pseudonym=lambda _party: "CUSTOMER_X", first_source_no=1)  # fmt: skip


#: what the tool adds or renames: the numbers to cite, the placeholder, "there is more", the time of the read
ADDED = {"sources", "source", "more_rows_exist", "customer_id", "brand_id", "as_of"}


def _shown(data: Any) -> set[str]:
    if isinstance(data, dict):
        return set().union(*(_shown(v) if isinstance(v, dict | list) else _scalars(v)
                             for k, v in data.items() if k not in ADDED))  # fmt: skip
    return set().union(*(_shown(v) if isinstance(v, dict | list) else _scalars(v) for v in data))


@pytest.fixture
def records(monkeypatch: pytest.MonkeyPatch) -> tuple[a.AiWorld, _Records]:
    r = _Records()
    aw = a.world(monkeypatch)
    w.open_gates(monkeypatch, *a.GATES, "PHASE_06_GATE", "DEC-015")
    return aw, r


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_a_tool_never_gives_more_than_the_page_of_the_same_data(records: tuple[a.AiWorld, _Records]) -> None:
    aw, r = records
    codes = _delivered_roles()
    a.grant_tools(
        aw, roles=tuple(codes)
    )  # every role may use every tool: only the person's own right decides
    released = [k for k in TOOLS if k not in NOT_APPROVED]
    assert set(r.calls) == set(released)
    answered: dict[str, set[str]] = {k: set() for k in released}
    for role in codes:
        who = holder(role).user
        cache.clear()
        c = session_client(who)
        for key in released:
            _args, path, query = r.calls[key]
            page, got = get(c, path, query), r.ask(who, key)
            if page.status_code != 200:
                assert page.status_code in (403, 404), (role, key, page.status_code, page.content)
                assert (got.outcome, got.data) == ("DENIED", {}), (role, key)
                continue
            if got.outcome != "RETURNED":  # narrower than the page is allowed
                assert got.data == {}
                continue
            answered[key].add(role)
            extra = _shown(got.data) - _scalars(json.loads(page.content))
            assert not extra, (role, key, extra)
    assert all(answered.values()), answered  # each tool answered somebody, so the comparison is not empty
    assert all(len(v) < len(codes) for v in answered.values()), answered  # and was refused to somebody


@pytest.mark.django_db
def test_rev1291_every_list_of_every_tool_is_bounded_and_says_when_it_was_cut(
    records: tuple[a.AiWorld, _Records], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The limit that a user reads is per list. Lines and balances are marked like orders and commitments."""
    aw, r = records
    a.grant_tools(aw)
    f6.received_lot("3", material=r.lot.material)
    f5.line(status="ACTIVE")
    lists = {"planning_overview": "line_load", "stock_availability": "balances"}
    full = {key: r.ask(aw.seer.user, key).data for key in r.calls}
    sizes = {key: len(full[key][name]) for key, name in lists.items()}
    assert all(n >= 2 for n in sizes.values()), sizes
    assert all("more_rows_exist" not in full[key] for key in lists)
    for rows in (1, *sizes.values()):
        monkeypatch.setattr(tools, "LIMITS", replace(LIMITS, max_rows=rows))
        for key in r.calls:
            got = r.ask(aw.seer.user, key)
            assert got.outcome == "RETURNED", key
            own = {k: v for k, v in got.data.items() if k != "sources"}
            assert all(len(v) <= rows for v in own.values() if isinstance(v, list)), (key, rows)
            if key in lists:
                assert got.data.get("more_rows_exist", False) is (sizes[key] > rows), (key, rows)
    # the resources of the plan: persons never, machines bounded and marked even when every line fits
    row = full["planning_overview"]["bottlenecks"][0]

    def busy(**kw: Any) -> dict[str, Any]:
        kinds = ("PERSON", "MACHINE", "MACHINE", "MACHINE")
        every = [{**row, "resource_kind": k} for k in kinds]
        return {**control_tower(**kw), "truncated": False, "bottlenecks": every}

    monkeypatch.setattr(tools, "control_tower", busy)
    for rows, cut in ((2, True), (3, False)):
        monkeypatch.setattr(tools, "LIMITS", replace(LIMITS, max_rows=rows))
        data = r.ask(aw.seer.user, "planning_overview").data
        assert [b["resource_kind"] for b in data["bottlenecks"]] == ["MACHINE"] * rows
        assert data.get("more_rows_exist", False) is cut


@pytest.mark.django_db
@pytest.mark.usefixtures("clear_cache")
def test_the_management_viewer_reads_the_summary_of_page_36_and_nothing_else() -> None:
    """Card of the employer, 2027-01-02 07:20 UTC (part of DEC-134): «بله، فقط خلاصه بالای صفحه». The rights
    are those of the delivered catalogue; nothing was granted for it."""
    viewer = session_client(holder("management_viewer").user)
    for path in ("/admin/health", "/admin/health/subsystems"):
        assert get(viewer, path).status_code == 200, path
    # REV-1294: no line per housekeeping job, only the number of alerts; who reads jobs gets both
    answers = {}
    for role in ("management_viewer", "it_ops", "owner_admin"):
        r = get(session_client(holder(role).user), "/admin/health")
        oc.validate_response("/admin/health", "get", r)
        answers[role] = r.json()["jobs"]
    assert set(answers["management_viewer"]) == {"running", "queued", "failed_24h", "housekeeping_alerts"}
    for role in ("it_ops", "owner_admin"):
        lines = answers[role].pop("housekeeping")
        assert {x["job_type"] for x in lines} == set(HOUSEKEEPING_TYPES), role
        assert answers[role] == answers["management_viewer"]
        assert answers[role]["housekeeping_alerts"] == len(lines)  # none ever ran
    for path in ("/admin/jobs", "/admin/job-definitions", "/admin/queues", "/admin/dead-letters"):
        assert get(viewer, path).status_code == 403, path
    acts = {"retryJob", "replayDeadLetter", "discardDeadLetter", "requestJobForceCancel"}
    seen = {o[2]["operationId"]: call(viewer, o).status_code for o in OPS if o[2]["operationId"] in acts}
    assert seen == dict.fromkeys(acts, 403)
    job = f"/admin/jobs/{uuid.uuid4()}"
    assert get(viewer, job).status_code == 403
    assert post(viewer, f"{job}/request-cancel", {}, **idem()).status_code == 403
    held = set(
        RolePermission.objects.filter(role__code="management_viewer").values_list("permission_id", flat=True)
    )
    assert {k for k in held if k.startswith("platform.ops.")} == {"platform.ops.health.read"}


# ------------------------------------------------------------------------------------------ 4. record level
@pytest.mark.django_db
def test_a_right_for_one_unit_opens_no_tool(records: tuple[a.AiWorld, _Records]) -> None:
    aw, r = records
    a.grant_tools(aw)
    unit = org_unit()
    whole, part = person(), person()
    give_role(whole, a.SEES)
    give_role(part, a.SEES, scope_kind="ORG_UNIT_SUBTREE", scope_unit=unit)
    for key in r.calls:
        assert r.ask(whole, key).outcome == "RETURNED", key
        got = r.ask(part, key)
        assert (got.outcome, got.data, got.sources) == ("DENIED", {}, []), key


# ------------------------------------------------------------------------------------ 5. a layout narrows
RANK = {"HIDDEN": 0, "READ_ONLY": 1, "EDITABLE": 2}


@pytest.mark.django_db
def test_a_random_layout_only_narrows(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rights are known here from what was granted, not asked from the code under test."""
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    w.grant(w.AUTHOR, "identity.customer.read", "identity.customer.manage")
    w.grant(w.CHECKER, "identity.customer.read", layouts.VALUE_READ, max_sensitivity="S2")
    editor, reader, nobody = holder(w.AUTHOR), holder(w.CHECKER), holder("employee")
    plain, closed = f.dynamic_field(), f.dynamic_field(security_class="S2")
    draft = f.dynamic_field(published=False)
    form = form_fields.FORMS["customer"]

    def most(who: Who, key: str) -> int:
        """The most this person may do with the field, whatever a layout says."""
        if who is nobody or key in (draft.field_key, "syn_unknown"):
            return 1 if who is nobody and key in form.fields else 0
        if key == closed.field_key:
            return 1 if who is reader else 0
        if key == plain.field_key:
            return 1 if who is reader else 2
        return 2 if who is editor and form.fields[key].editable else 1

    keys = [*form.fields, plain.field_key, closed.field_key, draft.field_key, "syn_unknown"]
    dice = random.Random(11)  # noqa: S311
    valid = 0
    for _ in range(400):
        chosen = dice.sample(keys, dice.randint(1, len(keys)))
        entries = [
            f.entry(k, i, access=dice.choice([*RANK, "EDITABLE", "EDITABLE"]), required=dice.random() < 0.2)
            for i, k in enumerate(chosen, 1)
        ]
        wanted = {e["field_key"]: e for e in entries}
        for who in (editor, reader, nobody):
            for e in layouts.shown_to(who.caller, form, entries):
                key, rank = e["field_key"], RANK[e["access"]]
                assert 0 < rank <= min(RANK[wanted[key]["access"]], most(who, key)), (key, e, wanted[key])
        if not layouts.problems(form, entries):  # it could be published
            valid += 1
            for key, own in form.fields.items():
                if own.mandatory:
                    assert wanted[key]["access"] == "EDITABLE", key
                if key in wanted and not own.editable:
                    assert wanted[key]["access"] != "EDITABLE", key
            assert not {draft.field_key, "syn_unknown"} & set(wanted)
            assert not [e for e in entries if e["required"] and e["access"] == "HIDDEN"]
    assert valid >= 5


@pytest.mark.django_db
def test_the_rights_of_a_form_are_asked_once_per_class(monkeypatch: pytest.MonkeyPatch) -> None:
    """Found by the measurement of 11.7: every field asked again, 886 statements for a form of 60 fields. The
    answers are kept for one form of one person only; the next form asks again."""
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    w.grant(w.AUTHOR, "identity.customer.read", "identity.customer.manage")
    who, form = holder(w.AUTHOR), form_fields.FORMS["customer"]
    made = [f.dynamic_field(security_class=c) for c in ("S1", "S2") * 10]
    entries = [f.entry(d.field_key, i) for i, d in enumerate(made, 1)]

    def shown(some: list[dict[str, Any]]) -> tuple[int, int]:
        with CaptureQueriesContext(connection) as got:
            seen = layouts.shown_to(who.caller, form, some)
        return len(seen), len(got.captured_queries)

    (two, few), (many, more) = shown(entries[:2]), shown(entries)
    assert (two, many) == (1, 10) and more == few  # the S2 fields stay closed
    w.grant(w.AUTHOR, layouts.VALUE_READ, max_sensitivity="S2")
    assert shown(entries)[0] == 20  # a right given in between counts for the next form
    w.grant(w.AUTHOR, layouts.VALUE_READ)
    assert shown(entries)[0] == 10  # and so does one that was taken away
