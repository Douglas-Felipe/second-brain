import time
from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessageChunk, BaseMessage
from langchain_core.tools import BaseTool

from second_brain.application.metering import Meter
from second_brain.domain.budget import Usage
from second_brain.shared.telemetry import traced


def _usage(message: AIMessageChunk | None) -> Usage | None:
    metadata = message.usage_metadata if message else None
    if metadata is None:
        return None
    details = metadata.get("input_token_details") or {}
    return Usage(
        metadata["input_tokens"], metadata["output_tokens"], details.get("cache_read") or 0
    )


@dataclass(frozen=True)
class MeteredChat:
    """Um modelo de conversa que registra o gasto de cada chamada."""

    model: BaseChatModel
    name: str
    meter: Meter

    def stream(
        self, messages: list[BaseMessage], tools: list[BaseTool]
    ) -> Generator[tuple[AIMessageChunk, AIMessageChunk]]:
        """Repassa cada pedaço com a resposta até ali."""
        self.meter.ensure_budget()
        return traced("model_call", self._stream(messages, tools), model=self.name)

    def _stream(
        self, messages: list[BaseMessage], tools: list[BaseTool]
    ) -> Generator[tuple[AIMessageChunk, AIMessageChunk]]:
        bound: Any = self.model.bind_tools(tools)
        started = time.monotonic()
        received: AIMessageChunk | None = None
        outcome = "cancelled"
        try:
            for chunk in bound.stream(messages):
                received = chunk if received is None else received + chunk
                yield chunk, received
            outcome = "ok"
        except Exception:
            outcome = "error"
            raise
        finally:
            # Registra mesmo se a resposta for interrompida.
            self.meter.record(
                "answer",
                self.name,
                _usage(received),
                round((time.monotonic() - started) * 1000),
                outcome,
                sum(len(str(message.content)) for message in messages),
                len(str(received.content)) if received else 0,
            )
