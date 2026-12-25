"""PHASE_10 / 10.3f (P10-D15, REV-1371): the cost officer finds the basis of an estimate by name and number.
SYNTHETIC data only."""

from __future__ import annotations

import itertools
import json
import uuid
from typing import Any

import pytest
from django.db import transaction

from platform_core.costing import estimates, p10common, read
from platform_core.costing.outdated import outdated_kinds
from platform_core.devtools import phase04_factories as f4
from platform_core.devtools.phase01_factories import user
from platform_core.devtools.phase02_engine import Who
from platform_core.devtools.phase02_engine import holder as role_holder
from platform_core.engine.errors import AleekhanError, ValidationFailed
from platform_core.engineering.bom_models import BomRevision
from platform_core.engineering.opc_models import OpcRevision
from platform_core.identity.models import Role
from platform_core.product_identity.models import Product, ProductClass, Style, StyleRevision
from platform_core.tests import phase10_world as w
from platform_core.tests.phase10_api import Session
from platform_core.tests.test_api_phase10_access import http as http  # pytest fixture

pytestmark = pytest.mark.django_db(transaction=True)
OF_THE_BASIS = {"STYLE_REVISION", "BOM", "OPC"}
CLOSED = ("/engineering/boms", "/engineering/opc", "/identity/products", "/materials/items")


@pytest.fixture
def maker(http: None) -> Who:
    return w.holder(*w.COSTING)


def past(model: Any, **where: Any) -> Any:
    """TEST-ONLY: the rows, to be updated without the triggers."""
    return model.objects.filter(**where)


def listed(who: Who, **kw: Any) -> set[tuple[str, str, str]]:
    rows = read.list_estimate_bases(who.caller, **kw)
    return {(r["id"], r["bom_revision_id"], r["opc_revision_id"]) for r in rows}


def newer(model: Any, make: Any, style: StyleRevision, status: str) -> Any:
    """Revision 2 of a BOM or OPC; an approved one replaces the first."""
    by = user()
    old = model.objects.get(style_revision=style, revision_no=1)
    if status == "APPROVED":
        model.objects.filter(pk=old.pk).update(status="SUPERSEDED")
    row = make(style, by, revision_no=2, change_reason="synthetic", parent_revision=old)
    if status != "DRAFT":
        f4.decide(model, row, by, user())
    return row


def test_the_list_offers_what_create_estimate_takes_without_being_outdated(maker: Who) -> None:
    """Every combination of the revisions of these worlds is tried: listed = calculated and not outdated in
    its basis. What is not listed is refused, or outdated at once."""
    worlds = [w.world(labour=False) for _ in range(6)]
    styles = [x.bom.style_revision for x in worlds]
    newer(BomRevision, f4.bom_revision, styles[0], "APPROVED")
    newer(OpcRevision, f4.opc_revision, styles[1], "DRAFT")
    newer(OpcRevision, f4.opc_revision, styles[2], "APPROVED")
    with transaction.atomic(), w.unguarded():
        past(StyleRevision, pk=styles[3].pk).update(status="SUPERSEDED")
        past(Style, pk=styles[4].style_id).update(status="RETIRED")
        past(BomRevision, style_revision=styles[5]).update(status="SUPERSEDED")
    offered = listed(maker)
    assert len(offered) == 3
    good, tried = set(), 0
    for style in styles:
        boms = BomRevision.objects.filter(style_revision__in=[style, styles[0]])
        opcs = OpcRevision.objects.filter(style_revision__in=[style, styles[0]])
        for bom, opc in itertools.product(boms, opcs):
            tried += 1
            try:
                est = estimates.create_estimate(
                    maker.caller, style_revision_id=style.pk, bom_revision_id=bom.pk, opc_revision_id=opc.pk,
                    quantity="3", as_of=w.AS_OF,
                )  # fmt: skip
            except AleekhanError:
                continue
            if not OF_THE_BASIS & set(outdated_kinds(est, p10common.today())):
                good.add((str(style.pk), str(bom.pk), str(opc.pk)))
    assert good == offered and tried > 20


@pytest.mark.parametrize("model", ["product", "type"])
def test_a_retired_product_or_product_type_is_not_offered(maker: Who, model: str) -> None:
    product = w.world(labour=False).bom.style_revision.style.product
    assert len(listed(maker)) == 1
    with transaction.atomic(), w.unguarded():
        if model == "product":
            past(Product, pk=product.pk).update(status="RETIRED")
        else:
            past(ProductClass, pk=product.product_type_id).update(status="RETIRED")
    assert listed(maker) == set()


def test_from_an_outdated_estimate_to_the_present_basis(http: None) -> None:
    """The way of REV-1371 without typing an id, by the role itself; the closed lists stay closed."""
    officer = Session.of(role_holder("cost_officer"))
    world, _other = w.world(labour=False), w.world(labour=False)
    old = officer.do("createEstimate", world.body)
    bom = newer(BomRevision, f4.bom_revision, world.bom.style_revision, "APPROVED")
    shown = officer.ask("getEstimate", target=old["id"])
    assert shown["outdated_kinds"] == ["BOM"] and shown["basis"]["bom_revision_no"] == 1

    ask = {"style_of_revision_id": shown["style_revision_id"]}
    (basis,) = officer.ask("listEstimateBases", query=ask)["items"]
    assert (basis["bom_revision_id"], basis["names"]["bom_revision_no"]) == (str(bom.pk), 2)
    assert str(world.bom.pk) not in str(officer.ask("listEstimateBases"))
    body = {
        "style_revision_id": basis["id"], "bom_revision_id": basis["bom_revision_id"],
        "opc_revision_id": basis["opc_revision_id"], "quantity": "3",
        "as_of": p10common.today().isoformat(),
    }  # fmt: skip
    made = officer.do("createEstimate", body)
    assert "basis" not in made  # the answer of a write is stored for a repetition
    after = officer.ask("getEstimate", target=made["id"])
    assert after["outdated_kinds"] == [] and after["basis"] == basis["names"]
    for path in CLOSED:
        assert officer.client.get(f"/api/v1{path}").status_code == 403, path


def test_a_newer_style_revision_is_found_from_the_old_one(maker: Who) -> None:
    old, new, _other = (w.world(labour=False).bom.style_revision for _ in range(3))
    with transaction.atomic(), w.unguarded():
        past(StyleRevision, pk=old.pk).update(status="SUPERSEDED")
        past(StyleRevision, pk=new.pk).update(style=old.style, revision_no=2)
    (row,) = read.list_estimate_bases(maker.caller, style_of=old.pk)
    assert (row["id"], row["names"]["style_revision_no"]) == (str(new.pk), 2)
    assert read.list_estimate_bases(maker.caller, style_of=uuid.uuid4()) == []


def test_search_and_pages(http: None) -> None:
    who = Session.of(w.holder("costing.estimate.manage"))
    worlds = [w.world(labour=False) for _ in range(3)]
    first = worlds[0].bom.style_revision.style
    with transaction.atomic(), w.unguarded():
        past(Style, pk=first.pk).update(name_fa="کیف ساختگی یکتا")
        past(Product, pk=first.product_id).update(name_fa="محصول تک")
    one = [str(worlds[0].bom.style_revision_id)]

    def found(q: str) -> list[str]:
        return [r["id"] for r in who.ask("listEstimateBases", query={"q": q})["items"]]

    for q in ("ساختگي يکتا", "محصول تک", worlds[0].bom.bom_no.lower(), worlds[0].opc.opc_no):
        assert found(q) == one, q
    assert set(found(first.style_no)) >= set(one) and set(found(first.product.product_no)) >= set(one)
    assert found("%") == found("nothing-like-this") == []
    for bad in ("", "x" * 101, "\x00"):
        who.fail("listEstimateBases", status=400, query={"q": bad})
    who.fail("listEstimateBases", status=400, query={"style_of_revision_id": "x"})

    seen: list[str] = []
    cursor = None
    while True:
        page = who.ask("listEstimateBases", query={"page_size": 2, **({"cursor": cursor} if cursor else {})})
        seen += [r["id"] for r in page["items"]]
        cursor = page["page"]["next_cursor"]
        if cursor is None:
            break
    everything = [r["id"] for r in who.ask("listEstimateBases")["items"]]
    assert seen == everything and set(seen) == {str(x.bom.style_revision_id) for x in worlds}


def test_every_word_of_the_search_is_found_somewhere(http: None) -> None:
    """REV-1402: type and category, words of two columns, Persian and Arabic digits."""
    who = Session.of(w.holder("costing.estimate.manage"))
    world, other = w.world(labour=False), w.world(labour=False)
    style = world.bom.style_revision.style
    with transaction.atomic(), w.unguarded():
        past(ProductClass, pk=style.product.product_type_id).update(label_fa="ساک ساختگی یک")
        past(ProductClass, pk=style.category_id).update(label_fa="رده ساختگی دو")
        past(Product, pk=style.product_id).update(name_fa="کیف‌دستی ۱۲")
        past(Style, pk=style.pk).update(name_fa="مدل آبی")

    def found(q: str) -> list[str]:
        return [r["id"] for r in who.ask("listEstimateBases", query={"q": q})["items"]]

    persian = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    arabic = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
    bom_no, opc_no = world.bom.bom_no, world.opc.opc_no
    for q in (
        "ساک", "رده دو", "آبي كيف", "دستی کیف", "کیف‌دستی", "کیف 12", f"{bom_no}  {opc_no} مدل",
        f"{style.product.product_no} {style.style_no} آبی", bom_no.translate(persian),
        bom_no.translate(arabic),
    ):  # fmt: skip
        assert found(q) == [str(world.bom.style_revision_id)], q
    for q in ("آبی قرمز", f"{bom_no} {other.opc.opc_no}", "مدلx", "%", "_"):
        assert found(q) == [], q
    assert len(found("  ")) == 2


def test_pages_in_the_order_of_the_names(maker: Who) -> None:
    """Persian order, one name in several rows, and a row that leaves the list between two pages."""
    names = [("پا", "با"), ("پا", "اب"), ("گل", "اب"), ("بار", "یک"), *[("اب", "اب")] * 3]
    ids = []
    for product, style in names:
        rev = w.world(labour=False).bom.style_revision
        with transaction.atomic(), w.unguarded():
            past(Product, pk=rev.style.product_id).update(name_fa=product)
            past(Style, pk=rev.style_id).update(name_fa=style)
        ids.append(rev.pk)
    want = [*sorted(ids[4:]), ids[3], ids[1], ids[0], ids[2]]

    def pages(size: int, gone: dict[int, uuid.UUID] | None = None) -> list[uuid.UUID]:
        seen: list[uuid.UUID] = []
        after = None
        while True:
            page = read.list_estimate_bases(maker.caller, after=after, limit=size)
            seen += [uuid.UUID(r["id"]) for r in page]
            if not page.more:
                return seen
            after = seen[-1]
            if gone and len(seen) in gone:
                with transaction.atomic(), w.unguarded():
                    past(StyleRevision, pk=gone[len(seen)]).update(status="SUPERSEDED")

    for size in (1, 2, 3, 7):
        assert pages(size) == want, size
    assert pages(2, {2: want[1]}) == want  # the row the cursor stands on
    with pytest.raises(ValidationFailed):
        read.list_estimate_bases(maker.caller, after=uuid.uuid4())


def test_only_the_cost_officer_and_no_contents(http: None) -> None:
    """Every role. The names in an opened estimate are for him alone too."""
    world = w.world(labour=False)
    officer = Session.of(role_holder("cost_officer"))
    made = officer.do("createEstimate", world.body)
    opened = {"cost_officer", "finance_manager", "commercial_officer", "commercial_manager", "owner_admin"}
    roles = Role.objects.filter(status="ACTIVE", provenance="MIGRATION_SEED").values_list("code", flat=True)
    assert opened < set(roles) and len(roles) > 25
    for role in roles:
        who = Session.of(role_holder(role))
        mine = role == "cost_officer"
        got = who.ask("listEstimateBases", status=200 if mine else 403)
        assert not mine or len(got["items"]) == 1
        shown = who.ask("getEstimate", target=made["id"], status=200 if role in opened else 403)
        assert ("basis" in shown) is mine, role
    text = json.dumps(officer.ask("listEstimateBases"), ensure_ascii=False)
    line = world.line
    assert line.material is not None
    for hidden in (str(line.material_id), line.material.canonical_name_fa, line.qty_uom_id, str(line.pk)):
        assert str(hidden) not in text
    (row,) = json.loads(text)["items"]
    assert set(row) == {"id", "bom_revision_id", "opc_revision_id", "names"}
    assert set(row["names"]) == {
        "product_type_name_fa", "category_name_fa", "product_no", "product_name_fa", "style_no",
        "style_name_fa", "style_revision_no", "bom_no", "bom_revision_no", "opc_no", "opc_revision_no",
    }  # fmt: skip
