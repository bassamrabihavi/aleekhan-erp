"""Production module (PHASE_07), step 07.3. Work ahead - the phase is not formally started. No API here.

**Engine** (part A; pure, no Django, no database; quantities are whole pieces, ``int``): ``route`` (route
graph, shared-unit sections, release checks), ``book`` (quantity ledger of one work order), ``status`` (batch
and order states, closing, lines), ``start`` (start blockers), ``offline`` (replay), ``calibration``,
``locks``, ``policy`` (decisions as explicit input), ``machines``, ``refusals``. The only place for the rules.

**Services** (part B; caller first, see ``p7common``): ``store`` (tables to book and back), ``facts`` and
``shiftread`` (what a start and an entry need to know), ``orders``, ``batches``, ``floor``, ``approvals``,
``transfers``, ``shifts``, ``lists``; ``waiting`` answers for commands without a decision. ``interfaces`` and
``reads`` serve other phases, ``ports`` reads from them.

Specification: ``docs/discovery/PHASE_07_DISCOVERY.md`` sections 7 to 9, 12 and 15."""
