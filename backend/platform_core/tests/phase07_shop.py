"""Independent oracle of the PHASE_07 route rules (REV-0941 to 0943): routes written
from the *physical process*.

A route says which object an operation takes in its hands, what is built in and what comes out. Nothing here
knows a unit, a separation or a section of the engine; the engine only gets what engineering would write
(operations, order, BOM). ``Shop`` moves the objects and compares.

Every BOM is one that ``engineering/bom.py`` accepts: cut parts are leaves under the product or an assembly,
never under a part (:func:`bom_is_valid`). Based on the reviewer's routes of round 2 (REV-0941); the numbers
are his. Every operation, part and quantity is SYNTHETIC."""

from __future__ import annotations

import copy
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal

from platform_core.engine.errors import AleekhanError
from platform_core.production.book import Batch, Bucket, Line, OrderBook, Outcome, Source
from platform_core.production.policy import RECOMMENDED
from platform_core.production.route import (
    NodeFacts,
    OpFacts,
    RouteFacts,
    Warning7,
    check_release,
    check_release_confirmed,
)
from platform_core.production.separate import Pair, SeparateKind, SeparateLine, in_id_order

type Bom = Mapping[str, tuple[str, int]]  # node -> (parent, quantity per product); assemblies have children


@dataclass(frozen=True)
class Op:
    """``hand``: the object worked on, ``"body:cut,fix"`` = a body after cut and fix; empty = raw material, or
    the pieces in ``uses``. ``gives``: new objects; empty = the object goes on. ``flags``: W wait, G gate,
    O optional. ``part``: the BOM node that engineering wrote, if any."""

    id: str
    part: str | None
    preds: str = ""
    hand: str = ""
    uses: Mapping[str, int] = field(default_factory=dict)
    gives: Mapping[str, int] = field(default_factory=dict)
    flags: str = ""


@dataclass(frozen=True)
class Shopfloor:
    bom: Bom
    ops: tuple[Op, ...]
    uom: str = "PIECE"
    stock: Mapping[str, int] = field(
        default_factory=dict
    )  # ready-made objects per product, no operation before

    @property
    def facts(self) -> RouteFacts:
        kinds = {"G": "QC", "W": "WAIT"}
        ops = tuple(
            OpFacts(o.id, kinds.get(o.flags[:1], "MANUAL"), o.part, "G" in o.flags, "O" in o.flags)
            for o in self.ops
        )
        nodes = (
            NodeFacts("root", None, Decimal(1)),
            *(NodeFacts(n, p, Decimal(q)) for n, (p, q) in self.bom.items()),
        )
        return RouteFacts(ops, tuple((p, o.id) for o in self.ops for p in o.preds.split()), nodes)

    def quantity(self, op: Op) -> int:
        if op.flags == "W" and op.part is None:  # it waits as many as came
            return max(self.quantity(o) for o in self.ops if o.id in op.preds.split())
        return self.bom[op.part][1] if op.part is not None and op.part in self.bom else 1

    def handled(self) -> dict[str, list[frozenset[int]]]:
        """Three products made without a loss: the objects in every single execution of an operation, those it
        took and those it made. Only the process is asked, never the engine."""
        shop = Shop.__new__(Shop)
        shop.r = random.Random(0)  # noqa: S311 - synthetic
        shop.first_marked = True
        pool = [Thing(kind, "stock") for kind, n in self.stock.items() for _ in range(3 * n)]
        out: dict[str, list[frozenset[int]]] = {o.id: [] for o in self.ops}
        keep = list(pool)  # an id() is only used again when its object is gone
        going = True
        while going:
            going = False
            for o in self.ops:
                while len(out[o.id]) < 3 * self.quantity(o) and (got := shop.pick(o, pool)) is not None:
                    seen = {id(x) for x in pool}
                    shop.finish(o, got, pool, good=True)
                    made = [x for x in pool if id(x) not in seen]
                    keep += made
                    out[o.id].append(frozenset(id(x) for x in [*got, *made]))
                    going = True
        return out

    def true_pairs(self, lines: Sequence[SeparateLine]) -> list[Pair]:
        """What an honest person confirms, line by line."""
        runs = self.handled()
        pieces = {o.id: self.quantity(o) for o in self.ops}

        def loose(o: str) -> bool:
            """Every piece of a product is an object of its own."""
            return len(runs[o]) == 3 * pieces[o] and len(frozenset().union(*runs[o])) == sum(
                map(len, runs[o])
            )

        def apart(a: str, b: str) -> bool:
            return not frozenset().union(*runs[a]) & frozenset().union(*runs[b])

        out = []
        for x in lines:
            sides = [str(o) for o in x.first_operations], [str(o) for o in x.second_operations]
            if x.kind == SeparateKind.PIECES:
                true = all(loose(o) for side in sides for o in side if pieces[o] > 1)
            else:
                true = all(
                    apart(a, b) for a in sides[0] for b in sides[1] if in_id_order(a, b) not in x.one_unit
                )
            if true:
                out.append(x.pair)
        return out

    def named(self, **parts: str | None) -> Shopfloor:
        """The same process, but engineering writes other parts."""
        return replace(self, ops=tuple(replace(o, part=parts.get(o.id, o.part)) for o in self.ops))

    def without(self, *gone: str) -> Shopfloor:
        """Skip operations that only work on the object in hand."""
        ops = list(self.ops)
        for name in gone:
            out = next(o for o in ops if o.id == name)
            assert out.hand and not out.gives and not out.uses
            before = out.hand.partition(":")[2]

            def swap(text: str, sep: str, by: str, name: str = name) -> str:
                return sep.join(x for y in text.split(sep) for x in ([by] if y == name else [y]) if x)

            def spec(text: str, before: str = before, name: str = name) -> str:
                kind, _, marks = text.partition(":")
                return f"{kind}:{swap(marks, ',', before)}"

            ops = [
                replace(
                    o,
                    preds=" ".join(dict.fromkeys(swap(o.preds, " ", out.preds).split())),
                    hand=spec(o.hand) if o.hand else "",
                    uses={spec(k): n for k, n in o.uses.items()},
                )
                for o in ops
                if o.id != name
            ]
        return replace(self, ops=tuple(ops))

    def only_used_parts(self) -> Shopfloor:
        """The BOM without parts that no operation names (and without assemblies left empty)."""
        used = {o.part for o in self.ops}
        keep = {n for n in self.bom if n in used or any(p == n for p, _ in self.bom.values())}
        return replace(self, bom={n: x for n, x in self.bom.items() if n in keep})


def bom_is_valid(floor: Shopfloor) -> bool:
    """``engineering/bom.py``: only an assembly or the product has nodes below it, never a cut part. Cut = an
    operation names the part and gives it, out of raw material and nothing else."""
    cut = {o.part for o in floor.ops if o.part in o.gives and not o.uses}
    return not cut & {p for p, _ in floor.bom.values()}


class Thing:
    __slots__ = ("kind", "marks")

    def __init__(self, kind: str, made_by: str) -> None:
        self.kind = kind
        self.marks = {made_by}


def parse(spec: str) -> tuple[str, set[str]]:
    kind, _, marks = spec.partition(":")
    return kind, {x for x in marks.split(",") if x}


class Shop:
    """One batch, piece by piece."""

    def __init__(
        self,
        floor: Shopfloor,
        plan: int,
        r: random.Random,
        pairs: Sequence[Pair] | None = None,
        *,
        first_marked: bool = True,
    ) -> None:
        """``pairs``: confirmed at release, ``None`` = whatever is asked. ``first_marked``: objects that
        already passed the parallel branch are taken first."""
        if pairs is None:
            pairs = check_release(floor.facts, uom=floor.uom).pairs
        self.first_marked = first_marked
        self.ops = {o.id: o for o in floor.ops}
        self.r, self.plan, self.stock = r, plan, floor.stock
        self.book = OrderBook(plan, RECOMMENDED, pairs)
        self.id = self.book.create_batch(plan, floor.facts)
        self.things = [Thing(kind, "stock") for kind, n in floor.stock.items() for _ in range(n * plan)]
        self.keys = self.done = 0
        self.low = False

    @property
    def b(self) -> Batch:
        return self.book.batches[self.id]

    @property
    def order(self) -> list[str]:
        return [str(o) for o in self.b.route.order]

    def key(self) -> int:
        self.keys += 1
        return self.keys

    def pick(self, o: Op, pool: Sequence[Thing]) -> list[Thing] | None:
        """The objects one unit of ``o`` takes, the one in hand first."""
        got: list[Thing] = []
        for i, (spec, n) in enumerate([*([(o.hand, 1)] if o.hand else []), *o.uses.items()]):
            kind, marks = parse(spec)
            in_hand = bool(o.hand) and i == 0
            fits = [
                x
                for x in pool
                if x.kind == kind and marks <= x.marks and x not in got and not (in_hand and o.id in x.marks)
            ]
            if len(fits) < n:
                return None
            self.r.shuffle(fits)
            if self.first_marked:
                fits.sort(key=lambda x: -len(x.marks))
            got += fits[:n]
        return got

    def finish(self, o: Op, got: list[Thing], pool: list[Thing], good: bool) -> None:
        for x in got[1 if o.hand and good and not o.gives else 0 :]:
            pool.remove(x)
        if good and o.gives:
            pool += [Thing(kind, o.id) for kind, n in o.gives.items() for _ in range(n)]
        elif good:
            got[0].marks.add(o.id)

    def act(self, name: str, good: bool) -> bool:
        o, b = self.ops[name], self.b
        got = self.pick(o, self.things)
        if got is None or b.intake(name) >= b.ceilings()[name]:
            return False
        try:
            if "G" in o.flags:
                sub = self.book.submit(self.id, name, 1, key=self.key())
                outcome = Outcome.RELEASED if good else Outcome.SCRAP
                self.book.apply_disposition(sub, f"d{self.key()}", [Line(outcome, Source.UNDECIDED, 1)])
            elif good:
                self.book.output(self.id, name, 1, key=self.key())
            else:
                others = {str(x) for edges in b.route.other_branches(name) for _, x in edges[:-1]}
                marks = got[0].marks if o.hand else set()
                self.book.scrap(self.id, name, 1, key=self.key(), passed=sorted(others & marks))
        except AleekhanError as exc:
            self.low = True
            if exc.errors[0].code not in (
                "OUTPUT_EXCEEDS_INPUT",
                "SUBMISSION_EXCEEDS_READY",
                "UNIT_POSITION_UNCLEAR",
            ):
                raise
            return False
        self.finish(o, got, self.things, good)
        self.done += good and name == b.route.last
        return True

    def possible(self) -> int:
        """Whole products the shop floor can still finish without a further loss, the engine not asked."""
        pool = copy.deepcopy(self.things)
        caps = self.b.ceilings()
        left = {o: caps[o] - self.b.intake(o) for o in self.order}
        done, going = self.done, True
        while going:
            going = False
            for name in self.order:
                while left[name] > 0 and (got := self.pick(self.ops[name], pool)) is not None:
                    self.finish(self.ops[name], got, pool, good=True)
                    left[name] -= 1
                    done += name == self.b.route.last
                    going = True
        return done

    def compare(self) -> None:
        real = self.possible()
        assert self.b.finished == self.done, "finished differs from the whole products"
        assert self.b.attainable <= real, f"TOO HIGH: {self.b.attainable} counted, {real} possible"
        self.low |= self.b.attainable < real

    def drain(self) -> None:
        going = True
        while going:
            going = False
            for name in self.order:
                while self.act(name, good=True):
                    going = True

    def play(self, loss: float = 0.25) -> bool:
        """Work with losses, finish, replace all scrap, finish again. True = right all the time, False = too
        low somewhere; too high is an AssertionError."""
        order = self.order
        for i in range(self.r.randint(5, 12 * len(order))):
            self.act(self.r.choice(order), self.r.random() > loss)
            if i % 9 == 0:
                self.compare()
        self.compare()
        self.drain()
        self.compare()
        if not self.low:
            assert self.b.attainable == self.done
            for o in order:  # not one unit more than there are pieces
                if o not in self.b.route.gates and o not in self.b.route.place:
                    assert self.b.input_limit(o) - self.b.intake(o) <= 0 or self.pick(
                        self.ops[o], self.things
                    )
        for e in [e for e in self.book.entries if e.to == Bucket.SCRAP]:
            q = self.book.request_replacement([e.id], e.qty, requested_by="syn-a", key=self.key())
            self.book.decide_replacement(q, True, decided_by="syn-b")
            self.things += [Thing(kind, "stock") for kind, n in self.stock.items() for _ in range(n * e.qty)]
        self.compare()
        self.drain()
        self.compare()
        assert self.low or self.done == self.plan, "all scrap replaced, but the plan is out of reach"
        return not self.low


def judge(floor: Shopfloor, seeds: Sequence[int], *, careless: bool = False) -> str:
    """REFUSED:<reason>, RIGHT, or LOW (allowed only when the release named the operations). The pairs
    are confirmed by an honest person, who confirms only what is true, or by a careless one: everything."""
    try:
        found = check_release(floor.facts, uom=floor.uom)
        pairs = found.pairs if careless else floor.true_pairs(found.separate)
        check_release_confirmed(floor.facts, uom=floor.uom, confirmed_pairs=pairs)
    except AleekhanError as exc:
        return f"REFUSED:{exc.errors[0].code}"
    warned = Warning7.COUNTED_AS_ONE_UNIT in dict(found.warnings)
    right = True
    for seed in seeds:
        r = random.Random(seed)  # noqa: S311 - reproducible synthetic runs, not crypto
        right &= Shop(floor, r.randint(2, 6), r, pairs).play()
    assert right or warned, "too low without a warning"
    return "RIGHT" if right else "LOW"


# ------------------------------------------------------------------------------- routes written by hand
FLAT: Bom = {"body": ("root", 1), "lining": ("root", 1), "handle": ("root", 2), "zip": ("root", 1)}
ONE: Bom = {**FLAT, "handle": ("root", 1)}
BELT: Bom = {"strap": ("root", 1), "keeper": ("root", 2), "buckle": ("root", 1)}
KITBAG = {"mb": 1, "ml": 1, "mh": 2, "mz": 1}


def tail(last: str, thing: str) -> tuple[Op, ...]:
    return (
        Op("qc", None, last, thing, {}, {"okbag": 1}, "G"),
        Op("pack", None, "qc", "okbag", {}, {"fg": 1}),
    )


def cut(name: str, part: str | None, pred: str = "", raw: str = "", gives: str = "") -> Op:
    return Op(name, part, pred, raw, {}, {gives or (part or ""): 1})


def floor(bom: Bom, *ops: Op, uom: str = "PIECE") -> Shopfloor:
    return Shopfloor(bom, ops, uom)


def fixed(bom: Bom, *first: Op, fix: str = "body", a: str = "body", b: str = "zip") -> Shopfloor:
    """Zip fixed on the body, then work on both in parallel."""
    return floor(
        bom,
        *first,
        Op("fix", fix, "cb cz", "body", {"zip": 1}),
        Op("paint", a, "fix", "body:fix"),
        Op("zend", b, "fix", "body:fix"),
        Op("asm", None, "paint zend", "body:paint,zend", {}, {"bag": 1}),
        *tail("asm", "bag"),
    )


_CUTS = (cut("cb", "body"), cut("cz", "zip"))
_MAT = Op("mat", None, gives={"mb": 1, "mz": 1})
_KCUTS = (_MAT, cut("cb", "body", "mat", "mb"), cut("cz", "zip", "mat", "mz"))
_CORPUS: Bom = {"corpus": ("root", 1), "body": ("corpus", 1), "zip": ("corpus", 1)}

ROUTES: dict[str, Shopfloor] = {
    "01 bag from a kit": floor(
        FLAT, Op("mat", None, gives={"k": 1}), Op("lam", None, "mat", "k", {}, KITBAG),
        cut("cb", "body", "lam", "mb"), cut("cl", "lining", "lam", "ml"), cut("ch", "handle", "lam", "mh"),
        Op("stamp", "body", "cb", "body"), Op("edge", "handle", "ch", "handle"),
        Op("dry", None, "edge", "handle:edge", flags="W"),
        Op("asm", None, "stamp cl dry", "body:stamp", {"lining": 1, "handle:edge,dry": 2}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "02 zip fixed on body, then both in parallel": fixed(FLAT, *_CUTS),
    "03 the same from a kit": fixed(FLAT, *_KCUTS),
    "05 paint and stamp in parallel, lining": floor(
        FLAT, Op("mat", None, gives={"mb": 1, "ml": 1}), cut("cb", "body", "mat", "mb"),
        cut("cl", "lining", "mat", "ml"), Op("paint", "body", "cb", "body"),
        Op("dry", None, "paint", "body:paint", flags="W"), Op("stamp", "body", "cb", "body"),
        Op("asm", None, "dry stamp cl", "body:dry,stamp", {"lining": 1}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "06 two handles, painted and stamped in parallel": floor(
        FLAT, cut("ch", "handle"), Op("p", "handle", "ch", "handle"), Op("s", "handle", "ch", "handle"),
        cut("cb", "body"), Op("asm", None, "p s cb", "body", {"handle:p,s": 2}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "07 two pockets with two zips each": floor(
        {"pocket": ("root", 2), "front": ("pocket", 2), "pz": ("pocket", 4), "body": ("root", 1)},
        Op("mat", None, gives={"mb": 1, "mp": 2, "mz": 4}), cut("cp", "front", "mat", "mp"),
        cut("cz", "pz", "mat", "mz"), cut("cb", "body", "mat", "mb"),
        Op("sew", "pocket", "cp cz", "front", {"pz": 2}),
        Op("asm", None, "sew cb", "body", {"front:sew": 2}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "08 pair of shoes from a kit": floor(
        {"upper": ("root", 2), "ulin": ("root", 2), "sole": ("root", 2), "left": ("root", 1)},
        Op("ctl", None, gives={"mu": 2, "ml": 2, "ms": 2}), cut("cu", "upper", "ctl", "mu"),
        cut("cl", "ulin", "ctl", "ml"), Op("skive", "upper", "cu", "upper", flags="O"),
        Op("stitch", "upper", "skive cl", "upper:skive", {"ulin": 1}),
        Op("last", "upper", "stitch", "upper:stitch"),
        cut("sole", "sole", "ctl", "ms"), Op("attach", "upper", "last sole", "upper:last", {"sole": 1}),
        Op("dry", None, "attach", "upper:attach", flags="W"),
        Op("finish", None, "dry", "", {"upper:dry": 2}, {"pair": 1}), *tail("finish", "pair"), uom="PAIR",
    ),
    "09 pair of shoes, shoe is an assembly": floor(
        {"shoe": ("root", 2), "upper": ("shoe", 2), "ulin": ("shoe", 2), "sole": ("shoe", 2)},
        Op("ctl", None, gives={"mu": 2, "ml": 2, "ms": 2}), cut("cu", "upper", "ctl", "mu"),
        cut("cl", "ulin", "ctl", "ml"), cut("cs", "sole", "ctl", "ms"),
        Op("stitch", "upper", "cu cl", "upper", {"ulin": 1}),
        Op("attach", "shoe", "stitch cs", "", {"upper:stitch": 1, "sole": 1}, {"shoe": 1}),
        Op("clean", "shoe", "attach", "shoe"), Op("ptag", "shoe", "attach", "shoe"),
        Op("pair", None, "clean ptag", "", {"shoe:clean,ptag": 2}, {"pair": 1}), *tail("pair", "pair"),
        uom="PAIR",
    ),
    "10 left and right shoe": floor(
        {"L": ("root", 1), "R": ("root", 1)}, Op("ctl", None, gives={"ml": 1, "mr": 1}),
        cut("l", "L", "ctl", "ml"),
        cut("r", "R", "ctl", "mr"), Op("pair", None, "l r", "L", {"R": 1}, {"pair": 1}),
        *tail("pair", "pair"),
        uom="PAIR",
    ),
    "11 belt with two keepers": floor(
        BELT, Op("lam", None, gives={"ms": 1, "mk": 2}), cut("slit", "strap", "lam", "ms"),
        Op("p1", "strap", "slit", "strap"), Op("d1", None, "p1", "strap:p1", flags="W"),
        Op("p2", "strap", "d1", "strap:d1"), Op("d2", None, "p2", "strap:p2", flags="W"),
        cut("keep", "keeper", "lam", "mk"), Op("asm", None, "d2 keep", "strap:d2", {"keeper": 2},
        {"belt": 1}),
        *tail("asm", "belt"),
    ),
    "12 belt in one line, only the strap named": floor(
        BELT, Op("lam", None, gives={"ms": 1}), cut("slit", "strap", "lam", "ms"),
        Op("p1", None, "slit", "strap"),
        Op("d1", None, "p1", "strap:p1", flags="W"), Op("asm", None, "d1", "strap:d1", {}, {"belt": 1}),
        *tail("asm", "belt"),
    ),
    "13 buckle on the strap, then both in parallel": floor(
        BELT, cut("slit", "strap"), cut("bu", "buckle"), Op("mount", "strap", "slit bu", "strap",
        {"buckle": 1}),
        Op("polish", "buckle", "mount", "strap:mount"), Op("punch", "strap", "mount", "strap:mount"),
        Op("asm", None, "polish punch", "strap:polish,punch", {}, {"belt": 1}), *tail("asm", "belt"),
    ),
    "14 wallet with four slots": floor(
        {"panel": ("root", 1), "slot": ("root", 4), "plin": ("root", 1)},
        Op("mat", None, gives={"mp": 1, "ms": 4, "ml": 1}), cut("cp", "panel", "mat", "mp"),
        cut("cs", "slot", "mat", "ms"), cut("cl", "plin", "mat", "ml"),
        Op("sew", "panel", "cp cs", "panel", {"slot": 4}),
        Op("edge", "panel", "sew", "panel:sew"), Op("dry", None, "edge", "panel:edge", flags="W"),
        Op("asm", None, "dry cl", "panel:dry", {"plin": 1}, {"w": 1}), *tail("asm", "w"),
    ),
    "15 slot on the panel, then both in parallel": floor(
        {"panel": ("root", 1), "slot": ("root", 1), "plin": ("root", 1)}, cut("cp", "panel"),
        cut("cs", "slot"),
        Op("sew", "panel", "cp cs", "panel", {"slot": 1}), Op("edge", "panel", "sew", "panel:sew"),
        Op("stamp", "slot", "sew", "panel:sew"), Op("asm", None, "edge stamp", "panel:edge,stamp", {},
        {"w": 1}),
        *tail("asm", "w"),
    ),
    "16 no part named anywhere": floor(
        FLAT, Op("mat", None, gives={"mb": 1, "ml": 1}), cut("b", None, "mat", "mb", "body"),
        cut("l", None, "mat", "ml", "lining"), Op("asm", None, "b l", "body", {"lining": 1}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "17 body named, lining not": floor(
        FLAT, Op("mat", None, gives={"mb": 1, "ml": 1}), cut("b", "body", "mat", "mb"),
        cut("l", None, "mat", "ml", "lining"), Op("asm", None, "b l", "body", {"lining": 1}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "18 paint and tag the bag": floor(
        FLAT, cut("cb", "body"), cut("cl", "lining"), Op("asm", None, "cb cl", "body", {"lining": 1},
        {"bag": 1}),
        Op("paint", None, "asm", "bag"), Op("tag", None, "asm", "bag"),
        Op("close", None, "paint tag", "bag:paint,tag"),
        *tail("close", "bag:close"),
    ),
    "19 glue without a part, then body and lining work": floor(
        FLAT, cut("cb", "body"), cut("cl", "lining"), Op("glue", None, "cb cl", "body", {"lining": 1},
        {"bl": 1}),
        Op("pb", "body", "glue", "bl"), Op("tl", "lining", "glue", "bl"),
        Op("asm", None, "pb tl", "bl:pb,tl", {}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "20 handle on the body, both in parallel, lining": floor(
        ONE, cut("cb", "body"), cut("ch", "handle"), Op("fix", "body", "cb ch", "body", {"handle": 1}),
        Op("eb", "body", "fix", "body:fix"), Op("eh", "handle", "fix", "body:fix"), cut("cl", "lining"),
        Op("asm", None, "eb eh cl", "body:eb,eh", {"lining": 1}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "21 lining glued, then only body work": floor(
        FLAT, Op("mat", None, gives={"mb": 1, "ml": 1, "mh": 2}), cut("cb", "body", "mat", "mb"),
        cut("cl", "lining", "mat", "ml"), Op("glue", "body", "cb cl", "body", {"lining": 1}),
        cut("ch", "handle", "mat", "mh"), Op("paint", "body", "glue", "body:glue"),
        Op("stamp", "body", "glue", "body:glue"),
        Op("asm", None, "paint stamp ch", "body:paint,stamp", {"handle": 2}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "22 two handles on the body, then body work": floor(
        FLAT, cut("cb", "body"), cut("ch", "handle"), Op("fix", "body", "cb ch", "body", {"handle": 2}),
        Op("eb", "body", "fix", "body:fix"), Op("asm", None, "eb", "body:eb", {}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "23 strip cut into a body and two handles": floor(
        {**FLAT, "strip": ("root", 1)}, Op("st", "strip", gives={"mb": 1, "mh": 2}),
        cut("cb", "body", "st", "mb"),
        cut("ch", "handle", "st", "mh"), Op("asm", None, "cb ch", "body", {"handle": 2}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "24 handles paired without a part": floor(
        FLAT, cut("ch", "handle"), Op("pairup", None, "ch", "", {"handle": 2}, {"hs": 1}), cut("cb", "body"),
        Op("asm", None, "pairup cb", "body", {"hs": 1}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "25 buckle polished after mounting": floor(
        BELT, cut("slit", "strap"), cut("bu", "buckle"), Op("mount", "strap", "slit bu", "strap",
        {"buckle": 1}),
        Op("polish", "buckle", "mount", "strap:mount"), Op("asm", None, "polish", "strap:polish", {},
        {"belt": 1}),
        *tail("asm", "belt"),
    ),
    "26 two handles on the body, then handle work": floor(
        FLAT, cut("cb", "body"), cut("ch", "handle"), Op("fix", "body", "cb ch", "body", {"handle": 2}),
        Op("eh", "handle", "fix", "body:fix"), Op("asm", None, "eh", "body:eh", {}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "27 mounting names the buckle": floor(
        BELT, cut("slit", "strap"), cut("bu", "buckle"), Op("mount", "buckle", "slit bu", "strap",
        {"buckle": 1}),
        Op("p", "strap", "mount", "strap:mount"), Op("q", "buckle", "mount", "strap:mount"),
        Op("asm", None, "p q", "strap:p,q", {}, {"belt": 1}), *tail("asm", "belt"),
    ),
    "28 glue names the assembly": floor(
        {"blk": ("root", 1), "body": ("blk", 1), "lining": ("blk", 1)},
        Op("m", None, gives={"mb": 1, "ml": 1}),
        cut("cb", "body", "m", "mb"), cut("cl", "lining", "m", "ml"),
        Op("glue", "blk", "cb cl", "body", {"lining": 1}, {"bl": 1}), Op("pb", "body", "glue", "bl"),
        Op("tl", "lining", "glue", "bl"), Op("asm", None, "pb tl", "bl:pb,tl", {}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "29 body and lining glued, then drying": floor(
        FLAT, Op("m", None, gives={"mb": 1, "ml": 1}), cut("cb", "body", "m", "mb"),
        cut("cl", "lining", "m", "ml"),
        Op("glue", "body", "cb cl", "body", {"lining": 1}), Op("w", None, "glue", "body:glue", flags="W"),
        Op("asm", None, "w", "body:w", {}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "30 kit with a waiting step": floor(
        FLAT, Op("m", None, gives={"k": 1}), Op("w", None, "m", "k", {}, {"mb": 1, "mh": 2}, "W"),
        cut("cb", "body", "w", "mb"), cut("ch", "handle", "w", "mh"), Op("e", "handle", "ch", "handle"),
        Op("asm", None, "cb e", "body", {"handle:e": 2}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "31 leather and hardware checked separately": floor(
        {"body": ("root", 1), "zip": ("root", 1)}, Op("l", None, gives={"mb": 1}),
        Op("h", None, gives={"mz": 1}),
        cut("cb", "body", "l", "mb"), cut("z", "zip", "h", "mz"),
        Op("asm", None, "cb z", "body", {"zip": 1}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "32 check of the set, then assembly": floor(
        FLAT, Op("m", None, gives={"mb": 1, "mh": 2}), cut("cb", "body", "m", "mb"),
        cut("ch", "handle", "m", "mh"),
        Op("chk", None, "cb ch", "", {"body": 1, "handle": 2}, {"set": 1}), Op("asm", None, "chk", "set",
        {}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "33 two sub-assemblies without a part": floor(
        FLAT, Op("m", None, gives={"mb": 1, "ml": 1, "mh": 2}), cut("cb", "body", "m", "mb"),
        cut("cl", "lining", "m", "ml"), cut("ch", "handle", "m", "mh"),
        Op("glue", None, "cb cl", "body", {"lining": 1}, {"bl": 1}), Op("join", None, "ch", "",
        {"handle": 2}, {"hs": 1}),
        Op("asm", None, "glue join", "bl", {"hs": 1}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "34 paint and stamp of the body without a part": floor(
        FLAT, cut("cb", "body"), cut("cl", "lining"), Op("p", None, "cb", "body"),
        Op("s", None, "cb", "body"),
        Op("asm", None, "p s cl", "body:p,s", {"lining": 1}, {"bag": 1}), *tail("asm", "bag"),
    ),
    "35 check of the set, then work on its parts": floor(
        FLAT, cut("cb", "body"), cut("ch", "handle"),
        Op("chk", None, "cb ch", "", {"body": 1, "handle": 2}, {"b2": 1, "h2": 2}),
        Op("eb", "body", "chk", "b2"),
        Op("eh", "handle", "chk", "h2"), Op("asm", None, "eb eh", "b2:eb", {"h2:eh": 2}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "36 assembly without a part, then zip and lining": floor(
        FLAT, Op("m", None, gives={"mb": 1}), cut("cb", "body", "m", "mb"), Op("asm", None, "cb", "body",
        {}, {"bag": 1}),
        Op("z", "zip", "asm", "bag"), Op("t", "lining", "asm", "bag"), Op("c", None, "z t", "bag:z,t"),
        *tail("c", "bag:c"),
    ),
    "38 zip and lining fixed on the cut body": floor(
        FLAT, cut("cb", "body"), Op("z", "zip", "cb", "body"), Op("t", "lining", "cb", "body"),
        Op("c", None, "z t", "body:z,t", {}, {"bag": 1}), *tail("c", "bag"),
    ),
    "39 assembly exists, fixing names the body": fixed(_CORPUS, *_CUTS),
    "40 fixing names the assembly": fixed(_CORPUS, *_CUTS, fix="corpus"),
    # own additions: the start *made* the body and says nothing about it
    "41 body cut without a part, zip and lining fixed on it": floor(
        FLAT, cut("cb", None, gives="body"), Op("z", "zip", "cb", "body"), Op("t", "lining", "cb", "body"),
        Op("c", "root", "z t", "body:z,t", {}, {"bag": 1}), *tail("c", "bag"),
    ),
    "42 body cut and turned without a part, then the same": floor(
        FLAT, cut("cb", None, gives="body"), Op("turn", None, "cb", "body"),
        Op("z", "zip", "turn", "body:turn"),
        Op("t", "lining", "turn", "body:turn"), Op("c", None, "z t", "body:z,t", {}, {"bag": 1}),
        *tail("c", "bag"),
    ),
    # what engineering writes instead of the refused 23, 26 and 35
    "23 corrected, the strip is material and names no part": floor(
        FLAT, Op("st", None, gives={"mb": 1, "mh": 2}), cut("cb", "body", "st", "mb"),
        cut("ch", "handle", "st", "mh"), Op("asm", None, "cb ch", "body", {"handle": 2}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "26 corrected, the assembly is named": floor(
        {"corpus": ("root", 1), "body": ("corpus", 1), "handle": ("corpus", 2)}, cut("cb", "body"),
        cut("ch", "handle"), Op("fix", "corpus", "cb ch", "body", {"handle": 2}),
        Op("eh", "corpus", "fix", "body:fix"), Op("asm", None, "eh", "body:eh", {}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "35 corrected, one check per part": floor(
        FLAT, cut("cb", "body"), cut("ch", "handle"), Op("kb", "body", "cb", "body"),
        Op("kh", "handle", "ch", "handle"), Op("eb", "body", "kb", "body:kb"),
        Op("eh", "handle", "kh", "handle:kh"),
        Op("asm", None, "eb eh", "body:eb", {"handle:eh": 2}, {"bag": 1}), *tail("asm", "bag"),
    ),
}  # fmt: skip
ROUTES["37 the same, assembly names the product"] = ROUTES[
    "36 assembly without a part, then zip and lining"
].named(asm="root")


# Round 3 (REV-0951): a body that comes in ready made. Nothing is cut at the check, and still both work on it.
BL: Bom = {"body": ("root", 1), "lining": ("root", 1)}
BLZ: Bom = {**BL, "zip": ("root", 1)}


def on_a_ready_body(bom: Bom, *work: Op, check: str | None = None) -> Shopfloor:
    chk = Op("chk", check, gives={"body": 1, **{f"m{n[0]}": 1 for n in bom if n != "body"}})
    done = ",".join(o.id for o in work)
    ends = " ".join(o.id for o in work if not any(o.id in x.preds.split() for x in work))
    asm = Op("asm", None, ends, f"body:{done}", {}, {"bag": 1})
    return floor(bom, chk, *work, asm, *tail("asm", "bag"))


READY: dict[str, Shopfloor] = {
    "50 edge paint and lining on a ready-made body": on_a_ready_body(
        BL, Op("pb", "body", "chk", "body"), Op("gl", "lining", "chk", "body", {"ml": 1})
    ),
    "51 zip then paint, lining in parallel": on_a_ready_body(
        BLZ, Op("fz", "zip", "chk", "body", {"mz": 1}), Op("pb", "body", "fz", "body:fz"),
        Op("gl", "lining", "chk", "body", {"ml": 1}),
    ),
    "52 zip and lining, nobody names the body": on_a_ready_body(
        BLZ, Op("fz", "zip", "chk", "body", {"mz": 1}), Op("gl", "lining", "chk", "body", {"ml": 1})
    ),
    "53 two starts on one ready-made body": replace(
        floor(
            BL, Op("pb", "body", "", "body"), Op("gl", "lining", "", "body"),
            Op("asm", None, "pb gl", "body:pb,gl", {}, {"bag": 1}), *tail("asm", "bag"),
        ),
        stock={"body": 1},
    ),
    "58 PCK-010 receives a ready-made body and material": floor(
        {"body": ("root", 1), "slot": ("root", 4)}, Op("PCK-010", None, gives={"body": 1, "ms": 4}),
        cut("PCK-020-slot", "slot", "PCK-010", "ms"), Op("PCK-040", "body", "PCK-010", "body"),
        Op("PCK-030", None, "PCK-010 PCK-020-slot", "body", {"slot": 4}),
        Op("PCK-050", None, "PCK-030 PCK-040", "body:PCK-030,PCK-040", {}, {"wallet": 1}),
        *tail("PCK-050", "wallet"),
    ),
}  # fmt: skip
SEPARATE: dict[str, Shopfloor] = {
    "54 common cutting of two parts, then work on each": floor(
        BL, Op("cut", None, gives={"body": 1, "lin": 1}), Op("pb", "body", "cut", "body"),
        Op("gl", "lining", "cut", "lin"), Op("asm", None, "pb gl", "body:pb", {"lin:gl": 1}, {"bag": 1}),
        *tail("asm", "bag"),
    ),
    "56 shoe with upper, lining and sole, two groups on the shoe": floor(
        {"shoe": ("root", 2), "up": ("shoe", 2), "li": ("shoe", 2), "so": ("shoe", 2)},
        Op("ctl", None, gives={"mu": 2, "ml": 2, "ms": 2}), cut("u", "up", "ctl", "mu"),
        cut("l", "li", "ctl", "ml"), cut("s", "so", "ctl", "ms"), Op("st", "shoe", "u l", "up", {"li": 1}),
        Op("dr", None, "st", "up:st", flags="W"), Op("a", "shoe", "dr s", "up:dr", {"so": 1}),
        Op("e", "shoe", "a", "up:a"), Op("f", "so", "a", "up:a"),
        Op("pr", None, "e f", "", {"up:e,f": 2}, {"pair": 1}), *tail("pr", "pair"), uom="PAIR",
    ),
    "57 bag with a pocket of two zips": floor(
        {"pocket": ("root", 1), "front": ("pocket", 1), "pz": ("pocket", 2), "body": ("root", 1)},
        Op("m", None, gives={"mf": 1, "mz": 2, "mb": 1}), cut("f", "front", "m", "mf"),
        cut("z", "pz", "m", "mz"), cut("b", "body", "m", "mb"),
        Op("s", "pocket", "f z", "front", {"pz": 2}), Op("t", "front", "s", "front:s"),
        Op("o", "pocket", "s", "front:s"), Op("fix", "body", "t o b", "body", {"front:t,o": 1}),
        Op("p", "body", "fix", "body:fix"), Op("q", "front", "fix", "body:fix"),
        Op("asm", None, "p q", "body:p,q", {}, {"bag": 1}), *tail("asm", "bag"),
    ),
}  # fmt: skip


# ---------------------------------------------------------------------------- the families of handoff TC/01
# 01_FAMILY_ROUTES_FA.md: the operations are those of the document; parts and quantities are SYNTHETIC.
KIT = {"mb": 1, "mh": 2, "mf": 1}


def bag(first: tuple[Op, ...]) -> Shopfloor:
    kit = first[-1].id
    return floor(
        {"body": ("root", 1), "handle": ("root", 2), "pocket": ("root", 1), "front": ("pocket", 1),
         "zip": ("pocket", 1)},
        *first, cut("BAG-030-body", "body", kit, "mb"), cut("BAG-030-handle", "handle", kit, "mh"),
        cut("BAG-030-front", "front", kit, "mf"), cut("BAG-060-zip", "zip", "BAG-010", "mz"),
        Op("BAG-040", "body", "BAG-030-body", "body", flags="O"),
        Op("BAG-050", "body", "BAG-040", "body:BAG-040"),
        Op("BAG-050-w", None, "BAG-050", "body:BAG-050", flags="W"),
        Op("BAG-050-handle", "handle", "BAG-030-handle", "handle"),
        Op("BAG-050-handle-w", None, "BAG-050-handle", "handle:BAG-050-handle", flags="W"),
        Op("BAG-060", "pocket", "BAG-030-front BAG-060-zip", "front", {"zip": 1}, {"pocket": 1}),
        Op("BAG-070", None, "BAG-050-w BAG-050-handle-w BAG-060", "body:BAG-050-w",
           {"handle:BAG-050-handle-w": 2, "pocket": 1}, {"bag": 1}),
        Op("BAG-080", None, "BAG-070", "bag", {}, {"okbag": 1}, "G"),
        Op("BAG-090", None, "BAG-080", "okbag", {}, {"fg": 1}),
    )  # fmt: skip


POCKET = floor(
    {"body": ("root", 1), "panel": ("root", 1), "slot": ("panel", 4), "lining": ("panel", 1)},
    Op("PCK-010", None, gives={"mb": 1, "ms": 4, "ml": 1}), cut("PCK-020-body", "body", "PCK-010", "mb"),
    cut("PCK-020-slot", "slot", "PCK-010", "ms"), cut("PCK-020-lining", "lining", "PCK-010", "ml"),
    Op("PCK-030", "panel", "PCK-020-slot PCK-020-lining", "lining", {"slot": 4}, {"panel": 1}),
    Op("PCK-030-stamp", "body", "PCK-020-body", "body"),  # stamp and edge paint of one body in any order
    Op("PCK-040", "body", "PCK-020-body", "body", flags="O"),
    Op("PCK-040-w", None, "PCK-040", "body:PCK-040", flags="W"),
    Op("PCK-045", "body", "PCK-040-w PCK-030-stamp", "body:PCK-040-w,PCK-030-stamp"),
    Op("PCK-050", None, "PCK-030 PCK-045", "body:PCK-045", {"panel": 1}, {"wallet": 1}),
    Op("PCK-060", None, "PCK-050", "wallet", {}, {"okw": 1}, "G"),
    Op("PCK-070", None, "PCK-060", "okw", {}, {"fg": 1}),
)  # fmt: skip
STRAP = floor(
    {"strap": ("root", 1), "loop": ("root", 2)}, Op("BLT-010", None, gives={"ms": 1, "mk": 2}),
    cut("BLT-020", "strap", "BLT-010", "ms"), cut("BLT-020-loop", "loop", "BLT-010", "mk"),
    Op("BLT-030-1", "strap", "BLT-020", "strap"),
    Op("BLT-030-1-w", None, "BLT-030-1", "strap:BLT-030-1", flags="W"),
    Op("BLT-030-2", "strap", "BLT-030-1-w", "strap:BLT-030-1-w"),
    Op("BLT-030-2-w", None, "BLT-030-2", "strap:BLT-030-2", flags="W"),
    Op("BLT-040", "loop", "BLT-020-loop", "loop", flags="O"),
    Op("BLT-050", None, "BLT-030-2-w BLT-040", "strap:BLT-030-2-w", {"loop:BLT-040": 2}, {"belt": 1}),
    Op("BLT-060", None, "BLT-050", "belt", {}, {"okbelt": 1}, "G"),
    Op("BLT-070", None, "BLT-060", "okbelt", {}, {"fg": 1}),
)  # fmt: skip
SHOE = floor(
    {"shoe": ("root", 2), "sole": ("shoe", 2), "upper": ("shoe", 2), "leather": ("upper", 2),
     "lining": ("upper", 2)},
    Op("SHOE-010", None, gives={"mu": 2, "ml": 2, "ms": 2}),
    cut("SHOE-020-upper", "leather", "SHOE-010", "mu"), cut("SHOE-020-lining", "lining", "SHOE-010", "ml"),
    cut("SHOE-020-sole", "sole", "SHOE-010", "ms"),
    Op("SHOE-030", "leather", "SHOE-020-upper", "leather", flags="O"),
    Op("SHOE-040", "upper", "SHOE-030 SHOE-020-lining", "leather:SHOE-030", {"lining": 1}, {"upper": 1}),
    Op("SHOE-050", "upper", "SHOE-040", "upper"), Op("SHOE-060-prep", "sole", "SHOE-020-sole", "sole"),
    Op("SHOE-060-prep-w", None, "SHOE-060-prep", "sole:SHOE-060-prep", flags="W"),
    Op("SHOE-060", "shoe", "SHOE-050 SHOE-060-prep-w", "upper:SHOE-050", {"sole:SHOE-060-prep-w": 1},
       {"shoe": 1}),
    Op("SHOE-060-w", None, "SHOE-060", "shoe", flags="W"),
    Op("SHOE-070", None, "SHOE-060-w", "", {"shoe:SHOE-060-w": 2}, {"pair": 1}),
    Op("SHOE-080", None, "SHOE-070", "pair", {}, {"okpair": 1}, "G"),
    Op("SHOE-090", None, "SHOE-080", "okpair", {}, {"fg": 1}), uom="PAIR",
)  # fmt: skip
FULL_BAG = bag((Op("BAG-010", None, gives={"kit": 1, "mz": 1}),
                Op("BAG-020", None, "BAG-010", "kit", {}, KIT, "O")))  # fmt: skip


def in_line(whole: Shopfloor, steps: str, optional: str) -> Shopfloor:
    """One operation after the other and no part written."""
    line, ops = steps.split(), []
    for o, before in zip(line, ["", *line], strict=False):
        flags = "G" if o == line[-2] else "O" * (o in optional.split())
        ops.append(
            Op(o, None, before, f"it:{before}" if before else "", {}, {} if before else {"it": 1}, flags)
        )
    return replace(whole, ops=tuple(ops))


BAG_LINE = in_line(
    FULL_BAG,
    "BAG-010 BAG-020 BAG-030 BAG-040 BAG-050 BAG-060 BAG-070 BAG-080 BAG-090",
    "BAG-020 BAG-040",
)
POCKET_LINE = in_line(POCKET, "PCK-010 PCK-020 PCK-030 PCK-040 PCK-050 PCK-060 PCK-070", "PCK-040")
BELT_LINE = in_line(STRAP, "BLT-010 BLT-020 BLT-030 BLT-040 BLT-050 BLT-060 BLT-070", "BLT-040")
SHOE_LINE = in_line(
    SHOE,
    "SHOE-010 SHOE-020 SHOE-030 SHOE-040 SHOE-050 SHOE-060 SHOE-070 SHOE-080 SHOE-090",
    "SHOE-030",
)
# with the optional steps, and without them
FAMILIES: dict[str, tuple[Shopfloor, Shopfloor]] = {
    "BAG parallel": (FULL_BAG, bag((Op("BAG-010", None, gives={**KIT, "mz": 1}),)).without("BAG-040")),
    "POCKET parallel": (POCKET, POCKET.without("PCK-040")),
    "BELT parallel": (STRAP, STRAP.without("BLT-040")),
    "SHOE parallel": (SHOE, SHOE.without("SHOE-030")),
    "BAG line": (BAG_LINE, BAG_LINE.without("BAG-020", "BAG-040")),
    "POCKET line": (POCKET_LINE, POCKET_LINE.without("PCK-040")),
    "BELT line": (BELT_LINE, BELT_LINE.without("BLT-040")),
    "SHOE line": (SHOE_LINE, SHOE_LINE.without("SHOE-030")),
}


# ------------------------------------------------------------------------------- random physical processes
@dataclass
class _Line:
    """An object on its way: how many per product, what is in it, which operations worked on it last."""

    kind: str
    q: int
    parts: frozenset[str]
    ends: tuple[str, ...]
    raw: bool = False  # material out of a kit
    known: str | None = None  # the part the last operation named

    @property
    def spec(self) -> str:
        return self.kind if self.raw or not self.ends else f"{self.kind}:{','.join(self.ends)}"


def random_floor(r: random.Random) -> Shopfloor:
    """First the process, then what an engineer might write about it: the right part, another part in the same
    object, its assembly, or nothing."""
    names = [f"p{i}" for i in range(r.randint(2, 4))]
    qty = {n: r.choice([1, 1, 1, 2]) for n in names}
    bom: dict[str, tuple[str, int]] = {n: ("root", qty[n]) for n in names}
    if r.random() < 0.5:
        inside = r.sample(names, 2)
        q = 1 if any(qty[n] == 1 for n in inside) else 2
        bom["block"] = ("root", q)
        bom.update({n: ("block", qty[n]) for n in inside})
    in_block = frozenset(n for n in names if bom[n][0] == "block")
    ops: list[Op] = []
    silent = r.choice([0.0, 0.1, 0.3])  # how often the engineer writes nothing

    def new(
        part: str | None, line_ends: Sequence[str], hand: str = "", flags: str = "", **more: Mapping[str, int]
    ) -> str:
        name = f"o{len(ops)}"
        ops.append(
            Op(name, part, " ".join(line_ends), hand, more.get("uses", {}), more.get("gives", {}), flags)
        )
        return name

    def write(q: int, parts: frozenset[str], extra: str | None = None) -> str | None:
        """A name whose quantity is the number of objects; nothing is possible only for one per product."""
        fits = [n for n in (*parts, *([extra] if extra else [])) if qty[n] == q]
        if in_block and in_block <= parts and bom["block"][1] == q:
            fits += ["block"] * 2
        if not fits:
            return None
        return None if q == 1 and r.random() < silent else r.choice(sorted(fits))

    lines: list[_Line] = []
    todo = list(names)
    start = r.random()
    if start < 0.5:  # a kit: material for some or all parts
        some = r.sample(todo, r.randint(1, len(todo)))
        k = new(None, (), gives={"k": 1})
        k = new(None, (k,), "k", gives={f"raw-{n}": qty[n] for n in some})
        lines += [_Line(f"raw-{n}", qty[n], frozenset({n}), (k,), raw=True) for n in some]
        todo = [n for n in todo if n not in some]
    elif start < 0.7 and qty[names[0]] == 1:  # the start makes the first part and writes nothing about it
        first = new(None, (), gives={"t0": 1})
        lines.append(_Line("t0", 1, frozenset({names[0]}), (first,)))
        todo = todo[1:]
    late = {n for n in todo if len(todo) > 1 and qty[n] == 1 and r.random() < 0.3}  # fixed on without a cut
    if not lines and set(todo) == late:
        late.pop()
    for n in [x for x in todo if x not in late]:
        o = new(n, (), gives={f"c-{n}": 1})
        lines.append(_Line(f"c-{n}", qty[n], frozenset({n}), (o,), known=n))
    # An operation that makes a part and does not say so. Either nobody names that part later, or somebody
    # does and the engine takes the operation for a kit; an honest person does not confirm separate pieces.
    secret = r.random() < 0.5
    hidden = {names[0]} if secret and start >= 0.5 and names[0] not in todo else set()
    for i, line in enumerate(lines):
        if line.raw:
            (n,) = line.parts
            o = new(
                n if qty[n] > 1 or r.random() >= silent else None, line.ends, line.kind, gives={f"c-{n}": 1}
            )
            hidden |= {n} if secret and ops[-1].part is None else set()
            lines[i] = _Line(f"c-{n}", qty[n], line.parts, (o,), known=ops[-1].part)

    def work(line: _Line) -> _Line:
        seen = line.parts - hidden
        x = r.random()
        if x < 0.2 and len(line.ends) == 1 and (line.q == 1 or line.known):
            o = new(None, line.ends, line.spec, "W")
            return replace(line, ends=(o,))
        guest = next(iter(sorted(late)), None) if x < 0.45 and line.q == 1 else None
        if x < 0.6:
            branches = []
            for _ in range(r.choice([2, 2, 3])):
                add = guest
                if guest:
                    late.discard(guest)
                    guest = next(iter(sorted(late)), None)
                part = add or (None if line.parts & hidden and r.random() < 0.7 else write(line.q, seen))
                if part in hidden or (part is None and line.q > 1):
                    part = None if line.q == 1 else write(line.q, seen)
                chain = new(part, line.ends, line.spec)
                if add:
                    line = replace(line, parts=line.parts | {add})
                if r.random() < 0.3:
                    chain = new(write(line.q, seen), (chain,), f"{line.kind}:{chain}")
                branches.append(chain)
            return replace(line, ends=tuple(branches), known=None)
        part = write(line.q, seen)
        o = new(part, line.ends, line.spec)
        return replace(line, ends=(o,), known=part)

    def join(host: _Line, guests: list[_Line], part: str | None) -> _Line:
        ends = tuple(e for x in (host, *guests) for e in x.ends)
        o = new(part, ends, host.spec, uses={g.spec: g.q // host.q for g in guests})
        parts = frozenset().union(host.parts, *(g.parts for g in guests))
        return _Line(host.kind, host.q, parts, (o,), known=part)

    for _ in range(r.randint(1, 5)):
        i = r.randrange(len(lines))
        pairs = [(a, b) for a in lines for b in lines if a is not b and b.q % a.q == 0]
        if r.random() < 0.4 and len(lines) > 1 and pairs:
            a, b = r.choice(pairs)
            parts = a.parts | b.parts
            lines = [x for x in lines if x is not a and x is not b]
            lines.append(join(a, [b], write(a.q, parts - hidden)))
        else:
            lines[i] = work(lines[i])
    ends = tuple(e for x in lines for e in x.ends)
    end = new(r.choice([None, None, "root"]), ends, uses={x.spec: x.q for x in lines}, gives={"bag": 1})
    bag = _Line("bag", 1, frozenset(names) - hidden, (end,))
    for _ in range(r.randint(0, 2)):
        bag = work(replace(bag, known=None))
    gate = new(None, bag.ends, bag.spec, "G", gives={"okbag": 1})
    new(None, (gate,), "okbag", gives={"fg": 1})
    return Shopfloor(bom, tuple(ops))


def random_process(r: random.Random, ready: str = "") -> Shopfloor:
    """The reviewer's generator of round 3 (REV-0951): material, joins, parallel work with material coming in,
    an assembly in the BOM, a part nobody works on. ``ready``: ``"kit"`` = the first part leaves the common
    start ready made and is worked on at once; ``"stock"`` = nothing comes before it, every start takes it."""
    names = ["pa", "pb", "pc", "pd"][: r.randint(2, 4)]
    qty = {n: 2 if n != "pa" and r.random() < 0.3 else 1 for n in names}
    bom: dict[str, tuple[str, int]] = {}
    block = len(names) > 2 and r.random() < 0.35
    if block:
        qty["pb"] = 1
        bom["block"] = ("root", 1)
    bom.update({n: ("block" if block and n in ("pa", "pb") else "root", qty[n]) for n in names})
    if r.random() < 0.25:
        bom["bought"] = ("root", 1)
    ops: list[Op] = []

    def new(part: str | None, preds: Sequence[str], hand: str, **more: Mapping[str, int]) -> str:
        name = f"o{len(ops):02}"
        line = " ".join(dict.fromkeys(preds))
        ops.append(Op(name, part, line, hand, more.get("uses", {}), more.get("gives", {})))
        return name

    @dataclass
    class Object:
        kind: str
        q: int
        held: list[str]
        ends: list[str]
        done: list[str] = field(default_factory=list)

        @property
        def spec(self) -> str:
            return f"{self.kind}:{','.join(self.done)}"

        def name(self) -> str | None:
            x = r.random()
            if self.q > 1:
                return self.held[0]
            if x < 0.15:
                return None
            if block and {"pa", "pb"} <= set(self.held) and x < 0.5:
                return "block"
            return r.choice([h for h in self.held if qty[h] == 1] or [None])

    start: list[str] = []
    if ready != "stock":
        first = [new(None, (), "", gives={"k": 1})] if r.random() < 0.3 else []
        out = {("c-" if ready and n == "pa" else "raw-") + n: qty[n] for n in names}
        start = [new(None, first, "k" if first else "", gives=out)]
    objects = []
    for n in names:
        if ready and n == "pa":
            objects.append(Object(f"c-{n}", 1, [n], list(start)))
        else:
            made = new(n, start, f"raw-{n}" if start else "", gives={f"c-{n}": 1})
            objects.append(Object(f"c-{n}", qty[n], [n], [made]))
    for _ in range(r.randint(1, 5)):
        x, todo = r.choice(objects), r.random()
        if todo < 0.3:
            o = new(x.name(), x.ends, x.spec)
            x.done.append(o)
            x.ends = [o]
        elif todo < 0.7:
            free = [t for t in objects if t is not x] if len(objects) > 2 and x.q == 1 else []
            both, held = [], []
            for _ in range(2):
                part, uses, ends = x.name(), {}, list(x.ends)
                if free and r.random() < 0.4:
                    t = free.pop(r.randrange(len(free)))
                    objects.remove(t)
                    uses, ends = {t.spec: t.q}, [*ends, *t.ends]
                    held += t.held
                    part = r.choice([*(h for h in x.held + t.held if qty[h] == 1), None])
                    free = free if len(objects) > 2 else []
                both.append(new(part, ends, x.spec, uses=uses))
            x.done += both
            x.held += held
            x.ends = both
        elif len(objects) > 1 and x.q == 1:
            t = r.choice([t for t in objects if t is not x])
            objects.remove(t)
            x.held += t.held
            o = new(x.name(), [*x.ends, *t.ends], x.spec, uses={t.spec: t.q})
            x.done.append(o)
            x.ends = [o]
    host = next(x for x in objects if x.q == 1)
    rest = [x for x in objects if x is not host]
    ends = [*host.ends, *(e for x in rest for e in x.ends)]
    end = new(None, ends, host.spec, uses={x.spec: x.q for x in rest}, gives={"bag": 1})
    return Shopfloor(bom, (*ops, *tail(end, "bag")), stock={"c-pa": 1} if ready == "stock" else {})
