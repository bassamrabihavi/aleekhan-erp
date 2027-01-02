"""PHASE_09 / 09.6 (WORK-AHEAD): the serial and its order show the delivery (reversible).
TEMPORARY NAME, see ``0900_phase09_dispatch_core``. DEC-020, DEC-127, DEC-128; C9-6, C9-7, C9-8, C9-14;
docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 35.

The quantities of ``phase09_serial_facts`` are the only truth. ``phase09_delivery_status`` (serial) and
``phase09_order_delivery`` (order) say what follows from them, and every guard below compares with these two:

1. ``identity_serial_guard`` (text of 0701): the steps IN_PRODUCTION -> PARTIALLY_DELIVERED, IN_PRODUCTION /
   PARTIALLY_DELIVERED -> DELIVERED -> CLOSED and CLOSED -> PARTIALLY_DELIVERED, each only while it is true. As with the start
   of the production (0701) the guard knows facts, not callers: whoever writes, no wrong state can be written.
2. ``commercial_order_guard`` (text of 0023): RELEASED_TO_PLAN -> PARTIAL_FULFILLED <-> FULFILLED, each only while it is true,
   without a new order version. A PARTIAL_FULFILLED order may be held; what a held order returns to does not change.
3. ``commercial_line_guard`` (0020) and ``commercial_change_request_guard`` (0025): the quantity of a PARTIALLY_DELIVERED serial of a
   PARTIAL_FULFILLED order may be lowered, never below what has left (C9-8). Everything else stays frozen after the release.
   A request that was open when the order became FULFILLED is not approved any more, and an approved one may be withdrawn (REV-1943).
4. At the COMMIT the other way round (``phase09_check_serial``, ``phase09_check_order``): goods that left, came back or
   are owed again without the step of the serial and the order are refused, also after a changed quantity or a resumed hold.
5. The orders of a shipment are locked before their lines and not only shared (``phase09_lock_order_lines``,
   ``phase09_lock_shipment_facts``): two commands on two lines of one order would otherwise both wait to change it.
6. ``planning_demand_v`` (0047): also the lines of PARTIAL_FULFILLED orders, with the quantity that is still owed.
7. ``phase06_separation_guard`` (0052): material is also issued for a PARTIALLY_DELIVERED serial, whose rest or replacement is
   still made (C9-7).

Forward also brings the departures along that are older than this migration (``bring_along``, REV-1944): serials, their orders and
what a held order returns to. No audit row and no event is written for it; this migration is the record.

Reverse: every text as it was, byte for byte. **Refused** (``PHASE09_ROLLBACK_REFUSED``) while a serial or an order is in a delivery state.
Frozen data: this file must not import application code (only the frozen texts of earlier migrations).
"""

import re
from importlib import import_module
from typing import Any

from django.db import migrations, models
from django.db.models.functions import Length
from django.db.models.lookups import GreaterThanOrEqual


def _m(name: str) -> Any:
    return import_module(f"platform_core.migrations.{name}")


_p02 = _m("0020_phase02_db_guards")
_orders = _m("0023_phase02_engine")
_requests = _m("0025_phase02_api_numbers")
_p05 = _m("0047_phase05_db_guards")
_p06 = _m("0052_phase06_db_guards")
_p07 = _m("0701_phase07_db_guards")
_delivery = _m("0907_phase09_delivery_guards")


def _text(sql: str, name: str) -> str:
    """The frozen text of one function, as CREATE OR REPLACE."""
    found = re.search(rf"CREATE (?:OR REPLACE )?(FUNCTION {name}\(.*?\n\$fn\$;)", sql, re.DOTALL)
    if found is None:
        raise RuntimeError(f"{name} is not in its migration")
    return "CREATE OR REPLACE " + found[1]


# function -> its text before this migration
BEFORE: dict[str, str] = {
    "identity_serial_guard": _text(_p07.SERIAL_FWD, "identity_serial_guard"),
    "commercial_order_guard": _text(_orders.ORDER_GUARD_FORWARD, "commercial_order_guard"),
    "commercial_line_guard": _text(_p02.GUARDS_SQL, "commercial_line_guard"),
    "commercial_change_request_guard": _text(_requests.CR_GUARD_FORWARD, "commercial_change_request_guard"),
    "phase06_separation_guard": _text(_p06.FUNCTIONS_SQL, "phase06_separation_guard"),
    "phase09_lock_order_lines": _text(_delivery.FUNCTIONS_SQL, "phase09_lock_order_lines"),
    "phase09_lock_shipment_facts": _text(_delivery.FUNCTIONS_SQL, "phase09_lock_shipment_facts"),
    "phase09_check_serial": _text(_delivery.FUNCTIONS_SQL, "phase09_check_serial"),
}
_RELEASED = "released := ord.status = 'RELEASED_TO_PLAN' OR (ord.status = 'ON_HOLD' AND ord.status_before_hold = 'RELEASED_TO_PLAN');"
_RELEASED_NOW = (
    "released := ord.status IN ('RELEASED_TO_PLAN', 'PARTIAL_FULFILLED', 'FULFILLED')\n"
    "        OR (ord.status = 'ON_HOLD' AND ord.status_before_hold IN ('RELEASED_TO_PLAN', 'PARTIAL_FULFILLED'));"
)
# function -> the places that change; every other rule stays word for word
CHANGES: dict[str, tuple[tuple[str, str], ...]] = {
    "identity_serial_guard": (
        (
            "NOT (OLD.status = 'ALLOCATED' AND NEW.status = 'CANCELLED')\n",
            """NOT (OLD.status = 'ALLOCATED' AND NEW.status = 'CANCELLED')
        -- 09.6: the delivery, and only as its quantities say; DELIVERED is only passed (DEC-020)
        AND NOT ((OLD.status, NEW.status) IN (('IN_PRODUCTION', 'PARTIALLY_DELIVERED'), ('IN_PRODUCTION', 'DELIVERED'),
                                              ('PARTIALLY_DELIVERED', 'DELIVERED'), ('DELIVERED', 'CLOSED'), ('CLOSED', 'PARTIALLY_DELIVERED'))
                 AND coalesce(public.phase09_delivery_status(NEW.id) = CASE NEW.status WHEN 'DELIVERED' THEN 'CLOSED' ELSE NEW.status END, false))
""",
        ),
    ),
    "commercial_order_guard": (
        (
            "(OLD.status IN ('CONFIRMED', 'RELEASED_TO_PLAN') AND NEW.status = 'ON_HOLD'",
            "(OLD.status IN ('CONFIRMED', 'RELEASED_TO_PLAN', 'PARTIAL_FULFILLED') AND NEW.status = 'ON_HOLD'",
        ),
        (
            "            OR (OLD.status = 'ON_HOLD' AND NEW.status = OLD.status_before_hold AND step = 1)\n",
            """            OR (OLD.status = 'ON_HOLD' AND NEW.status = OLD.status_before_hold AND step = 1)
            -- 09.6: what the serials of the order say (C9-14); no change of the order, so no new version
            OR ((OLD.status, NEW.status) IN (('RELEASED_TO_PLAN', 'PARTIAL_FULFILLED'), ('RELEASED_TO_PLAN', 'FULFILLED'),
                                             ('PARTIAL_FULFILLED', 'FULFILLED'), ('FULFILLED', 'PARTIAL_FULFILLED'))
                AND step = 0 AND NEW.status = public.phase09_order_delivery(NEW.id))
""",
        ),
        (
            "    o := to_jsonb(OLD);\n",
            """    IF OLD.status = 'ON_HOLD' AND NEW.status = 'ON_HOLD' AND NEW.status_before_hold IS DISTINCT FROM OLD.status_before_hold THEN
        RAISE EXCEPTION 'ck_commercial_order_held_state_kept: a held order returns to the state it was held in'
            USING ERRCODE = 'restrict_violation';
    END IF;
    o := to_jsonb(OLD);
""",
        ),
    ),
    "commercial_line_guard": (
        (_RELEASED, _RELEASED_NOW),
        (
            "    IF released AND NOT (changed_cols <@ ARRAY['requested_due_date', 'order_version']) THEN\n",
            """    -- DEC-128 (a), DEC-127: the serial is partly delivered and gets fewer pieces. The caller holds the order, so nothing
    -- leaves meanwhile
    IF ord.status = 'PARTIAL_FULFILLED' AND NEW.quantity < OLD.quantity AND EXISTS (
        SELECT 1 FROM public.identity_serial WHERE id = NEW.serial_id AND status = 'PARTIALLY_DELIVERED') THEN
        IF NEW.quantity < (SELECT in_transit + delivered FROM public.phase09_serial_facts(NEW.serial_id)) THEN
            RAISE EXCEPTION 'ck_commercial_line_quantity_left: QTY_BELOW_SHIPPED, more pieces than that have left the factory (C9-8)'
                USING ERRCODE = 'check_violation';
        END IF;
        changed_cols := array_remove(changed_cols, 'quantity');
    END IF;
    IF released AND NOT (changed_cols <@ ARRAY['requested_due_date', 'order_version']) THEN
""",
        ),
    ),
    "commercial_change_request_guard": (
        (_RELEASED, _RELEASED_NOW),
        (
            "IF ord.status NOT IN ('CONFIRMED', 'RELEASED_TO_PLAN', 'ON_HOLD') THEN",
            "IF ord.status NOT IN ('CONFIRMED', 'RELEASED_TO_PLAN', 'PARTIAL_FULFILLED', 'ON_HOLD') THEN",
        ),
        (
            "IF released AND NEW.kind NOT IN ('DUE_DATE_CHANGE', 'HOLD', 'RESUME') THEN",
            "IF released AND NEW.kind NOT IN ('DUE_DATE_CHANGE', 'HOLD', 'RESUME')\n"
            "           AND NOT (NEW.kind = 'QTY_CHANGE' AND ord.status = 'PARTIAL_FULFILLED') THEN",
        ),
        (
            "        OR (OLD.status = 'APPROVED' AND NEW.status = 'REJECTED' AND NEW.planning_rejected_by_id IS NOT NULL)) THEN\n",
            """        OR (OLD.status = 'APPROVED' AND NEW.status = 'REJECTED' AND NEW.planning_rejected_by_id IS NOT NULL)
        -- REV-1943: the goods have all left, so nobody can apply it any more
        OR (OLD.status = 'APPROVED' AND NEW.status = 'WITHDRAWN' AND ord.status = 'FULFILLED')) THEN
""",
        ),
        (
            "    IF OLD.status <> 'DRAFT' THEN\n",
            """    IF OLD.status = 'SUBMITTED' AND NEW.status = 'APPROVED' AND ord.status = 'FULFILLED' THEN
        RAISE EXCEPTION 'ck_commercial_cr_order_fulfilled: the goods have all left, a request is only rejected or withdrawn (REV-1943)'
            USING ERRCODE = 'restrict_violation';
    END IF;
    IF OLD.status <> 'DRAFT' THEN
""",
        ),
    ),
    "phase06_separation_guard": (
        (
            "s.status IN ('ALLOCATED', 'IN_PRODUCTION')",
            "s.status IN ('ALLOCATED', 'IN_PRODUCTION', 'PARTIALLY_DELIVERED')",
        ),
    ),
    "phase09_lock_order_lines": (
        (
            "BEGIN\n",
            """BEGIN
    PERFORM 1 FROM public.commercial_customer_order WHERE id IN (
        SELECT o.order_id FROM public.dispatch_shipment_line l JOIN public.commercial_customer_order_line o ON o.id = l.order_line_id
         WHERE l.shipment_id = p_shipment) ORDER BY id FOR NO KEY UPDATE;
""",
        ),
    ),
    "phase09_lock_shipment_facts": (
        (
            """    PERFORM 1 FROM public.commercial_customer_order WHERE id IN (
        SELECT o.order_id FROM public.dispatch_shipment_line l JOIN public.commercial_customer_order_line o ON o.id = l.order_line_id
         WHERE l.shipment_id = p_shipment) ORDER BY id FOR SHARE;
""",
            "",  # phase09_lock_order_lines takes them now
        ),
    ),
    "phase09_check_serial": (
        (
            "            USING ERRCODE = 'check_violation';\n    END IF;\nEND;\n",
            """            USING ERRCODE = 'check_violation';
    END IF;
    IF f.ever_shipped AND public.phase09_delivery_status(p_serial) IS DISTINCT FROM (SELECT status FROM public.identity_serial WHERE id = p_serial) THEN
        RAISE EXCEPTION 'ck_dispatch_serial_status_follows: the status of the serial follows its delivery in the same transaction (DEC-020)'
            USING ERRCODE = 'check_violation';
    END IF;
    PERFORM public.phase09_check_order(order_id) FROM public.commercial_customer_order_line WHERE serial_id = p_serial;
END;
""",
        ),
    ),
}


def _after(name: str) -> str:
    sql = BEFORE[name]
    for old, new in CHANGES[name]:
        if sql.count(old) != 1:
            raise RuntimeError(f"{name} has changed: {old!r}")
        sql = sql.replace(old, new)
    return sql


AFTER: dict[str, str] = {name: _after(name) for name in CHANGES}

FUNCTIONS_SQL = r"""
-- what the quantities say about a serial; NULL = nothing has left yet (INV-09-07, DEC-020)
CREATE FUNCTION phase09_delivery_status(p_serial uuid) RETURNS text
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE WHEN f.ever_shipped AND f.ordered = f.in_transit + f.delivered AND f.open_returns = 0 THEN 'CLOSED'
                WHEN f.ever_shipped THEN 'PARTIALLY_DELIVERED' END
      FROM public.phase09_serial_facts(p_serial) f
$fn$;

-- what the serials of its live lines say about an order; NULL = nothing has left yet. The caller holds the order.
CREATE FUNCTION phase09_order_delivery(p_order uuid) RETURNS text
LANGUAGE sql VOLATILE SET search_path = pg_catalog, pg_temp AS $fn$
    SELECT CASE WHEN bool_and(s.status = 'CLOSED') THEN 'FULFILLED'
                WHEN bool_or(s.status IN ('PARTIALLY_DELIVERED', 'DELIVERED', 'CLOSED')) THEN 'PARTIAL_FULFILLED' END
      FROM public.commercial_customer_order_line l JOIN public.identity_serial s ON s.id = l.serial_id
     WHERE l.order_id = p_order AND l.status = 'CONFIRMED'
$fn$;

-- at COMMIT. A held order keeps its hold and is looked at again when it is resumed.
CREATE FUNCTION phase09_check_order(p_order uuid) RETURNS void
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
DECLARE
    o record;
    says text := public.phase09_order_delivery(p_order);
BEGIN
    SELECT status, status_before_hold INTO o FROM public.commercial_customer_order WHERE id = p_order;
    IF says IS NOT NULL AND o.status <> says AND NOT (o.status = 'ON_HOLD' AND o.status_before_hold = 'PARTIAL_FULFILLED') THEN
        RAISE EXCEPTION 'ck_dispatch_order_status_follows: the order follows the delivery of its serials in the same transaction (C9-14)'
            USING ERRCODE = 'check_violation';
    END IF;
END;
$fn$;

CREATE FUNCTION phase09_delivery_state_follows() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
    IF TG_TABLE_NAME = 'commercial_customer_order' THEN
        PERFORM public.phase09_check_order(NEW.id);
    ELSE
        PERFORM public.phase09_check_serial((to_jsonb(NEW) ->> CASE TG_TABLE_NAME WHEN 'identity_serial' THEN 'id' ELSE 'serial_id' END)::uuid);
    END IF;
    RETURN NULL;
END;
$fn$;
"""

FUNCTIONS_REVERSE_SQL = """
DROP FUNCTION phase09_delivery_state_follows();
DROP FUNCTION phase09_check_order(uuid);
DROP FUNCTION phase09_order_delivery(uuid);
DROP FUNCTION phase09_delivery_status(uuid);
"""

TRIGGERS_SQL = """
CREATE CONSTRAINT TRIGGER trg_dispatch_serial_status_follows AFTER UPDATE ON public.identity_serial
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status IN ('PARTIALLY_DELIVERED', 'DELIVERED', 'CLOSED')) EXECUTE FUNCTION phase09_delivery_state_follows();
CREATE CONSTRAINT TRIGGER trg_dispatch_order_status_follows AFTER UPDATE ON public.commercial_customer_order
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status IN ('RELEASED_TO_PLAN', 'PARTIAL_FULFILLED', 'FULFILLED')) EXECUTE FUNCTION phase09_delivery_state_follows();
CREATE CONSTRAINT TRIGGER trg_dispatch_line_quantity_follows AFTER UPDATE ON public.commercial_customer_order_line
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    WHEN (NEW.serial_id IS NOT NULL AND OLD.quantity IS DISTINCT FROM NEW.quantity) EXECUTE FUNCTION phase09_delivery_state_follows();
"""

TRIGGERS_REVERSE_SQL = """
DROP TRIGGER trg_dispatch_line_quantity_follows ON public.commercial_customer_order_line;
DROP TRIGGER trg_dispatch_order_status_follows ON public.commercial_customer_order;
DROP TRIGGER trg_dispatch_serial_status_follows ON public.identity_serial;
"""


def _view() -> tuple[str, str]:
    """(before, after) of ``planning_demand_v``: the same columns, so readers and grants stay."""
    found = re.search(r"CREATE (VIEW public\.planning_demand_v AS.*?;)", _p05.FUNCTIONS_SQL, re.DOTALL)
    if found is None:
        raise RuntimeError("planning_demand_v is not in 0047")
    before = after = "CREATE OR REPLACE " + found[1]
    for old, new in (
        (
            "l.style_revision_id, l.quantity, l.uom_code,",
            "l.style_revision_id, (l.quantity - gone.qty)::integer AS quantity, l.uom_code,",
        ),
        (
            "  JOIN public.identity_style st ON st.id = l.style_id\n WHERE o.status = 'RELEASED_TO_PLAN' AND l.status = 'CONFIRMED';",
            """  JOIN public.identity_style st ON st.id = l.style_id
 CROSS JOIN LATERAL (SELECT CASE o.status WHEN 'PARTIAL_FULFILLED'
                                 THEN (SELECT f.in_transit + f.delivered FROM public.phase09_serial_facts(l.serial_id) f) ELSE 0 END AS qty) gone
 WHERE o.status IN ('RELEASED_TO_PLAN', 'PARTIAL_FULFILLED') AND l.status = 'CONFIRMED' AND l.quantity > gone.qty;""",
        ),
    ):
        if after.count(old) != 1:
            raise RuntimeError(f"planning_demand_v has changed: {old!r}")
        after = after.replace(old, new)
    return before, after


VIEW_BEFORE, VIEW_AFTER = _view()

HOLDABLE = ("CONFIRMED", "RELEASED_TO_PLAN", "PARTIAL_FULFILLED")
DELIVERY_STATES = (
    ("identity_serial", ("PARTIALLY_DELIVERED", "DELIVERED", "CLOSED")),
    ("commercial_customer_order", ("PARTIAL_FULFILLED", "FULFILLED")),
)


# REV-1944. Every statement asks the quantities, changes only what does not follow them yet and passes the guards.
HELD_ORDERS_SQL = """
UPDATE public.commercial_customer_order o SET status_before_hold = 'PARTIAL_FULFILLED'
 WHERE o.status = 'ON_HOLD' AND o.status_before_hold = 'RELEASED_TO_PLAN' AND public.phase09_order_delivery(o.id) IS NOT NULL;
"""
SERIALS_SQL = """
UPDATE public.identity_serial s SET status = CASE public.phase09_delivery_status(s.id) WHEN 'CLOSED' THEN 'DELIVERED' ELSE 'PARTIALLY_DELIVERED' END
 WHERE s.status = 'IN_PRODUCTION' AND s.id IN (SELECT serial_id FROM public.dispatch_shipment_line)
   AND public.phase09_delivery_status(s.id) IS NOT NULL;
UPDATE public.identity_serial SET status = 'CLOSED' WHERE status = 'DELIVERED';
"""
ORDERS_SQL = """
UPDATE public.commercial_customer_order o SET status = public.phase09_order_delivery(o.id)
 WHERE o.status = 'RELEASED_TO_PLAN' AND public.phase09_order_delivery(o.id) IS NOT NULL;
"""
LEFT_BEHIND_SQL = """
SELECT (SELECT count(*) FROM public.identity_serial s WHERE s.id IN (SELECT serial_id FROM public.dispatch_shipment_line)
           AND public.phase09_delivery_status(s.id) <> s.status)
     + (SELECT count(*) FROM public.commercial_customer_order o
         WHERE public.phase09_order_delivery(o.id) <> CASE o.status WHEN 'ON_HOLD' THEN coalesce(nullif(o.status_before_hold, 'PARTIAL_FULFILLED'),
                                                                                        public.phase09_order_delivery(o.id)) ELSE o.status END)
"""


def bring_along(*statements: str) -> Any:
    def forward(apps: Any, schema_editor: Any) -> None:
        with schema_editor.connection.cursor() as cur:
            for sql in statements:
                cur.execute(sql)
            # nothing may wait on these tables when the next statement changes them
            cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
            cur.execute("SET CONSTRAINTS ALL DEFERRED")

    return forward


def nothing_is_left_behind(apps: Any, schema_editor: Any) -> None:
    """A departure of a serial or an order in an unexpected state stops the migration instead of staying wrong in silence."""
    with schema_editor.connection.cursor() as cur:
        cur.execute(LEFT_BEHIND_SQL)
        found = cur.fetchone()[0]
    if found:
        raise RuntimeError(
            f"PHASE09_DELIVERY_STATUS_UNCLEAR: {found} serials or orders with departures are in no state that can follow them"
        )


def refuse_while_used(apps: Any, schema_editor: Any) -> None:
    """The first step of a rollback: refused while the old guards would not know a state."""
    used = []
    with schema_editor.connection.cursor() as cur:
        for table, states in DELIVERY_STATES:
            held = " OR status_before_hold = 'PARTIAL_FULFILLED'" if table.startswith("commercial") else ""
            cur.execute(
                f"SELECT EXISTS (SELECT 1 FROM public.{table} WHERE status = ANY(%s){held})",  # noqa: S608 - fixed texts
                [list(states)],
            )
            if cur.fetchone()[0]:
                used.append(table)
    if used:
        raise RuntimeError(
            "PHASE09_ROLLBACK_REFUSED: delivery states exist in "
            + ", ".join(used)
            + " (the earlier guards know none of them)"
        )


def _hold_check(states: tuple[str, ...]) -> models.CheckConstraint:
    held = models.Q(
        ("hold_reason__isnull", False),
        ("status", "ON_HOLD"),
        ("status_before_hold__in", states),
        ("status_before_hold__isnull", False),
        GreaterThanOrEqual(Length("hold_reason"), 3),
    )
    running = models.Q(
        models.Q(("status", "ON_HOLD"), _negated=True),
        ("hold_reason__isnull", True),
        ("status_before_hold__isnull", True),
    )
    return models.CheckConstraint(
        condition=models.Q(held, running, _connector="OR"), name="ck_commercial_order_hold_consistent"
    )


ORDER_STATUS = models.CharField(
    choices=[
        ("DRAFT", "Draft (edited directly)"),
        ("VALIDATED", "Validated"),
        ("CONFIRMED", "Confirmed by planning; serials allocated (DEC-006 L-A / DEC-057)"),
        ("RELEASED_TO_PLAN", "Released to planning"),
        ("ON_HOLD", "On hold (single hold state, DEC-059)"),
        ("CANCELLED", "Cancelled"),
        ("PARTIAL_FULFILLED", "Partially fulfilled (some goods have left)"),
        ("FULFILLED", "Fulfilled (the serial of every live line is closed)"),
        ("CLOSED", "Closed (nobody writes it: who closes an order is not decided)"),
    ],
    db_default="DRAFT",
    max_length=20,
)


class Migration(migrations.Migration):
    dependencies = [
        ("platform_core", "0908_phase09_delivery_rollback_guard"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="customerorder", name="ck_commercial_order_hold_consistent"),
        migrations.AddConstraint(model_name="customerorder", constraint=_hold_check(HOLDABLE)),
        # only the texts of the states; nothing in the database
        migrations.AlterField(model_name="customerorder", name="status", field=ORDER_STATUS),
        migrations.RunSQL(sql=FUNCTIONS_SQL, reverse_sql=FUNCTIONS_REVERSE_SQL),
        # the guard of the serial first; the held orders while the old guard of the order is in place: the new one keeps what they return to
        migrations.RunSQL(sql=AFTER["identity_serial_guard"], reverse_sql=BEFORE["identity_serial_guard"]),
        migrations.RunPython(bring_along(SERIALS_SQL, HELD_ORDERS_SQL), migrations.RunPython.noop),
        *(
            migrations.RunSQL(sql=AFTER[name], reverse_sql=BEFORE[name])
            for name in CHANGES
            if name != "identity_serial_guard"
        ),
        migrations.RunPython(bring_along(ORDERS_SQL), migrations.RunPython.noop),
        migrations.RunSQL(sql=VIEW_AFTER, reverse_sql=VIEW_BEFORE),
        migrations.RunSQL(sql=TRIGGERS_SQL, reverse_sql=TRIGGERS_REVERSE_SQL),
        migrations.RunPython(nothing_is_left_behind, refuse_while_used),
    ]
