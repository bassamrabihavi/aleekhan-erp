"""E2E only (07.5): the unchanged ``manage.py runserver_e2e`` with a test double for Quality and Warehouse.

Work on an operation starts only when Quality (PHASE_08) and the material receipts (PHASE_06 integration) answer.
The material receipts are not connected in the application, so today every start is refused. To test the steps after a
start in a browser, this launcher - not the application - connects a double. It answers for the batches listed in
``E2E_P07_PORTS_FILE`` (JSON list of ids, written by the seed) and says "not known" for every other batch, so the real
refusal is tested on the same server. Of Quality it answers the question of the start only; rights, decisions and
releases stay with the real port (08.5: page 25 decides on the same server). Refuses to run outside ``ALEEKHAN_ENV=dev``.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys


def main() -> None:
    if os.environ.get("ALEEKHAN_ENV") != "dev":
        sys.exit("phase07_server.py is for the local E2E run only")
    listed = pathlib.Path(os.environ["E2E_P07_PORTS_FILE"])
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aleekhan.settings")

    import django

    django.setup()
    from django.core.management import execute_from_command_line

    from platform_core.production import ports
    from platform_core.production.start import Hold

    def known(batch: object) -> bool:
        return listed.exists() and str(batch) in json.loads(listed.read_text(encoding="utf-8"))

    real = ports._connected.quality  # connected by PlatformCoreConfig.ready

    class Double:
        def __getattr__(self, name):
            return getattr(real, name)

        def quality_hold_state(self, caller, *, work_batch_id=None, material_lot_id=None):
            return Hold.CLEAR if known(work_batch_id) else Hold.UNKNOWN

        def material_accepted(self, work_batch_id):
            return True if known(work_batch_id) else None

        def lots(self, work_batch_id):
            return [] if known(work_batch_id) else None

        def open_returns(self, work_order_id):
            return None

    double = Double()
    ports.connect(quality=double, material=double)
    execute_from_command_line(["manage.py", "runserver_e2e", "127.0.0.1:8000", "--noreload"])


if __name__ == "__main__":
    main()
