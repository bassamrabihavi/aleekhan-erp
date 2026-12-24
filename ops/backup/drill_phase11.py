#!/usr/bin/env python3
"""Synthetic PHASE_11 life in a throw-away database, through the engine (PHASE_11 / 11.7).

Used by the backup drill, the rollback rehearsal and the least-privilege check. It refuses any database whose
name is not one of theirs and any environment but ``test``. The gates are opened, and the scripted provider is
used, in **this process only**; nothing is sent anywhere and the reviewed registry of the program is not
changed. «محیط آزمایشی — داده ساختگی»

* ``prepare``  as the administrator of the database: the proposed permission keys (DEC-134 is OPEN, no
  migration creates them), two synthetic roles and the grants of the owner;
* ``seed``     as the login of the application: a rule published and put back by a second person, a layout,
  a field retired by two people, values of class S1 and S2, a simulation run by its command, a question
  answered by its command, a note, a secret of the second factor;
* ``read``     the texts open with the keys of the key directory; ``read --closed``: they do not (no or
  another directory); ``read --gone``: they do not and every list says so, because the key was destroyed;
* ``mfa``      the secret of the second factor opens with the data key; ``mfa --closed``: it does not;
* ``scan``     the plain text of a dump on standard input: no text of a person and no key (data key, key of
  a month) in it, in any spelling; the values of dynamic fields are in it (they are not encrypted, the backup
  must be);
* ``purge``    the retention command, with the clock 91 days ahead, deletes every text that is left;
* ``destroy``  the same command after the month and its 90 days: the key is gone, recorded once.

Prints counts only, never a text and never a key. Usage: python ops/backup/drill_phase11.py <action>
"""

from __future__ import annotations

import base64
import io
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from types import MappingProxyType
from typing import Any
from unittest import mock

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aleekhan.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connection, transaction  # noqa: E402

DATABASES = ("aleekhan_drill_", "test_aleekhan_drill_", "aleekhan_roles_check")
RULE_DECISION = "DEC-999"  # invented
OPENED = ("DEC-138", "DEC-140", "DEC-144", RULE_DECISION)  # OPEN decisions, tried here only
TITLE, QUESTION, ANSWER, NOTE = "drillmarktitle", "drillmarkask", "drillmarkreply", "drillmarknote"
OPEN_VALUE, CLOSED_VALUE = "drillmarkopen", "drillmarkclosed"
MAKER, CHECKER, OWNER = "syn_drill_maker", "syn_drill_checker", "owner_admin"
GRANTS = {
    MAKER: (
        *(
            "platform.rule.read",
            "platform.rule.draft",
            "platform.rule.simulate",
            "platform.config.layout.read",
        ),
        *("platform.config.layout.draft", "platform.config.layout.use", "platform.config.field_value.read"),
        *("platform.config.field_value.update", "platform.config.field.define", "identity.customer.read"),
        *("identity.customer.manage", "commercial.order.read", "ai.assistant.use", "ai.proposal.create"),
    ),
    CHECKER: (
        *(
            "platform.rule.read",
            "platform.rule.approve",
            "platform.rule.publish",
            "platform.config.layout.read",
        ),
        *(
            "platform.config.layout.approve",
            "platform.config.layout.publish",
            "platform.config.field.publish",
        ),
        "identity.customer.read",
    ),
    OWNER: (
        *("ai.gateway.read", "ai.gateway.enable", "ai.budget.set", "ai.tool_policy.read"),
        *("ai.tool_policy.propose", "ai.tool_policy.approve"),
    ),
}
WHY = "synthetic_drill"


def prepare() -> dict[str, Any]:
    from platform_core.identity.models import Permission, Role, RolePermission

    made = 0
    with transaction.atomic(), connection.cursor() as cur:
        for action in sorted({a for actions in GRANTS.values() for a in actions}):
            made += Permission.objects.get_or_create(
                action=action,
                defaults={
                    "module": "platform",
                    "description_fa": "مجوز ساختگی تمرین",
                    "mfa_step_up": False,
                    "business_approval": False,
                    "maker_checker": False,
                    "matrix_version": "9.9",
                    "decision_id": RULE_DECISION,
                },
            )[1]
        cur.execute("ALTER TABLE platform_role_permission DISABLE TRIGGER trg_role_permission_guard")
        for code, actions in GRANTS.items():
            role, new = Role.objects.get_or_create(
                code=code, defaults={"name_fa": "نقش ساختگی تمرین", "kind": "BUSINESS", "status": "DRAFT"}
            )
            for action in actions:
                RolePermission.objects.get_or_create(
                    role=role,
                    permission_id=action,
                    defaults={"grant_mode": "SCOPE", "max_sensitivity": "" if code == OWNER else "S2"},
                )
            if new:
                Role.objects.filter(pk=role.pk).update(status="ACTIVE", matrix_version="1.0")
        cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cur.execute("ALTER TABLE platform_role_permission ENABLE TRIGGER trg_role_permission_guard")
    return {"permissions": made, "roles": len(GRANTS)}


def _command(name: str, *args: str) -> dict[str, Any]:
    out = io.StringIO()
    call_command(name, *args, stdout=out)
    result: dict[str, Any] = json.loads(out.getvalue())
    return result


def _rule(maker: Any, checker: Any, second: Any) -> Any:
    """Two publications, then the first content put back by two people. Answers (rule, revision in force)."""
    from platform_core.devtools import phase11_factories as f
    from platform_core.rules import registry

    rule = registry.create_rule(
        maker.caller,
        rule_key=f.key("syn_drill_rule"),
        group="PLATFORM",
        label_fa="قاعده ساختگی",
        owner_module="platform",
        decision_id=RULE_DECISION,
        reason=WHY,
    )
    first = None
    for hours, plus in ((1, "1"), (2, "5")):
        rev = registry.draft_revision(
            maker.caller, rule.pk, scope={"level": "FACTORY", "entity_id": None}, inputs=[f.inp("syn_input")],
            expression={"op": "ADD", "args": [f.var("syn_input"), f.lit(plus)]}, result_type="DECIMAL",
            result_uom=None, effective_from=f.later(hours), reason=WHY)  # fmt: skip
        case = {"case_no": 1, "inputs": {"syn_input": "1"}, "expected": str(1 + int(plus)), "source_ref": WHY}
        rev = registry.add_golden_cases(
            maker.caller, rule.pk, rev.pk, expected_version=rev.row_version, cases=[case]
        )
        rev = registry.submit_revision(maker.caller, rule.pk, rev.pk, expected_version=rev.row_version)
        rev = _decide(registry, checker, rule, rev)
        first = first or rev
    rule.refresh_from_db()
    back = registry.rollback_rule(checker.caller, rule.pk, target_revision_id=first.pk,
                                  expected_version=rule.row_version, reason=WHY)  # fmt: skip
    return rule, _decide(registry, second, rule, back)


def _decide(module: Any, who: Any, owner: Any, rev: Any) -> Any:
    for step in (module.approve_revision, module.publish_revision):
        rev = step(who.caller, owner.pk, rev.pk, expected_version=rev.row_version, reason=WHY)
    return rev


def _retired_field(maker: Any, checker: Any, second: Any) -> str:
    """A field no layout names: one person asks, the other approves."""
    from platform_core.devtools import phase11_factories as f
    from platform_core.params import fields, service

    d = service.create_dynamic_field(maker.caller, field_key=f.key("syn_drill"), entity_scope="customer",
                                label_fa="فیلد ساختگی", datatype="STRING", security_class="S1")  # fmt: skip
    d = fields.publish_field(checker.caller, d.field_key, expected_version=d.row_version, reason=WHY)
    r = fields.retire_field(checker.caller, d.field_key, expected_version=d.row_version, reason=WHY)
    fields.approve_retirement(second.caller, d.field_key, r.pk, expected_version=r.row_version, reason=WHY)
    d.refresh_from_db()
    return str(d.status)


def _form(maker: Any, checker: Any, second: Any, customer: Any) -> None:
    from platform_core.devtools import phase11_factories as f
    from platform_core.params import field_values, fields, layouts, service

    made = []
    for cls in ("S1", "S2"):
        d = service.create_dynamic_field(maker.caller, field_key=f.key("syn_drill"), entity_scope="customer",
                                label_fa="فیلد ساختگی", datatype="STRING", security_class=cls)  # fmt: skip
        made.append(
            fields.publish_field(checker.caller, d.field_key, expected_version=d.row_version, reason=WHY)
        )
    lay = layouts.create_layout(maker.caller, entity_scope="customer", label_fa="فرم ساختگی", reason=WHY)
    entries = [f.entry("display_name_fa", 1), *(f.entry(d.field_key, i) for i, d in enumerate(made, 2))]
    first = None
    for hours in (1, 2):
        rev = layouts.draft_revision(
            maker.caller, lay.pk, fields=entries, effective_from=f.later(hours), reason=WHY
        )
        rev = layouts.submit_revision(maker.caller, lay.pk, rev.pk, expected_version=rev.row_version)
        rev = _decide(layouts, checker, lay, rev)
        first = first or rev
    lay.refresh_from_db()
    back = layouts.rollback_layout(checker.caller, lay.pk, target_revision_id=first.pk,
                                   expected_version=lay.row_version, reason=WHY)  # fmt: skip
    _decide(layouts, second, lay, back)
    values = [
        {"field_key": d.field_key, "value": v} for d, v in zip(made, (OPEN_VALUE, CLOSED_VALUE), strict=True)
    ]
    now = field_values.get_values(maker.caller, "customer", customer.pk)["row_version"]
    field_values.update_values(
        maker.caller, "customer", customer.pk, expected_version=now, values=values, reason=WHY
    )


def _switch_on(owner: Any, second: Any, provider: str) -> None:
    from platform_core.ai import budget, gateway, tool_policy
    from platform_core.ai.models import AiGateway

    budget.set_budget(owner.caller, expected_version=budget.row_version(budget.newest()), period="DAY",
                      ceiling_amount="1000", currency="XTS", input_price="1", output_price="1",
                      tariff_unit_tokens=1000, reason=WHY)  # fmt: skip
    p = tool_policy.propose(
        owner.caller, tool_key="order_lookup", role_code=MAKER, max_security_class="S1", reason=WHY
    )
    tool_policy.approve(second.caller, p.pk, expected_version=p.row_version, reason=WHY)
    gateway.enable(owner.caller, provider_key=provider, retention_days=90,
                   expected_version=AiGateway.objects.get().row_version, reason=WHY)  # fmt: skip


def _ask(who: Any, question: str, title: str) -> Any:
    from platform_core.ai import conversations

    r = conversations.ask(
        who.caller, conversations.create_conversation(who.caller, title=title).pk, question=question
    )
    if r.state == "NEEDS_CONFIRMATION":
        r = conversations.confirm(who.caller, r.pk, expected_version=r.row_version)
    return r


def _order() -> tuple[Any, Any]:
    from platform_core.devtools import phase02_engine as e2
    from platform_core.product_identity.master import create_customer

    p = e2.people()
    customer = create_customer(p.co.caller, display_name_fa="مشتری ساختگی تمرین")
    return e2.confirmed_order(p.co, p.po, lines=1, customer=customer), customer


def seed() -> dict[str, Any]:
    from platform_core.ai import conversations, proposals
    from platform_core.ai.provider import FinalAnswer, ToolRequest, use_test_provider
    from platform_core.devtools.ai_fake_provider import FakeProvider
    from platform_core.devtools.phase02_engine import holder
    from platform_core.identity import mfa
    from platform_core.rules import simulation
    from platform_core.rules.effective import evaluate_rule

    maker, checker, second = holder(MAKER), holder(CHECKER), holder(CHECKER)
    owner, owner2 = holder(OWNER), holder(OWNER)
    order, customer = _order()
    rule, rev = _rule(maker, checker, second)
    value = evaluate_rule(rule.rule_key, {"syn_input": "1"}).value
    _form(maker, checker, second, customer)
    retired = _retired_field(maker, checker, second)
    asked = simulation.request_simulation(maker.caller, rule.pk, rev.pk, expected_version=rev.row_version)
    simulated = _command("run_rule_simulations")
    asked.refresh_from_db()
    steps = (ToolRequest("order_lookup", {"order": order.order_no}), FinalAnswer(f"{ANSWER} [1]", (1,)))
    provider = FakeProvider(*steps)
    with use_test_provider(provider):
        _switch_on(owner, owner2, provider.key)
        r = _ask(maker, f"{QUESTION} {order.order_no}", TITLE)
        stats = _command("run_ai_requests")
        r.refresh_from_db()
        proposals.create(maker.caller, r.pk, text=NOTE)
    mfa.start_enrolment(maker.caller)  # its secret has a data key of the server, like stored files
    shown = conversations.request(maker.caller, r.pk)
    done = {
        "rule_value_after_rollback": value,
        "field_after_two_people": retired,
        "simulation": asked.state,
        "simulations_picked": simulated["picked"],
        "question": r.state,
        "questions_picked": stats["picked"],
        "messages": len(provider.messages),
        "answer_readable": ANSWER in str(shown["answer_text"]),
    }
    expected = {"rule_value_after_rollback": "2", "field_after_two_people": "RETIRED",
                "simulation": "SUCCEEDED", "simulations_picked": 1,
                "question": "ANSWERED", "questions_picked": 1, "messages": 2,
                "answer_readable": True}  # fmt: skip
    if done != expected:
        raise SystemExit(f"drill_phase11: unexpected result {json.dumps(done, sort_keys=True)}")
    return done


def _texts() -> dict[str, int]:
    """How many of the texts open with the configured keys, and how many do not."""
    from platform_core.ai import texts
    from platform_core.ai.models import AiActionProposal, AiConversation, AiRequest
    from platform_core.engine.errors import AleekhanError, EngineContractError

    found = {"open": 0, "closed": 0, "deleted": 0}
    for model, columns in (
        (AiConversation, ("title",)),
        (AiRequest, ("question", "answer")),
        (AiActionProposal, ("text",)),
    ):
        for row in model.objects.all():
            for column in columns:
                blob = getattr(row, f"{column}_ciphertext")
                if blob is None:
                    found["deleted"] += 1
                    continue
                try:
                    texts.reveal(blob, row.pk, column, row.key_ref)
                    found["open"] += 1
                except (AleekhanError, EngineContractError):
                    found["closed"] += 1
    return found


def read(closed: bool) -> dict[str, Any]:
    found = _texts()
    want, other = ("closed", "open") if closed else ("open", "closed")
    if found[want] < 4 or found[other]:
        raise SystemExit(f"drill_phase11: unexpected {json.dumps(found, sort_keys=True)}")
    return found


def read_gone() -> dict[str, Any]:
    from platform_core.ai import conversations, proposals
    from platform_core.ai.models import AiConversation
    from platform_core.authz.policy import Caller

    found = {**read(True), "named": 0, "keys": len(_month_keys())}
    for talk in AiConversation.objects.all():
        who = Caller(user_id=talk.owner_id)
        shown = [c["title"] for c in conversations.conversations(who)]
        found["named"] += shown.count(conversations.CLOSED_TITLE)
        for r in conversations.requests(who, talk.pk):
            found["named"] += r["question"] is None and r["answer_text"] is None and not r["sources"]
        found["named"] += [p["text"] for p in proposals.list_mine(who)].count(proposals.CLOSED_TEXT)
    if found["named"] != 3 or found["keys"]:
        raise SystemExit(f"drill_phase11: unexpected {json.dumps(found, sort_keys=True)}")
    return found


def _month_keys() -> dict[str, bytes]:
    from platform_core.identity import key_store

    return {name: key_store.read(name) for name in key_store.names() if key_store.holds(name)}


def second_factor(closed: bool) -> dict[str, Any]:
    from platform_core.engine.errors import AleekhanError, EngineContractError
    from platform_core.identity import crypto
    from platform_core.identity.models import MfaFactor

    found = {"open": 0, "closed": 0}
    for m in MfaFactor.objects.filter(secret_ciphertext__isnull=False, key_ref__in=_data_key_names()):
        try:
            crypto.decrypt(bytes(m.secret_ciphertext), key_ref=m.key_ref, aad=b"mfa:" + m.user_id.bytes)
            found["open"] += 1
        except (AleekhanError, EngineContractError):
            found["closed"] += 1
    if not found["closed" if closed else "open"] or found["open" if closed else "closed"]:
        raise SystemExit(f"drill_phase11: unexpected {json.dumps(found, sort_keys=True)}")
    return found


def _data_key_names() -> set[str]:
    """The rows this script wrote: the other seeds store invented names."""
    return {"drill-1", "roles-1", "rehearsal-1"}


def spellings(raw: bytes) -> dict[str, bytes]:
    """How these bytes may stand in a text. The last base64 group is left out, so the search finds the value
    with and without padding, and also when more bytes follow it."""
    whole = len(raw) // 3 * 4
    return {
        "raw": raw,
        "hex": raw.hex().encode(),
        "HEX": raw.hex().upper().encode(),
        "base64": base64.b64encode(raw)[:whole],
        "base64url": base64.urlsafe_b64encode(raw)[:whole],
    }


def times(raw: bytes, text: bytes) -> int:
    return sum(text.count(x) for x in set(spellings(raw).values()))


def controls(raw: bytes) -> dict[str, bytes]:
    """A text with the value in it, per spelling: a search that misses one of them proves nothing."""
    std, url = base64.b64encode(raw), base64.urlsafe_b64encode(raw)
    shapes = {
        "raw": raw,
        "hex": raw.hex().encode(),
        "HEX": raw.hex().upper().encode(),
        "base64 padded": std,
        "base64 unpadded": std.rstrip(b"="),
        "base64url padded": url,
        "base64url unpadded": url.rstrip(b"="),
    }
    return {name: b"INSERT '" + shape + b"' ;" for name, shape in shapes.items()}


CONTROL_KEY = b"\xfb\xff\xbe" * 10 + b"\xfb\xff"  # synthetic; 32 bytes whose two base64 alphabets differ


def scan() -> dict[str, Any]:
    dump = sys.stdin.buffer.read()
    if b"PostgreSQL database dump" not in dump[:200] or b"platform_ai_request" not in dump:
        raise SystemExit("drill_phase11: this is not the plain text of a dump")

    data, months = list(settings.ALEEKHAN_DATA_KEYS.values()), list(_month_keys().values())
    keys = data + months
    missed = sorted(
        {n for k in (*keys, CONTROL_KEY) for n, text in controls(k).items() if not times(k, text)}
    )
    if missed:
        raise SystemExit(f"drill_phase11: the search misses {missed}")
    found = {
        "data_keys_searched": len(data),
        "month_keys_searched": len(months),
        "spellings_proven": len(controls(CONTROL_KEY)),
        "key": sum(times(k, dump) for k in keys),
        "texts": sum(times(t.encode(), dump) for t in (TITLE, QUESTION, ANSWER, NOTE)),
        "field_values": sum(times(v.encode(), dump) for v in (OPEN_VALUE, CLOSED_VALUE)),
    }
    if not data or not months or found["key"] or found["texts"] or not found["field_values"]:
        raise SystemExit(f"drill_phase11: unexpected {json.dumps(found, sort_keys=True)}")
    return found


def purge() -> dict[str, Any]:
    from platform_core.ai import retention
    from platform_core.engine.context import db_now

    ahead = lambda using="default": db_now(using) + timedelta(days=91)  # noqa: E731
    with mock.patch.object(retention, "db_now", ahead):
        stats = _command("run_ai_retention")
        overdue = retention.overdue()
    found = _texts()
    if found["open"] or found["closed"] or overdue or stats["questions"] < 1:
        raise SystemExit(f"drill_phase11: unexpected {json.dumps([found, stats, overdue])}")
    return {**stats, "overdue": overdue}


def destroy() -> dict[str, Any]:
    from platform_core.ai import retention, text_keys
    from platform_core.identity import key_store
    from platform_core.models import AuditEvent, OutboxEvent

    names = text_keys.months()
    late = text_keys.month_end(names[-1]) + timedelta(days=90, hours=1)
    with mock.patch.object(retention, "db_now", lambda using="default": late):
        first, second = _command("run_ai_retention"), _command("run_ai_retention")
        overdue = retention.keys_overdue()
    rows = AuditEvent.objects.filter(action="platform.ai_retention.destroy_key", resource_id__in=names)
    events = OutboxEvent.objects.filter(event_type="platform.ai_retention.key_destroyed")
    done = {
        "months": len(names),
        "keys_left": sum(key_store.holds(n) for n in names),
        "names_kept": sum(key_store.destroyed(n) for n in names),
        "audit_rows": rows.count(),
        "events": events.count(),
        "second_pass": second["keys_destroyed"] + second["keys_in_use"],
        "overdue": overdue,
    }
    n = len(names)
    if not n or done != {"months": n, "keys_left": 0, "names_kept": n, "audit_rows": n, "events": n,
                         "second_pass": 0, "overdue": 0}:  # fmt: skip
        raise SystemExit(f"drill_phase11: unexpected {json.dumps([done, first])}")
    return done


def main() -> int:
    from platform_core.engine import rules

    name = str(connection.settings_dict.get("NAME") or "")
    if not name.startswith(DATABASES) or settings.ALEEKHAN_ENV != "test":
        print("drill_phase11: refused (throw-away database and ALEEKHAN_ENV=test only)", file=sys.stderr)
        return 2
    args = sys.argv[1:]
    actions = {
        ("prepare",): prepare,
        ("seed",): seed,
        ("read",): lambda: read(False),
        ("read", "--closed"): lambda: read(True),
        ("read", "--gone"): read_gone,
        ("mfa",): lambda: second_factor(False),
        ("mfa", "--closed"): lambda: second_factor(True),
        ("scan",): scan,
        ("purge",): purge,
        ("destroy",): destroy,
    }
    if tuple(args) not in actions:
        print(__doc__, file=sys.stderr)
        return 2
    opened = {**rules.APPROVED_RULE_DECISIONS, **dict.fromkeys(OPENED, "11.7 drill (synthetic)")}
    with mock.patch.object(rules, "APPROVED_RULE_DECISIONS", MappingProxyType(opened)):
        done = actions[tuple(args)]()
    print(f"drill_phase11 {' '.join(args)}: {json.dumps(done, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
