"""Read-only, deterministic DXF parse of the die extraction (PHASE_03 / 03.3; ENG-01, ENG-02, C-77, T03-T05,
T12, T14).

Input: the exact bytes of a CLEAN document revision. Output: a :class:`ParseResult` - source SHA-256, DXF
version,
``$INSUNITS`` as read (never assumed to be mm), entity count, the die candidates of rule ``LEGACY_ACI1_V1``
with
their geometry warnings, and file-level warning counts. Pure: no database, no file system write, no network,
no
legacy code. The parser never builds, proposes or issues any ERP / die code (ENG-02): candidates carry
geometry,
handles and the raw texts only.

Rule ``LEGACY_ACI1_V1`` (C-77) reproduces the die (``tighe``) grouping of the legacy ``AutoJ-BoM.py``
``read_dxf``
exactly as documented in ``handoff/10_REFERENCE_SPECS/die_legacy_audit_v1/LEGACY_DIE_EXCERPTS.txt`` (source
lines
425-513, read as text, never executed or imported):

1. every model-space entity whose **own** colour attribute is ACI 1 (``dxf.color == 1``; BYLAYER = 256 and
   BYBLOCK = 0 are NOT resolved) seeds one group with its bounding box (``ezdxf.bbox.extents``);
2. in model-space order, every ``TEXT`` whose placement point (``get_placement()[1]``) is inside a seed box,
and
   every ``LWPOLYLINE`` / ``CIRCLE`` / ``SPLINE`` whose box is completely inside a seed box, is appended to
   that
   group (box borders count as inside). The seed itself is appended again when it is one of these types
   (legacy behaviour, kept for parity and reported as warning ``SEED_COUNTED_TWICE``);
3. groups with more than 2 members (legacy ``len(i) > 2``) are candidates; smaller groups are dropped and
counted
   (``SMALL_GROUP_DROPPED``).

What the legacy rule misses is reported, never silently "fixed" (a colour-resolved or layer-based rule is a
new
rule version that engineering approves, DEC-029 inputs section 5): red-layer BYLAYER entities
(``BYLAYER_RED_NOT_RESOLVED``), BYBLOCK colours, block references (``INSERT_NOT_EXPLODED``), MTEXT / LINE /
ARC /
other geometry inside a group (candidate warnings), open seed contours, members shared by several candidates.

Determinism: same bytes + same rule + same parser version = same result (model-space order, fixed rounding to
6 decimals, no clock in the result). Text boxes are measured with ezdxf's built-in monospace font only (the
system font cache is disabled for the parse), so a text seed gives the same box on every machine
(``SEED_IS_TEXT``). Limits (T14, TECHNICAL DEFAULT values, not business rules): file size, entity count and
wall
time; exceeding one raises :class:`DxfParseError` with a stable code and publishes nothing (T12).
"""

from __future__ import annotations

import hashlib
import io
import re
import threading
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, Final

RULE_LEGACY_ACI1_V1: Final = "LEGACY_ACI1_V1"
SUPPORTED_RULES: Final = frozenset({RULE_LEGACY_ACI1_V1})
PARSER_NAME: Final = "aleekhan-dxf-1"
RED: Final = 1
BYBLOCK: Final = 0
BYLAYER: Final = 256
MEMBER_GEOMETRY: Final = frozenset({"LWPOLYLINE", "CIRCLE", "SPLINE"})  # legacy membership by box
MEMBER_TEXT: Final = "TEXT"  # legacy membership by placement point
OTHER_GEOMETRY: Final = frozenset({"LINE", "ARC", "ELLIPSE", "POLYLINE", "HATCH", "SOLID", "POINT"})
TEXT_LIKE: Final = frozenset({"TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION"})
INSUNITS_MAP: Final = {0: "UNITLESS", 1: "INCH", 2: "FOOT", 4: "MM", 5: "CM", 6: "M"}  # = models.INSUNITS_MAP
_SIX: Final = Decimal("0.000001")
_BINARY_SIGNATURE: Final = b"AutoCAD Binary DXF\r\n\x1a\x00"
_UNICODE_ESCAPE: Final = re.compile(r"\\U\+([0-9A-Fa-f]{4,6})")
_WS: Final = re.compile(r"\s+")
_FONT_LOCK = threading.Lock()
_fonts_fixed = False

# ---- file-level warning codes (``DxfExtractionRun.warnings``: code + count only, never geometry)
W_NO_ACI1 = "NO_ACI1_ENTITY"  # T03: no explicit red entity -> SUCCEEDED with 0 candidates
W_UNITS_UNKNOWN = "UNITS_UNKNOWN"  # $INSUNITS missing or not a mapped code (C-103)
W_UNITLESS = "UNITS_UNITLESS"  # $INSUNITS = 0
W_BYLAYER_RED = "BYLAYER_RED_NOT_RESOLVED"  # BYLAYER entity on a red layer: the legacy rule misses it (C-77)
W_BYBLOCK = "BYBLOCK_COLOUR_NOT_RESOLVED"
W_INSERT = "INSERT_NOT_EXPLODED"  # block references: their content is not scanned (T05)
W_SMALL_GROUP = "SMALL_GROUP_DROPPED"  # red seed with <= 2 members (legacy drops it)
W_EMPTY_SEED = "RED_ENTITY_WITHOUT_EXTENTS"  # red entity without a box: cannot contain anything
W_PAPER_SPACE = "PAPER_SPACE_NOT_SCANNED"
# ---- candidate warning codes (``DieCandidate.warnings``)
CW_NO_TEXT = "GROUP_WITHOUT_TEXT"  # T04: too little text -> stays for human review
CW_SEED_TWICE = "SEED_COUNTED_TWICE"  # legacy parity: the seed polyline/circle/spline counts itself
CW_SEED_TEXT = "SEED_IS_TEXT"  # box from the deterministic monospace measurement
CW_SEED_INSERT = "SEED_IS_BLOCK_REFERENCE"
CW_SEED_OPEN = "SEED_CONTOUR_OPEN"  # red LWPOLYLINE seed that is not closed
CW_SHARED = "MEMBER_IN_SEVERAL_CANDIDATES"  # overlapping / nested groups
CW_MTEXT = "MTEXT_INSIDE_NOT_COUNTED"
CW_OTHER = "OTHER_GEOMETRY_INSIDE_NOT_COUNTED"  # LINE / ARC / ... inside: the legacy rule ignores them
CW_ZERO_AREA = "SEED_BOX_ZERO_AREA"

# ---- failure codes of a run (``DxfExtractionRun.error_code``)
E_NOT_READABLE = "DXF_NOT_READABLE"
E_TOO_LARGE = "DXF_TOO_LARGE"
E_TOO_MANY_ENTITIES = "DXF_TOO_MANY_ENTITIES"
E_TIME_LIMIT = "DXF_TIME_LIMIT"
E_RULE_UNKNOWN = "DXF_RULE_UNKNOWN"
E_HASH_MISMATCH = "SOURCE_HASH_MISMATCH"  # the stored bytes are not the registered artifact (engine check)
E_PARSER_CHANGED = "PARSER_VERSION_CHANGED"  # the run was queued for another parser build (engine check)
E_UNIT_MISMATCH = "SOURCE_UNIT_MISMATCH"  # header unit at parse != unit recorded at registration
E_SOURCE_UNAVAILABLE = "SOURCE_BYTES_UNAVAILABLE"  # stored object missing / purged
E_PARSE_FAILED = "DXF_PARSE_FAILED"  # unexpected parser failure (bug): nothing published
ERROR_CODES: Final = frozenset(
    {
        E_NOT_READABLE,
        E_TOO_LARGE,
        E_TOO_MANY_ENTITIES,
        E_TIME_LIMIT,
        E_RULE_UNKNOWN,
        E_HASH_MISMATCH,
        E_PARSER_CHANGED,
        E_UNIT_MISMATCH,
        E_SOURCE_UNAVAILABLE,
        E_PARSE_FAILED,
    }
)


class DxfParseError(Exception):
    """A parse that publishes nothing (T12). ``code`` is stable and safe to store; no file content."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Limits:
    """T14 sandbox limits - TECHNICAL DEFAULT values (03.3), not business rules."""

    max_bytes: int = 64 * 1024 * 1024
    max_entities: int = 250_000
    max_seconds: float = 120.0


DEFAULT_LIMITS: Final = Limits()


@dataclass(frozen=True)
class Box:
    min_x: Decimal
    min_y: Decimal
    max_x: Decimal
    max_y: Decimal


@dataclass(frozen=True)
class Candidate:
    group_index: int
    seed_handle: str
    seed_type: str
    source_entity_handles: tuple[str, ...]  # unique, model-space order, seed first
    source_aci_color: int
    source_layer: str
    geometry_types: tuple[str, ...]  # sorted unique types of the members
    member_count: int  # legacy group length (``len(i)``, may count the seed twice)
    bbox: Box
    extracted_text_raw: tuple[str, ...]
    candidate_name_normalized: str
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class ParseResult:
    rule_version: str
    parser_version: str
    sha256: str
    size_bytes: int
    dxf_version: str
    insunits_code: int | None
    source_unit: str
    entity_count: int
    entity_types: dict[str, int]
    candidates: tuple[Candidate, ...]
    warnings: tuple[tuple[str, int], ...]  # (code, count), sorted by code
    red_seed_count: int = 0
    coverage_note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def candidate_count(self) -> int:
        return len(self.candidates)

    def warnings_json(self) -> list[dict[str, Any]]:
        return [{"code": c, "count": n} for c, n in self.warnings]

    def summary(self) -> dict[str, Any]:
        """Counts and hashes only (safe for logs, reports and events)."""
        return {
            "sha256": self.sha256,
            "rule_version": self.rule_version,
            "parser_version": self.parser_version,
            "dxf_version": self.dxf_version,
            "insunits_code": self.insunits_code,
            "source_unit": self.source_unit,
            "entity_count": self.entity_count,
            "red_seed_count": self.red_seed_count,
            "candidate_count": self.candidate_count,
            "member_counts": sorted(c.member_count for c in self.candidates),
            "warnings": dict(self.warnings),
            "candidate_warnings": dict(
                sorted(Counter(w for c in self.candidates for w in c.warnings).items())
            ),
            "fingerprint": result_fingerprint(self),
        }


def parser_version() -> str:
    from ezdxf.version import __version__

    return f"{PARSER_NAME}/ezdxf-{__version__}"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_unit_of(insunits_code: int | None) -> str:
    if insunits_code is None:
        return "UNKNOWN"
    return INSUNITS_MAP.get(insunits_code, "UNKNOWN")


def decode_unicode_escape(text: str) -> str:
    """Legacy ``decode_unicode_escape`` (excerpt lines 25-33): ``\\U+XXXX`` -> the character."""

    def repl(m: re.Match[str]) -> str:
        cp = int(m.group(1), 16)
        return chr(cp) if cp <= 0x10FFFF else m.group(0)

    return _UNICODE_ESCAPE.sub(repl, text)


def normalise_name(text: str) -> str:
    """A candidate / die name key: Arabic ي/ك -> Persian ی/ک, zero-width non-joiner and any whitespace -> one
    space, trimmed, case-folded. Digits and letters are otherwise kept exactly (no transliteration)."""
    value = unicodedata.normalize("NFC", text or "")
    value = value.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    return _WS.sub(" ", value).strip().casefold()


_VERSION_TOKEN: Final = re.compile(r"(?:^|[_\s.-])[Vv]([0-9]{1,3})(?=$|[_\s.-])")
_DATE_TOKEN: Final = re.compile(r"(?<![0-9])([0-9]{2}\.[0-9]{2}\.[0-9]{2})(?![0-9])")


def filename_hint(name: str) -> str:
    """``V<n>`` and ``yy.mm.dd`` tokens of a file name, shown as a hint only (DEC-029: never used to choose
    the
    current file; two token orders exist, PHASE_03_SOURCE_FACTS C)."""
    stem = re.sub(r"\.dxf$", "", name or "", flags=re.IGNORECASE)
    versions = [f"V{int(v)}" for v in _VERSION_TOKEN.findall(stem)]
    dates = _DATE_TOKEN.findall(stem)
    return " ".join([*versions, *dates])[:64]


def _q(value: float) -> Decimal:
    return Decimal(repr(float(value))).quantize(_SIX, rounding=ROUND_HALF_EVEN)


def _fix_fonts() -> None:
    """Text boxes are measured with ezdxf's monospace fallback only (machine independent)."""
    global _fonts_fixed
    with _FONT_LOCK:
        if _fonts_fixed:
            return
        import logging

        from ezdxf.fonts import fonts

        fonts.font_manager.clear()
        # every text box now falls back to MonospaceFont; the "no font found" notice is expected, not an error
        logging.getLogger("ezdxf").setLevel(logging.ERROR)
        _fonts_fixed = True


def _load(data: bytes) -> Any:
    """``ezdxf.readfile`` semantics on bytes in memory (encoding detection; never touches the file system)."""
    from ezdxf import filemanagement
    from ezdxf.document import Drawing
    from ezdxf.filemanagement import dxf_stream_info
    from ezdxf.lldxf.tagger import binary_tags_loader

    try:
        if data.startswith(_BINARY_SIGNATURE):
            return Drawing.load(binary_tags_loader(data, errors="surrogateescape"))
        probe = data.decode("utf-8", errors="ignore")
        if "SECTION" not in probe[:4096] and "HEADER" not in probe[:4096]:
            raise DxfParseError(E_NOT_READABLE)
        info = dxf_stream_info(io.StringIO(probe, newline=None))
        text = data.decode(info.encoding, errors="surrogateescape")
        return filemanagement.read(io.StringIO(text, newline=None))
    except DxfParseError:
        raise
    except Exception as exc:  # any reader failure is a stable code, never the library message (T12)
        raise DxfParseError(E_NOT_READABLE) from exc


@dataclass(frozen=True)
class Header:
    dxf_version: str
    insunits_code: int | None

    @property
    def source_unit(self) -> str:
        return source_unit_of(self.insunits_code)


def read_header(data: bytes) -> Header:
    """``$ACADVER`` and ``$INSUNITS`` of the HEADER section (registration, DEC-029 / C-103): a tag scan of
    an ASCII
    DXF; a binary DXF is loaded with ezdxf. Raises :class:`DxfParseError` (``DXF_NOT_READABLE``)."""
    if data.startswith(_BINARY_SIGNATURE):
        doc = _load(data)
        raw = doc.header.get("$INSUNITS", None)
        return Header(str(doc.dxfversion)[:16], int(raw) if isinstance(raw, int) else None)
    lines = data.decode("utf-8", errors="ignore").splitlines()
    if len(lines) < 2 or lines[0].strip() not in {"0", "999"}:
        raise DxfParseError(E_NOT_READABLE)
    version = ""
    insunits: int | None = None
    in_header = False
    pending: str | None = None
    for i in range(0, len(lines) - 1, 2):
        code, value = lines[i].strip(), lines[i + 1].strip()
        if code == "2" and value == "HEADER":
            in_header = True
            continue
        if not in_header:
            if code == "2" and value in {"ENTITIES", "TABLES", "BLOCKS"}:
                break
            continue
        if code == "0" and value == "ENDSEC":
            break
        if code == "9":
            pending = value
            continue
        if pending == "$ACADVER" and code == "1":
            version = value[:16]
        elif pending == "$INSUNITS" and code == "70":
            try:
                insunits = int(value)
            except ValueError:
                insunits = None
    if not in_header:
        raise DxfParseError(E_NOT_READABLE)
    return Header(version, insunits)


class _Clock:
    def __init__(self, limits: Limits, now: Callable[[], float]) -> None:
        self.limits = limits
        self.now = now
        self.start = now()

    def check(self) -> None:
        if self.now() - self.start > self.limits.max_seconds:
            raise DxfParseError(E_TIME_LIMIT)


def _bbox(entity: Any, cache: Any) -> Any:
    from ezdxf import bbox
    from ezdxf.math import BoundingBox

    try:
        return bbox.extents([entity], cache=cache)
    except Exception:  # an entity ezdxf cannot measure has no box (never a crash of the run)
        return BoundingBox()


def _text_of(entity: Any) -> str:
    try:
        return decode_unicode_escape(str(entity.plain_text())).strip()
    except Exception:
        return ""


def _layer_colours(doc: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for layer in doc.layers:
        try:
            out[layer.dxf.name.casefold()] = abs(int(layer.dxf.color))
        except (AttributeError, TypeError, ValueError):  # a layer without a readable colour is skipped
            continue
    return out


def parse(
    data: bytes,
    *,
    rule_version: str = RULE_LEGACY_ACI1_V1,
    limits: Limits = DEFAULT_LIMITS,
    now: Callable[[], float] = time.monotonic,
) -> ParseResult:
    """Parse ``data`` read-only under ``rule_version``. Raises :class:`DxfParseError` (stable code)."""
    if rule_version not in SUPPORTED_RULES:
        raise DxfParseError(E_RULE_UNKNOWN)
    if len(data) > limits.max_bytes:
        raise DxfParseError(E_TOO_LARGE)
    clock = _Clock(limits, now)
    digest = sha256_hex(data)
    _fix_fonts()
    from ezdxf import bbox as ezbbox

    doc = _load(data)
    clock.check()
    msp = doc.modelspace()
    entities = list(msp)
    if len(entities) > limits.max_entities:
        raise DxfParseError(E_TOO_MANY_ENTITIES)
    raw_units = doc.header.get("$INSUNITS", None)
    try:
        insunits = int(raw_units) if raw_units is not None else None
    except (TypeError, ValueError):
        insunits = None
    unit = source_unit_of(insunits)
    file_warnings: Counter[str] = Counter()
    if unit == "UNKNOWN":
        file_warnings[W_UNITS_UNKNOWN] += 1
    elif unit == "UNITLESS":
        file_warnings[W_UNITLESS] += 1
    layer_colour = _layer_colours(doc)
    types: Counter[str] = Counter()
    cache = ezbbox.Cache()
    boxes: list[Any] = []
    for e in entities:
        t = e.dxftype()
        types[t] += 1
        colour = int(e.dxf.get("color", BYLAYER))
        if colour == BYLAYER and layer_colour.get(str(e.dxf.get("layer", "0")).casefold()) == RED:
            file_warnings[W_BYLAYER_RED] += 1
        elif colour == BYBLOCK:
            file_warnings[W_BYBLOCK] += 1
        if t == "INSERT":
            file_warnings[W_INSERT] += 1
        boxes.append(_bbox(e, cache))
        clock.check()
    try:
        paper = sum(len(list(layout)) for layout in doc.layouts if not layout.is_modelspace)
    except Exception:
        paper = 0
    if paper:
        file_warnings[W_PAPER_SPACE] += paper

    # step 1: red seeds (explicit ACI 1 only)
    seeds = [i for i, e in enumerate(entities) if int(e.dxf.get("color", BYLAYER)) == RED]
    if not seeds:
        file_warnings[W_NO_ACI1] += 1
    groups: dict[int, list[int]] = {s: [s] for s in seeds}
    mtext_inside: Counter[int] = Counter()
    other_inside: Counter[int] = Counter()
    # step 2: membership in model-space order (legacy loop order: entities outer, groups inner)
    for i, e in enumerate(entities):
        t = e.dxftype()
        if t == MEMBER_TEXT:
            try:
                point = e.get_placement()[1]
            except Exception:
                point = None
            if point is not None:
                for s in seeds:
                    if boxes[s].inside(point):
                        groups[s].append(i)
        elif t in MEMBER_GEOMETRY:
            for s in seeds:
                if boxes[i].has_data and boxes[s].contains(boxes[i]):
                    groups[s].append(i)
        elif t == "MTEXT" or t in OTHER_GEOMETRY:
            for s in seeds:
                if s != i and boxes[i].has_data and boxes[s].contains(boxes[i]):
                    (mtext_inside if t == "MTEXT" else other_inside)[s] += 1
        clock.check()

    # step 3: keep groups of more than 2 (legacy ``len(i) > 2``)
    kept: list[int] = []
    for s in seeds:
        if not boxes[s].has_data:
            file_warnings[W_EMPTY_SEED] += 1
        if len(groups[s]) > 2:
            kept.append(s)
        else:
            file_warnings[W_SMALL_GROUP] += 1
    membership: Counter[int] = Counter()
    for s in kept:
        for i in set(groups[s]):
            membership[i] += 1
    candidates: list[Candidate] = []
    for index, s in enumerate(kept):
        members = groups[s]
        unique = list(dict.fromkeys(members))
        seed = entities[s]
        seed_type = seed.dxftype()
        texts = tuple(
            t for t in (_text_of(entities[i]) for i in unique if entities[i].dxftype() == "TEXT") if t
        )
        warns: list[str] = []
        if not texts:
            warns.append(CW_NO_TEXT)
        if len(unique) < len(members):
            warns.append(CW_SEED_TWICE)
        if seed_type in TEXT_LIKE:
            warns.append(CW_SEED_TEXT)
        if seed_type == "INSERT":
            warns.append(CW_SEED_INSERT)
        if seed_type == "LWPOLYLINE" and not bool(getattr(seed, "closed", True)):
            warns.append(CW_SEED_OPEN)
        if any(membership[i] > 1 for i in unique):
            warns.append(CW_SHARED)
        if mtext_inside[s]:
            warns.append(CW_MTEXT)
        if other_inside[s]:
            warns.append(CW_OTHER)
        b = boxes[s]
        box = Box(_q(b.extmin.x), _q(b.extmin.y), _q(b.extmax.x), _q(b.extmax.y))
        if box.min_x == box.max_x or box.min_y == box.max_y:
            warns.append(CW_ZERO_AREA)
        candidates.append(
            Candidate(
                group_index=index,
                seed_handle=str(seed.dxf.handle),
                seed_type=seed_type,
                source_entity_handles=tuple(str(entities[i].dxf.handle) for i in unique),
                source_aci_color=RED,
                source_layer=str(seed.dxf.get("layer", "0"))[:255],
                geometry_types=tuple(sorted({entities[i].dxftype() for i in unique})),
                member_count=len(members),
                bbox=box,
                extracted_text_raw=texts,
                candidate_name_normalized=normalise_name(" ".join(texts))[:255],
                warnings=tuple(sorted(set(warns))),
            )
        )
    clock.check()
    note = coverage_note(file_warnings)
    return ParseResult(
        rule_version=rule_version,
        parser_version=parser_version(),
        sha256=digest,
        size_bytes=len(data),
        dxf_version=str(doc.dxfversion)[:16],
        insunits_code=insunits,
        source_unit=unit,
        entity_count=len(entities),
        entity_types=dict(sorted(types.items())),
        candidates=tuple(candidates),
        warnings=tuple(sorted(file_warnings.items())),
        red_seed_count=len(seeds),
        coverage_note=note,
    )


def coverage_note(warnings: Counter[str] | dict[str, int]) -> str:
    """Persian coverage note for the run (codes + counts only, T05)."""
    parts = []
    if warnings.get(W_BYLAYER_RED):
        parts.append(
            f"{warnings[W_BYLAYER_RED]} موجودیت با رنگ لایه قرمز (BYLAYER) در قاعده قدیمی دیده نمی‌شود"
        )
    if warnings.get(W_INSERT):
        parts.append(f"{warnings[W_INSERT]} بلوک (INSERT) باز نشده است")
    if warnings.get(W_BYBLOCK):
        parts.append(f"{warnings[W_BYBLOCK]} موجودیت با رنگ BYBLOCK بررسی نشده است")
    if warnings.get(W_SMALL_GROUP):
        parts.append(f"{warnings[W_SMALL_GROUP]} گروه قرمز با کمتر از ۳ عضو کنار گذاشته شد")
    if warnings.get(W_UNITS_UNKNOWN):
        parts.append("واحد فایل ($INSUNITS) معلوم نیست؛ ابعاد بدون تبدیل نمایش داده می‌شود")
    return "؛ ".join(parts)


def result_fingerprint(result: ParseResult) -> str:
    """SHA-256 over the deterministic content of a result (handles, boxes, counts, warnings; not the
    texts)."""
    h = hashlib.sha256()
    h.update(f"{result.rule_version}|{result.sha256}|{result.entity_count}|{result.source_unit}".encode())
    for c in result.candidates:
        h.update(
            "|".join(
                [
                    str(c.group_index),
                    ",".join(c.source_entity_handles),
                    str(c.member_count),
                    f"{c.bbox.min_x},{c.bbox.min_y},{c.bbox.max_x},{c.bbox.max_y}",
                    ",".join(c.warnings),
                ]
            ).encode()
        )
    for code, n in result.warnings:
        h.update(f"{code}={n}".encode())
    return h.hexdigest()


def summarise_many(results: Iterable[ParseResult]) -> dict[str, Any]:
    """Aggregate of several parses (golden harness): counts only."""
    rows = list(results)
    return {
        "files": len(rows),
        "entities": sum(r.entity_count for r in rows),
        "candidates": sum(r.candidate_count for r in rows),
        "units": dict(sorted(Counter(r.source_unit for r in rows).items())),
    }
