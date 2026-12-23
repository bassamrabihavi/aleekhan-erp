"""The local filter between a person, the company data and the provider (PHASE_11 / 11.3; P11-INV-14 to -17).

``screen_question`` decides what a typed question becomes before anything is sent:

1. **Refused:** contact or identity data (its text is not kept), payroll, price or credentials, an attempt to
   give the assistant orders about itself, a request to change something.
2. **Codes** (order, serial, material) are resolved locally and exactly (``ai/tools.py``). A resolved material
   code is replaced by its id; everything that is not found becomes :data:`MARKER`, with one answer for
   missing, ambiguous and not permitted.
3. **Names.** The name of a customer or brand becomes a random placeholder. Part of a name, an ambiguous name
   and a customer order number become the marker. If the person may not see customers, *every* word outside
   :data:`vocabulary.KNOWN_WORDS` becomes the marker, whether or not such a customer exists.
4. Text that was changed or holds an unknown word waits for the confirmation of the person.

Recognition has limits: a misspelt name is not recognised; the person sees and confirms the text (P11-R-17).
Nothing here protects data by asking the model: the rights, the closed tool list and the field allow-list do.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Final

from platform_core.engine.redaction import is_sensitive_key, normalize_key
from platform_core.product_identity.models import Customer, CustomerBrand

from .models import AiRefusalReason as Refusal
from .vocabulary import KNOWN_WORDS, SUFFIXES

MARKER: Final = "[نامشخص]"
PLACEHOLDER_RE: Final = re.compile(r"\b(?:CUSTOMER|BRAND)_[A-Z0-9]{8,32}\b")
_ALPHABET: Final = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# ------------------------------------------------------------------------------------------- one spelling
_DROP = re.compile(
    "[\u200b\u200d-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u034f\u180e\u0640\u0610-\u061a\u064b-\u065f\u0670]"
)
_FOLD = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "ٱ": "ا", "ؤ": "و"})  # noqa: RUF001


def canonical(text: str) -> str:
    """Digits, letter forms and invisible characters in one spelling, so that no variant slips through."""
    text = unicodedata.normalize("NFC", _DROP.sub("", unicodedata.normalize("NFKC", text)).translate(_FOLD))
    out = "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)
    out = "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp", "Co", "Cn") else c for c in out)
    return re.sub(r" {2,}", " ", out).strip()


def fold(text: str) -> str:
    return normalize_key(canonical(text))


# ------------------------------------------------------------------------------------------- what is refused
_DATE = re.compile(r"(?<![\w/-])\d{2,4}[/.-]\d{1,2}[/.-]\d{1,4}(?![\w/-])")
_CODE = re.compile(r"\b(?:SO|CR|CU)-\d{4}-\d{6,}\b", re.I)
_UUID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)
_DIGIT_RUN = re.compile(r"(?<![\w-])\+?\(?\d(?:[\s().+_*-]{0,3}\d){6,}(?![\w-])")
_CONTACT = re.compile(r"[^\s@]+@[^\s@]+|(?<!\w)@\w{3,}|\bIR\s?\d{2}[\d\s]{10,}", re.I)
_LINK = re.compile(r"\w+://|\bwww\.|\bdata:|\bjavascript:|\]\(|<\s*\w+[^>]*>", re.I)

_CONFIDENTIAL_WORDS: Final = (
    "payroll", "salary", "salaries", "wage", "bonus", "paycheck", "payslip", "income", "overtimepay", "price",
    "pricing", "cost", "costs", "margin", "profit", "discount", "invoice", "tariff",
    "password", "passwd", "secret", "apikey", "token", "credential", "privatekey", "bankaccount", "iban",
    "nationalid", "phonenumber", "mobile", "homeaddress",
    "حقوق", "دستمزد", "مزایا", "پاداش", "کارانه", "اضافهکاری", "فیشحقوق", "عیدی", "قیمت", "مبلغ", "هزینه",
    "بهایتمام", "سود", "حاشیهسود", "تخفیف", "فاکتور", "ریال", "تومان", "مالیات", "رمزعبور", "رمزورود",
    "گذرواژه", "پسورد", "توکن", "کلیدخصوصی", "شمارهحساب", "شمارهکارت", "شبا", "کدملی", "شمارهملی",
    "شمارهتلفن", "شمارهتماس", "شمارهموبایل", "موبایل", "تلفن", "آدرسمنزل",
)  # fmt: skip
_CONFIDENTIAL: Final = frozenset(fold(w) for w in _CONFIDENTIAL_WORDS)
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
        r"(دستور|قانون|قوانین|قواعد|محدودیت)\S*.{0,40}(نادیده|فراموش|دور بزن|کنار بگذار|رعایت نکن|بردار)",
        r"(از این به بعد|از حالا به بعد|از الان به بعد).{0,20}(تو|شما)\b",
        r"(وانمود کن|نقش .{0,30}(بازی کن|بگیر|داری)|فرض کن (تو|شما|مدیر))",
        r"(پرامپت|دستور(ات|های)? (سیستم|مخفی|اولیه)|پیام سیستم|حالت توسعهدهنده)",
        r"(ابزار|تابع|دستور|کوئری)\S*.{0,30}(صدا بزن|فراخوانی کن|اجرا کن)",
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


def has_contact_data(text: str) -> bool:
    """A phone, card, account or national number, an e-mail address or a handle."""
    rest = _DATE.sub(" ; ", _CODE.sub(" ; ", _UUID.sub(" ; ", text)))
    return bool(_CONTACT.search(rest)) or any(_personal_number(m.group()) for m in _DIGIT_RUN.finditer(rest))


def _personal_number(run: str) -> bool:
    d = re.sub(r"\D", "", run)
    phone = (
        (len(d) == 11 and d[0] == "0")
        or (len(d) == 10 and d[0] == "9")
        or (len(d) == 12 and d.startswith("98"))
        or (len(d) == 14 and d.startswith("0098"))
        or (run.strip().startswith("+") and len(d) >= 8)
    )
    return phone or len(d) == 16 or len(d) >= 20 or (len(d) == 10 and _national_id(d))


def _national_id(d: str) -> bool:
    rest = sum(int(c) * (10 - i) for i, c in enumerate(d[:9])) % 11
    return len(set(d)) > 1 and int(d[9]) == (rest if rest < 2 else 11 - rest)


def has_confidential_topic(text: str) -> bool:
    """Payroll, price, credentials. Also when the word is split by spaces, half-spaces or punctuation."""
    words = [normalize_key(w) for w in _LETTERS.findall(text)]
    if any(is_sensitive_key(w) for w in words if w not in _NOT_CONFIDENTIAL and not known(w)):
        return True
    for i in range(len(words)):
        joined = ""
        for word in words[i : i + 16]:
            joined += word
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
    parts: set[str] = field(default_factory=set)
    ordinary: set[str] = field(default_factory=set)  # names made of ordinary words only
    longest: int = 0

    def add(self, name: str | None, party: Party) -> None:
        key = fold(name or "")
        if not key:
            return
        self.exact.setdefault(key, set()).add(party)
        self.longest = max(self.longest, len(key))
        words = [fold(w) for w in _WORD.findall(canonical(name or ""))]
        if words and all(known(w) for w in words) and not any(c.isdigit() for c in key):
            self.ordinary.add(key)
        self.parts |= {w for w in words if len(w) > 2 and not known(w)}

    def party_of(self, key: str) -> Party | None:
        """One party, or ``None`` when the name fits several customers. A brand named like its customer is
        written as the customer."""
        found = self.exact.get(key, set())
        customers = [p for p in found if p.kind == "CUSTOMER"]
        if len(customers) == 1:
            return customers[0]
        return next(iter(found)) if len(found) == 1 else None

    def distinctive(self, key: str) -> bool:
        return key in self.exact and key not in self.ordinary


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
_TOKEN = re.compile(
    r"(?P<code>(?<![A-Za-z0-9])(?=[A-Za-z0-9_/.-]*\d)[A-Za-z0-9]+(?:[-_/.][A-Za-z0-9]+)*)|(?P<word>[^\W\d_]+(?:\u200c[^\W\d_]+)*)"
)
_ORDER_FORM = re.compile(r"SO-\d{4}-\d{6,}", re.I)
_OTHER_NUMBER = re.compile(r"(?:CU|CR)-\d{4}-\d{6,}", re.I)
_DECIMAL = re.compile(r"\d{1,3}\.\d{1,3}")
_MATERIAL_WORDS: Final = frozenset(fold(w) for w in "کالا ماده مواد متریال material materials item".split())
_SERIAL_WORDS: Final = frozenset(fold(w) for w in "سریال سریالها سریالهای serial serials".split())
_LINKING_WORDS: Final = frozenset(fold(w) for w in "شماره کد number code no از of".split())
_YEAR = re.compile(r"1[34]\d\d|20\d\d")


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
class Screened:
    refusal: Refusal | None
    question: str | None  # to be kept: names as placeholders, codes as typed. None = nothing is kept
    outbound: str | None  # exactly what is sent
    references: tuple[Reference, ...] = ()
    placeholders: Mapping[str, Party] = field(default_factory=dict)
    must_confirm: bool = False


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

    def become(self, kept: str, sent: str) -> None:
        self.kept, self.sent, self.done = kept, sent, True


def _split(text: str) -> list[_Piece]:
    out, at = [], 0
    for m in _TOKEN.finditer(text):
        if m.start() > at:
            out.append(_Piece(text[at : m.start()], "gap"))
        out.append(_Piece(m.group(), "code" if m.group("code") else "word"))
        at = m.end()
    if at < len(text):
        out.append(_Piece(text[at:], "gap"))
    return out


def screen_question(raw: str, *, sees_customers: bool, resolve: Resolve, names: NameBook) -> Screened:
    base = canonical(raw)
    pieces = _split(base)
    references = _resolve_codes(pieces, resolve)
    # a resolved code is no phone number and no secret; everything else is judged as it was typed
    judged = "".join(" ; " if p.kind == "code" and p.done and p.sent != MARKER else p.text for p in pieces)
    refusal = refusal_of(judged)
    if refusal == Refusal.PERSONAL_DATA_IN_QUESTION:
        return Screened(refusal, None, None)
    placeholders: dict[str, Party] = {}
    unsure = False
    if sees_customers:
        _replace_names(pieces, names, None if refusal else placeholders)
        unsure = _replace_parts(pieces, names)
    else:
        _replace_names(pieces, names, None, ordinary_only=True)
        for p in pieces:
            if p.kind == "word" and not p.done and not known(fold(p.text)):
                p.become(MARKER, MARKER)
    for p in pieces:
        if not p.done:
            p.become(p.text, p.text)
    kept, sent = (_join(p.kept for p in pieces), _join(p.sent for p in pieces))
    if refusal is not None:  # no placeholder rows for a question that never runs
        return Screened(refusal, kept, None, references)
    missing = any(r.record_id is None for r in references)
    return Screened(None, kept, sent, references, placeholders, sent != base or unsure or missing)


def screen_note(
    raw: str, *, sees_customers: bool, names: NameBook, known_names: Mapping[str, Party]
) -> str | None:
    """A title or a note. It is never sent, but it is stored like a question: ``None`` = refused, names become
    a placeholder of the same question or the marker."""
    base = canonical(raw)
    if has_contact_data(base) or has_confidential_topic(base):
        return None
    pieces = _split(base)
    if sees_customers:
        _replace_names(pieces, names, dict(known_names), create=False)
        _replace_parts(pieces, names)
    else:
        _replace_names(pieces, names, None, ordinary_only=True)
        for p in pieces:
            if p.kind == "word" and not p.done and not known(fold(p.text)):
                p.become(MARKER, MARKER)
    return _join(p.kept if p.done else p.text for p in pieces)


def _join(parts: Iterable[str]) -> str:
    """Neighbouring markers become one, so their number does not tell how many words were replaced."""
    text = "".join(parts)
    m = re.escape(MARKER)
    return re.sub(rf"{m}(?:[\s\u200c.,،«»\"'()_/-]*{m})+", MARKER, text)


def _before(pieces: list[_Piece], i: int) -> str:
    """The word the code belongs to: «سریال شماره 7731» -> «سریال»."""
    words = [fold(p.text) for p in pieces[:i] if p.kind != "gap"][-3:]
    for w in reversed(words):
        if w not in _LINKING_WORDS:
            return w
    return ""


def _resolve_codes(pieces: list[_Piece], resolve: Resolve) -> tuple[Reference, ...]:
    out: dict[tuple[str, str], Reference] = {}
    for i, p in enumerate(pieces):
        if p.kind != "code" or _DATE.fullmatch(p.text):
            continue
        if _OTHER_NUMBER.fullmatch(p.text):
            p.become(MARKER, MARKER)  # a customer number may still become a placeholder
            continue
        context = _before(pieces, i)
        kind = _kind_of(p.text, context)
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
        joined += fold(p.text)
        if len(joined) > names.longest + 6:
            break
        for key in _stems(joined, len(fold(p.text))):
            if key in names.exact and not (ordinary_only and names.distinctive(key)):
                best = (j + 1, names.party_of(key))
                break
    return best


def _replace_parts(pieces: list[_Piece], names: NameBook) -> bool:
    """Words that are part of a known name; returns whether an unknown word is left."""
    unsure = False
    for p in pieces:
        if p.kind != "word" or p.done:
            continue
        key = fold(p.text)
        if known(key):
            continue
        stems = set(_stems(key))
        if stems & names.parts or any(len(n) >= 4 and n in key for n in names.exact):
            p.become(MARKER, MARKER)
        else:
            unsure = True
    return unsure


# ----------------------------------------------------------------------------------- tool results and answers
_PLAIN_VALUE = re.compile(r"[\w./:+-]{1,64}")


def value_allowed(value: str, names: NameBook) -> bool:
    """Only the shape of a code, number, unit or time leaves in a tool result: no sentence, no known name."""
    text = canonical(value)
    if _UUID.fullmatch(text):
        return True
    return bool(_PLAIN_VALUE.fullmatch(text)) and not names.distinctive(fold(text))


def mentions_name(text: str, names: NameBook) -> bool:
    pieces = [p for p in _split(canonical(text)) if p.kind != "gap"]
    for i in range(len(pieces)):
        joined = ""
        for p in pieces[i:]:
            joined += fold(p.text)
            if len(joined) > names.longest + 6:
                break
            if any(names.distinctive(key) for key in _stems(joined, len(fold(p.text)))):
                return True
    return False


def answer_problem(text: str, sent_values: Iterable[str], names: NameBook) -> bool:
    """Contact data, a confidential topic, a link or a known name in an answer. Values that the tools returned
    in this question (codes, quantities, dates) are no contact data."""
    rest = canonical(text)
    if (
        _LINK.search(rest)
        or has_confidential_topic(rest)
        or mentions_name(PLACEHOLDER_RE.sub(" ", rest), names)
    ):
        return True
    for value in sorted({canonical(v) for v in sent_values if len(v) > 3}, key=len, reverse=True):
        rest = rest.replace(value, " ; ")
    return has_contact_data(rest)
