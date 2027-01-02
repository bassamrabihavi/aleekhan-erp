"""Placeholders of one question: random codes instead of customer and brand names (PHASE_11 / 11.3, D17a).

New for every question, so two questions cannot be linked. The mapping never leaves the database. A code
becomes a name only when a text is shown, and only for a reader who holds ``identity.customer.read`` at that
moment."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping

from platform_core.authz.policy import Caller, RecordScope, can

from .models import AiPseudonym
from .outbound import PLACEHOLDER_RE, Party, new_placeholder
from .policy import CUSTOMER_READ


def sees_customers(caller: Caller) -> bool:
    return can(caller, CUSTOMER_READ, RecordScope())


def store(request_id: uuid.UUID, issued: Mapping[str, Party]) -> None:
    AiPseudonym.objects.bulk_create(
        AiPseudonym(
            request_id=request_id,
            placeholder=placeholder,
            customer_id=party.pk if party.kind == "CUSTOMER" else None,
            brand_id=party.pk if party.kind == "BRAND" else None,
        )
        for placeholder, party in issued.items()
    )


def of_request(request_id: uuid.UUID) -> dict[str, Party]:
    return {
        p.placeholder: Party("CUSTOMER", p.customer_id)
        if p.customer_id
        else Party("BRAND", p.brand_id or p.pk)
        for p in AiPseudonym.objects.filter(request_id=request_id)
    }


class Issuer:
    """Placeholders of a running question: one per party, also for parties the question already named."""

    def __init__(self, known: Mapping[str, Party]) -> None:
        self._by_party = {party: placeholder for placeholder, party in known.items()}
        self.new: dict[str, Party] = {}

    def __call__(self, party: Party) -> str:
        placeholder = self._by_party.get(party)
        if placeholder is None:
            placeholder = self._by_party[party] = new_placeholder(party.kind)
            self.new[placeholder] = party
        return placeholder

    def take_new(self) -> dict[str, Party]:
        new, self.new = self.new, {}
        return new


class Names:
    """Placeholder -> name for the questions of one page: read once, and only when a text needs it."""

    def __init__(self, request_ids: Iterable[uuid.UUID]) -> None:
        self._ids = list(request_ids)
        self._names: dict[uuid.UUID, dict[str, str]] | None = None

    def of(self, request_id: uuid.UUID) -> dict[str, str]:
        if self._names is None:
            self._names = {pk: {} for pk in self._ids}
            rows = AiPseudonym.objects.filter(request_id__in=self._ids).select_related("customer", "brand")
            for p in rows:
                if p.customer or p.brand:
                    name = p.customer.display_name_fa if p.customer else p.brand.brand_name_fa
                    self._names[p.request_id][p.placeholder] = name
        return self._names[request_id]


def restore(
    text: str | None, request_id: uuid.UUID, caller: Caller, names: Names | None = None
) -> str | None:
    """The text as this reader may see it. Never stored or logged."""
    if text is None or not PLACEHOLDER_RE.search(text) or not sees_customers(caller):
        return text
    known = (names or Names([request_id])).of(request_id)
    return PLACEHOLDER_RE.sub(lambda m: known.get(m.group(), m.group()), text)
