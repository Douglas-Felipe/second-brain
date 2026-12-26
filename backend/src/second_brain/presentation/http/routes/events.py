"""Eventos que o Lambda Web Adapter repassa ao papel `worker`.

Estas rotas não têm login. Só podem existir em uma função sem endereço público.
"""

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from second_brain.application.processing import EntryProcessor
from second_brain.domain.processing import Outcome
from second_brain.presentation.http.dependencies import ServicesDep
from second_brain.shared.telemetry import continued_trace, log_event

router = APIRouter()


def _succeeded(record: dict[str, Any], processor: EntryProcessor) -> bool:
    try:
        message = json.loads(record["body"])
        with continued_trace(message):
            return processor.process(message["entry_id"]) is not Outcome.RETRY
    except Exception as error:
        log_event("request_failed", error, operation="message")
        return False


@router.post("/events")
def handle(event: dict[str, Any], services: ServicesDep) -> dict[str, Any]:
    if "Records" in event:
        failed = [item for item in event["Records"] if not _succeeded(item, services.processor)]
        return {"batchItemFailures": [{"itemIdentifier": item["messageId"]} for item in failed]}
    match event.get("task"):
        case "sweep":
            return {"resent": services.sweeper.sweep()}
        case "backup":
            # Uma falha aqui vira erro 500, para que a execução apareça como falha.
            return {"backup": services.backup.run()}
        case _:
            raise HTTPException(400, "evento desconhecido")
