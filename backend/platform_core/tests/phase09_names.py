"""TEST-ONLY: the migration names of PHASE_09 (parts A, B1 and B2, work-ahead) in **one** place.

The names are temporary: the files are renumbered at the integration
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
# part B1: the stock side of finished goods
STOCK: Final = "0903_phase09_fg_stock"
STOCK_GUARDS: Final = "0904_phase09_fg_stock_guards"
STOCK_ROLLBACK_GUARD: Final = "0905_phase09_fg_stock_rollback_guard"
# part B2: the delivery side
DELIVERY: Final = "0906_phase09_delivery"
DELIVERY_GUARDS: Final = "0907_phase09_delivery_guards"
DELIVERY_ROLLBACK_GUARD: Final = "0908_phase09_delivery_rollback_guard"
# 09.6: the serial, its order and the firm demand follow the delivery (replaces functions of 02, 05, 06)
DELIVERY_STATUS: Final = "0909_phase09_delivery_status"
# 09.6d: the planned work of a machine that is out of use (replaces two functions of 05)
FROZEN_ALLOCATIONS: Final = "0910_phase09_frozen_allocations"
# 09.7d: a count that was started by mistake is cancelled (replaces one function and three triggers of 0904)
COUNT_CANCEL: Final = "0911_phase09_count_cancel"
MIGRATIONS: Final = (
    CORE,
    GUARDS,
    ROLLBACK_GUARD,
    STOCK,
    STOCK_GUARDS,
    STOCK_ROLLBACK_GUARD,
    DELIVERY,
    DELIVERY_GUARDS,
    DELIVERY_ROLLBACK_GUARD,
    DELIVERY_STATUS,
    FROZEN_ALLOCATIONS,
    COUNT_CANCEL,
)
HEAD: Final = (APP, COUNT_CANCEL)
CORE_TABLES: Final[tuple[str, ...]] = import_module(f"{APP}.migrations.{GUARDS}").PHASE09_TABLES
STOCK_TABLES: Final[tuple[str, ...]] = import_module(f"{APP}.migrations.{STOCK_GUARDS}").STOCK_TABLES
DELIVERY_TABLES: Final[tuple[str, ...]] = import_module(f"{APP}.migrations.{DELIVERY_GUARDS}").DELIVERY_TABLES
TABLES: Final[tuple[str, ...]] = (*CORE_TABLES, *STOCK_TABLES, *DELIVERY_TABLES)
