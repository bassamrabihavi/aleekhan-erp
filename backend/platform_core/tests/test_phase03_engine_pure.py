"""PHASE_03 / 03.3 pure engine parts (no database): the DXF parser on synthetic drawings built in memory, the
DEC-008 die-code builder / sequence / golden replay (unit + property), the tracker rules, the state machines
(= the 0031 DB guard edges) and the refusal catalogue (golden). Synthetic data only - no private file."""

from __future__ import annotations

import io
import json
import logging
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from ezdxf.filemanagement import new as new_dxf
from hypothesis import given, settings
from hypothesis import strategies as st

from platform_core.engine.errors import AleekhanError, RuleNotApproved
from platform_core.engineering import cliches, diecode, dxf_parse, machines, refusals, tracker_rules
from platform_core.engineering.refusals import Reason

logging.getLogger("ezdxf").setLevel(logging.WARNING)  # new_dxf() logs every default dictionary
GOLDEN = Path(__file__).parent / "golden" / "phase03_refusals.golden.json"
GUARDS = import_module("platform_core.migrations.0031_phase03_db_guards")


# --------------------------------------------------------------------------------------- synthetic drawings
def _doc(insunits: int | None = 5) -> Any:
    doc = new_dxf("R2013")
    if insunits is None:
        del doc.header["$INSUNITS"]  # ezdxf.new writes 6 (m) by default: drop it to test a missing header
    else:
        doc.header["$INSUNITS"] = insunits
    return doc


def _bytes(doc: Any) -> bytes:
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


def _rect(msp: Any, x: float, y: float, w: float, h: float, **attrs: Any) -> Any:
    return msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs=attrs)


def _die_drawing(groups: int = 2, *, insunits: int | None = 5) -> bytes:
    doc = _doc(insunits)
    msp = doc.modelspace()
    for g in range(groups):
        x = g * 100.0
        _rect(msp, x, 0, 50, 30, color=1)
        msp.add_text(f"تیغه ساختگی {g}", dxfattribs={"color": 7, "height": 2}).set_placement((x + 5, 5))
        msp.add_circle((x + 25, 15), 3)
    return _bytes(doc)


def test_parser_groups_red_contours_with_their_texts_and_hashes_the_source() -> None:
    data = _die_drawing(2)
    r = dxf_parse.parse(data)
    assert r.sha256 == dxf_parse.sha256_hex(data)
    assert r.source_unit == "CM" and r.insunits_code == 5
    assert r.candidate_count == 2
    assert [c.group_index for c in r.candidates] == [0, 1]
    for c in r.candidates:
        assert c.source_aci_color == 1
        assert c.member_count > 2  # LEGACY_ACI1_V1 keeps groups with more than 2 members
        assert c.bbox.min_x < c.bbox.max_x and c.bbox.min_y < c.bbox.max_y
        assert c.extracted_text_raw and c.candidate_name_normalized.startswith("تیغه ساختگی")
    # deterministic: same bytes -> same fingerprint
    assert dxf_parse.parse(data).summary()["fingerprint"] == r.summary()["fingerprint"]


def test_parser_never_proposes_a_code_and_summary_is_counts_and_hashes_only() -> None:
    r = dxf_parse.parse(_die_drawing(1))
    summary = r.summary()
    text = json.dumps(summary, ensure_ascii=False)
    assert "تیغه" not in text  # no names / texts in the summary
    for c in r.candidates:
        assert not hasattr(c, "code") and not hasattr(c, "die_code")  # ENG-02


def test_parser_small_groups_are_dropped_with_a_warning() -> None:
    doc = _doc()
    msp = doc.modelspace()
    _rect(msp, 0, 0, 10, 10, color=1)  # seed alone (self + nothing else) -> dropped
    r = dxf_parse.parse(_bytes(doc))
    assert r.candidate_count == 0
    assert (
        dict(r.warnings).get("SMALL_GROUP_DROPPED", 0) >= 1
        or "SMALL_GROUP_DROPPED" in r.summary()["warnings"]
    )


def test_parser_reports_unknown_units_never_assumes_millimetres() -> None:
    r = dxf_parse.parse(_die_drawing(1, insunits=None))
    assert r.source_unit in ("UNKNOWN", "UNITLESS")
    assert r.source_unit != "MM"


def test_parser_no_red_entity_warns_and_returns_no_candidate() -> None:
    doc = _doc()
    _rect(doc.modelspace(), 0, 0, 10, 10, color=3)
    r = dxf_parse.parse(_bytes(doc))
    assert r.candidate_count == 0
    assert "NO_ACI1_ENTITY" in r.summary()["warnings"]


@pytest.mark.parametrize("payload", [b"", b"not a dxf at all", b"0\nSECTION\n2\nENTITIES\n0\nGARBAGE"])
def test_parser_refuses_unreadable_bytes_with_a_stable_code(payload: bytes) -> None:
    with pytest.raises(dxf_parse.DxfParseError) as exc:
        dxf_parse.parse(payload)
    assert exc.value.code in dxf_parse.ERROR_CODES


def test_parser_limits_are_enforced() -> None:
    data = _die_drawing(3)
    with pytest.raises(dxf_parse.DxfParseError) as exc:
        dxf_parse.parse(data, limits=dxf_parse.Limits(max_bytes=10))
    assert exc.value.code == dxf_parse.E_TOO_LARGE
    with pytest.raises(dxf_parse.DxfParseError) as exc2:
        dxf_parse.parse(data, limits=dxf_parse.Limits(max_entities=2))
    assert exc2.value.code == dxf_parse.E_TOO_MANY_ENTITIES
    with pytest.raises(dxf_parse.DxfParseError) as exc3:
        dxf_parse.parse(data, rule_version="NO_SUCH_RULE")
    assert exc3.value.code == dxf_parse.E_RULE_UNKNOWN


def test_red_text_seed_uses_the_monospace_fallback_deterministically() -> None:
    doc = _doc()
    msp = doc.modelspace()
    msp.add_text("SEED", dxfattribs={"color": 1, "height": 5}).set_placement((0, 0))
    data = _bytes(doc)
    a = dxf_parse.parse(data)
    b = dxf_parse.parse(data)
    assert a.summary()["fingerprint"] == b.summary()["fingerprint"]
    assert a.red_seed_count == 1


def test_read_header_reads_version_and_units_without_ezdxf_for_ascii() -> None:
    h = dxf_parse.read_header(_die_drawing(1))
    assert h.dxf_version == "AC1027" and h.insunits_code == 5 and h.source_unit == "CM"
    with pytest.raises(dxf_parse.DxfParseError):
        dxf_parse.read_header(b"hello")


@pytest.mark.parametrize(
    ("name", "hint"),
    [("die_V3_05.06.07.dxf", "V3 05.06.07"), ("05.06.07 v12.DXF", "V12 05.06.07"), ("plain.dxf", "")],
)
def test_filename_hint_is_tokens_only(name: str, hint: str) -> None:
    assert dxf_parse.filename_hint(name) == hint


@given(st.text(max_size=60))
@settings(max_examples=150, deadline=None)
def test_normalise_name_is_idempotent_and_unifies_arabic_letters(text: str) -> None:
    once = dxf_parse.normalise_name(text)
    assert dxf_parse.normalise_name(once) == once
    assert "ي" not in once and "ك" not in once and "‌" not in once
    assert once == once.strip()


# ------------------------------------------------------------------------------------------ die codes
def test_build_and_parse_die_code_keep_leading_zeros_as_text() -> None:
    code = diecode.build_die_code("0099", "07", "0012", "WOOD", 3)
    assert code == "00990700120103" and isinstance(code, str) and len(code) == 14
    parts = diecode.parse_die_code(code)
    assert (parts.prefix, parts.type_segment, parts.product_segment, parts.material, parts.seq) == (
        "0099",
        "07",
        "0012",
        "WOOD",
        3,
    )


@pytest.mark.parametrize(
    "bad",
    [
        (99, "07", "0012", "WOOD", 1),  # integer prefix is refused, never padded
        ("0099", "7", "0012", "WOOD", 1),
        ("0099", "07", "12", "WOOD", 1),
        ("0099", "07", "0012", "PLASTIC", 1),
        ("0099", "07", "0012", "WOOD", 0),
    ],
)
def test_build_die_code_refuses_bad_segments(bad: tuple[Any, ...]) -> None:
    with pytest.raises(AleekhanError):
        diecode.build_die_code(*bad)


def test_sequence_99_is_the_end() -> None:
    assert diecode.seq_segment(99) == "99"
    with pytest.raises(AleekhanError) as exc:
        diecode.seq_segment(100)
    assert exc.value.errors[0].code == Reason.DIE_CODE_SEQUENCE_EXHAUSTED


def test_unknown_rule_spec_is_rule_not_approved() -> None:
    with pytest.raises(RuleNotApproved):
        diecode.spec_scope({"synthetic": True})
    assert diecode.spec_scope(diecode.rule_spec("PRODUCT")) == "PRODUCT"


_names = st.lists(st.sampled_from(["a", "b", "c", "d", "e"]), min_size=1, max_size=30)


@given(_names, st.sampled_from(["PRODUCT", "PRODUCT_MATERIAL"]))
@settings(max_examples=200, deadline=None)
def test_sequence_property_same_key_reuses_new_name_gets_next(names: list[str], scope: str) -> None:
    """seq of a new name = distinct names in scope + 1; the same (product, material, name) reuses its seq."""
    state = diecode.SequenceState(scope)
    seen: dict[str, int] = {}
    for n in names:
        seq, reused = state.propose("p1", "WOOD", n)
        if n in seen:
            assert reused and seq == seen[n]
        else:
            assert not reused and seq == len(seen) + 1
            seen[n] = seq
            state.record("p1", "WOOD", n, seq)
    assert sorted(seen.values()) == list(range(1, len(seen) + 1))  # contiguous, no duplicate


def test_scopes_differ_on_a_second_material() -> None:
    used = [("p", "WOOD", "a", 1), ("p", "WOOD", "b", 2)]
    assert diecode.state_from("PRODUCT", used).propose("p", "METAL", "c") == (3, False)
    assert diecode.state_from("PRODUCT_MATERIAL", used).propose("p", "METAL", "c") == (1, False)


def _row(name: str, code: str, *, formula: bool = True, material: str = "WOOD") -> diecode.TrackerRow:
    return diecode.TrackerRow("9999", "07", "0012", material, name, code, formula)


def test_golden_replay_counts_reproduced_formula_codes() -> None:
    rows = [
        _row("a", "99990700120101"),
        _row("b", "99990700120102"),
        _row("a", "99990700120101"),  # reuse
        _row("c", "99990700120199"),  # not what the rule gives
        _row("x", "12345", formula=False),  # pasted, not checked
    ]
    r = diecode.replay(rows, "PRODUCT")
    assert (r.rows, r.formula_rows, r.formula_matched) == (5, 4, 3)
    assert r.mismatch_indexes == (3,) and not r.complete
    ok = diecode.replay(rows[:3], "PRODUCT")
    assert ok.complete and ok.summary()["not_reproduced"] == 0


# ------------------------------------------------------------------------------------------ tracker rules
@pytest.mark.parametrize(
    ("value", "validation"),
    [
        (None, "EMPTY"),
        ("", "EMPTY"),
        ("01234567890123", "VALID"),
        ("‏01234567890123", "VALID"),
        (1234567890123, "WRONG_LENGTH"),  # lost leading zero: never padded
        (1.5, "NOT_DIGITS"),
        ("0123-456", "NOT_DIGITS"),
    ],
)
def test_classify_code_cell(value: Any, validation: str) -> None:
    cell = tracker_rules.classify_code_cell(value)
    assert cell.validation == validation
    assert (cell.code is not None) == (validation == "VALID")


def test_legacy_exception_reasons() -> None:
    rule = tracker_rules.RuleView("9999", frozenset({"07"}))
    assert tracker_rules.legacy_exception("99990700120101", product_no="0012", rule=rule) is None
    assert tracker_rules.legacy_exception("88880700120101", product_no="0012", rule=rule) == "OTHER_PREFIX"
    assert (
        tracker_rules.legacy_exception("99990700130101", product_no="0012", rule=rule) == "PRODUCT_MISMATCH"
    )
    assert tracker_rules.legacy_exception("99990700120001", product_no="0012", rule=rule) == "TYPE_SEGMENT_00"
    assert (
        tracker_rules.legacy_exception("99990800120101", product_no="0012", rule=rule)
        == "TYPE_SEGMENT_UNMAPPED"
    )


def test_link_suggestions_are_deterministic_and_ranked() -> None:
    dies = [
        tracker_rules.DieFacts("d2", None, "تیغه الف", "0012", frozenset()),
        tracker_rules.DieFacts("d1", "99990700120101", "x", None, frozenset()),
        tracker_rules.DieFacts("d3", None, "y", None, frozenset({"syn.dxf"})),
    ]
    entry = tracker_rules.EntryFacts("99990700120101", "تیغه  الف", "0012", "SYN.dxf")
    got = tracker_rules.suggest_links(entry, dies)
    assert [(s.die_id, s.basis) for s in got] == [
        ("d1", "CODE_EXACT"),
        ("d2", "NAME_PRODUCT"),
        ("d3", "FILE_NAME"),
    ]
    assert tracker_rules.duplicate_codes(["a", "b", "a", None]) == {"a": 2}


# ------------------------------------------------------------------------------------------- cliches
def test_cliche_differences() -> None:
    a = {"length_mm": Decimal("100.0"), "width_mm": Decimal("50"), "brand_label": "X"}
    b = {"length_mm": Decimal("100"), "width_mm": Decimal("51"), "brand_label": " x "}
    assert cliches.cliche_differences([a, b]) == ["width"]
    assert cliches.cliche_differences([a, dict(a)]) == []


# ---------------------------------------------------------------------------------------- state machines
def test_engine_machines_equal_the_0031_db_guard_edges() -> None:
    assert dict(machines.EDGES) == dict(GUARDS.LIFECYCLES)


# ---------------------------------------------------------------------------------------------- refusals
def _catalogue() -> dict[str, Any]:
    return {
        r.value: {"code": str(refusals.REASON_CODE[r]), "decision": refusals.REASON_DECISION.get(r)}
        for r in Reason
    }


def test_refusal_catalogue_matches_golden() -> None:
    assert json.loads(GOLDEN.read_text(encoding="utf-8"))["refusals"] == _catalogue()


def test_open_decisions_are_rule_not_approved() -> None:
    for reason, dec in (
        (Reason.SKIVING_F_CONVERSION_NOT_DECIDED, "DEC-065"),
        (Reason.WATCHED_FOLDER_NOT_DECIDED, "DEC-066"),
        (Reason.AT_RISK_NOT_DECIDED, "DEC-067"),
        (Reason.PACKAGE_RELEASE_BLOCKED, "DEC-063"),
    ):
        exc = refusals.error(reason)
        assert isinstance(exc, RuleNotApproved) and dec in str(exc.decision_id), reason
