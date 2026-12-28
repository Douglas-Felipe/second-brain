"""Monta os casos de uso com as peças reais. Só aqui as camadas se encontram."""

from datetime import datetime
from functools import partial

from langchain_core.language_models import BaseChatModel

from second_brain.application.access import DemoQuota, LoginService
from second_brain.application.asking.assistant import Assistant
from second_brain.application.asking.chat import MeteredChat
from second_brain.application.demo import DemoDiary
from second_brain.application.entries import EntryService
from second_brain.application.metering import Meter, MeteredEmbedder
from second_brain.application.ports import Embedder, Queue, UnitOfWorkFactory
from second_brain.application.processing import EntryProcessor, PendingSweeper
from second_brain.application.search import DiarySearch
from second_brain.application.services import Services
from second_brain.application.transfer import BackupService, DiaryTransfer
from second_brain.infrastructure.ai.prices import load_prices
from second_brain.infrastructure.backup_storage import build_backup_storage
from second_brain.infrastructure.persistence.engine import create_db_engine, create_session_factory
from second_brain.infrastructure.persistence.unit_of_work import SqlUnitOfWorkFactory
from second_brain.infrastructure.queues import LocalQueue, SqsQueue
from second_brain.infrastructure.security import matches_password, pseudonym
from second_brain.shared.config import Settings


def build_unit_of_work(settings: Settings) -> UnitOfWorkFactory:
    engine = create_db_engine(settings.database_url.get_secret_value())
    return SqlUnitOfWorkFactory(create_session_factory(engine))


def build_services(
    settings: Settings,
    unit_of_work: UnitOfWorkFactory,
    embedder: Embedder,
    chat_model: BaseChatModel | None = None,
    queue: Queue | None = None,
) -> Services:
    """Sem `queue`, usa a da AWS, se configurada, ou uma no próprio processo."""
    meter = Meter(unit_of_work, load_prices(), settings.monthly_ai_limit_usd, settings.app_timezone)
    metered_embedder = MeteredEmbedder(embedder, meter)
    processor = EntryProcessor(unit_of_work, metered_embedder, meter)
    if queue is None:
        queue = (
            SqsQueue(settings.queue_url) if settings.queue_url else LocalQueue(processor.process)
        )
    search = DiarySearch(unit_of_work, metered_embedder)
    transfer = DiaryTransfer(unit_of_work)
    destination = settings.backup_destination
    keyed_pseudonym = partial(pseudonym, key=settings.session_key)
    return Services(
        entries=EntryService(unit_of_work, queue),
        processor=processor,
        sweeper=PendingSweeper(unit_of_work, meter, queue),
        search=search,
        meter=meter,
        login=LoginService(unit_of_work, partial(_verify_password, settings), keyed_pseudonym),
        demo_quota=DemoQuota(
            unit_of_work,
            keyed_pseudonym,
            settings.demo_daily_per_visitor,
            settings.demo_daily_total,
            settings.app_timezone,
        ),
        demo_diary=DemoDiary(unit_of_work, settings.demo_mode),
        transfer=transfer,
        backup=BackupService(transfer, build_backup_storage(destination) if destination else None),
        assistant=(
            Assistant(
                unit_of_work,
                search,
                MeteredChat(chat_model, settings.llm_model, meter),
                settings.app_timezone.key,
                today=lambda: datetime.now(settings.app_timezone).date(),
                demo=settings.demo_mode,
            )
            if chat_model is not None
            else None
        ),
    )


def _verify_password(settings: Settings, password: str) -> bool:
    expected = settings.app_password_hash
    return expected is not None and matches_password(password, expected.get_secret_value())
