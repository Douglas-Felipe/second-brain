from dataclasses import dataclass, field
from typing import Literal


class ConversationNotFound(Exception):
    pass


@dataclass(frozen=True)
class Message:
    role: Literal["user", "assistant"]
    text: str
    source_entry_ids: list[int] = field(default_factory=list)
    first_token_ms: int | None = None
    total_ms: int | None = None
    trace_id: str | None = None
