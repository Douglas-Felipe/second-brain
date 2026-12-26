import os
from datetime import date
from decimal import Decimal

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fakes import FakeEmbedder, scripted
from fastapi.testclient import TestClient
from opentelemetry import logs, trace
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import InMemoryLogRecordExporter, SimpleLogRecordProcessor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import text

from second_brain.infrastructure.security import encode_password
from second_brain.shared import telemetry

telemetry.strict = True

PASSWORD = "senha-de-teste-123"
PASSWORD_HASH = encode_password(PASSWORD)
REQUIRED_ENV = {
    "DEEPINFRA_API_KEY": "chave-de-teste",
    "MONTHLY_AI_LIMIT_USD": "10",
    "APP_PASSWORD_HASH": PASSWORD_HASH,
    "SESSION_SECRET": "s" * 32,
}
ADMIN_URL = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres")


@pytest.fixture(scope="session")
def database_url():
    """Um banco por processo, para que partes dos testes rodem ao mesmo tempo."""
    name = f"test_{os.getpid()}"
    with psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=5) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
        url = f"{ADMIN_URL.rsplit('/', 1)[0]}/{name}"
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("DATABASE_URL", url)
            command.upgrade(Config("alembic.ini"), "head")
        yield url
        admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


class Exported:
    def __init__(self):
        self._spans = InMemorySpanExporter()
        self._logs = InMemoryLogRecordExporter()
        tracer_provider = TracerProvider()
        tracer_provider.add_span_processor(SimpleSpanProcessor(self._spans))
        trace.set_tracer_provider(tracer_provider)
        logger_provider = LoggerProvider()
        logger_provider.add_log_record_processor(SimpleLogRecordProcessor(self._logs))
        logs.set_logger_provider(logger_provider)

    def clear(self):
        self._spans.clear()
        self._logs.clear()

    @property
    def spans(self):
        return self._spans.get_finished_spans()

    @property
    def logs(self):
        return self._logs.get_finished_logs()

    def as_json(self):
        return "".join(item.to_json() for item in (*self.spans, *self.logs))


@pytest.fixture(scope="session")
def _exporters():
    return Exported()


@pytest.fixture
def exported(_exporters):
    """Rastros e logs que sairiam para o Grafana durante o teste."""
    _exporters.clear()
    return _exporters


@pytest.fixture(scope="session")
def engine(database_url):
    from second_brain.infrastructure.persistence.engine import create_db_engine

    engine = create_db_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    from second_brain.infrastructure.persistence.engine import create_session_factory

    yield create_session_factory(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE entries, chunks, conversations, messages, llm_usage,"
                " login_attempts, demo_questions RESTART IDENTITY CASCADE"
            )
        )


@pytest.fixture
def session(session_factory):
    with session_factory() as session:
        yield session


@pytest.fixture
def unit_of_work(session_factory):
    from second_brain.infrastructure.persistence.unit_of_work import SqlUnitOfWorkFactory

    return SqlUnitOfWorkFactory(session_factory)


@pytest.fixture
def settings(monkeypatch, database_url):
    from second_brain.shared.config import load_settings

    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("LLM_MODEL", "openai:fake")
    monkeypatch.setenv("OPENAI_API_KEY", "chave-de-teste")
    for name, value in REQUIRED_ENV.items():
        monkeypatch.setenv(name, value)
    return load_settings()


class RecordingQueue:
    def __init__(self):
        self.sent = []

    def send(self, entry_id):
        self.sent.append(entry_id)

    def send_many(self, entry_ids):
        self.sent.extend(entry_ids)


class BrokenQueue:
    def send(self, entry_id):
        raise ConnectionError("fila fora do ar")

    send_many = send


@pytest.fixture
def queue():
    return RecordingQueue()


@pytest.fixture
def make_client(settings, unit_of_work):
    from second_brain.bootstrap import build_services
    from second_brain.presentation.http.app import create_app

    clients = []

    default_settings = settings

    def make(queue, settings=default_settings, login=True, **overrides):
        embedder = overrides.get("embedder", FakeEmbedder())
        chat_model = overrides.get("chat_model", scripted("oi"))
        services = build_services(settings, unit_of_work, embedder, chat_model, queue)
        app = create_app(settings, services)
        client = TestClient(app, base_url="https://testserver").__enter__()
        clients.append(client)
        if login:
            assert client.post("/api/login", json={"password": PASSWORD}).status_code == 204
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client, queue):
    return make_client(queue)


@pytest.fixture
def add_entry(unit_of_work):
    def add(text="Estudei pgvector", entry_date=date(2026, 3, 12)):
        with unit_of_work() as work:
            return work.entries.add(text, entry_date)

    return add


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def make_services(settings, unit_of_work, embedder, queue):
    from second_brain.bootstrap import build_services

    def make(limit="10"):
        limited = settings.model_copy(update={"monthly_ai_limit_usd": Decimal(limit)})
        return build_services(limited, unit_of_work, embedder, queue=queue)

    return make


@pytest.fixture
def services(make_services):
    return make_services()


@pytest.fixture
def services_over_budget(make_services):
    services = make_services("0.000001")
    services.meter.record("answer", "novo:modelo", None, 1, "ok", 1_000_000)
    return services
