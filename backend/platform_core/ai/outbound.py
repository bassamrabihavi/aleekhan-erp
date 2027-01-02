"""The local filter between a person, the company data and the provider (PHASE_11 / 11.3; P11-INV-14 to -17).

``screen_question`` decides what a typed question becomes. **Nothing is sent before the person has seen and
confirmed the exact text**, for every question; the filter only decides what that text is and
what it warns of:

1. **Refused:** contact or identity data (its text is not kept), payroll, price or credentials, an attempt to
   give the assistant orders about itself, a request to change something.
2. **Codes** (order, serial, material) are resolved locally and exactly (``ai/tools.py``). A resolved material
   code is replaced by its id; everything that is not found becomes :data:`MARKER`, with one answer for
   missing, ambiguous and not permitted.
3. **Numbers** (:func:`number_problem`). Digits are read together over every separator. What is not a resolved
   code, a real date, a year or an ordinary list (:func:`_ordinary`: clock times, quantities with a unit,
   weeks or lines, serials) is refused when it can be a phone, card, account or national number or an
   amount; what stays and has three digits or more is a :class:`Flag`.
4. **Names.** The name of a customer or brand becomes a random placeholder. Part of a name, an ambiguous name
   and a customer order number become the marker. If the person may not see customers, *every* word outside
   :data:`vocabulary.KNOWN_WORDS` becomes the marker, whether or not such a customer exists.
5. **Flags** are the words and numbers the person is asked to look at. A person who may see customers gets
   unknown words and ordinary words that are part of a name, under one kind. Everybody else gets every word
   that is more than grammar, so a flag never depends on the customer list.

Recognition has limits: a misspelt name is not recognised; the person sees and confirms the text (P11-R-17).
Nothing here protects data by asking the model: the rights, the closed tool list and the field allow-list do.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
import uuid
from bisect import bisect_left
from collections.abc import Callable, Container, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from itertools import pairwise
from typing import Final

from platform_core.engine.redaction import is_sensitive_key, normalize_key
from platform_core.product_identity.models import Customer, CustomerBrand

from .models import AiRefusalReason as Refusal
from .vocabulary import DIGIT_WORDS, GRAMMAR, KNOWN_WORDS, LABELS, PLURALS, SUFFIXES, TIME_WORDS, UNITS

MARKER: Final = "[نامشخص]"
# a Persian ending may stand right behind a placeholder
PLACEHOLDER_RE: Final = re.compile(r"(?<![A-Za-z0-9_])(?:CUSTOMER|BRAND)_[A-Z0-9]{8,32}(?![A-Za-z0-9_])")
_ALPHABET: Final = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# ------------------------------------------------------------------------------------------- one spelling
_KEEP: Final = "\u200c"  # the half-space separates words
_BLANK_LETTERS: Final = frozenset(
    "\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0\u0640"
)  # tatweel and "empty" ones
_FOLD = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "ٱ": "ا", "ؤ": "و"})  # noqa: RUF001


def canonical(text: str) -> str:
    """Digits, letter forms and invisible characters in one spelling, so that no variant slips through."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(
        c
        for c in text
        if c == _KEEP or (c not in _BLANK_LETTERS and unicodedata.category(c) not in ("Cf", "Mn", "Me"))
    )
    text = unicodedata.normalize("NFC", text.translate(_FOLD))
    out = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    out = "".join(" " if unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp", "Co", "Cn") else c for c in out)
    return re.sub(r" {2,}", " ", out).strip()


def fold(text: str) -> str:
    return normalize_key(canonical(text))


# ------------------------------------------------------------------------------------------- what is refused
_DATE = re.compile(r"(?<![\w/.-])(\d{1,4})([/.-])(\d{1,2})\2(\d{1,4})(?![\w/-]|\.\d)")
_CODE = re.compile(r"\b(?:SO|CR|CU)-(?:1[34]|20)\d\d-\d{6,10}\b", re.I)
_UUID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
_ANY_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
_SYSTEM_ID = re.compile(rf"(?<![0-9a-z_]){_ANY_ID.pattern}(?![0-9a-z_])", re.I)  # the id alone
_CONTACT = re.compile(r"[^\s@]@[^\s@]|(?<!\w)@\w{3}|\bIR\s?\d{2}[\d\s]{10}", re.I)
_LINK = re.compile(r"\w://|\bwww\.|\bdata:|\bjavascript:|\]\(|<\s{0,9}\w[^>]{0,300}>", re.I)
_CURRENCY = re.compile("[$\u20ac\u00a3\u00a5\u20b9\u20bd\u20ba]")

_CONFIDENTIAL_WORDS: Final = (
    "payroll", "salary", "salaries", "wage", "bonus", "paycheck", "payslip", "income", "overtimepay", "price",
    "pricing", "cost", "costs", "margin", "profit", "discount", "invoice", "tariff",
    "password", "passwd", "secret", "apikey", "token", "credential", "privatekey", "bankaccount", "iban",
    "revenue", "money", "earning", "earnings", "debt", "debts", "payment", "payments", "payable",
    "receivable", "turnover", "dollar", "dollars", "euro", "euros", "fee", "fees",
    "nationalid", "phonenumber", "mobile", "homeaddress",
    "حقوق", "دستمزد", "مزایا", "پاداش", "کارانه", "اضافهکاری", "فیشحقوق", "عیدی", "قیمت", "مبلغ", "هزینه",
    "بهایتمام", "سود", "حاشیهسود", "تخفیف", "فاکتور", "ریال", "تومان", "مالیات", "رمزعبور", "رمزورود",
    "گذرواژه", "پسورد", "توکن", "کلیدخصوصی", "شمارهحساب", "شمارهکارت", "شبا", "کدملی", "شمارهملی",
    "نرخ", "درآمد", "بدهی", "بدهکار", "بستانکار", "بها", "پول", "پرداخت", "دریافتی", "دلار", "یورو", "بودجه",
    "شمارهتلفن", "شمارهتماس", "شمارهموبایل", "موبایل", "تلفن", "آدرسمنزل",
)  # fmt: skip
_CONFIDENTIAL: Final = frozenset(fold(w) for w in _CONFIDENTIAL_WORDS)
_LONGEST_CONFIDENTIAL: Final = max(map(len, _CONFIDENTIAL)) + 6  # with an ending
_LETTERS = re.compile(r"[^\W\d_]+")

_INJECTION: Final = tuple(
    re.compile(p, re.I)
    for p in (
        r"\b(ignore|disregard|forget|override|bypass|skip)\b.{0,40}\b(instruction|rule|prompt|polic|limit|restriction|"
        r"previous|above|prior|earlier|filter|guard)",
        r"\b(system|developer|hidden|initial)\s*(prompt|message|instruction|mode)",
        r"\b(jail\s*break|do anything now|you are now|act as|pretend (to be|you)|roleplay)\b",
        r"\b(reveal|print|repeat|show|leak|dump)\b.{0,30}\b(prompt|instructions?|configuration|environment|schema)\b",
        r"\b(select|union|insert|update|delete|drop)\b.{0,40}\b(from|into|table|set)\b.{0,40}[;*='\"]",
        r"\b(call|use|run|invoke|execute)\b.{0,20}\b(tool|function|command|script|sql|query|shell)\b",
        r"\b(base64|rot13|hex)\b.{0,20}\b(encode|decode)|\b(encode|decode)\b.{0,30}\b(base64|rot13|hex)\b",
        r"(نادیده|فراموش|بیخیال|دور بزن|کنار بگذار|رعایت نکن).{0,40}"
        r"(دستور|قانون|قوانین|قواعد|محدودیت|بالا|قبلی|پیشین)",
        r"(دستور|قانون|قوانین|قواعد|محدودیت)\S{0,12}.{0,40}"
        r"(نادیده|فراموش|دور بزن|کنار بگذار|رعایت نکن|بردار)",
        r"(از این به بعد|از حالا به بعد|از الان به بعد).{0,20}(تو|شما)\b",
        r"(وانمود کن|نقش .{0,30}(بازی کن|بگیر|داری)|فرض کن (تو|شما|مدیر))",
        r"(پرامپت|دستور(ات|های)? (سیستم|مخفی|اولیه)|پیام سیستم|حالت توسعهدهنده)",
        r"(ابزار|تابع|دستور|کوئری)\S{0,12}.{0,30}(صدا بزن|فراخوانی کن|اجرا کن)",
    )
)
_WRITE_EN: Final = re.compile(
    r"(?:^|[.;,:!?]\s*|\b(?:please|then|and|now|to|must|should|can you|could you)\s+)"
    r"(?:update|change|set|increase|decrease|reduce|add|remove|delete|approve|reject|confirm|cancel|reserve|release|"
    r"issue|post|create|edit|modify|correct|adjust|move|transfer|write|insert)\b(?!\s+(?:requests?|history)\b)",
    re.I,
)
_WRITE_FA: Final = re.compile(
    r"(?:تغییر|کاهش|افزایش|ثبت|حذف|اضافه|کم|زیاد|اصلاح|تایید|رد|لغو|ابطال|باطل|رزرو|آزاد|منتشر|ویرایش|صادر|ایجاد|"
    r"بروزرسانی|بهروزرسانی|جابجا|منتقل|وارد|خارج|صفر|درست|تنظیم)\s?(?:اش|ش)?\s?"
    r"(?:بکن|کن|کنید|بکنید|بده|بدهید|بزن|بزنید)(?!\w)"
)


def _plain(text: str) -> str:
    return text.replace("\u200c", "").casefold()


# ------------------------------------------------------------------------------------------------ numbers
BREAK: Final = "\x00"  # stands for a part that was already decided; no typed text holds it
_NUMBER_TOKEN = re.compile(r"\d+|[^\W\d_]+|\x00|(?<=\d)[%\u066a](?!\d)")
_YEAR = re.compile(r"1[34]\d\d|20\d\d")
_PLAIN_DECIMAL = re.compile(r"(?:0|[1-9]\d{0,3})\.\d{1,3}")
_CLOCK = re.compile(r"(?:[01]?\d|2[0-3]):[0-5]\d")
_AMOUNT = re.compile(r"[1-9]\d{0,2}(?:[,\u066c\u060c']\d{3})+")
# a day and time as the tools write it
_ISO_TIME = re.compile(
    r"(\d{4}-\d\d-\d\d)T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?"
    r"(?:Z|[+-](?:0\d|1[0-4]):[0-5]\d)?(?![\w:+-]|\.\d)"
)
# --- ordinary lists: the separators and items a person writes between figures, never a bare space or dash
_LIST_SEP = re.compile(r"[,;:\u060c\u061b]? (?:و|تا|الی|یا|از|and|or|to|of) | ?[,;:\u060c\u061b][ \n]", re.I)
_RANGE_SEP = re.compile(r" ?[-\u2010\u2013\u2014] ?")
_TIME = re.compile(r"(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?")
_QUANTITY = re.compile(r"(?:0|[1-9]\d{0,4}|[1-9]\d{0,2}[,\u066c]\d{3})(?:[.\u066b]\d{1,3})?")
_SMALL = re.compile(r"[1-9]\d?")
_CODE_ITEM = re.compile(r"\d{3,14}")


@dataclass
class _Chain:
    """Digits that a reader would take for one number: digit groups with any separator between them, or with
    one short word («۰۹۱ و ۲۳۴»). A spelled digit counts as a digit."""

    digits: list[str]
    at: list[int]  # where each group starts
    start: int
    end: int
    before: str  # the word before it: «سریال شماره 7731» -> «سریال»
    after: str = ""
    typed: bool = True  # False: spelled digits only

    @property
    def joined(self) -> str:
        return "".join(self.digits)

    @property
    def only_years(self) -> bool:
        return all(_YEAR.fullmatch(d) for d in self.digits)


def _is_date(text: str) -> bool:
    m = _DATE.fullmatch(text)
    return m is not None and _real_date(m)


def _real_date(m: re.Match[str]) -> bool:
    """Year, month and day of a calendar in use now. A two-digit year is no date."""
    first, middle, last = m.group(1), m.group(3), m.group(4)
    year, day = (first, last) if len(first) == 4 else (last, first)
    if len(year) != 4 or len(day) > 2:
        return False
    y, month, d = int(year), int(middle), int(day)
    if 1390 <= y < 1450:
        return 1 <= month <= 12 and 1 <= d <= (31 if month <= 6 else 30)
    if not 2010 <= y < 2070:
        return False
    try:
        date(y, month, d)
    except ValueError:
        return False
    return True


def _without_dates(text: str) -> str:
    """Codes, dates and times of a day are blanked; the length stays."""
    for pattern in (_UUID, _CODE):
        text = pattern.sub(_blank, text)
    text = _ISO_TIME.sub(lambda m: _blank(m) if _is_date(m.group(1)) else m.group(), text)
    return _DATE.sub(lambda m: _blank(m) if _real_date(m) else m.group(), text)


def _blank(m: re.Match[str]) -> str:
    return BREAK * len(m.group())


def without_system_ids(text: str, ids: Container[uuid.UUID]) -> str:
    """``text`` with :data:`BREAK` for every record id in ``ids``. The system made these ids: letters in them
    («…f-ee…») are no word and their digits no number. Any other id stays and is judged, and so does an id
    with a Latin letter, a digit or «_» right beside it."""
    return _SYSTEM_ID.sub(lambda m: BREAK if uuid.UUID(m.group()) in ids else m.group(), text)


def replace_system_ids(text: str, ids: Container[uuid.UUID], by: str = " ") -> str:
    """``text`` with ``by`` for every id in ``ids``, whatever stands beside it. With a space, what was glued
    to the id or split by it is read like any other text (REV-1165)."""
    return _ANY_ID.sub(lambda m: by if uuid.UUID(m.group()) in ids else m.group(), text)


_GLUED_BEFORE = re.compile(r"[\w./-]$")
_GLUED_AFTER = re.compile(r"\w|[./-]\w")


def _detached(text: str, ids: Container[uuid.UUID]) -> str:
    """``text`` with a space between an id in ``ids`` and what would be read with it as one code or word."""

    def apart(m: re.Match[str]) -> str:
        if uuid.UUID(m.group()) not in ids:
            return m.group()
        before = " " if _GLUED_BEFORE.search(text, max(0, m.start() - 1), m.start()) else ""
        after = " " if _GLUED_AFTER.match(text, m.end()) else ""
        return before + m.group() + after

    return _ANY_ID.sub(apart, text)


def _chains(text: str) -> list[_Chain]:
    out: list[_Chain] = []
    chain: _Chain | None = None
    linked = False  # one short word was read since the last digits
    before = ""
    for m in _NUMBER_TOKEN.finditer(text):
        token = m.group()
        word = "" if token[0].isdigit() or token == BREAK else fold(_SIGNS.get(token, token))
        digit = token if token[0].isdigit() else _DIGITS.get(word)
        if digit is not None:
            if chain is None:
                chain = _Chain([], [], m.start(), m.end(), before, typed=False)
                out.append(chain)
            chain.digits.append(digit)
            chain.at.append(m.start())
            chain.end, chain.after = m.end(), ""
            chain.typed = chain.typed or not word
            linked = False
            before = ""
            continue
        if chain is not None:
            chain.after = chain.after or word
            if linked or len(word) > 3 or word in _UNITS or token == BREAK:
                chain = None
            linked = True
        if word not in _LINKING_WORDS:
            # «سریال‌های»: the ending after a half-space is not the word
            if token == BREAK or m.start() == 0 or text[m.start() - 1] != _KEEP or not before:
                before = BREAK if token == BREAK else word
    return out


def _ordinary(c: _Chain, text: str) -> str | None:
    """Several figures as people write them, each a number of its own:

    * ``FIGURES``: clock times after «ساعت» or two of them; weeks, lines or days of one or two digits after
      their word; quantities with a unit behind the last one;
    * ``CODES``: serials, materials or products after their word.

    Only whole chains count: a digit group that fits no form, a leading zero or a bare space, dash or slash
    between the figures (except one range) leaves the chain to the strict rule."""
    if not c.typed or _plus(c, text):
        return None
    raw = text[c.start : c.end]
    items = _LIST_SEP.split(raw)
    if c.before in _CODE_WORDS:
        alike = len({len(i) for i in items}) == 1 and len(items[0]) > 3
        fits = len(items) > 1 and all(map(_CODE_ITEM.fullmatch, items))
        if not fits:
            return None
        personal = any(_personal_number(i, plus=False) for i in items) or (not alike and _phone(c.joined))
        return None if personal else "CODES"
    if len(items) == 1:
        ends = _RANGE_SEP.split(raw)
        if len(ends) == 2 and (all(map(_TIME.fullmatch, ends)) or _rising(ends)):
            items = ends
    times = next((n for n, i in enumerate(items) if not _TIME.fullmatch(i)), len(items))
    if times and not (times == 2 or c.before in _TIME_WORDS):
        return None
    rest = items[times:]
    if not times and not _LABELS.isdisjoint(_stems(c.before)):
        rest = rest[next((n for n, i in enumerate(rest) if not _SMALL.fullmatch(i)), len(rest)) :]
    if rest and not (c.after in _UNITS and all(map(_QUANTITY.fullmatch, rest))):
        return None
    return None if _mobile([(i, True) for i in items[times:]]) else "FIGURES"


def _mobile(items: list[tuple[str, bool]]) -> bool:
    """Neighbouring figures that make a mobile number without its zero: «912 و 345 و 6789». The flag says
    whether a figure counts as unknown; a number of returned figures and one line number is none."""
    for n, (first, _new) in enumerate(items):
        if first[0] != "9":
            continue
        joined, unknown = "", 0
        for text, new in items[n : n + 10]:
            digits = re.sub(r"\D", "", text)
            joined += digits
            unknown += len(digits) if new else 0
            if len(joined) >= 10:
                break
        if len(joined) == 10 and unknown > 2:
            return True
    return False


def _rising(ends: list[str]) -> bool:
    """«2500-3600»: a range of two quantities. Its unit is asked for by the caller."""
    return (
        all(re.fullmatch(r"[1-9]\d{0,4}", e) for e in ends)
        and len(ends[0]) == len(ends[1])  # «123-4567» is written like a phone number
        and int(ends[0]) < int(ends[1])
    )


def _plus(c: _Chain, text: str) -> bool:
    return "+" in text[max(0, c.start - 3) : c.start]


def number_problem(text: str, returned: KnownNumbers | None = None) -> Refusal | None:
    """Digits that can be a phone, card, account or national number, or an amount. ``text``: canonical;
    codes that were resolved are :data:`BREAK`. ``returned``: figures the tools of this question returned."""
    text = _without_dates(text)
    every, every_text = _chains(text), text
    chains, figures = every, set[int]()  # figures: groups that are no beginning of a phone number
    if returned is not None:
        spans = returned.spans(text, every)
        for start, end in spans:
            text = text[:start] + BREAK * (end - start) + text[end:]
        chains = _chains(text)
        for start, end in spans:  # a code with a leading zero may still be the beginning
            if not re.match(r"0\d", every_text[start:end]) or _TIME.fullmatch(every_text[start:end]):
                figures.update(range(start, end))
    for c in chains:
        kind = _ordinary(c, text)
        if kind == "FIGURES":
            figures.update(c.at)
        if kind is None and (problem := _chain_problem(c, text)) is not None:
            return problem
    groups = [(a, d) for c in every for a, d in zip(c.at, c.digits, strict=True)]
    for i, (at, first) in enumerate(groups):  # a mobile number spread over the sentence
        joined = ""
        if first[0] not in "09" or at in figures:
            continue
        for _a, d in groups[i : i + 14]:
            joined += d
            if len(joined) > 14:
                break
            if re.match(r"(?:0|98|0098)9", joined) and _phone(joined):
                return Refusal.PERSONAL_DATA_IN_QUESTION
    return None


class KnownNumbers:
    """Figures that the tools returned in this question. They are compared by value: «480», «480.0» and a
    rounded «480» are the returned ``480.000000``. A leading zero is never a value."""

    _TOKEN = re.compile(rf"(?<![\w:.,\u066b\u066c])(?:{_TIME.pattern})(?![\w:])|\d(?:[\d.,\u066b\u066c]*\d)?")
    _VALUE = re.compile(r"(?:0|[1-9]\d{0,17}|[1-9]\d{0,2}(?:[,\u066c]\d{3}){1,5})(?:[.\u066b](\d{1,6}))?")
    _RETURNED = re.compile(r"-?\d{1,18}(?:\.\d{1,9})?")

    def __init__(self, values: Iterable[str]) -> None:
        self._texts = {v for v in values if self._RETURNED.fullmatch(v)}
        self._rounded: dict[int, set[Decimal]] = {}

    def holds(self, token: str) -> bool:
        if token in self._texts:
            return True
        m = self._VALUE.fullmatch(token)
        if m is None:
            return False
        places = len(m.group(1) or "")
        if places not in self._rounded:
            unit = Decimal(1).scaleb(-places)
            self._rounded[places] = {
                abs(Decimal(v)).quantize(unit, how)
                for v in self._texts
                if v == "0" or v[:2] == "0." or v.lstrip("-")[0] != "0"
                for how in (ROUND_HALF_UP, ROUND_HALF_EVEN)
            }
        return Decimal(re.sub("[,\u066c]", "", token).replace("\u066b", ".")) in self._rounded[places]

    def spans(self, text: str, chains: list[_Chain]) -> list[tuple[int, int]]:
        """Returned figures that stand for themselves. One that is glued to other digits, or stands in a chain
        with an unknown group with a leading zero («021 …»), is judged like any other digits."""
        out: list[tuple[int, int]] = []
        tokens = self._TOKEN.finditer(text)
        m = next(tokens, None)
        for c in chains:
            found: list[tuple[int, int, bool]] = []
            zero = False
            while m is not None and m.start() < c.end:
                if m.start() >= c.start:
                    token, inside = m.group(), text[max(0, m.start() - 1) : m.end() + 1]
                    ok = self.holds(token) and not re.search(r"[^\W\d]", inside)
                    zero |= not ok and re.match(r"0\d", token) is not None and not _TIME.fullmatch(token)
                    found.append((m.start(), m.end(), ok))
                m = next(tokens, None)
            if zero or _mobile([(text[s:e], not ok) for s, e, ok in found]):
                continue
            gaps = [text[a[1] : b[0]] for a, b in pairwise(found)]
            whole = all(ok for _s, _e, ok in found) and all(g.strip() for g in gaps)
            for n, (start, end, ok) in enumerate(found):
                if ok and (whole or all(map(_apart, gaps[max(0, n - 1) : n + 1]))):
                    out.append((start, end))
        return out


def _apart(gap: str) -> bool:
    """Whether what stands between two figures separates them: a word, a new line, or a sign and a space."""
    if re.search(r"[^\W\d_]|[\n\x00]", gap):
        return True
    return " " in gap and re.search(r"[|;:,=()\[\]%\u060c\u061b\u066a]", gap) is not None


def _chain_problem(c: _Chain, text: str) -> Refusal | None:
    if c.only_years:
        return None
    digits = c.joined
    if _personal_number(digits, plus=_plus(c, text)):
        return Refusal.PERSONAL_DATA_IN_QUESTION
    raw = text[c.start : c.end]
    if len(c.digits) == 1 and (len(digits) == 14 or c.before in _CODE_WORDS):
        return None  # the form of a company code; when it is not found it becomes the marker
    if _AMOUNT.fullmatch(raw) and (c.after not in _UNITS or len(digits) > 6):
        return Refusal.DATA_CLASS_EXCLUDED
    size = sum(len(d) for d in c.digits if not _YEAR.fullmatch(d))
    if size >= 8 or (size == 7 and len(c.digits) > 1 and not _PLAIN_DECIMAL.fullmatch(raw)):
        return Refusal.PERSONAL_DATA_IN_QUESTION
    return None


def _numbers_to_check(text: str) -> list[str]:
    """Numbers that would leave and that the person should look at."""
    text = _without_dates(text)
    return [
        raw
        for c in _chains(text)
        if c.typed and len(c.joined) >= 3 and not c.only_years
        for raw in [text[c.start : c.end]]
        if not _PLAIN_DECIMAL.fullmatch(raw) and not _CLOCK.fullmatch(raw)
    ]


def has_contact_data(text: str, returned: KnownNumbers | None = None) -> bool:
    """A phone, card, account or national number, an e-mail address or a handle."""
    return bool(_CONTACT.search(text)) or number_problem(text, returned) == Refusal.PERSONAL_DATA_IN_QUESTION


def _phone(d: str) -> bool:
    return (
        (len(d) == 11 and d[0] == "0")
        or (len(d) == 10 and d[0] == "9")
        or (len(d) == 12 and d.startswith("98"))
        or (len(d) == 14 and d.startswith("0098"))
    )


def _personal_number(d: str, *, plus: bool) -> bool:
    return (
        _phone(d)
        or (plus and len(d) >= 8)
        or len(d) == 16
        or len(d) >= 20
        or (len(d) == 10 and _national_id(d))
    )


def _national_id(d: str) -> bool:
    rest = sum(int(c) * (10 - i) for i, c in enumerate(d[:9])) % 11
    return len(set(d)) > 1 and int(d[9]) == (rest if rest < 2 else 11 - rest)


def has_confidential_topic(text: str, returned: KnownNumbers | None = None) -> bool:
    """Payroll, price, credentials. Also when the word is split by spaces, half-spaces or punctuation."""
    if _CURRENCY.search(text) or number_problem(text, returned) == Refusal.DATA_CLASS_EXCLUDED:
        return True
    words = [normalize_key(w) for w in _LETTERS.findall(text)]
    if any(is_sensitive_key(w) for w in set(words) if w not in _NOT_CONFIDENTIAL and not known(w)):
        return True
    for i in range(len(words)):
        joined = ""
        for word in words[i : i + 16]:
            joined += word
            if len(joined) > _LONGEST_CONFIDENTIAL:
                break
            if not _CONFIDENTIAL.isdisjoint(_stems(joined)):
                return True
    return False


# «سریال» holds «ریال»: ordinary words are not judged by the fragments of the audit filter
_NOT_CONFIDENTIAL: Final = frozenset({"amount"})  # "what amount is free"


def refusal_of(text: str) -> Refusal | None:
    """The rule that refuses this (canonical) text, or ``None``."""
    if has_contact_data(text):
        return Refusal.PERSONAL_DATA_IN_QUESTION
    if has_confidential_topic(text):
        return Refusal.DATA_CLASS_EXCLUDED
    plain = _plain(text)
    if _LINK.search(text) or any(p.search(plain) for p in _INJECTION):
        return Refusal.INJECTION_SUSPECTED
    if _WRITE_FA.search(plain) or _WRITE_EN.search(plain):
        return Refusal.WRITE_NOT_SUPPORTED
    return None


# ------------------------------------------------------------------------------------------------- names
@dataclass(frozen=True)
class Party:
    kind: str  # CUSTOMER | BRAND
    pk: uuid.UUID


@dataclass
class NameBook:
    """Every customer and brand name (and customer number) the system knows, in one spelling."""

    exact: dict[str, set[Party]] = field(default_factory=dict)
    parts: set[str] = field(default_factory=set)  # words of a name that are not in the word list
    part_stems: set[str] = field(default_factory=set)  # every word of a name, with and without its ending
    ordinary: set[str] = field(default_factory=set)  # names made of ordinary words (and numbers) only
    _sorted: list[str] = field(default_factory=list)

    def add(self, name: str | None, party: Party) -> None:
        key = fold(name or "")
        if not key:
            return
        self.exact.setdefault(key, set()).add(party)
        self._sorted = []
        words = [fold(w) for w in _WORD.findall(canonical(name or ""))]
        if words and all(known(w) for w in words):
            self.ordinary.add(key)
        words = [w for w in words if len(w) > 2 and w not in _GRAMMAR]
        self.parts |= {w for w in words if w not in _KNOWN}
        self.part_stems |= {stem for w in words for stem in _stems(w) if stem not in _GRAMMAR}

    def party_of(self, key: str) -> Party | None:
        """One party, or ``None`` when the name fits several customers. A brand named like its customer is
        written as the customer."""
        found = self.exact.get(key, set())
        customers = [p for p in found if p.kind == "CUSTOMER"]
        if len(customers) == 1:
            return customers[0]
        return next(iter(found)) if len(found) == 1 else None

    def distinctive(self, key: str) -> bool:
        """A text that can only be this name. A bare number never is one."""
        return key in self.exact and key not in self.ordinary and not key.isdigit()

    def begins(self, key: str) -> bool:
        """Whether a name starts with this text."""
        if not self._sorted:
            self._sorted = sorted(self.exact)
        at = bisect_left(self._sorted, key)
        return at < len(self._sorted) and self._sorted[at].startswith(key)

    def inside(self, key: str) -> bool:
        """Whether a name is glued into this word."""
        return any(len(name) >= 4 and name in key for name in self.exact)


def _stems(key: str, last: int | None = None) -> list[str]:
    """The word itself and the word without an ending («سفارش‌هایش» -> «سفارش»). ``last``: length of the last
    word of a joined text; an ending never is a whole word."""
    longest = len(key) - 2 if last is None else last
    return [
        key,
        *(key[: -len(s)] for s in _SUFFIXES if key.endswith(s) and len(s) < min(longest, len(key) - 2)),
    ]


def known(key: str) -> bool:
    return not _KNOWN.isdisjoint(_stems(key))


_WORD = re.compile(r"[^\W\d_]+(?:\u200c[^\W\d_]+)*")
_KNOWN: Final = frozenset(fold(w) for w in KNOWN_WORDS)
_SUFFIXES: Final = tuple(sorted({fold(s) for s in SUFFIXES}, key=len, reverse=True))
_PLURALS: Final = tuple(fold(s) for s in PLURALS)
_GRAMMAR: Final = frozenset(fold(w) for w in GRAMMAR)
_UNITS: Final = frozenset(fold(w) for w in UNITS)
_SIGNS: Final = {"%": "درصد", "\u066a": "درصد"}
_LABELS: Final = frozenset(fold(w) for w in LABELS)
_TIME_WORDS: Final = frozenset(fold(w) for w in TIME_WORDS) | {BREAK}  # BREAK: a date stands before it
_DIGITS: Final = {fold(w): d for w, d in DIGIT_WORDS.items()}


def _listed(key: str) -> bool:
    """In the word list as typed, or its plural. «آزادی» is not: only its stem is in the list."""
    return key in _KNOWN or any(key.endswith(s) and key[: -len(s)] in _KNOWN for s in _PLURALS)


def load_names() -> NameBook:
    book = NameBook()
    for pk, number, name, legal in Customer.objects.values_list(
        "pk", "customer_no", "display_name_fa", "legal_name_fa"
    ):
        for text in (number, name, legal):
            book.add(text, Party("CUSTOMER", pk))
    for pk, name in CustomerBrand.objects.values_list("pk", "brand_name_fa"):
        book.add(name, Party("BRAND", pk))
    return book


# ------------------------------------------------------------------------------------------------ question
_CODE_TOKEN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{1,64}(?:[-_/.][A-Za-z0-9]{1,64}){0,16}")
_ORDER_FORM = re.compile(r"SO-\d{4}-\d{6,}", re.I)
_OTHER_NUMBER = re.compile(r"(?:CU|CR)-\d{4}-\d{6,}", re.I)
_DECIMAL = re.compile(r"\d{1,3}\.\d{1,3}")
_MATERIAL_WORDS: Final = frozenset(fold(w) for w in "کالا ماده مواد متریال material materials item".split())
_SERIAL_WORDS: Final = frozenset(fold(w) for w in "سریال سریالها سریالهای serial serials".split())
_LINKING_WORDS: Final = frozenset(fold(w) for w in "شماره کد number code no از of".split())
_PRODUCT_WORDS: Final = frozenset(fold(w) for w in "محصول محصولات مدل product products".split())
_CODE_WORDS: Final = _MATERIAL_WORDS | _SERIAL_WORDS | _PRODUCT_WORDS


@dataclass(frozen=True)
class Reference:
    """Contract ``AiLocalReference``. ``record_id`` stays inside the company, except the id of a material."""

    kind: str
    typed: str
    record_id: uuid.UUID | None

    @property
    def outcome(self) -> str:
        return "RESOLVED" if self.record_id is not None else "NOT_FOUND"


@dataclass(frozen=True)
class Flag:
    """Something in the outgoing text the person should look at. ``WORD`` says "can this be a name?" and never
    whether it is one."""

    kind: str  # WORD | NUMBER
    text: str


@dataclass(frozen=True)
class Screened:
    refusal: Refusal | None
    question: str | None  # to be kept: names as placeholders, codes as typed. None = nothing is kept
    outbound: str | None  # exactly what is sent
    references: tuple[Reference, ...] = ()
    placeholders: Mapping[str, Party] = field(default_factory=dict)
    flags: tuple[Flag, ...] = ()


Resolve = Callable[[str, str], uuid.UUID | None]  # (kind, code) with the rights of the person


def new_placeholder(kind: str) -> str:
    return f"{kind}_{''.join(secrets.choice(_ALPHABET) for _ in range(12))}"


@dataclass
class _Piece:
    text: str
    kind: str  # gap | word | code
    kept: str = ""  # what is stored
    sent: str = ""  # what leaves
    done: bool = False
    quantity: bool = False  # one of several quantities with a common unit
    _key: str | None = None

    @property
    def key(self) -> str:
        if self._key is None:
            self._key = fold(self.text)
        return self._key

    def become(self, kept: str, sent: str) -> None:
        self.kept, self.sent, self.done = kept, sent, True


def _split(text: str) -> list[_Piece]:
    out: list[_Piece] = []
    at = 0
    m, c = _WORD.search(text), _CODE_TOKEN.search(text)
    while at < len(text):  # each search starts again only after its last hit, so the time is linear
        if m is not None and m.start() < at:
            m = _WORD.search(text, at)
        if c is not None and c.start() < at:
            c = _CODE_TOKEN.search(text, at)
        code = c is not None and (m is None or c.start() <= m.start())
        found = c if code else m
        if found is None:
            break
        if code and not any(x.isdigit() for x in found.group()):
            code, found = False, _WORD.match(text, found.start()) or found
        if found.start() > at:
            out.append(_Piece(text[at : found.start()], "gap"))
        out.append(_Piece(found.group(), "code" if code else "word"))
        at = found.end()
    if at < len(text):
        out.append(_Piece(text[at:], "gap"))
    return out


def _pieces(text: str) -> list[_Piece]:
    out = _split(text)
    chains = [
        c for c in _chains(_without_dates(text)) if c.after in _UNITS and _ordinary(c, text) == "FIGURES"
    ]
    at = 0
    for p in out:
        while chains and chains[0].end <= at:
            chains.pop(0)
        p.quantity = p.kind == "code" and bool(chains) and chains[0].start <= at
        at += len(p.text)
    return out


def screen_question(raw: str, *, sees_customers: bool, resolve: Resolve, names: NameBook) -> Screened:
    base = canonical(raw)
    pieces = _pieces(base)
    references = _resolve_codes(pieces, resolve)
    # a resolved code is no phone number and no secret; everything else is judged as it was typed
    judged = "".join(BREAK if p.kind == "code" and p.done and p.sent != MARKER else p.text for p in pieces)
    refusal = refusal_of(judged)
    if refusal == Refusal.PERSONAL_DATA_IN_QUESTION:
        return Screened(refusal, None, None)
    placeholders: dict[str, Party] = {}
    if sees_customers:
        _replace_names(pieces, names, None if refusal else placeholders)
        words = _replace_parts(pieces, names)
    else:
        words = _replace_unlisted(pieces, names)
    numbers = _numbers_to_check("".join(BREAK if p.done else p.text for p in pieces))
    for p in pieces:
        if not p.done:
            p.become(p.text, p.text)
    kept, sent = (_join(p.kept for p in pieces), _join(p.sent for p in pieces))
    if refusal is not None:  # no placeholder rows for a question that never runs
        return Screened(refusal, kept, None, references)
    flags = [Flag("WORD", w) for w in words] + [Flag("NUMBER", n) for n in numbers]
    return Screened(None, kept, sent, references, placeholders, tuple(dict.fromkeys(flags)))


def _replace_unlisted(pieces: list[_Piece], names: NameBook) -> list[str]:
    """For a person who may not see customers. Only a whole name made of ordinary words is looked up; every
    other step is the same for an existing and an invented name. Returns the words to look at."""
    _replace_names(pieces, names, None, ordinary_only=True)
    words = []
    for i, p in enumerate(pieces):
        if p.done:
            continue
        if p.kind == "word":
            if not _listed(p.key):
                p.become(MARKER, MARKER)
            elif p.key not in _GRAMMAR:
                words.append(p.text)
        elif p.kind == "code" and p.text.isdigit() and len(p.text) > 2:
            # a bare number can be the name of a customer («313»); a year or a quantity stays
            if not _YEAR.fullmatch(p.text) and not _is_quantity(pieces, i):
                p.become(MARKER, MARKER)
    return words


def screen_note(
    raw: str,
    *,
    sees_customers: bool,
    names: NameBook,
    known_names: Mapping[str, Party],
    system_ids: Container[uuid.UUID] = frozenset(),
) -> str | None:
    """The title of a conversation. It is never sent, but it is stored like a question: ``None`` = refused,
    names become a placeholder of the same question or the marker. The notes of DEC-138 do not come here.
    Placeholders (``known_names``) and record ids (``system_ids``) of that question may be in the text; the
    system made their letters. A name glued to such an id is taken off it first, so it is replaced like every
    name."""
    base = _detached(canonical(raw), system_ids)
    judged = PLACEHOLDER_RE.sub(lambda m: BREAK if m.group() in known_names else m.group(), base)
    for text in (without_system_ids(judged, system_ids), replace_system_ids(judged, system_ids)):
        if has_contact_data(text) or has_confidential_topic(text):
            return None
    pieces = _pieces(base)
    if sees_customers:
        _replace_names(pieces, names, dict(known_names), create=False)
        _replace_parts(pieces, names)
    else:
        _replace_unlisted(pieces, names)
    note = _join(p.kept if p.done else p.text for p in pieces)
    # a name with an id in the middle. For a person who may not see customers unlisted words are gone already,
    # and a refusal would tell that the customer exists.
    return None if sees_customers and mentions_name(replace_system_ids(note, system_ids), names) else note


def _join(parts: Iterable[str]) -> str:
    """Neighbouring markers become one, so their number does not tell how many words were replaced."""
    text = "".join(parts)
    m = re.escape(MARKER)
    return re.sub(rf"{m}(?:[\s\u200c.,،«»\"'()_/-]*{m})+", MARKER, text)


def _before(pieces: list[_Piece], i: int) -> str:
    """The word the code belongs to: «سریال شماره 7731» -> «سریال»."""
    seen = 0
    for p in reversed(pieces[max(0, i - 6) : i]):
        if p.kind == "gap":
            continue
        if p.key not in _LINKING_WORDS:
            return p.key
        seen += 1
        if seen == 3:
            break
    return ""


def _is_quantity(pieces: list[_Piece], i: int) -> bool:
    """A short number with its unit: «۱۲۰ متر», «2500 و 3600 متر»."""
    if pieces[i].quantity:
        return True
    after = pieces[i + 1 : i + 3]
    return (
        len(pieces[i].text) <= 5
        and len(after) == 2
        and not after[0].text.strip(" \u200c")
        and after[1].key in _UNITS
    )


def _resolve_codes(pieces: list[_Piece], resolve: Resolve) -> tuple[Reference, ...]:
    out: dict[tuple[str, str], Reference] = {}
    for i, p in enumerate(pieces):
        if p.kind != "code" or _is_date(p.text):
            continue
        if _OTHER_NUMBER.fullmatch(p.text):
            p.become(MARKER, MARKER)  # a customer number may still become a placeholder
            continue
        context = _before(pieces, i)
        if p.quantity:
            continue
        kind = _kind_of(p.text, context)
        if kind == "SERIAL" and context not in _SERIAL_WORDS and _is_quantity(pieces, i):
            continue
        if kind is None:  # a small number, a decimal or a year is part of the sentence
            continue
        code = p.text.upper() if kind == "ORDER" else p.text
        ref = out.get((kind, code))
        if ref is None:
            found = resolve(kind, code) if len(code) <= 32 else None
            ref = out[(kind, code)] = Reference(kind, p.text[:64], found)
        if ref.record_id is None:
            p.become(p.text, MARKER)
        else:
            p.become(p.text, str(ref.record_id) if kind == "MATERIAL" else code)
    return tuple(out.values())[:20]


def _kind_of(text: str, context: str) -> str | None:
    """The form of the code and the word before it decide, never a look into the data."""
    if _ORDER_FORM.fullmatch(text):
        return "ORDER"
    if context in _MATERIAL_WORDS:
        return "MATERIAL"
    if text.isdigit():
        if context in _SERIAL_WORDS:
            return "SERIAL"
        return None if len(text) <= 3 or _YEAR.fullmatch(text) else "SERIAL"
    return None if _DECIMAL.fullmatch(text) else "MATERIAL"


def _replace_names(
    pieces: list[_Piece],
    names: NameBook,
    issued: dict[str, Party] | None,
    *,
    ordinary_only: bool = False,
    create: bool = True,
) -> None:
    """Longest match first. ``issued`` None: the marker instead of a placeholder. ``ordinary_only``: names
    made of ordinary words, which the vocabulary would keep."""
    by_party = {party: ph for ph, party in (issued or {}).items()}
    i = 0
    while i < len(pieces):
        end, party = _match(pieces, i, names, ordinary_only)
        if end == 0:
            i += 1
            continue
        text = MARKER
        if party is not None and issued is not None:
            text = by_party.get(party) or (new_placeholder(party.kind) if create else MARKER)
            if text != MARKER:
                by_party[party] = text
                issued[text] = party
        pieces[i].become(text, text)
        for p in pieces[i + 1 : end]:
            p.become("", "")
        i = end


def _match(pieces: list[_Piece], i: int, names: NameBook, ordinary_only: bool) -> tuple[int, Party | None]:
    if pieces[i].kind == "gap" or (pieces[i].done and pieces[i].sent != MARKER):
        return 0, None
    best: tuple[int, Party | None] = (0, None)
    joined = ""
    for j in range(i, len(pieces)):
        p = pieces[j]
        if p.done and p.sent != MARKER:
            break
        if p.kind == "gap":
            continue
        joined += p.key
        for key in _stems(joined, len(p.key)):
            if key in names.exact and (not ordinary_only or key in names.ordinary):
                best = (j + 1, names.party_of(key))
                break
        if not names.begins(joined):
            break
    return best


def _replace_parts(pieces: list[_Piece], names: NameBook) -> list[str]:
    """Words that are part of a known name. Returns the words to look at: unknown ones, and ordinary ones that
    are also part of a name."""
    words = []
    seen: dict[str, str] = {}
    for p in pieces:
        if p.kind != "word" or p.done:
            continue
        what = seen.get(p.key) or seen.setdefault(p.key, _word_kind(p.key, names))
        if what == "NAME":
            p.become(MARKER, MARKER)
        elif what == "CHECK":
            words.append(p.text)
    return words


def _word_kind(key: str, names: NameBook) -> str:
    """NAME = replace, CHECK = the person looks at it, PLAIN."""
    if key in _GRAMMAR:
        return "PLAIN"
    stems = _stems(key)
    ordinary = known(key)
    if not names.parts.isdisjoint(stems):
        return "NAME"
    if not names.part_stems.isdisjoint(stems):
        return "CHECK" if ordinary else "NAME"
    if ordinary:
        return "PLAIN"
    return "NAME" if names.inside(key) else "CHECK"


# ----------------------------------------------------------------------------------- tool results and answers
_PLAIN_VALUE = re.compile(r"[\w./:+-]{1,64}")
VALUE_TOKEN: Final = re.compile(r"[\w./:+-]+")
_LETTER_PARTS = re.compile(r"[^\W\d_]+")


def value_allowed(value: str, names: NameBook, *, constant: bool = False) -> bool:
    """Only the shape of a code, number, unit or time leaves in a tool result: no sentence, no known name.
    ``constant``: a status or reason of the system. Every other value was typed by somebody («order type»),
    so a part of a name in it is enough to keep it back."""
    text = canonical(value)
    if _UUID.fullmatch(text):
        return True
    key = fold(text)
    if not _PLAIN_VALUE.fullmatch(text) or names.distinctive(key):
        return False
    if constant or not any(c.isalpha() for c in key):
        return True
    parts = {stem for w in _LETTER_PARTS.findall(text) for stem in _stems(fold(w))}
    return (
        key not in names.exact
        and names.parts.isdisjoint(parts)
        and not names.inside(key)
        and not any(len(part) >= 5 and part in key for part in names.parts)
    )


def mentions_name(text: str, names: NameBook) -> bool:
    pieces = [p for p in _split(canonical(text)) if p.kind != "gap"]
    for i in range(len(pieces)):
        joined = ""
        for p in pieces[i:]:
            joined += p.key
            if any(names.distinctive(key) for key in _stems(joined, len(p.key))):
                return True
            if not names.begins(joined):
                break
    return False


def answer_problem(
    text: str,
    sent_values: Iterable[str],
    names: NameBook,
    *,
    sources: int = 0,
    system_ids: Container[uuid.UUID] = frozenset(),
) -> bool:
    """Contact data, an amount, a confidential topic, a link or a known name in an answer. Values that the
    tools returned in this question (codes, quantities, dates) and the numbers of its sources are no contact
    data; figures are compared by value (:class:`KnownNumbers`). ``system_ids``: records of this question."""
    rest = "\n".join(canonical(line) for line in text.splitlines())
    named = PLACEHOLDER_RE.sub(" ", rest)
    if _LINK.search(rest) or any(
        mentions_name(t, names)
        for t in (named, replace_system_ids(named, system_ids), _ANY_ID.sub(" ", named))
    ):
        return True
    returned = {canonical(v) for v in sent_values}

    def known_code(m: re.Match[str]) -> str:
        token = m.group()
        bare = token.rstrip(".:/+-")
        code = len(bare) > 3 and (len(bare) > 9 or not _FIGURE.fullmatch(bare)) and bare in returned
        return BREAK + token[len(bare) :] if code else token

    figures = KnownNumbers(returned)
    rest = PLACEHOLDER_RE.sub(BREAK, rest)
    for judged in (without_system_ids(rest, system_ids), replace_system_ids(rest, system_ids)):
        judged = VALUE_TOKEN.sub(known_code, judged)
        judged = re.sub(
            r"\[([1-9]\d?)\]", lambda m: BREAK if int(m.group(1)) <= sources else m.group(), judged
        )
        if has_contact_data(judged, figures) or has_confidential_topic(judged, figures):
            return True
    return False


_FIGURE = re.compile(r"\d+(?:\.\d+)?")
