"""Base class for every API view.

DRF runs ``check_permissions`` *before* ``check_throttles``, so requests rejected with 401/403 would never be
rate limited (an anonymous client could hammer a protected endpoint, and later the login endpoint, without
limit). :class:`AleekhanAPIView` throttles first, then checks permissions. A contract test asserts that every
production view derives from it.

It is also the one place that refuses a NUL (or any text PostgreSQL cannot store) in a query parameter, of
every name and in every view: 400 ``VALIDATION_FAILED``, field = the parameter, code ``INVALID`` (REV-2105).
Who may not call the operation hears that first (401 / 403).
"""

from __future__ import annotations

from typing import Any

from rest_framework.request import Request
from rest_framework.views import APIView

from platform_core.engine.errors import FieldError, ValidationFailed

from .parsers import storable


def check_query(request: Request) -> None:
    for name, values in request.query_params.lists():
        if not storable(name):
            raise ValidationFailed(errors=[FieldError("query", "INVALID")])
        if not all(storable(v) for v in values):
            raise ValidationFailed(errors=[FieldError(name[:64], "INVALID")])


class AleekhanAPIView(APIView):
    _throttles_checked = False

    def check_throttles(self, request: Request) -> None:
        if self._throttles_checked:
            return
        self._throttles_checked = True
        super().check_throttles(request)

    def check_permissions(self, request: Request) -> None:
        self.check_throttles(request)  # rate limit applies to rejected requests too
        super().check_permissions(request)

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        self._throttles_checked = False
        super().initial(request, *args, **kwargs)
        check_query(request)
