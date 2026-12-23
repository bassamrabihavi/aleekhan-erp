"""Pay values at rest (PHASE_10 / 10.3; docs/db/PHASE_10_TABLES.md, "Pay"): the only place that encrypts and
decrypts them.

The plaintext is always 32 ASCII bytes, so the ciphertext does not show the number of digits. The associated
data names the **request**: the pay record carries the ciphertext of its request, and a ciphertext moved to
another request does not decrypt. No message of this module holds a value.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Final

from django.views.decorators.debug import sensitive_variables

from platform_core.engine.errors import DependencyUnavailable, EngineContractError
from platform_core.identity import crypto

from .models import KEY_REF_PATTERN

PLAIN_BYTES: Final = 32
_LIMIT: Final = Decimal(10) ** 18  # contract PayValueRial: at most 18 integer digits


@sensitive_variables()
def plaintext(value: Decimal) -> bytes:
    exponent = value.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -4 or value.is_signed() or value >= _LIMIT:
        raise EngineContractError("a pay value is a non-negative decimal of at most 18 + 4 digits")
    return f"{value:.4f}".rjust(PLAIN_BYTES, "0").encode("ascii")


def _aad(request_id: uuid.UUID) -> bytes:
    return b"hr_pay:" + str(request_id).encode("ascii")


@sensitive_variables()
def seal(value: Decimal, request_id: uuid.UUID) -> tuple[str, bytes]:
    """``(key_ref, ciphertext)``."""
    if not re.fullmatch(KEY_REF_PATTERN, crypto.current_key_ref()):
        raise DependencyUnavailable("the name of the current data key does not start with a letter")
    return crypto.encrypt(plaintext(value), aad=_aad(request_id))


@sensitive_variables()
def unseal(blob: bytes | memoryview, *, key_ref: str, request_id: uuid.UUID) -> Decimal:
    raw = crypto.decrypt(bytes(blob), key_ref=key_ref, aad=_aad(request_id))
    if not re.fullmatch(rb"[0-9]{27}\.[0-9]{4}", raw):
        raise EngineContractError("a decrypted pay value does not have the fixed format")
    return Decimal(raw.decode("ascii"))


@sensitive_variables()
def fingerprints(body: Mapping[str, Any], *, actor_id: uuid.UUID, key: uuid.UUID | None) -> tuple[str, ...]:
    """What the idempotency record may hash instead of a request with a pay value: from a plain hash the value
    could be found by trying, because everything else in the request is known.

    The person and the idempotency key are part of the keyed data (REV-1061): otherwise somebody else could
    send guesses and compare the stored hashes. One fingerprint per configured key, that of the current key
    first, so a retry after a key change is still recognised (REV-1069). When the old key is taken out of the
    configuration within the 24 hours of an idempotency record, the retry is answered with 422."""
    data = json.dumps(
        {"actor": str(actor_id), "key": str(key), "body": body}, sort_keys=True, default=str
    ).encode("ascii")
    return tuple(
        crypto.keyed_digest(data, purpose=b"hr_pay_request", key_ref=ref) for ref in crypto.key_refs()
    )
