"""The one way out (PHASE_11 / 11.3, D15): what a provider gets and what it gives back.

**There is no provider.** :data:`PROVIDERS` is empty until N11-9 is decided, and this package has no
network client (``test_phase11_ai_static.py`` proves it). An adapter added later is one reviewed entry here:
it calls one configured address, follows no redirect and keeps the time limit it is given.

**The fake provider is for tests only.** It lives in ``devtools`` and can be installed only while
``ALEEKHAN_ENV`` is ``test``; the environment is checked at installation and again at every use. No database
value, page or variable can choose it in staging or production.

The model is untrusted. A reply is only a wish: the runner decides whether a tool runs, and checks the answer.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Protocol

from django.conf import settings

from .models import MODEL_REF_PATTERN


@dataclass(frozen=True)
class ToolOffer:
    key: str
    description: str
    arguments: Mapping[str, str]


@dataclass(frozen=True)
class Exchange:
    """A tool the model asked for in this question, and the data it got (JSON, marked as data)."""

    tool_key: str
    arguments: Mapping[str, str]
    result: str


@dataclass(frozen=True)
class OutboundMessage:
    """Everything that leaves the company for one call. Built from the allow-list, not cut down later."""

    instructions: str
    question: str
    tools: tuple[ToolOffer, ...]
    exchanges: tuple[Exchange, ...]
    max_output_tokens: int

    def serialised(self) -> str:
        return json.dumps(
            {
                "instructions": self.instructions,
                "question": self.question,
                "tools": [[t.key, t.description, dict(t.arguments)] for t in self.tools],
                "exchanges": [[e.tool_key, dict(e.arguments), e.result] for e in self.exchanges],
                "max_output_tokens": self.max_output_tokens,
            },
            ensure_ascii=False,
        )


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ToolRequest:
    tool_key: str
    arguments: Mapping[str, object]


@dataclass(frozen=True)
class FinalAnswer:
    text: str
    sources: tuple[int, ...]


@dataclass(frozen=True)
class Reply:
    content: ToolRequest | FinalAnswer
    usage: Usage | None = None  # None: not reported, the call is charged at its upper bound


class ProviderError(Exception):
    """``sent``: the message may have reached the provider, so the call may cost money."""

    code = "PROVIDER_FAILED"

    def __init__(self, *, sent: bool = True) -> None:
        super().__init__(self.code)
        self.sent = sent


class ProviderUnreachable(ProviderError):
    code = "PROVIDER_UNREACHABLE"


class ProviderTimeout(ProviderError):
    code = "PROVIDER_TIMEOUT"


class Provider(Protocol):
    key: str
    kind: str  # ProviderKind
    model_ref: str

    def complete(self, message: OutboundMessage, *, timeout_s: float) -> Reply: ...


PROVIDERS: Final[Mapping[str, Callable[[], Provider]]] = MappingProxyType({})
_test_provider: Provider | None = None


def _test_environment() -> bool:
    return getattr(settings, "ALEEKHAN_ENV", "") == "test"


@contextmanager
def use_test_provider(provider: Provider) -> Iterator[None]:
    global _test_provider
    if not _test_environment():
        raise RuntimeError("the fake provider exists only in the test environment")
    before, _test_provider = _test_provider, provider
    try:
        yield
    finally:
        _test_provider = before


def resolve(key: str | None) -> Provider | None:
    """The provider with this key, or ``None``. A model name that is not a plain name is not accepted."""
    provider: Provider | None = None
    if key is not None and key in PROVIDERS:
        provider = PROVIDERS[key]()
    elif _test_provider is not None and _test_environment() and key == _test_provider.key:
        provider = _test_provider
    if provider is not None and not re.fullmatch(MODEL_REF_PATTERN, provider.model_ref):
        return None
    return provider
