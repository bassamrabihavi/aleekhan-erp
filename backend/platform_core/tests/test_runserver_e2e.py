"""``manage.py runserver_e2e`` (02.8 / REV-0295): differs from runserver only by its listen backlog."""

from __future__ import annotations

import pytest
from django.core.management import CommandError
from django.core.management.commands.runserver import Command as RunserverCommand
from django.core.servers import basehttp
from django.test import override_settings

from platform_core.management.commands import runserver_e2e


def test_server_class_has_a_larger_backlog_and_is_otherwise_djangos() -> None:
    cls = runserver_e2e.Command.server_cls
    assert issubclass(cls, basehttp.WSGIServer)
    assert cls.request_queue_size == runserver_e2e.E2E_BACKLOG >= 128
    assert basehttp.WSGIServer.request_queue_size == 10  # Django's own server is untouched
    assert issubclass(runserver_e2e.Command, RunserverCommand)


@pytest.mark.parametrize("env", ["staging", "prod"])
def test_refuses_outside_dev_and_test(env: str) -> None:
    with (
        override_settings(ALEEKHAN_ENV=env),
        pytest.raises(CommandError, match="only for ALEEKHAN_ENV=dev or test"),
    ):
        runserver_e2e.Command().handle(
            addrport="127.0.0.1:0", use_ipv6=False, use_threading=True, use_reloader=False, skip_checks=True
        )


def test_connections_are_closed_per_request_only_in_this_command() -> None:
    """04.8: the threaded E2E server must not keep one idle connection per finished request thread."""
    from django.db import connections

    saved = {
        a: (connections.settings[a]["CONN_MAX_AGE"], connections[a].settings_dict["CONN_MAX_AGE"])
        for a in connections
    }
    try:
        runserver_e2e.close_connections_per_request()
        for alias in connections:
            assert connections.settings[alias]["CONN_MAX_AGE"] == 0
            assert connections[alias].settings_dict["CONN_MAX_AGE"] == 0
    finally:
        for alias, (handler_age, conn_age) in saved.items():
            connections.settings[alias]["CONN_MAX_AGE"] = handler_age
            connections[alias].settings_dict["CONN_MAX_AGE"] = conn_age
    from aleekhan import settings as base

    assert base.DATABASES["default"]["CONN_MAX_AGE"] == 60  # shared / production settings unchanged


def test_handle_switches_to_per_request_connections_before_serving(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(runserver_e2e, "close_connections_per_request", lambda: calls.append("close"))
    monkeypatch.setattr(RunserverCommand, "handle", lambda self, *a, **k: calls.append("serve"))
    with override_settings(ALEEKHAN_ENV="test"):
        runserver_e2e.Command().handle(addrport="127.0.0.1:0")
    assert calls == ["close", "serve"]
