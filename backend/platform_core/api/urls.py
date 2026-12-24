"""Routes under ``/api/v1`` (openapi-draft ``servers``). PHASE_00: platform probes, access gate,
integration. PHASE_01 / 01.4: ``api/phase01/urls.py`` (auth, me, admin identity, org, workflow, audit, jobs,
documents, parameters). PHASE_02 / 02.4: ``api/phase02/urls.py`` (identity, commercial). PHASE_03 / 03.4:
``api/phase03/urls.py`` (engineering, supply, toolroom). PHASE_04 / 04.4: ``api/phase04/urls.py``
(materials, BOM, OPC, time study / standards, production sheets). PHASE_05 / 05.4: ``api/phase05/urls.py``.
PHASE_06 / 06.4: ``api/phase06/urls.py`` (warehouse, Rahkaran snapshot import, reconciliation, QA holds,
GAP). WORK-AHEAD, phases not started: PHASE_07 / 07.4 ``api/phase07/urls.py`` (production), PHASE_08 / 08.4
``api/phase08/urls.py`` (quality) and PHASE_09 / 09.4 part A ``api/phase09/urls.py`` (finished-goods
locations, sales documents, shipment plans); their contracts are still the files ``phase-0N.yaml`` in
``docs/api/planned/``."""

from __future__ import annotations

from django.urls import URLPattern, URLResolver, include, path

from . import integration_views, views

urlpatterns: list[URLPattern | URLResolver] = [
    path("health/live", views.LivenessView.as_view(), name="health-live"),
    path("health/ready", views.ReadinessView.as_view(), name="health-ready"),
    path("version", views.VersionView.as_view(), name="version"),
    path("access-gate/check", views.AccessGateCheckView.as_view(), name="access-gate-check"),
    path(
        "integration/freshness",
        integration_views.IntegrationFreshnessView.as_view(),
        name="integration-freshness",
    ),
    path("integration/conflicts", integration_views.ConflictListView.as_view(), name="integration-conflicts"),
    path(
        "integration/conflicts/<uuid:conflict_id>",
        integration_views.ConflictDetailView.as_view(),
        name="integration-conflict",
    ),
    path(
        "integration/conflicts/<uuid:conflict_id>/resolve",
        integration_views.ConflictResolveView.as_view(),
        name="integration-conflict-resolve",
    ),
    path("", include("platform_core.api.phase01.urls")),
    path("", include("platform_core.api.phase02.urls")),
    path("", include("platform_core.api.phase03.urls")),
    path("", include("platform_core.api.phase04.urls")),
    path("", include("platform_core.api.phase05.urls")),
    path("", include("platform_core.api.phase06.urls")),
    path("", include("platform_core.api.phase07.urls")),
    path("", include("platform_core.api.phase08.urls")),
    path("", include("platform_core.api.phase09.urls")),
]
