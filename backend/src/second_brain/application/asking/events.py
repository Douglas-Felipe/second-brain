from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Event:
    """Um passo da resposta, enviado ao navegador assim que acontece."""

    name: str
    data: dict[str, Any] = field(default_factory=dict)


def error_event(code: str, message: str) -> Event:
    return Event("error", {"code": code, "message": message})
