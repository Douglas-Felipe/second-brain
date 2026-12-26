"""Monta as peças reais a partir da configuração."""

from datetime import datetime

from langchain_core.language_models import BaseChatModel

from second_brain.agent import AgentDeps
from second_brain.config import Settings
from second_brain.db import SessionFactory, create_db_engine, create_session_factory
from second_brain.llm.embeddings import build_embedder
from second_brain.llm.usage import Meter, load_prices
from second_brain.processing import Deps, process_entry
from second_brain.queue import LocalQueue, Queue, SqsQueue
from second_brain.telemetry import setup_telemetry


def build_meter(settings: Settings, session_factory: SessionFactory) -> Meter:
    return Meter(
        session_factory, load_prices(), settings.monthly_ai_limit_usd, settings.app_timezone
    )


def build_deps(settings: Settings) -> Deps:
    setup_telemetry()
    engine = create_db_engine(settings.database_url.get_secret_value())
    session_factory = create_session_factory(engine)
    return Deps(
        session_factory=session_factory,
        embedder=build_embedder(settings.embedding_model, settings),
        meter=build_meter(settings, session_factory),
    )


def build_agent_deps(settings: Settings, deps: Deps, chat_model: BaseChatModel) -> AgentDeps:
    return AgentDeps(
        deps.session_factory,
        deps.embedder,
        deps.meter,
        chat_model=chat_model,
        chat_model_name=settings.llm_model,
        timezone=settings.app_timezone.key,
        today=lambda: datetime.now(settings.app_timezone).date(),
    )


def build_queue(settings: Settings, deps: Deps) -> Queue:
    if settings.queue_url:
        return SqsQueue(settings.queue_url)
    return LocalQueue(lambda entry_id: process_entry(entry_id, deps))
