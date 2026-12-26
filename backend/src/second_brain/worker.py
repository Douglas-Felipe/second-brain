"""Eventos que o Lambda Web Adapter repassa ao papel `worker`.

Estas rotas não têm login. Só podem existir em uma função sem endereço público.
"""

import json
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from second_brain.processing import Deps, Outcome, process_entry, sweep
from second_brain.queue import Queue
from second_brain.telemetry import continued_trace, log_event
from second_brain.transfer import backup


def _succeeded(record: dict[str, Any], deps: Deps) -> bool:
    try:
        message = json.loads(record["body"])
        with continued_trace(message):
            return process_entry(message["entry_id"], deps) is not Outcome.RETRY
    except Exception as error:
        log_event("request_failed", error, operation="message")
        return False


def create_worker_router(deps: Deps, queue: Queue, backup_destination: str | None) -> APIRouter:
    router = APIRouter()

    @router.post("/events", response_model=None)
    def handle(event: dict[str, Any]) -> dict[str, Any] | JSONResponse:
        if "Records" in event:
            failed = [item for item in event["Records"] if not _succeeded(item, deps)]
            return {"batchItemFailures": [{"itemIdentifier": item["messageId"]} for item in failed]}
        if event.get("task") == "sweep":
            return {"resent": sweep(deps, queue)}
        if event.get("task") == "backup":
            # Uma falha aqui vira erro 500, para que a execução apareça como falha.
            if backup_destination is None:
                raise RuntimeError("BACKUP_DESTINATION não foi definida")
            with deps.session_factory() as session:
                return {"backup": backup(session, backup_destination)}
        return JSONResponse({"message": "evento desconhecido"}, status_code=400)

    return router
