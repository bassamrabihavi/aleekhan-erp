# ruff: noqa
"""prof_migrate.py <targets...>: seconds per migration operation (state + database), slowest first."""

import collections, os, sys, time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aleekhan.settings")
sys.path.insert(0, os.getcwd())
import django

django.setup()
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.migration import Migration
from django.db.migrations.operations import base

spent = collections.Counter()


def wrap(cls, name):
    f = getattr(cls, name)

    def g(self, *a, **k):
        t = time.perf_counter()
        try:
            return f(self, *a, **k)
        finally:
            spent[(name, cls.__name__, getattr(self, "name", ""))] += time.perf_counter() - t

    setattr(cls, name, g)


wrap(Migration, "unapply")
wrap(Migration, "apply")
wrap(Migration, "mutate_state")
from django.db.migrations.state import StateApps, ProjectState

wrap(StateApps, "render_multiple")
for m in ("clone", "reload_model", "reload_models"):
    wrap(ProjectState, m)
for target in sys.argv[1:]:
    spent.clear()
    t = time.perf_counter()
    e = MigrationExecutor(connection)
    e.migrate([("platform_core", target)])
    print(f"== {target}: {time.perf_counter() - t:.1f} s")
    for k, v in spent.most_common(22):
        print(f"{v:8.1f}  {' '.join(k)}")
