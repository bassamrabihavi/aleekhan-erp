"""Quality module (PHASE_08, WORK-AHEAD: the phase is not formally started).

08.2 (independent part): schema only - grade codes, quality standards, sampling plans, defect master, defect
reports, non-conformity cases (NCR) with their CAPA actions, deviation permits. See ``models.py``.

08.3 (independent part): the engine - ``services/`` on top of ``commands.py`` (one way to run a command),
``pure.py`` (rules without a database), ``gates.py`` (one closed switch per open decision), ``machines.py``,
``inputs.py`` and ``refusals.py``. No permission is seeded and no factory value lives here.
"""
