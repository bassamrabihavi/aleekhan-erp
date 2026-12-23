"""TEST-ONLY second server of the PHASE_11 E2E suite: page 45 with the assistant switched ON.

``python3 e2e/phase11_fake_server.py <port>`` (started and stopped by ``e2e/phase11-assistant.ts``). It serves the
throw-away E2E database under ``ALEEKHAN_ENV=test`` (REV-1182: it refuses every other database, judged on the connection
Django really uses and the marker of ``scripts/e2e.sh``) and, in this process only, treats the open decisions DEC-138 and
DEC-140 as approved and installs the scripted ``FakeProvider`` of the backend tests: no connection leaves the machine and
every answer is synthetic. The ordinary server of the suite keeps every gate closed and has no provider."""

from __future__ import annotations

import os
import re
import sys
import threading
import time
from pathlib import Path
from types import MappingProxyType

DB = os.environ.get("E2E_DB", "aleekhan_e2e")
MARKER = os.environ.get("E2E_DB_MARKER", "")
if os.environ.get("DATABASE_URL"):
    sys.exit("refused: DATABASE_URL is set")
if os.environ.get("ALEEKHAN_ENV") not in ("dev", "test"):
    sys.exit("refused: ALEEKHAN_ENV is not dev or test")
if not re.fullmatch(r"aleekhan-e2e-throwaway:[0-9a-f]{32}", MARKER):
    sys.exit("refused: no throw-away marker (run through scripts/e2e.sh)")
os.environ["ALEEKHAN_ENV"] = "test"
os.environ["DJANGO_SETTINGS_MODULE"] = "aleekhan.settings"
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

import django

django.setup()

from django.core.management import call_command
from django.db import connection, connections

with connection.cursor() as cur:
    cur.execute(
        "SELECT datname, shobj_description(oid, 'pg_database') FROM pg_database"
        " WHERE datname = current_database()"
    )
    used, comment = cur.fetchone()
if used != DB:
    sys.exit(f"refused: Django uses the database {used}, not {DB}")
if comment != MARKER:
    sys.exit(f"refused: the database {used} has no marker of this run")

from platform_core.ai import runner
from platform_core.ai.provider import (
    FinalAnswer,
    OutboundMessage,
    Reply,
    ToolRequest,
    Usage,
    use_test_provider,
)
from platform_core.devtools.ai_fake_provider import USAGE, FakeProvider
from platform_core.engine import rules

rules.APPROVED_RULE_DECISIONS = MappingProxyType(
    {
        **rules.APPROVED_RULE_DECISIONS,
        "DEC-138": "E2E (synthetic)",
        "DEC-140": "E2E (synthetic)",
    }
)
ORDER_NO = re.compile(r"[A-Z0-9-]*[0-9]{4,}[A-Z0-9-]*")
# a report above the reservation (REV-1149): the gateway stops itself
IMPOSSIBLE = Usage(3 * 10**11, 5)


def step(m: OutboundMessage) -> Reply:
    """First the order of the question, then an answer that names it as source 1."""
    if m.exchanges:
        return Reply(
            FinalAnswer("پاسخ ساختگی: این سفارش در سامانه ثبت است [1]", (1,)), USAGE
        )
    found = ORDER_NO.search(m.question)
    if "خلاصه" in m.question:
        return Reply(
            ToolRequest("order_lookup", {"order": found.group() if found else ""}),
            IMPOSSIBLE,
        )
    return Reply(
        ToolRequest("order_lookup", {"order": found.group() if found else ""}), USAGE
    )


def answer_queue() -> None:
    while True:
        try:
            runner.run_queued()
        finally:
            connections.close_all()
        time.sleep(0.5)


if __name__ == "__main__":
    with use_test_provider(FakeProvider(step)):
        threading.Thread(target=answer_queue, daemon=True).start()
        call_command(
            "runserver_e2e", f"127.0.0.1:{int(sys.argv[1])}", use_reloader=False
        )
