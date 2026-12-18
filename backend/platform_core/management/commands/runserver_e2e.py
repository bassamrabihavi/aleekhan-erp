"""``manage.py runserver_e2e`` - Django's dev server for the local E2E / fidelity runs only (PHASE_02 / 02.8).

Why: the E2E suite (Playwright via the Vite proxy) opens many connections at once. Django's dev
``WSGIServer`` listens with a backlog of only ``request_queue_size = 10``; on Windows a full backlog answers
new connections with a reset, which the Vite proxy reports as ``ECONNREFUSED`` and the UI (correctly) shows
as a failed refresh / stale data. This command is ``runserver`` unchanged except for a larger listen
backlog, so the real stale / error handling of the UI stays untouched and only the test server stops
dropping connections.

04.8: the server is threaded (one thread per request) and the shared settings keep a database connection
open for ``CONN_MAX_AGE = 60`` s. A request thread ends without closing its connection, so a long fidelity
run piled up idle connections until PostgreSQL's ``max_connections`` was exhausted. This command - and only
this command, production settings are untouched - sets ``CONN_MAX_AGE = 0`` for every database alias before
serving: Django closes each request's connection when the request finishes (``request_finished``).

Refuses to run unless ``ALEEKHAN_ENV`` is ``dev`` or ``test`` (never staging / prod).
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import CommandError
from django.core.management.commands.runserver import Command as RunserverCommand
from django.core.servers import basehttp
from django.db import connections

#: Listen backlog for the E2E dev server (Django's default is 10).
E2E_BACKLOG = 256
#: Persistent-connection lifetime of the E2E dev server: closed at the end of every request (04.8).
E2E_CONN_MAX_AGE = 0


def close_connections_per_request() -> None:
    """``CONN_MAX_AGE = 0`` for every alias of this process (new per-thread connections read it from
    ``connections.settings``; already open ones from their own ``settings_dict``)."""
    for alias in connections:
        connections.settings[alias]["CONN_MAX_AGE"] = E2E_CONN_MAX_AGE
        connections[alias].settings_dict["CONN_MAX_AGE"] = E2E_CONN_MAX_AGE


class _E2EWSGIServer(basehttp.WSGIServer):
    request_queue_size = E2E_BACKLOG


class Command(RunserverCommand):
    help = "runserver for the local E2E runs (larger listen backlog; dev / test only)."
    server_cls = _E2EWSGIServer

    def handle(self, *args: Any, **options: Any) -> None:
        if getattr(settings, "ALEEKHAN_ENV", None) not in {"dev", "test"}:
            raise CommandError("runserver_e2e is only for ALEEKHAN_ENV=dev or test")
        close_connections_per_request()
        super().handle(*args, **options)
