"""Pontos de entrada: a aplicação web (`api`) e a linha de comando (`cli`)."""

from collections.abc import Generator
from contextlib import contextmanager

from fastapi import FastAPI

from second_brain.application.services import Services
from second_brain.bootstrap import build_services, build_unit_of_work
from second_brain.infrastructure.ai.embeddings import build_embedder
from second_brain.infrastructure.queues import LocalQueue
from second_brain.infrastructure.security import encode_password
from second_brain.presentation.cli import run
from second_brain.presentation.http.app import create_app
from second_brain.shared.config import get_settings
from second_brain.shared.telemetry import setup_telemetry


def api() -> FastAPI:
    settings = get_settings()
    setup_telemetry()
    chat_model = None
    if settings.app_role == "api":
        # Só aqui: carregar os provedores atrasaria a partida do worker, que não os usa.
        from second_brain.infrastructure.ai.chat_models import build_chat_model

        chat_model = build_chat_model(settings.llm_model, settings)
    embedder = build_embedder(settings.embedding_model, settings)
    services = build_services(settings, build_unit_of_work(settings), embedder, chat_model)
    return create_app(settings, services)


@contextmanager
def _local_services() -> Generator[Services]:
    """Processa neste computador e, ao sair, espera o que estiver na fila."""
    settings = get_settings()
    setup_telemetry()
    embedder = build_embedder(settings.embedding_model, settings)
    queue = LocalQueue(lambda entry_id: services.processor.process(entry_id))
    services = build_services(settings, build_unit_of_work(settings), embedder, queue=queue)
    try:
        yield services
    finally:
        queue.close()


def cli() -> None:
    run(_local_services, encode_password)
