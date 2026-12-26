from collections.abc import Generator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel

from second_brain.application.asking.assistant import Assistant
from second_brain.application.asking.events import Event, error_event
from second_brain.domain.entry import InvalidText, validate_storable
from second_brain.presentation.http.dependencies import ServicesDep, SettingsDep, client_ip
from second_brain.presentation.http.streaming import EventStream

MAX_QUESTION_CHARS = 2_000


def _validate_question(text: str) -> str:
    validate_storable(text)
    if not text.strip():
        raise InvalidText("Escreva a pergunta.")
    if len(text) > MAX_QUESTION_CHARS:
        raise InvalidText("A pergunta passa do limite de 2.000 caracteres.")
    return text


class AskInput(BaseModel):
    question: Annotated[str, AfterValidator(_validate_question)]
    conversation_id: UUID | None = None


def _demo_limit_reached() -> Generator[Event]:
    yield error_event(
        "demo_limit",
        "O limite diário de perguntas da demonstração acabou. O diário continua aberto.",
    )


def create_ask_router(assistant: Assistant) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/ask")
    def ask(
        body: AskInput, request: Request, services: ServicesDep, settings: SettingsDep
    ) -> EventStream:
        if settings.demo_mode and not services.demo_quota.allow(client_ip(request)):
            return EventStream(_demo_limit_reached())
        return EventStream(assistant.answer(body.question, body.conversation_id))

    return router
