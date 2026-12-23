"""TEST-ONLY: the migration names of the PHASE_09 dispatch core (part A, work-ahead) in **one** place.

The names are temporary: the three files are renumbered at the integration
(docs/discovery/PHASE_09_INTEGRATION_NOTES.md section 2). Tests that pin the migration head read
:data:`HEAD`."""

from __future__ import annotations

from importlib import import_module
from typing import Final

APP: Final = "platform_core"
CORE: Final = "0900_phase09_dispatch_core"
# the last migration before PHASE_09, read from the dependency of its first one (the only place that names it)
BEFORE: Final[str] = import_module(f"{APP}.migrations.{CORE}").Migration.dependencies[0][1]
GUARDS: Final = "0901_phase09_dispatch_core_guards"
ROLLBACK_GUARD: Final = "0902_phase09_dispatch_core_rollback_guard"
MIGRATIONS: Final = (CORE, GUARDS, ROLLBACK_GUARD)
HEAD: Final = (APP, ROLLBACK_GUARD)
TABLES: Final[tuple[str, ...]] = import_module(f"{APP}.migrations.{GUARDS}").PHASE09_TABLES
