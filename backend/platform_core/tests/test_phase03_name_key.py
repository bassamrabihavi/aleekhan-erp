"""REV-0340: the die-name occurrence key (``diecode.excel_name_key``) keeps ``str.casefold``; its
deviation from Excel's case-insensitive compare (sharp s, final sigma) is pinned here and documented in the
function, in docs/engine/ERROR_CODES.md and docs/api/API_RUNTIME.md section 17. Pure functions, no DB."""

from __future__ import annotations

import pytest

from platform_core.engineering import diecode
from platform_core.engineering.dxf_parse import normalise_name


def test_casefold_choice_is_pinned_sharp_s_equals_ss() -> None:
    # documented deviation: Excel would keep "Straße" and "STRASSE" apart; casefold makes them one key
    assert diecode.excel_name_key("Straße") == diecode.excel_name_key("STRASSE") == "strasse"
    assert "Straße".lower() != "STRASSE".lower()  # what lower() would have done
    assert diecode.excel_name_key("ΟΔΟΣ") == diecode.excel_name_key("οδος")  # final sigma folds too


NAMES = ["تیغه اول", "تيغه اول", "تیغه\u200cاول", "Die-A 12", "تیغه 12 cm"]  # noqa: RUF001 - Persian text


@pytest.mark.parametrize("name", NAMES)
def test_persian_arabic_digits_and_ascii_are_identical_to_lower(name: str) -> None:
    assert diecode.excel_name_key(name) == name.lower()


def test_excel_key_keeps_what_display_normalisation_folds() -> None:
    """REV-0333 / REV-0339: ي/ی, ZWNJ and extra spaces are different sequence keys; only the display key
    (``normalise_name``) folds them - the basis of the NEAR_DUPLICATE_DIE_NAME warning."""
    a, b = "تیغه اول", "تیغه  اول"
    assert diecode.excel_name_key(a) != diecode.excel_name_key(b)
    assert normalise_name(a) == normalise_name(b)
    assert diecode.excel_name_key("تيغه") != diecode.excel_name_key("تیغه")
    assert normalise_name("تيغه") == normalise_name("تیغه")
