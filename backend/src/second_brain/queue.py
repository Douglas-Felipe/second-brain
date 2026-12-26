from typing import Protocol


class Queue(Protocol):
    def send(self, entry_id: int) -> None: ...


class NullQueue:
    def send(self, entry_id: int) -> None:
        """As entradas ficam pendentes."""
