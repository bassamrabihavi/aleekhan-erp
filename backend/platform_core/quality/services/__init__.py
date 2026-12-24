"""Use cases of PHASE_08 (08.3, independent part; WORK-AHEAD): ``grades``, ``standards``, ``sampling``,
``defects``, ``ncr``, ``capa``, ``permits``, ``holds`` (also the read for PHASE_07), ``reads`` and ``files``;
product part: ``inspections``, ``dispositions``, ``records``, ``returns``, ``blocked``, ``permit_use``,
``releases`` (the read for PHASE_07 / 09), ``product_reads`` and the shared ``goods``.

Every command goes through ``quality.commands.run``. The calls of PHASE_09 inside its own transaction go
through ``returns.joined``. The product part has no API route, and nobody holds its permissions yet."""
