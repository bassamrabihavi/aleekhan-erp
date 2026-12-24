"""A runner in its own process, to be killed by ``test_phase11_integration.py`` (TEST-ONLY).

``python -m platform_core.tests.phase11_runner_process question|retention``. It opens the gates and uses the
scripted provider in this process only, prints ``READY`` at the point where the test kills it, then waits."""

from __future__ import annotations

import os
import sys
import time
from datetime import timedelta
from typing import Any

os.environ["DJANGO_SETTINGS_MODULE"] = "aleekhan.settings_test"


def wait_here() -> None:
    print("READY", flush=True)
    time.sleep(120)


def question() -> None:
    import pytest
    from django.core.management import call_command

    from platform_core.ai.provider import use_test_provider
    from platform_core.devtools.ai_fake_provider import FakeProvider
    from platform_core.tests import phase11_world as w
    from platform_core.tests.phase11_ai_world import GATES

    def hold(_message: Any) -> Any:
        wait_here()

    w.open_gates(pytest.MonkeyPatch(), *GATES)
    with use_test_provider(FakeProvider(hold)):
        call_command("run_ai_requests")


def retention() -> None:
    """Dies inside the second batch, before its commit."""
    import pytest
    from django.core.management import call_command

    from platform_core.ai import retention as r
    from platform_core.engine.context import db_now
    from platform_core.rules.p11common import record11

    calls: list[int] = []

    def second(uow: Any, resource: str, *args: Any, **kw: Any) -> None:
        record11(uow, resource, *args, **kw)
        if resource == "platform.ai_retention":
            calls.append(1)
            if len(calls) == 2:
                wait_here()

    patch = pytest.MonkeyPatch()
    patch.setattr(r, "BATCH", 2)
    patch.setattr(r, "db_now", lambda using="default": db_now(using) + timedelta(days=91))
    patch.setattr(r, "record11", second)
    call_command("run_ai_retention")


if __name__ == "__main__":
    import django
    from django.conf import settings
    from django.db import connection

    django.setup()
    from platform_core.tests.conftest import assert_throwaway_test_db

    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    {"question": question, "retention": retention}[sys.argv[1]]()
