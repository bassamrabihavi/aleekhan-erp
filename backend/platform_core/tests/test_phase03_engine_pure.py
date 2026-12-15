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


def test_only_the_live_product_scope_is_a_rule_spec() -> None:
    with pytest.raises(AleekhanError):
        diecode.rule_spec("PRODUCT_MATERIAL")  # superseded reading (REV-0332)
    spec = diecode.rule_spec("PRODUCT")
    assert spec["spec_version"] == 3 and spec["seq"] == "FIRST_OCCURRENCES_IN_SCOPE_PLUS_1"
    assert spec["name_key"] == "EXCEL_TEXT_CASEFOLD"
    v1 = {**spec, "spec_version": 1, "seq": "DISTINCT_NAMES_IN_SCOPE_PLUS_1"}
    v2 = {k: v for k, v in spec.items() if k != "name_key"} | {"spec_version": 2}  # normalised-key reading
    for old in (v1, v2):
        with pytest.raises(RuleNotApproved):
            diecode.spec_scope(old)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("تيغه", "تیغه"),  # Arabic ي vs Persian ی
        ("كف", "کف"),  # Arabic ك vs Persian ک
        ("تیغه اول", "تیغه  اول"),  # an extra inner space
        ("تیغه", "تیغه "),  # a trailing space
        ("نیم‌فاصله", "نیم فاصله"),  # ZWNJ vs space
    ],
)
def test_sequence_name_key_is_excel_text_no_folding(a: str, b: str) -> None:
    """REV-0333: the sequence / reuse key compares names as the live COUNTIFS / MATCH do."""
    assert diecode.name_key(a) != diecode.name_key(b)
    assert dxf_parse.normalise_name(a) == dxf_parse.normalise_name(b)  # display / search folding only
    state = diecode.SequenceState()
    state.record("0012", "WOOD", diecode.name_key(a), 1)
    assert state.propose("0012", "WOOD", diecode.name_key(b)) == (2, False)  # a new first occurrence


def test_sequence_name_key_is_case_insensitive_and_refuses_blank_or_too_long() -> None:
    assert diecode.name_key("Die-A") == diecode.name_key("die-a")
    assert diecode.excel_name_key(12.0) == "12" and diecode.excel_name_key(None) == ""
    for bad in ("", "   "):
        with pytest.raises(AleekhanError):
            diecode.name_key(bad)
    with pytest.raises(AleekhanError):
        diecode.name_key("x" * (diecode.NAME_KEY_MAX + 1))


def test_golden_replay_keys_names_like_excel() -> None:
    rows = [
        diecode.TrackerRow("9999", "07", "0012", "WOOD", "تیغه", "99990700120101", True),
        diecode.TrackerRow("9999", "07", "0012", "WOOD", "تيغه", "99990700120102", True),
        diecode.TrackerRow("9999", "07", "0012", "WOOD", "تیغه", "99990700120101", True),  # reuse
    ]
    r = diecode.replay(rows)
    assert (r.formula_matched, r.mismatch_indexes) == (3, ())


@given(_names)
@settings(max_examples=200, deadline=None)
def test_sequence_property_same_key_reuses_new_name_gets_next(names: list[str]) -> None:
    """seq of a new key = first occurrences in the product + 1; the same (product, material, name) reuses."""
    state = diecode.SequenceState()
    seen: dict[str, int] = {}
    for n in names:
        seq, reused = state.propose("0012", "WOOD", n)
        if n in seen:
            assert reused and seq == seen[n]
        else:
            assert not reused and seq == len(seen) + 1
            seen[n] = seq
        state.record("0012", "WOOD", n, seq)
    assert sorted(seen.values()) == list(range(1, len(seen) + 1))  # contiguous, no duplicate


def test_live_rule_counts_per_product_number_across_materials() -> None:
    """The scope is the product number only: a second material continues the count (REV-0332)."""
    used = [("0012", "WOOD", "a", 1, False), ("0012", "WOOD", "b", 2, False)]
    state = diecode.state_from("PRODUCT", used)
    assert state.propose("0012", "METAL", "a") == (3, False)  # same name, other material: a new key
    assert state.propose("0012", "WOOD", "a") == (1, True)
    assert state.propose("0099", "WOOD", "a") == (1, False)  # another product number starts at 01
    with pytest.raises(RuleNotApproved):
        diecode.state_from("PRODUCT_MATERIAL", used)


def test_live_rule_is_a_count_not_max_plus_one() -> None:
    """Legacy gaps do not matter: two legacy codes ...07 and ...31 make the next new name 03."""
    used = [("0012", "WOOD", "a", 7, True), ("0012", "WOOD", "b", 31, True)]
    assert diecode.state_from("PRODUCT", used).propose("0012", "WOOD", "c") == (3, False)


def test_legacy_rows_count_a_first_occurrence_per_product_and_name() -> None:
    """A static row's COUNTIFS ignores the material: the same name in a second material is not a new first."""
    used = [
        ("0012", "WOOD", "a", 1, True),
        ("0012", "METAL", "a", 2, True),  # legacy: (product, name) already seen -> not counted
        ("0012", "WOOD", "b", 3, True),
    ]
    state = diecode.state_from("PRODUCT", used)
    assert state.propose("0012", "WOOD", "c") == (3, False)
    assert state.propose("0012", "METAL", "a") == (2, True)  # reuse takes the I of the first row of the key
    # the same rows as formula rows: the second material IS a first occurrence
    formula = [(p, m, k, q, False) for p, m, k, q, _ in used]
    assert diecode.state_from("PRODUCT", formula).propose("0012", "WOOD", "c") == (4, False)


def test_reuse_takes_the_first_rows_sequence_and_unknown_stays_unknown() -> None:
    state = diecode.SequenceState()
    state.record("0012", "WOOD", "a", None, legacy=True)  # a legacy row without a readable code
    state.record("0012", "WOOD", "a", 5, legacy=True)
    assert state.propose("0012", "WOOD", "a") == (None, True)
    assert state.propose("0012", "WOOD", "b") == (2, False)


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


def test_golden_replay_follows_the_live_formula_with_legacy_rows() -> None:
    rows = [
        _row("a", "99990700120105", formula=False),  # legacy: I = 05, first (0012, a)
        _row("a", "99990700120206", formula=False, material="METAL"),  # legacy: not a first (same name)
        diecode.TrackerRow("9999", "07", "", "WOOD", "z", "", True),  # blank product row: ignored
        _row("b", "99990700120102"),  # 1 first above -> 02
        _row("a", "99990700120105"),  # reuse of the first (WOOD, a) row -> 05
        _row("a", "99990700120206", material="METAL"),  # reuse of the legacy METAL row -> 06
        _row("c", "99990700120203", material="METAL"),  # 2 firsts above -> 03
        diecode.TrackerRow("9999", "", "0012", "WOOD", "d", "99990700120104", True),  # no T: skipped, counted
        _row("e", "99990700120105"),  # 4 firsts above -> 05, the code says 05
    ]
    r = diecode.replay(rows)
    assert (r.formula_rows, r.formula_matched, r.skipped_indexes, r.mismatch_indexes) == (6, 5, (7,), ())
    assert r.reproduces_all_checkable and not r.complete and r.summary()["checkable"] == 5


def test_golden_formula_row_without_a_code_feeds_the_sequence_but_is_not_a_code() -> None:
    """03.6: a formula row whose cell is not a 14-digit code (the formula built no code) is counted as
    ``formula_invalid_code_rows``, never checked, and still takes its place in the sequence."""
    rows = [
        diecode.TrackerRow("9999", "07", "0012", "WOOD", "a", "99990700120101", True),
        diecode.TrackerRow("9999", "07", "0012", "WOOD", "b", "9999", True),  # no code built: seq 02 used
        diecode.TrackerRow("9999", "07", "0012", "WOOD", "c", "99990700120103", True),
    ]
    r = diecode.replay(rows)
    assert (r.formula_rows, r.formula_codes, r.formula_matched, r.invalid_code_indexes) == (3, 2, 2, (1,))
    assert r.complete and r.summary()["formula_invalid_code_rows"] == 1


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
