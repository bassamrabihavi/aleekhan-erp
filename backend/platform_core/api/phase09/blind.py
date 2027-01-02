"""A person who counts a place does not read from the books what lies there (09.7b, F-2, NOTES §42).

While a count is OPEN, whoever started it or counted in it gets ``null`` instead of every quantity of the
counted place, and of every sum that tells it (what a release has received, what may leave), with the number
of the count in ``hidden_by_count``. Rows, ids, states and the rules of the commands do not change, nobody
else is affected, and after the submit everything is back. This is the recommended answer to §37 question 1;
``FG_COUNT_HIDES_STOCK = False`` in the settings is the former behaviour, without another change.

The functions take and give the view dicts of the engine. Cost: one query for everybody, at most two more for
a person who is counting, whatever the page size.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable
from functools import cached_property
from typing import Any, Final

from django.conf import settings
from django.db.models import Exists, OuterRef, Q

from platform_core.authz.policy import Caller
from platform_core.dispatch.delivery_models import DispatchReturnOutcome
from platform_core.dispatch.stock_models import (
    FgCount,
    FgCountLine,
    FgCountState,
    FgLedgerKind,
    FgStockBalance,
)

FLAG: Final = "hidden_by_count"
View = dict[str, Any]
Cut = Callable[[Caller, list[View]], list[View]]


def switched_on() -> bool:
    return bool(getattr(settings, "FG_COUNT_HIDES_STOCK", True))


class Counting:
    """The open counts in which one person has a hand, and the goods in their places."""

    def __init__(self, caller: Caller) -> None:
        mine = Q(created_by=caller.user_id) | Exists(
            FgCountLine.objects.filter(count=OuterRef("pk"), counted_by=caller.user_id)
        )
        rows = FgCount.objects.filter(mine, state=FgCountState.OPEN).order_by("-created_at", "pk")
        self.counts: set[uuid.UUID] = set()
        self.places: dict[uuid.UUID, str] = {}  # location -> number of the count (the oldest)
        for pk, place, number in rows.values_list("pk", "location_id", "count_no"):
            self.counts.add(pk)
            self.places[place] = number

    @cached_property
    def _goods(self) -> list[tuple[Any, ...]]:
        """What a count of the places can count: goods of a release, and not the goods of a return, which
        have none (REV-1962)."""
        if not self.places:
            return []
        rows = FgStockBalance.objects.filter(
            location__in=self.places, on_hand_qty__gt=0, qc_release__isnull=False
        )
        return list(rows.values_list("location_id", "qc_release_id", "serial_id"))

    @cached_property
    def releases(self) -> dict[uuid.UUID, str]:
        """Releases with goods in a counted place: a total of one minus its other places tells the number."""
        return {release: self.places[place] for place, release, _serial in self._goods}

    @cached_property
    def serials(self) -> dict[uuid.UUID, str]:
        return {serial: self.places[place] for place, _release, serial in self._goods}

    @cached_property
    def returns(self) -> dict[uuid.UUID, str]:
        """Returns whose good part went there under a new release. Returned goods themselves are shown."""
        out: dict[uuid.UUID, str] = {}
        if not self.places:
            return out
        went = DispatchReturnOutcome.objects.filter(
            Q(to_location__in=self.places) | Q(new_qc_release__in=self.releases)
        )
        names = ("goods_return_id", "to_location_id", "new_qc_release_id")
        for back, place, release in went.values_list(*names):
            out.setdefault(back, self.places.get(place) or self.releases[release])
        return out


Why = Callable[[Counting, View], str | None]


def _hide(caller: Caller, rows: Iterable[View], why: Why, *fields: str) -> list[View]:
    """Every row gets the flag; the fields of a row with a reason become null."""
    c = Counting(caller) if switched_on() else None
    return [_row(row, why(c, row) if c else None, *fields) for row in rows]


def _row(row: View, number: str | None, *fields: str) -> View:
    return {**row, **(dict.fromkeys(fields) if number else {}), FLAG: number}


# --------------------------------------------------------------------------------------------- the store
def releases(caller: Caller, rows: list[View]) -> list[View]:
    return _hide(
        caller,
        rows,
        lambda c, r: c.releases.get(r["qc_release_id"]),
        "released_qty",
        "received_qty",
        "receivable_qty",
    )


def receipts(caller: Caller, rows: list[View]) -> list[View]:
    """A receipt into another place counts too: the goods may have been moved here since."""
    return _hide(
        caller,
        rows,
        lambda c, r: c.places.get(r["location_id"]) or c.releases.get(r["qc_release_id"]),
        "released_qty",
        "counted_qty",
    )


def discrepancies(caller: Caller, rows: list[View]) -> list[View]:
    return _hide(caller, rows, lambda c, r: c.releases.get(r["qc_release_id"]), "released_qty", "counted_qty")


def stock(caller: Caller, rows: list[View]) -> list[View]:
    """Another place of the same release keeps what lies there, but not ``dispatchable_qty``: the free pieces
    of the whole release limit it."""
    c = Counting(caller) if switched_on() else None
    out = []
    for r in rows:
        here = c.places.get(r["location_id"]) if c and r["qc_release_id"] else None  # not of a return
        shared = c.releases.get(r["qc_release_id"]) if c else None
        out.append(
            _row(r, here or shared, "dispatchable_qty", *(("on_hand_qty", "picked_qty") if here else ()))
        )
    return out


def _entry(c: Counting, r: View) -> str | None:
    """The whole history of a release that lies here: receipts less departures is what is left. Goods of a
    return have no release, and RETURN_RELEASED takes them out of a place where they had none."""
    if r["qc_release_id"] is None:
        return c.returns.get(r["return_id"])
    left = None if r["kind"] == FgLedgerKind.RETURN_RELEASED else c.places.get(r["from_location_id"])
    place = left or c.places.get(r["to_location_id"])
    return place or c.releases.get(r["qc_release_id"]) or c.returns.get(r["return_id"])


def ledger(caller: Caller, rows: list[View]) -> list[View]:
    return _hide(caller, rows, _entry, "qty")


def posting(caller: Caller, view: View) -> View:
    return {**view, "entries": ledger(caller, view["entries"])}


def counts(c: Counting, rows: list[View]) -> list[View]:
    """Of the open counts of this person nothing is cut here. What other counts of the same place found is the
    number of the place as well."""
    out = []
    for row in rows:
        other = switched_on() and row["count_id"] not in c.counts
        number = c.places.get(row["location_id"]) if other else None
        out.append({**row, "lines": [_row(x, number, "counted_qty", "expected_qty") for x in row["lines"]]})
    return out


def summary(caller: Caller, view: View) -> View:
    """Sums over all places: with the rows that are still shown they would tell the rest."""
    return _hide(
        caller,
        [view],
        lambda c, _v: next(iter(c.releases.values()), None),
        "receivable_qty",
        "dispatchable_qty",
    )[0]


# --------------------------------------------------------------------------------------------- the dispatch
def shipments(caller: Caller, rows: list[View]) -> list[View]:
    """The picks from the place. The quantity of a line stays: it is what the customer gets."""
    c = Counting(caller) if switched_on() else None

    def line(x: View) -> View:
        picks = [_row(p, c.places.get(p["location_id"]) if c else None, "qty") for p in x["picks"]]
        return {**x, "picks": picks}

    return [{**s, "lines": [line(x) for x in s["lines"]]} for s in rows]


def commitments(caller: Caller, rows: list[View]) -> list[View]:
    return _hide(caller, rows, lambda c, r: c.serials.get(r["serial_id"]), "dispatchable_qty")


def returns(caller: Caller, rows: list[View]) -> list[View]:
    """Only a closed return whose good part went to the place, then without its parts too: their sum is what
    was counted. An open one is shown, so that it can be closed; ``decided_parts`` is empty after that."""
    out = []
    for r in _hide(caller, rows, lambda c, r: c.returns.get(r["return_id"]), "qty", "counted_qty"):
        out.append({**r, "outcomes": [{**part, "qty": None} for part in r["outcomes"]]} if r[FLAG] else r)
    return out
