"""Synthetic DXF drawings for the PHASE_03 ops drill and the perf evidence (03.7). SYNTHETIC only, labelled
«ساختگی»: closed red (ACI 1) rectangles with a Persian text and a circle each - no real die geometry, name or
file name (DEC-028 / DEC-046, R-38). Same shape as the engine tests' ``drawing`` helper, kept here so the ops
scripts never import the test package (02.8 REV-0275).
"""

from __future__ import annotations

import hashlib
import io
import logging
from collections.abc import Callable
from typing import Any

from django.db.models.functions import Now

from platform_core.documents.models import DocumentRevision

from .phase01_factories import SYN, document, revision, stored_object

logging.getLogger("ezdxf").setLevel(logging.WARNING)  # new() logs every default dictionary


def synthetic_drawing(groups: int = 2, *, text: str | None = None, seed: int = 0) -> bytes:
    """A cm drawing ($INSUNITS 5) with ``groups`` red closed outlines; ``seed`` shifts the geometry so two
    drawings of the same size have different bytes (different SHA-256)."""
    from ezdxf.filemanagement import new as new_dxf

    doc = new_dxf("R2013")
    doc.header["$INSUNITS"] = 5
    msp = doc.modelspace()
    for g in range(groups):
        x = g * 100.0 + seed * 0.5
        msp.add_lwpolyline([(x, 0), (x + 50, 0), (x + 50, 30), (x, 30)], close=True, dxfattribs={"color": 1})
        msp.add_text(text or f"تیغه {SYN} {g}", dxfattribs={"height": 2}).set_placement((x + 5, 5))
        msp.add_circle((x + 25, 15), 3)
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


def dxf_revision(uploader: Any, data: bytes, name: str = "syn_V2_05.06.07.dxf") -> DocumentRevision:
    """A CLEAN document revision whose stored object has the drawing's SHA-256 (metadata only, no bytes)."""
    sha = hashlib.sha256(data).hexdigest()
    rev = revision(
        document(uploader),
        uploader,
        obj=stored_object(sha256=sha, size=len(data)),
        upload_type_id="dxf",
        original_name=name,
    )
    DocumentRevision.objects.filter(pk=rev.pk).update(
        scan_status="CLEAN", scanned_at=Now(), scanner_version="syn"
    )
    rev.refresh_from_db()
    return rev


def loader_for(data: bytes) -> Callable[[DocumentRevision], bytes]:
    return lambda _rev: data
