"""Fixtures for platform_core tests."""

from __future__ import annotations

import contextlib
import os
import shutil
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.cache import cache
from django.db import connection


def assert_throwaway_test_db(settings_dict: Mapping[str, Any], env: str) -> None:
    """REV-0008: refuse destructive test helpers unless connected to the throw-away test database.

    pytest-django creates it as ``test_<NAME>`` (or ``TEST.NAME``); ``ALEEKHAN_ENV`` must be ``test``.
    """
    name = str(settings_dict.get("NAME") or "")
    if env != "test":
        raise RuntimeError(f"destructive test helper refused: ALEEKHAN_ENV={env!r} is not 'test'")
    if not name.startswith("test_"):
        raise RuntimeError(f"destructive test helper refused: database {name!r} is not a test_ database")


@pytest.fixture(autouse=True)
def _own_ai_keys() -> Iterator[None]:
    """Every test starts without a key of the assistant (11.7): the rows of a test are rolled back, a file is
    not. Only the directory that ``settings_test`` named is made and removed."""
    base = Path(os.environ["ALEEKHAN_TEST_AI_KEY_BASE"])
    mine = base / os.environ.get("PYTEST_XDIST_WORKER", "main")
    mine.mkdir(mode=0o700, parents=True, exist_ok=True)
    yield
    shutil.rmtree(mine)
    with contextlib.suppress(OSError):  # another worker still has its part
        base.rmdir()


@pytest.fixture
def audit_cleanup(transactional_db: None) -> Iterator[None]:
    """TEST-ONLY teardown for transactional tests that *commit* audit rows.

    The audit table is append-only (DB trigger rejects DELETE and TRUNCATE of a non-empty table), so
    pytest-django's TRUNCATE flush would fail after such a test. This fixture runs before that flush (it
    depends on ``transactional_db``) and, as the throw-away test database owner, temporarily disables the
    row trigger to delete the synthetic rows. It refuses to run on anything but the test database.
    """
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    yield
    assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE platform_audit_event DISABLE TRIGGER trg_audit_event_append_only")
        try:
            cur.execute("DELETE FROM platform_audit_event")
        finally:
            cur.execute("ALTER TABLE platform_audit_event ENABLE TRIGGER trg_audit_event_append_only")


@pytest.fixture
def clear_cache() -> Iterator[None]:
    """Rate-limit counters live in the (local-memory) cache: isolate API tests from each other.

    Also resets the per-process readiness migrations-check cache (REV-0016)."""
    from platform_core.api.views import reset_migrations_check_cache

    cache.clear()
    reset_migrations_check_cache()
    yield
    cache.clear()
    reset_migrations_check_cache()


@pytest.fixture
def api_db(audit_cleanup: None) -> Iterator[None]:
    """01.4 HTTP tests: writes go through ``run_idempotent``, which refuses an outer transaction, so the API
    tests run on a transactional test database (committed rows, cleaned up afterwards). The seeded catalogue
    (permissions, roles, parameters, job types, upload types) is re-created after the previous test's flush.
    """
    from platform_core.devtools.engine_fixtures import ensure_catalogue, ensure_upload_types

    ensure_catalogue()
    ensure_upload_types()  # DEC-053 allow-list, same values as migration 0010
    yield


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup: None, django_db_blocker: Any) -> None:
    """04.7 (04.6 test-order fragility): with ``--reuse-db`` the test database of an earlier session may have
    been flushed by its transactional tests (pytest-django runs them last and TRUNCATEs every table), so the
    rows the data migrations seed are gone and non-transactional tests that read them fail. A migrated
    database always holds the 0003 schema-meta singleton: when it is missing, every migration seed is
    re-created once (``ensure_migration_seeds``, same frozen values). A freshly created test database is not
    touched."""
    from platform_core.devtools.engine_fixtures import ensure_migration_seeds
    from platform_core.models import SchemaMeta

    with django_db_blocker.unblock():
        assert_throwaway_test_db(connection.settings_dict, settings.ALEEKHAN_ENV)
        if not SchemaMeta.objects.filter(pk=1).exists():
            ensure_migration_seeds()
