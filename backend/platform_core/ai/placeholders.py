"""Placeholders of one question: random codes instead of customer and brand names (PHASE_11 / 11.3, D17a).

New for every question, so two questions cannot be linked. The mapping never leaves the database. A code
becomes a name only when a text is shown, and only for a reader who holds ``identity.customer.read`` at that
moment."""

from __future__ import annotations

import uuid
from collections.abc import Mapping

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


def restore(text: str | None, request_id: uuid.UUID, caller: Caller) -> str | None:
    """The text as this reader may see it. Never stored or logged."""
    if text is None or not PLACEHOLDER_RE.search(text) or not sees_customers(caller):
        return text
    rows = AiPseudonym.objects.filter(request_id=request_id).select_related("customer", "brand")
    names = {
        p.placeholder: p.customer.display_name_fa if p.customer else p.brand.brand_name_fa
        for p in rows
        if p.customer or p.brand
    }
    return PLACEHOLDER_RE.sub(lambda m: names.get(m.group(), m.group()), text)
