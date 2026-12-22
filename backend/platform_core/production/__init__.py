"""Production module (PHASE_07), part A of step 07.3: the pure domain engine. Work ahead - the phase is not
formally started. No Django model, database access, service or API here; quantities are whole pieces
(``int``).

``route`` (route graph, shared-unit sections, release checks), ``book`` (quantity ledger of one work order),
``status`` (batch / order states, closing, lines), ``start`` (start blockers), ``offline`` (replay),
``calibration``, ``locks``, ``policy`` (open decisions as explicit input), ``machines``, ``refusals``.
Specification: ``docs/discovery/PHASE_07_DISCOVERY.md`` sections 7 and 8."""
