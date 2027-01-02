"""REV-1182: the TEST-ONLY assistant server of the E2E suite serves the marked throw-away database only.

Each case starts the real script. The accepted case is AI-02 of ``frontend/e2e/phase11b.spec.ts``."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from django.db import connection

SCRIPT = Path(__file__).resolve().parents[3] / "frontend" / "e2e" / "phase11_fake_server.py"
MARKER = "aleekhan-e2e-throwaway:" + "a" * 32
OTHER_MARKER = "aleekhan-e2e-throwaway:" + "b" * 32


def _refused(**over: str | None) -> str:
    """Runs the script with an environment that is right but for ``over`` (None = unset); its last words."""
    env = {**os.environ, "ALEEKHAN_ENV": "dev", "E2E_DB_MARKER": MARKER}
    env |= {"PGDATABASE": "aleekhan_e2e", "E2E_DB": "aleekhan_e2e"}
    env.pop("DATABASE_URL", None)
    for key, value in over.items():
        env.pop(key, None)
        if value is not None:
            env[key] = value
    run = subprocess.run(
        [sys.executable, str(SCRIPT), "0"], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert run.returncode != 0
    return run.stderr


def test_refuses_a_database_url_even_with_the_right_names() -> None:
    assert "refused: DATABASE_URL is set" in _refused(DATABASE_URL="postgres://127.0.0.1:1/other")


@pytest.mark.parametrize("env", ["prod", "staging", "", None])
def test_refuses_every_environment_but_dev_and_test(env: str | None) -> None:
    assert "refused: ALEEKHAN_ENV is not dev or test" in _refused(ALEEKHAN_ENV=env)


@pytest.mark.parametrize("marker", [None, "", "yes"])
def test_refuses_without_a_marker_of_the_runner(marker: str | None) -> None:
    assert "refused: no throw-away marker" in _refused(E2E_DB_MARKER=marker)


@pytest.fixture
def database(transactional_db: None) -> Iterator[str]:
    name = str(connection.settings_dict["NAME"])
    assert name.startswith("test_")
    yield name
    with connection.cursor() as cur:
        cur.execute(f"COMMENT ON DATABASE {connection.ops.quote_name(name)} IS NULL")


def _mark(name: str, marker: str) -> None:
    with connection.cursor() as cur:
        cur.execute(f"COMMENT ON DATABASE {connection.ops.quote_name(name)} IS '{marker}'")


def test_refuses_a_real_database_that_is_not_marked(database: str) -> None:
    assert f"refused: the database {database} has no marker" in _refused(PGDATABASE=database, E2E_DB=database)


def test_refuses_the_marker_of_another_run(database: str) -> None:
    _mark(database, OTHER_MARKER)
    assert f"refused: the database {database} has no marker" in _refused(PGDATABASE=database, E2E_DB=database)


def test_refuses_when_django_uses_another_database_than_the_named_one(database: str) -> None:
    _mark(database, MARKER)
    assert f"refused: Django uses the database {database}, not aleekhan_e2e" in _refused(PGDATABASE=database)
