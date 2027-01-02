"""Deterministic provider for tests (PHASE_11 / 11.3). It answers from a script, records every message it gets
and never opens a connection. It cannot be created outside ``ALEEKHAN_ENV=test`` (see ``ai/provider.py``)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from django.conf import settings

from platform_core.ai.provider import FinalAnswer, OutboundMessage, Reply, ToolRequest, Usage

Step = Reply | ToolRequest | FinalAnswer | Exception | Callable[[OutboundMessage], "Step"]
USAGE = Usage(input_tokens=100, output_tokens=10)


class FakeProvider:
    key = "syn_provider"  # = phase11_factories.PROVIDER
    kind = "EXTERNAL"
    model_ref = "synthetic-model:v1"

    def __init__(self, *steps: Step, usage: Usage | None = USAGE) -> None:
        if settings.ALEEKHAN_ENV != "test":
            raise RuntimeError("the fake provider exists only in the test environment")
        self.steps: Sequence[Step] = steps
        self.usage = usage
        self.messages: list[OutboundMessage] = []

    def complete(self, message: OutboundMessage, *, timeout_s: float) -> Reply:
        assert timeout_s > 0
        self.messages.append(message)
        step = self.steps[min(len(self.messages), len(self.steps)) - 1]
        while callable(step):
            step = step(message)
        if isinstance(step, Exception):
            raise step
        return step if isinstance(step, Reply) else Reply(step, self.usage)

    @property
    def sent(self) -> str:
        """All text that left, for the tests of the outbound filter."""
        return "\n".join(m.serialised() for m in self.messages)
