"""PHASE_11 / 11.3 part A: dynamic fields, form layouts and values (synthetic data only)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from functools import partial
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.db import connection

from platform_core.authz import policy
from platform_core.commercial.models import CustomerOrder
from platform_core.devtools import phase02_factories as f2
from platform_core.devtools import phase11_factories as f
from platform_core.devtools.phase02_engine import Who, confirmed_order, draft_order, holder
from platform_core.engine.errors import AccessDenied, AleekhanError
from platform_core.models import AuditEvent, OutboxEvent
from platform_core.params import field_values, fields, form_fields, layouts, service
from platform_core.params.layout_models import FormLayoutRevision
from platform_core.params.models import DynamicFieldDefinition
from platform_core.product_identity.models import Customer, Product, Serial, Style
from platform_core.rules import gates
from platform_core.rules.expression import CLASS_OF
from platform_core.rules.refusals import R11

from . import phase11_world as w
from .test_phase11_rules import refused

pytestmark = pytest.mark.django_db
INPUT, STATE = "VALIDATION_FAILED", "STATE_TRANSITION_NOT_ALLOWED"
MUST = "display_name_fa"  # the mandatory field of the customer form


@pytest.fixture
def p(monkeypatch: pytest.MonkeyPatch) -> w.People:
    w.world(monkeypatch)
    w.open_gates(monkeypatch, *w.ALL)
    w.grant(w.AUTHOR, "identity.customer.read", "identity.customer.manage", "platform.config.field.define")
    w.grant(w.CHECKER, "identity.customer.read")
    return w.people()


def layout_of(who: Who, scope: str = "customer") -> Any:
    return layouts.create_layout(who.caller, entity_scope=scope, label_fa="فرم ساختگی", reason="synthetic")


def entries(*own: dict[str, Any]) -> list[dict[str, Any]]:
    return [f.entry(MUST, 1), *own]


def draft(who: Who, lay: Any, *own: dict[str, Any], hours: int = 1) -> FormLayoutRevision:
    return layouts.draft_revision(
        who.caller, lay.pk, fields=entries(*own), effective_from=f.later(hours), reason="synthetic"
    )


def act(fn: Any, who: Who, lay: Any, rev: Any) -> Any:
    return fn(who.caller, lay.pk, rev.pk, expected_version=rev.row_version, reason="synthetic")


def published(p: w.People, lay: Any, *own: dict[str, Any], hours: int = 1) -> FormLayoutRevision:
    rev = draft(p.author, lay, *own, hours=hours)
    rev = layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    rev = act(layouts.approve_revision, p.checker, lay, rev)
    done: FormLayoutRevision = act(layouts.publish_revision, p.checker, lay, rev)
    return done


def in_force(p: w.People, lay: Any, *own: dict[str, Any]) -> FormLayoutRevision:
    """Through a rollback, the only way to make a layout start at once."""
    one = published(p, lay, *own)
    published(p, lay, *own)
    back: FormLayoutRevision = w.put_layout_back(p, lay, one)
    return back


def values_of(who: Who, c: Any, scope: str = "customer") -> dict[str, Any]:
    got = field_values.get_values(who.caller, scope, c.pk)
    return {v["field_key"]: v["value"] for v in got["values"]}


def put(who: Who, c: Any, values: dict[str, Any], scope: str = "customer") -> dict[str, Any]:
    v = field_values.get_values(who.caller, scope, c.pk)["row_version"]
    rows = [{"field_key": k, "value": x} for k, x in values.items()]
    return field_values.update_values(who.caller, scope, c.pk, expected_version=v, values=rows, reason="syn")


# --------------------------------------------------------------------------------- built-in fields = contract
REQUESTS = {
    "customer": ("CustomerCreateRequest", "CustomerUpdateRequest", "Customer"),
    "product": ("ProductCreateRequest", "ProductUpdateRequest", "Product"),
    "style": ("StyleCreateRequest", "StyleUpdateRequest", "Style"),
    "order": ("CustomerOrderCreateRequest", "CustomerOrderUpdateRequest", "CustomerOrder"),
    "serial": (None, None, "Serial"),
}
NOT_A_FIELD = {
    "reason",
    "acknowledge_possible_duplicate",
    "initial_attributes",
}  # of the request, not the form


def test_builtin_fields_follow_the_contract_of_their_module() -> None:
    path = Path(__file__).resolve().parents[3] / "docs/api/openapi-draft.yaml"
    schemas = yaml.safe_load(path.read_text(encoding="utf-8"))["components"]["schemas"]
    for scope, (create, update, full) in REQUESTS.items():
        own = form_fields.FORMS[scope].fields
        taken = {k for n in (create, update) if n for k in schemas[n]["properties"]} - NOT_A_FIELD
        assert {k for k, x in own.items() if x.editable} == taken, scope
        must = set(schemas[create]["required"]) if create else set()
        assert {k for k, x in own.items() if x.mandatory} == must, scope
        assert set(own) <= set(schemas[full]["properties"]), scope
        assert all(x.kind in CLASS_OF for x in own.values())


# ------------------------------------------------------------------------------------------------ field life
def _define(who: Who, **over: Any) -> DynamicFieldDefinition:
    values = {
        "field_key": f.key("syn_field"),
        "entity_scope": "customer",
        "label_fa": "فیلد ساختگی",
        "datatype": "STRING",
        "security_class": "S1",
    }
    return service.create_dynamic_field(who.caller, **{**values, **over})


def step(fn: Any, who: Who, d: Any, **more: Any) -> Any:
    return fn(who.caller, d.field_key, expected_version=d.row_version, reason="synthetic", **more)


def test_life_of_a_field(p: w.People) -> None:
    d = _define(p.author)
    refused(partial(step, fields.publish_field, p.stranger, d), "ACCESS_DENIED")
    d = step(fields.publish_field, p.checker, d)
    assert d.status == "PUBLISHED" and str(p.author.pk) in d.author_ids
    refused(
        lambda: service.update_dynamic_field(
            p.author.caller, d.field_key, expected_version=d.row_version, label_fa="نام دیگر"
        ),
        STATE,
    )
    w.retire(p, d)
    assert (d.status, d.retired_by_id) == ("RETIRED", p.checker2.user.pk)
    refused(partial(step, fields.publish_field, p.checker, d), STATE, R11.STATE_NOT_ALLOWED)


def test_what_a_field_needs_before_it_is_published(p: w.People) -> None:
    mine = _define(p.owner)
    refused(
        partial(step, fields.publish_field, p.owner, mine), "SELF_APPROVAL_FORBIDDEN", R11.PUBLISHER_IS_AUTHOR
    )
    for over, reason in (
        ({"security_class": "S3"}, R11.FIELD_CLASS_NOT_ALLOWED),
        ({"field_key": "legal_name_fa"}, R11.FIELD_KEY_IS_BUILTIN),
        ({"entity_scope": "warehouse"}, R11.FORM_NOT_SUPPORTED),
        ({"datatype": "ENUM"}, R11.FIELD_OPTIONS_INVALID),
        ({"datatype": "REFERENCE"}, R11.FIELD_OPTIONS_INVALID),
    ):
        refused(partial(step, fields.publish_field, p.checker, _define(p.author, **over)), INPUT, reason)
    d = _define(p.author, datatype="ENUM")
    refused(partial(step, fields.set_field_options, p.author, d, allowed_values=["a", "a"]), INPUT)
    refused(partial(step, fields.set_field_options, p.author, d, reference_scope="style"), INPUT)
    d = step(fields.set_field_options, p.author, d, allowed_values=["a", "b"])
    assert step(fields.publish_field, p.checker, d).status == "PUBLISHED"


def test_without_dec_136_fields_and_layouts_are_closed(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    d = _define(p.author)
    lay = layout_of(p.author)
    rev = draft(p.author, lay)
    w.open_gates(monkeypatch, "DEC-111", "N11-1", "N11-2", "N11-3")
    c = f2.customer()
    calls = [
        partial(step, fields.publish_field, p.checker, d),
        partial(step, fields.retire_field, p.checker, d),
        partial(act, layouts.approve_revision, p.checker, lay, rev),
        partial(act, layouts.reject_revision, p.checker, lay, rev),
        partial(act, layouts.publish_revision, p.checker, lay, rev),
        lambda: layouts.rollback_layout(
            p.checker.caller, lay.pk, target_revision_id=rev.pk, expected_version=1, reason="xxx"
        ),
        partial(put, p.author, c, {"syn_x": "1"}),
    ]
    for call in calls:
        err = refused(call, "RULE_NOT_APPROVED", R11.GOVERNANCE_NOT_OPEN)
        assert err.decision_id == "DEC-136"
    # drafting, submitting and looking are open
    layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    assert values_of(p.author, c) == {}


# ---------------------------------------------------------------------------------- DEC-135: two people
SELF = "SELF_APPROVAL_FORBIDDEN"
RETIREMENT_EVENTS = "platform.dynamic_field_retirement."


def _all_may_decide() -> None:
    """The permissions do not separate the people here, so only the rule does."""
    w.grant(w.AUTHOR, *(f"platform.config.layout.{x}" for x in ("approve", "publish")), fields.FIELD_PUBLISH)


def test_a_layout_is_put_back_by_two_people(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real registry. Never an author of what is restored, never who asked, the owner included."""
    lay = layout_of(p.owner)
    rev = draft(p.owner, lay)
    rev = layouts.submit_revision(p.owner.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    for fn in (layouts.approve_revision, layouts.publish_revision):
        rev = act(fn, p.checker, lay, rev)
    live = published(p, lay)
    lay.refresh_from_db()
    monkeypatch.undo()
    monkeypatch.setattr(policy, "OWNER_BA_ACTIONS", policy.OWNER_BA_ACTIONS | set(w._DECIDING))
    _all_may_decide()
    back = layouts.rollback_layout(
        p.author.caller, lay.pk, target_revision_id=rev.pk, expected_version=lay.row_version, reason="back"
    )
    live.refresh_from_db()
    assert (back.status, live.status) == ("IN_REVIEW", "PUBLISHED")  # the old one stays in force
    assert set(back.author_ids) == {str(p.owner.pk), str(p.author.pk)}
    for who in (p.owner, p.author):
        for fn in (layouts.approve_revision, layouts.reject_revision):
            refused(partial(act, fn, who, lay, back), SELF, R11.APPROVER_IS_AUTHOR)
    back = act(layouts.approve_revision, p.checker, lay, back)
    for who in (p.owner, p.author):
        refused(partial(act, layouts.publish_revision, who, lay, back), SELF, R11.PUBLISHER_IS_AUTHOR)
    back = act(layouts.publish_revision, p.checker, lay, back)
    live.refresh_from_db()
    assert (back.status, live.status) == ("PUBLISHED", "SUPERSEDED")
    assert back.effective_from == back.published_at


def test_a_field_is_retired_by_two_people(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    d = f.dynamic_field(author=p.owner.user)
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    monkeypatch.undo()  # the real registry
    monkeypatch.setattr(policy, "OWNER_BA_ACTIONS", policy.OWNER_BA_ACTIONS | set(w._DECIDING))
    _all_may_decide()
    refused(partial(w.ask_retirement, p.stranger, d), "ACCESS_DENIED")
    r = w.ask_retirement(p.author, d)
    d.refresh_from_db()
    assert (r.status, d.status) == ("PENDING", "PUBLISHED")
    c = f2.customer()
    assert put(p.author, c, {d.field_key: "still in use"})["values"]
    refused(partial(w.ask_retirement, p.checker, d), STATE, R11.STATE_NOT_ALLOWED)  # one at a time
    for who in (p.author, p.owner):  # who asked; the author of the field, here the owner
        for fn in (fields.approve_retirement, fields.reject_retirement):
            refused(partial(w.decide_retirement, fn, who, d, r), SELF, R11.APPROVER_IS_AUTHOR)
    old = type(r)(pk=r.pk, row_version=r.row_version + 1)
    refused(partial(w.decide_retirement, fields.approve_retirement, p.checker, d, old), "VERSION_CONFLICT")
    w.decide_retirement(fields.approve_retirement, p.checker, d, r)
    d.refresh_from_db()
    r.refresh_from_db()
    assert (r.status, d.status, d.retired_by_id) == ("APPROVED", "RETIRED", p.checker.user.pk)
    assert values_of(p.author, c) == {d.field_key: "still in use"}
    got = OutboxEvent.objects.filter(aggregate_id=str(r.pk)).order_by("id")
    assert [e.event_type for e in got] == [RETIREMENT_EVENTS + x for x in ("requested", "approved")]
    refused(partial(w.decide_retirement, fields.reject_retirement, p.checker2, d, r), STATE)


def test_a_retirement_is_rejected_or_taken_back(p: w.People) -> None:
    w.grant(w.AUTHOR, "platform.config.field.read")
    d, other = f.dynamic_field(), f.dynamic_field()
    r = w.ask_retirement(p.checker, d)
    with pytest.raises(AccessDenied):
        w.decide_retirement(fields.withdraw_retirement, p.checker2, d, r)
    refused(partial(w.decide_retirement, fields.approve_retirement, p.checker2, other, r), "NOT_FOUND")
    w.decide_retirement(fields.withdraw_retirement, p.checker, d, r)
    second = w.ask_retirement(p.checker, d)
    w.decide_retirement(fields.reject_retirement, p.checker2, d, second)
    d.refresh_from_db()
    rows = [x.status for x in fields.retirement_rows(p.author.caller, d.field_key).order_by("created_at")]
    assert (d.status, sorted(rows)) == ("PUBLISHED", ["REJECTED", "WITHDRAWN"])
    assert w.ask_retirement(p.checker2, d).status == "PENDING"  # a new request is possible


def test_dec_135_closed_again_closes_the_three_operations(
    p: w.People, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The way back to "not decided" is one line of the registry."""
    d, lay = f.dynamic_field(), layout_of(p.author)
    r, one = w.ask_retirement(p.checker, d), published(p, lay)
    published(p, lay)
    lay.refresh_from_db()
    w.open_gates(monkeypatch, *(g for g in w.ALL if g != "N11-3"))
    for call in (
        partial(w.ask_retirement, p.checker, d),
        partial(w.decide_retirement, fields.approve_retirement, p.checker2, d, r),
        partial(w.decide_retirement, fields.reject_retirement, p.checker2, d, r),
        partial(w.put_layout_back, p, lay, one),
    ):
        assert refused(call, "RULE_NOT_APPROVED", R11.GOVERNANCE_NOT_OPEN).decision_id == "DEC-135"
    w.decide_retirement(fields.withdraw_retirement, p.checker, d, r)  # taking back has no gate


def test_the_way_back_to_one_person(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two flags and the three triggers of 1104 (engine notes, section 12); nothing else."""
    monkeypatch.setattr(gates, "ROLLBACK_NEEDS_REVIEW", False)
    monkeypatch.setattr(gates, "RETIREMENT_NEEDS_REVIEW", False)
    two = import_module("platform_core.migrations.1104_phase11_two_people")
    lay, d = layout_of(p.author), f.dynamic_field()
    one = published(p, lay)
    published(p, lay)
    lay.refresh_from_db()
    with connection.cursor() as cur:  # rolled back with the test
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        for name, table in two.TWO_PEOPLE:
            cur.execute(f"DROP TRIGGER {name} ON {table}")
        cur.execute("SET CONSTRAINTS ALL DEFERRED")  # as in a transaction of the application
    back = layouts.rollback_layout(
        p.checker.caller, lay.pk, target_revision_id=one.pk, expected_version=lay.row_version, reason="now"
    )
    r = w.ask_retirement(p.checker, d)
    d.refresh_from_db()
    assert (back.status, r.status, d.status) == ("PUBLISHED", "APPROVED", "RETIRED")
    with connection.cursor() as cur:
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # what the commit checks


# ------------------------------------------------------------------------------------------------ layout
def test_layout_problems_are_all_named(p: w.People) -> None:
    lay = layout_of(p.author)
    d = f.dynamic_field()
    unpublished = f.dynamic_field(published=False)
    flag = {"op": "EQ", "args": [f.var("nowhere"), f.lit("x")]}
    rev = layouts.draft_revision(
        p.author.caller,
        lay.pk,
        fields=[
            f.entry("customer_no", 1),  # read-only in the module
            f.entry(unpublished.field_key, 2),
            f.entry(d.field_key, 3, access="HIDDEN", required=True),
            f.entry("legal_name_fa", 4, required_if=flag),
        ],
        effective_from=f.later(),
        reason="synthetic",
    )
    got = layouts.validation(p.author.caller, lay.pk, rev.pk)
    assert got["valid"] is False and got["history_affected_count"] == 0
    assert [(x["field_key"], x["code"]) for x in got["problems"]] == [
        ("customer_no", "LAYOUT_ACCESS_WIDENED"),
        (unpublished.field_key, "LAYOUT_FIELD_NOT_PUBLISHED"),
        (d.field_key, "LAYOUT_REQUIRED_HIDDEN"),
        ("legal_name_fa", "LAYOUT_CONDITION_INVALID"),
        (MUST, "LAYOUT_MANDATORY_MISSING"),
    ]
    refused(
        lambda: layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version),
        INPUT,
        R11.LAYOUT_ACCESS_WIDENED,
    )


@pytest.mark.parametrize(
    "bad",
    [
        [{"field_key": "syn_x"}],
        [f.entry("syn_x", 0)],
        [f.entry("syn_x", 1, access="ADMIN")],
        [f.entry("syn_x", 1), f.entry("syn_x", 2)],
        [f.entry("syn_x", 1, required_if={"op": "EVAL", "args": []})],
        [f.entry("Bad Key", 1)],
    ],
)
def test_a_malformed_layout_is_not_saved(p: w.People, bad: Any) -> None:
    lay = layout_of(p.author)
    refused(
        lambda: layouts.draft_revision(
            p.author.caller, lay.pk, fields=bad, effective_from=f.later(), reason="synthetic"
        ),
        INPUT,
        R11.INVALID,
    )


def test_only_the_system_fills_a_mandatory_read_only_field(p: w.People) -> None:
    own, d = form_fields.FORMS["customer"], f.dynamic_field()
    filled = f.entry("customer_no", 2, access="READ_ONLY", required=True)
    assert layouts.problems(own, entries(filled)) == []
    stuck = f.entry(d.field_key, 2, access="READ_ONLY", required=True)
    assert layouts.problems(own, entries(stuck)) == [(d.field_key, R11.LAYOUT_REQUIRED_HIDDEN)]


def test_layout_life_diff_and_rollback(p: w.People) -> None:
    lay = layout_of(p.author)
    refused(lambda: layout_of(p.author), INPUT, R11.ALREADY_EXISTS)
    a, b = f.dynamic_field(), f.dynamic_field()
    one = published(p, lay, f.entry(a.field_key, 2))
    two = published(p, lay, f.entry(b.field_key, 2), f.entry(a.field_key, 3), hours=2)
    d = layouts.diff(p.author.caller, lay.pk, two.pk, base_revision_id=one.pk)
    assert {c["path"] for c in d["changes"]} >= {f"fields.{b.field_key}"}
    back = w.put_layout_back(p, lay, one)
    assert back.fields == one.fields and back.revision_no == 3 and back.status == "PUBLISHED"
    assert layouts.get_layout(p.author.caller, lay.pk)["published_revision_id"] == str(back.pk)
    assert layouts.effective_layout(p.author.caller, "customer")["revision_id"] == str(back.pk)


def test_the_approver_of_a_layout_is_a_second_person(p: w.People) -> None:
    lay = layout_of(p.owner)
    rev = draft(p.owner, lay)
    rev = layouts.submit_revision(p.owner.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    refused(partial(act, layouts.approve_revision, p.owner, lay, rev), "SELF_APPROVAL_FORBIDDEN")
    refused(partial(act, layouts.approve_revision, p.author, lay, rev), "ACCESS_DENIED")
    rev = act(layouts.approve_revision, p.checker, lay, rev)
    mine = partial(act, layouts.publish_revision, p.owner, lay, rev)
    refused(mine, "SELF_APPROVAL_FORBIDDEN", R11.PUBLISHER_IS_AUTHOR)
    refused(
        lambda: layouts.publish_revision(
            p.checker.caller, lay.pk, rev.pk, expected_version=1, reason="synthetic"
        ),
        "VERSION_CONFLICT",
    )


def test_a_rollback_to_a_retired_field_is_refused(p: w.People) -> None:
    lay = layout_of(p.author)
    d = f.dynamic_field()
    one = published(p, lay, f.entry(d.field_key, 2))
    published(p, lay)
    d.refresh_from_db()
    w.retire(p, d)
    lay.refresh_from_db()
    refused(
        lambda: layouts.rollback_layout(
            p.checker.caller,
            lay.pk,
            target_revision_id=one.pk,
            expected_version=lay.row_version,
            reason="xxx",
        ),
        INPUT,
        R11.LAYOUT_FIELD_NOT_PUBLISHED,
    )


def test_a_mandatory_field_in_use_is_not_retired(p: w.People) -> None:
    lay = layout_of(p.author)
    d = f.dynamic_field()
    in_force(p, lay, f.entry(d.field_key, 2, required=True))
    r = w.ask_retirement(p.checker, d)
    decide = partial(w.decide_retirement, fields.approve_retirement, p.checker2, d, r)
    refused(decide, STATE, R11.FIELD_MANDATORY_IN_USE)
    for x in (r, d):
        x.refresh_from_db()
    assert (r.status, d.status) == ("PENDING", "PUBLISHED")  # nothing half done; the request waits on


def reads(key: str) -> dict[str, Any]:
    return {"op": "EQ", "args": [f.var(key), f.lit("x")]}


def try_retire(p: w.People, d: Any, *want: tuple[str, str]) -> None:
    """The approval is refused for ``want`` (place, reason) and the request waits on."""
    r = w.ask_retirement(p.checker, d)
    with pytest.raises(AleekhanError) as e:
        w.decide_retirement(fields.approve_retirement, p.checker2, d, r)
    assert str(e.value.code) == STATE and [(x.field, x.code) for x in e.value.errors] == list(want)
    for x in (r, d):
        x.refresh_from_db()
    assert (r.status, d.status) == ("PENDING", "PUBLISHED")
    fields.withdraw_retirement(
        p.checker.caller, d.field_key, r.pk, expected_version=r.row_version, reason="later"
    )


def test_a_field_read_by_a_condition_in_use_is_not_retired(p: w.People) -> None:
    """REV-1201: in force now and later; the answer names the layout and the field with the condition."""
    lay, read, other = layout_of(p.author), f.dynamic_field(), f.dynamic_field()
    with_condition = (
        f.entry(read.field_key, 2),
        f.entry(other.field_key, 3, required_if=reads(read.field_key)),
    )
    place = f"customer.revisions.{{}}.{other.field_key}"
    published(p, lay, *with_condition, hours=2)  # starts later
    try_retire(p, read, (place.format(1) + ".required_if", R11.FIELD_CONDITION_IN_USE))
    try_retire(p, other, (place.format(1), R11.FIELD_MANDATORY_IN_USE))
    now = in_force(p, lay, *with_condition).revision_no
    try_retire(p, read, (place.format(now) + ".required_if", R11.FIELD_CONDITION_IN_USE))
    # the next layout has no condition but starts later: the one in force still reads the field
    without = published(p, lay, f.entry(read.field_key, 2), f.entry(other.field_key, 3), hours=3)
    try_retire(p, read, (place.format(now) + ".required_if", R11.FIELD_CONDITION_IN_USE))
    published(p, lay, hours=4)
    w.put_layout_back(p, lay, without)  # in force at once: nothing reads the field any more
    w.retire(p, read)
    assert read.status == "RETIRED"


def test_a_layout_whose_condition_reads_a_retired_or_retiring_field(p: w.People) -> None:
    """REV-1201: a retired field stops submission, publication and restoring; a waiting request stops nothing,
    but its approval is then refused."""
    lay, read, other = layout_of(p.author), f.dynamic_field(), f.dynamic_field()
    own = (f.entry(read.field_key, 2), f.entry(other.field_key, 3, required_if=reads(read.field_key)))
    old = in_force(p, lay, *own)
    plain = published(p, lay)
    published(p, lay)
    w.put_layout_back(p, lay, plain)
    late = draft(p.author, lay, *own)
    approved = draft(p.author, lay, *own, hours=5)
    approved = layouts.submit_revision(
        p.author.caller, lay.pk, approved.pk, expected_version=approved.row_version
    )
    approved = act(layouts.approve_revision, p.checker, lay, approved)
    r = w.ask_retirement(p.checker, read)
    w.decide_retirement(fields.approve_retirement, p.checker2, read, r)
    lay.refresh_from_db()
    refused(
        lambda: layouts.submit_revision(p.author.caller, lay.pk, late.pk, expected_version=late.row_version),
        INPUT,
        R11.LAYOUT_FIELD_NOT_PUBLISHED,
    )
    refused(
        partial(act, layouts.publish_revision, p.checker, lay, approved),
        INPUT,
        R11.LAYOUT_FIELD_NOT_PUBLISHED,
    )
    refused(partial(w.put_layout_back, p, lay, old), INPUT, R11.LAYOUT_FIELD_NOT_PUBLISHED)


def test_a_retiring_field_may_be_published_in_a_condition_and_is_then_kept(p: w.People) -> None:
    lay, read, other = layout_of(p.author), f.dynamic_field(), f.dynamic_field()
    r = w.ask_retirement(p.checker, read)
    published(
        p, lay, f.entry(read.field_key, 2), f.entry(other.field_key, 3, required_if=reads(read.field_key))
    )
    refused(
        partial(w.decide_retirement, fields.approve_retirement, p.checker2, read, r),
        STATE,
        R11.FIELD_CONDITION_IN_USE,
    )


def test_a_hidden_value_is_in_no_read_and_in_no_answer_of_a_change(p: w.People) -> None:
    """REV-1211: a value stored before the layout hid its field."""
    lay, secret, open_ = layout_of(p.author), f.dynamic_field(), f.dynamic_field()
    c = f2.customer()
    in_force(p, lay, f.entry(secret.field_key, 2), f.entry(open_.field_key, 3))
    put(p.author, c, {secret.field_key: "syn-hidden-7", open_.field_key: "one"})
    assert values_of(p.author, c)[secret.field_key] == "syn-hidden-7"
    in_force(p, lay, f.entry(secret.field_key, 2, access="HIDDEN"), f.entry(open_.field_key, 3))
    assert values_of(p.author, c) == {open_.field_key: "one"}
    answer = put(p.author, c, {open_.field_key: "two"})
    assert [(v["field_key"], v["value"]) for v in answer["values"]] == [(open_.field_key, "two")]
    assert "syn-hidden-7" not in str(answer) and secret.field_key not in str(answer)


# --------------------------------------------------------------------------------------------- who sees what
def test_each_person_gets_the_form_narrowed_to_his_rights(p: w.People) -> None:
    lay = layout_of(p.author)
    s1, s2, gone = f.dynamic_field(), f.dynamic_field(security_class="S2"), f.dynamic_field()
    tells = {"op": "EQ", "args": [f.var(s2.field_key), f.lit("x")]}
    in_force(
        p,
        lay,
        f.entry(s1.field_key, 2, required_if=tells),
        f.entry(s2.field_key, 3),
        f.entry("legal_name_fa", 4, access="HIDDEN"),
        f.entry(gone.field_key, 5),
    )
    gone.refresh_from_db()
    w.retire(p, gone)
    w.grant(w.OWNER, "identity.customer.read")

    def form(who: Who) -> dict[str, Any]:
        return {e["field_key"]: e for e in layouts.effective_layout(who.caller, "customer")["fields"]}

    mine = form(p.author)
    assert {k: e["access"] for k, e in mine.items()} == {MUST: "EDITABLE", s1.field_key: "EDITABLE"}
    assert mine[s1.field_key]["required_if"] is None  # it would name a field he may not know
    assert {e["access"] for e in form(p.owner).values()} == {
        "READ_ONLY"
    }  # reads customers, does not edit them
    w.grant(w.AUTHOR, layouts.VALUE_READ, max_sensitivity="S2")
    assert form(p.author)[s2.field_key]["access"] == "READ_ONLY"
    assert form(p.author)[s1.field_key]["required_if"] == tells
    refused(lambda: layouts.effective_layout(p.stranger.caller, "customer"), "ACCESS_DENIED")
    refused(lambda: layouts.effective_layout(p.author.caller, "warehouse"), INPUT, R11.FORM_NOT_SUPPORTED)


def test_without_a_layout_the_form_stays_as_it_is(p: w.People) -> None:
    got = layouts.effective_layout(p.author.caller, "customer")
    assert got == {"entity_scope": "customer", "revision_id": None, "fields": []}


def test_preview_shows_what_would_be_demanded(p: w.People) -> None:
    lay = layout_of(p.author)
    d = f.dynamic_field()
    when = {"op": "EQ", "args": [f.var("status"), f.lit("INACTIVE")]}
    rev = draft(p.author, lay, f.entry("status", 2), f.entry(d.field_key, 3, required_if=when))

    def need(**values: str) -> bool:
        got = layouts.preview(p.author.caller, lay.pk, rev.pk, values=values)
        return bool({e["field_key"]: e for e in got["fields"]}[d.field_key]["required_now"])

    assert need(status="INACTIVE") and not need(status="ACTIVE") and not need()
    refused(lambda: need(nowhere="1"), INPUT, R11.FIELD_NOT_EDITABLE)


# ------------------------------------------------------------------------------------------------ values
@pytest.mark.parametrize(
    ("datatype", "good", "bad"),
    [
        ("STRING", "متن ساختگی", " "),
        ("STRING", "x" * 2000, "x" * 2001),
        ("STRING", "a", "a\x00"),
        ("INTEGER", "-12", "012"),
        ("DECIMAL", "1.5", "1.1234567"),
        ("DECIMAL", "0", "1e3"),
        ("BOOLEAN", "true", "True"),
        ("DATE", "2030-02-28", "2030-02-30"),
        ("ENUM", "a", "c"),
        ("STRING", "a", 5),
    ],
)
def test_values_are_typed(p: w.People, datatype: str, good: str, bad: Any) -> None:
    over: dict[str, Any] = {"allowed_values": ["a", "b"]} if datatype == "ENUM" else {}
    d = f.dynamic_field(datatype=datatype, **over)
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    c = f2.customer()
    refused(partial(put, p.author, c, {d.field_key: bad}), INPUT, R11.FIELD_VALUE_INVALID)
    put(p.author, c, {d.field_key: good})
    assert values_of(p.author, c) == {d.field_key: good}


def test_a_reference_names_a_record_the_writer_may_read(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    d = f.dynamic_field(datatype="REFERENCE", reference_scope="customer")
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    c, other = f2.customer(), f2.customer()
    for bad in (str(uuid.uuid4()), "x", str(other.pk).upper()):
        refused(partial(put, p.author, c, {d.field_key: bad}), INPUT, R11.FIELD_VALUE_INVALID)
    put(p.author, c, {d.field_key: str(other.pk)})


def test_write_answers_and_versions(p: w.People) -> None:
    a, ro, hidden = f.dynamic_field(), f.dynamic_field(), f.dynamic_field()
    in_force(
        p,
        layout_of(p.author),
        f.entry(a.field_key, 2),
        f.entry(ro.field_key, 3, access="READ_ONLY"),
        f.entry(hidden.field_key, 4, access="HIDDEN"),
    )
    c = f2.customer()
    answers = {
        str(refused(partial(put, p.author, c, {k: "x"}), INPUT, R11.FIELD_NOT_EDITABLE).detail)
        for k in (ro.field_key, hidden.field_key, "syn_unknown", MUST)
    }
    assert len(answers) == 1  # unknown and invisible look the same
    first = field_values.get_values(p.author.caller, "customer", c.pk)["row_version"]
    done = put(p.author, c, {a.field_key: "x"})
    assert first == 1 and done["row_version"] > 1
    refused(partial(put, p.author, c, {a.field_key: "x"}), INPUT, R11.NO_CHANGE)
    refused(
        lambda: field_values.update_values(
            p.author.caller,
            "customer",
            c.pk,
            expected_version=first,
            values=[{"field_key": a.field_key, "value": "y"}],
        ),
        "VERSION_CONFLICT",
    )
    put(p.author, c, {a.field_key: None})
    assert values_of(p.author, c) == {a.field_key: None}


def test_values_need_both_permissions(p: w.People) -> None:
    d = f.dynamic_field()
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    c = f2.customer()
    refused(lambda: values_of(p.stranger, c), "ACCESS_DENIED")
    refused(lambda: values_of(p.checker, c), "ACCESS_DENIED")  # reads customers, not dynamic values
    w.grant("employee", layouts.VALUE_READ)
    refused(lambda: values_of(p.stranger, c), "NOT_FOUND")  # reads dynamic values, not customers
    assert values_of(p.owner, c) == {}
    refused(partial(put, p.owner, c, {d.field_key: "x"}), "ACCESS_DENIED")
    refused(lambda: field_values.get_values(p.author.caller, "customer", uuid.uuid4()), "NOT_FOUND")


def test_a_higher_class_is_hidden_and_redacted(p: w.People) -> None:
    d = f.dynamic_field(security_class="S2")
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    c = f2.customer()
    refused(partial(put, p.author, c, {d.field_key: "hush-hush"}), INPUT, R11.FIELD_NOT_EDITABLE)
    w.grant(w.AUTHOR, layouts.VALUE_READ, layouts.VALUE_UPDATE, max_sensitivity="S2")
    put(p.author, c, {d.field_key: "hush-hush"})
    assert values_of(p.author, c) == {d.field_key: "hush-hush"}
    row = AuditEvent.objects.filter(action="platform.dynamic_field_values.change").get()
    assert "hush-hush" not in str((row.before, row.after)) and "[REDACTED]" in str(row.after)
    w.grant(w.AUTHOR, layouts.VALUE_READ, max_sensitivity="S1")
    assert values_of(p.author, c) == {}


def test_a_retired_field_stays_readable(p: w.People) -> None:
    d = f.dynamic_field()
    in_force(p, layout_of(p.author), f.entry(d.field_key, 2))
    c = f2.customer()
    put(p.author, c, {d.field_key: "old"})
    w.retire(p, d)
    assert values_of(p.author, c) == {d.field_key: "old"}
    refused(partial(put, p.author, c, {d.field_key: "new"}), INPUT, R11.FIELD_NOT_EDITABLE)


def test_a_new_mandatory_field_never_breaks_an_old_record(p: w.People) -> None:
    old = f2.customer()
    old_row = Customer.objects.get(pk=old.pk)
    a, must = f.dynamic_field(), f.dynamic_field()
    in_force(p, layout_of(p.author), f.entry(a.field_key, 2), f.entry(must.field_key, 3, required=True))
    put(p.author, old, {a.field_key: "x"})  # the old record lacks the new field and stays usable
    assert Customer.objects.get(pk=old.pk).row_version == old_row.row_version
    new = f2.customer()
    if new.created_at <= FormLayoutRevision.objects.get(status="PUBLISHED").effective_from:
        # one transaction = one clock in PostgreSQL's now(); move the record behind the layout
        Customer.objects.filter(pk=new.pk).update(created_at=f.later(0))
    err = refused(partial(put, p.author, new, {a.field_key: "x"}), INPUT, R11.FIELD_REQUIRED)
    assert err.errors[0].field == must.field_key
    put(p.author, new, {a.field_key: "x", must.field_key: "y"})
    refused(partial(put, p.author, new, {must.field_key: None}), INPUT, R11.FIELD_REQUIRED)


def test_required_if_looks_at_the_record(p: w.People) -> None:
    a, must = f.dynamic_field(datatype="INTEGER"), f.dynamic_field()
    when = {"op": "GT", "args": [f.var(a.field_key), f.lit("5")]}
    in_force(p, layout_of(p.author), f.entry(a.field_key, 2), f.entry(must.field_key, 3, required_if=when))
    c = f2.customer()
    Customer.objects.filter(pk=c.pk).update(created_at=f.later(0))
    put(p.author, c, {a.field_key: "5"})
    refused(partial(put, p.author, c, {a.field_key: "6"}), INPUT, R11.FIELD_REQUIRED)
    put(p.author, c, {a.field_key: "6", must.field_key: "y"})


def test_order_values_change_only_while_the_order_is_a_draft(p: w.People) -> None:
    w.grant(w.AUTHOR, "commercial.order.read", "commercial.order.manage")
    d = f.dynamic_field(entity_scope="order")
    lay = layout_of(p.author, "order")
    own = [f.entry(k, i) for i, k in enumerate(("customer_id", "order_type", "order_date", d.field_key), 1)]

    def make() -> FormLayoutRevision:
        rev = layouts.draft_revision(
            p.author.caller, lay.pk, fields=own, effective_from=f.later(), reason="synthetic"
        )
        rev = layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version)
        rev = act(layouts.approve_revision, p.checker, lay, rev)
        out: FormLayoutRevision = act(layouts.publish_revision, p.checker, lay, rev)
        return out

    one = make()
    make()
    w.put_layout_back(p, lay, one)
    co, po = holder("commercial_officer"), holder("planning_officer")
    o = draft_order(co)
    put(p.author, o, {d.field_key: "x"}, "order")
    done = confirmed_order(co, po)
    refused(partial(put, p.author, done, {d.field_key: "x"}, "order"), STATE, R11.RECORD_NOT_EDITABLE)


def test_serial_values_wait_for_a_permission(p: w.People, monkeypatch: pytest.MonkeyPatch) -> None:
    from platform_core.devtools.phase02_engine import released_order
    from platform_core.product_identity.models import Serial

    released_order(holder("commercial_officer"), holder("planning_officer"))
    s = Serial.objects.first()
    w.grant(w.AUTHOR, "identity.serial.read")
    w.open_gates(monkeypatch, "N11-4")
    err = refused(
        partial(put, p.author, s, {"syn_x": "1"}, "serial"), "RULE_NOT_APPROVED", R11.GOVERNANCE_NOT_OPEN
    )
    assert err.decision_id == "DEC-134"
    w.open_gates(monkeypatch, "N11-4", "N11-1")
    refused(partial(put, p.author, s, {"syn_x": "1"}, "serial"), STATE, R11.RECORD_NOT_EDITABLE)


def test_planned_views_match_the_contract(p: w.People) -> None:
    path = Path(__file__).resolve().parents[3] / "docs/api/planned/phase-11.yaml"
    schemas = yaml.safe_load(path.read_text(encoding="utf-8"))["components"]["schemas"]
    lay = layout_of(p.author)
    rev = draft(p.author, lay)
    c = p.author.caller
    for name, view in (
        ("FormLayout", layouts.get_layout(c, lay.pk)),
        ("FormLayoutRevision", layouts.get_revision(c, lay.pk, rev.pk)),
        ("LayoutValidation", layouts.validation(c, lay.pk, rev.pk)),
        ("EffectiveFormLayout", layouts.effective_layout(c, "customer")),
        ("DynamicFieldValueSet", field_values.get_values(c, "customer", f2.customer().pk)),
        ("PublishedDynamicField", fields.view(f.dynamic_field())),
    ):
        names = {k for k in schemas[name]["properties"] if k.endswith("_by_name")}  # added by the API (11.8)
        assert set(view) == set(schemas[name]["properties"]) - names, name


# ------------------------------------------------------------------------ DEC-136 (employer, option (a))
def test_dec_136_is_open_in_the_delivered_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the permissions are test-made: a field and a layout go through with the real registry."""
    w.world(monkeypatch)
    w.grant(w.AUTHOR, "identity.customer.read", "identity.customer.manage", "platform.config.field.define")
    people = w.people()
    assert gates.is_open("N11-4") and not gates.is_open("N11-1")
    d = step(fields.publish_field, people.checker, _define(people.author))
    assert published(people, layout_of(people.author), f.entry(d.field_key, 2)).status == "PUBLISHED"


def test_dec_136_only_the_five_forms(p: w.People) -> None:
    five = {"customer", "product", "style", "order", "serial"}
    assert set(form_fields.FORMS) == five
    for scope in sorted(five):
        assert layout_of(p.author, scope).entity_scope == scope
        d = _define(p.author, entity_scope=scope)
        assert step(fields.publish_field, p.checker, d).status == "PUBLISHED"
    for scope in ("warehouse", "material", "machine", "Customer", ""):
        refused(partial(layout_of, p.author, scope), INPUT, R11.FORM_NOT_SUPPORTED)


def test_dec_136_nobody_who_worked_on_it_approves_not_even_the_owner(p: w.People) -> None:
    """Creator, editor and submitter count; the owner has no exception, and decides on the work of others only
    as a holder of the permission."""
    w.grant(w.OWNER, "platform.config.field.define")
    lay = layout_of(p.author)
    rev = draft(p.author, lay)
    rev = layouts.update_revision(
        p.owner.caller,
        lay.pk,
        rev.pk,
        expected_version=rev.row_version,
        reason="synthetic",
        fields=entries(f.entry("legal_name_fa", 2)),
    )
    rev = layouts.submit_revision(p.author.caller, lay.pk, rev.pk, expected_version=rev.row_version)
    for decide in (layouts.approve_revision, layouts.reject_revision):
        refused(partial(act, decide, p.owner, lay, rev), "SELF_APPROVAL_FORBIDDEN", R11.APPROVER_IS_AUTHOR)
    assert act(layouts.approve_revision, p.checker, lay, rev).status == "APPROVED"

    other = draft(p.author, lay)
    refused(partial(act, layouts.publish_revision, p.checker, lay, other), STATE)  # nothing without approval
    other = layouts.submit_revision(p.author.caller, lay.pk, other.pk, expected_version=other.row_version)
    assert act(layouts.approve_revision, p.owner, lay, other).status == "APPROVED"

    d = _define(p.author)
    d = service.update_dynamic_field(
        p.owner.caller, d.field_key, expected_version=d.row_version, label_fa="نام دیگر"
    )
    mine = partial(step, fields.publish_field, p.owner, d)
    refused(mine, "SELF_APPROVAL_FORBIDDEN", R11.PUBLISHER_IS_AUTHOR)


def test_dec_136_a_duty_counts_only_for_records_made_after_its_start(
    p: w.People, monkeypatch: pytest.MonkeyPatch
) -> None:
    lay, d, own = layout_of(p.author), f.dynamic_field(), form_fields.form("customer")
    free, must = f.entry(d.field_key, 2), f.entry(d.field_key, 2, required=True)
    for hours, one in ((1, free), (2, must), (3, must), (4, free), (5, must)):
        published(p, lay, one, hours=hours)
    record = f2.customer()

    def due(made: int, now: int) -> bool:
        """Both in minutes after now."""
        monkeypatch.setattr(layouts, "db_now", lambda: start + timedelta(minutes=now))
        record.created_at = start + timedelta(minutes=made)
        return d.field_key in layouts.demanded(own, record, {})

    start = f.later(0)
    assert not due(30, 45) and not due(90, 150)  # made before the first start
    assert due(150, 160) and due(150, 200)  # made after it, also under the next layout that keeps the duty
    assert not due(150, 250)  # the duty was dropped
    assert not due(150, 310) and not due(270, 310)  # it came back: older records stay free
    assert due(305, 310)


def test_the_effective_layout_describes_its_fields(p: w.People) -> None:
    choice = f.dynamic_field(datatype="ENUM", allowed_values=["الف", "ب"], label_fa="انتخاب ساختگی")
    ref = f.dynamic_field(datatype="REFERENCE", reference_scope="style")
    number, hidden = f.dynamic_field(datatype="DECIMAL"), f.dynamic_field(security_class="S2")
    in_force(
        p,
        layout_of(p.author),
        f.entry(ref.field_key, 5),
        f.entry(choice.field_key, 3, required=True),
        f.entry(number.field_key, 4),
        f.entry(hidden.field_key, 6),
        f.entry("legal_name_fa", 2, access="READ_ONLY"),
    )
    path = Path(__file__).resolve().parents[3] / "docs/api/planned/phase-11.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))["components"]["schemas"]["EffectiveLayoutField"]
    got = layouts.effective_layout(p.author.caller, "customer")["fields"]
    assert all(set(e) == set(spec["properties"]) == set(spec["required"]) for e in got)
    keys = ("field_key", "label_fa", "datatype", "allowed_values", "reference_scope", "required")
    assert [tuple(e[k] for k in keys) for e in got] == [
        (MUST, "نام نمایشی", "STRING", None, None, False),
        ("legal_name_fa", "نام حقوقی", "STRING", None, None, False),
        (choice.field_key, "انتخاب ساختگی", "ENUM", ["الف", "ب"], None, True),
        (number.field_key, "فیلد ساختگی", "DECIMAL", None, None, False),
        (ref.field_key, "فیلد ساختگی", "REFERENCE", None, "style", False),
    ]  # the S2 field is absent, with its label
    offered = {e["field_key"]: e["options"] for e in got if e["options"] is not None}
    assert offered == {choice.field_key: [{"value": v, "label_fa": v} for v in ("الف", "ب")]}


def test_the_preview_names_its_fields_like_the_effective_layout(p: w.People) -> None:
    """Same label, type and options in both, for a module field and a dynamic one; nothing of a field the
    caller may not see."""
    choice = f.dynamic_field(datatype="ENUM", allowed_values=["الف", "ب"], label_fa="انتخاب ساختگی")
    hidden = f.dynamic_field(security_class="S2", label_fa="برچسب محرمانه")
    path = Path(__file__).resolve().parents[3] / "docs/api/planned/phase-11.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))["components"]["schemas"]["LayoutPreviewField"]
    lay = layout_of(p.author)
    rev = in_force(
        p,
        lay,
        f.entry("status", 2),
        f.entry(choice.field_key, 3),
        f.entry(hidden.field_key, 4),
    )
    got = layouts.preview(p.author.caller, lay.pk, rev.pk, values={})["fields"]
    assert all(set(e) == set(spec["properties"]) == set(spec["required"]) for e in got)
    now = [{k: v for k, v in e.items() if k != "required_now"} for e in got]
    assert now == layouts.effective_layout(p.author.caller, "customer")["fields"]
    seen = {e["field_key"]: e for e in got}
    assert set(seen) == {MUST, "status", choice.field_key} and "برچسب محرمانه" not in str(got)
    assert (seen["status"]["label_fa"], seen["status"]["datatype"]) == ("وضعیت", "STRING")
    assert seen["status"]["options"] == [
        {"value": "ACTIVE", "label_fa": "فعال"},
        {"value": "INACTIVE", "label_fa": "غیرفعال"},
    ]
    assert seen[MUST]["options"] is None


@pytest.mark.parametrize("published_first", [False, True])
def test_rev1293_a_field_published_between_two_reads(
    p: w.People, monkeypatch: pytest.MonkeyPatch, published_first: bool
) -> None:
    """The published fields are read once, so the answer is that of one moment and never an error."""
    d = f.dynamic_field()
    lay = layout_of(p.author)
    rev = in_force(p, lay, f.entry(d.field_key, 3, required=True))
    real = layouts._dynamic
    reads: list[str] = []

    def changing(scope: str, **kw: Any) -> dict[str, DynamicFieldDefinition]:
        reads.append(scope)
        known = (len(reads) == 1) is published_first
        return {k: v for k, v in real(scope, **kw).items() if known or k != d.field_key}

    monkeypatch.setattr(layouts, "_dynamic", changing)
    for read in (
        partial(layouts.effective_layout, p.author.caller, "customer"),
        partial(layouts.preview, p.author.caller, lay.pk, rev.pk, values={}),
    ):
        reads.clear()
        got = read()
        assert (d.field_key in {e["field_key"] for e in got["fields"]}) is published_first
        assert reads == ["customer"]
        unknown = [x for x in got.get("problems", []) if x["field_key"] == d.field_key]
        assert "problems" not in got or bool(unknown) is not published_first


def test_the_options_of_a_module_field_are_those_the_module_stores() -> None:
    """A status has all its values, in the order of the model; every other choice of a module comes from a
    table of its own and is not offered here."""
    models = {
        "customer": Customer,
        "product": Product,
        "style": Style,
        "order": CustomerOrder,
        "serial": Serial,
    }
    assert set(models) == set(form_fields.FORMS)
    for scope, own in form_fields.FORMS.items():
        for key, x in own.fields.items():
            column = {c.name: c for c in models[scope]._meta.concrete_fields}.get(x.attr)
            stored = [str(v) for v, _ in column.choices or ()] if column is not None else []
            assert list(x.options or ()) == stored, (scope, key)
            assert all(label.strip() for label in (x.options or {}).values())


def test_every_module_field_has_a_label_and_a_known_type() -> None:
    for own in form_fields.FORMS.values():
        labels = [x.label_fa for x in own.fields.values()]
        assert all(labels) and len(set(labels)) == len(labels)
        assert {str(x.kind) for x in own.fields.values()} <= {"TEXT", "DATE"}
