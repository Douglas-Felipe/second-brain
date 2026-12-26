"""Eventos que o Lambda Web Adapter repassa ao papel `worker`.

Estas rotas não têm login. Só podem existir em uma função sem endereço público.
"""

import json
import logging
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from second_brain.processing import Deps, Outcome, process_entry, sweep
from second_brain.queue import Queue

logger = logging.getLogger(__name__)


def _succeeded(record: dict[str, Any], deps: Deps) -> bool:
    try:
        return process_entry(json.loads(record["body"])["entry_id"], deps) is not Outcome.RETRY
    except Exception as error:
        logger.warning("message_failed %s", type(error).__name__)
        return False


def create_worker_router(deps: Deps, queue: Queue) -> APIRouter:
    router = APIRouter()

    @router.post("/events", response_model=None)
    def handle(event: dict[str, Any]) -> dict[str, Any] | JSONResponse:
        if "Records" in event:
            failed = [item for item in event["Records"] if not _succeeded(item, deps)]
            return {"batchItemFailures": [{"itemIdentifier": item["messageId"]} for item in failed]}
        if event.get("task") == "sweep":
            return {"resent": sweep(deps, queue)}
        return JSONResponse({"message": "evento desconhecido"}, status_code=400)

    return router
