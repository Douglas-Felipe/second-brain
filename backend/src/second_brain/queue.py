import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from typing import TYPE_CHECKING, Any, Protocol

from second_brain.telemetry import log_event, trace_headers

if TYPE_CHECKING:
    from second_brain.processing import Outcome


class Queue(Protocol):
    def send(self, entry_id: int) -> None: ...


class LocalQueue:
    """Fila dentro do próprio processo, para rodar sem AWS.

    O que se perder em um reinício é reenviado pela varredura.
    """

    def __init__(
        self, process: Callable[[int], "Outcome"], delays: tuple[float, ...] = (1, 5)
    ) -> None:
        self._process = process
        self._delays = delays
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="queue")

    def send(self, entry_id: int) -> None:
        self._executor.submit(copy_context().run, self._run, entry_id)

    def close(self) -> None:
        self._executor.shutdown(wait=True)

    def _run(self, entry_id: int) -> None:
        try:
            for delay in (*self._delays, 0):
                if self._process(entry_id).value != "retry":
                    return
                time.sleep(delay)
        except Exception as error:
            log_event("request_failed", error, operation="queue", entry_id=entry_id)


class SqsQueue:
    def __init__(self, url: str, client: Any = None) -> None:
        if client is None:
            import boto3

            client = boto3.client("sqs")
        self._url = url
        self._client = client

    def send(self, entry_id: int) -> None:
        body = json.dumps({"entry_id": entry_id, **trace_headers()})
        self._client.send_message(QueueUrl=self._url, MessageBody=body)
