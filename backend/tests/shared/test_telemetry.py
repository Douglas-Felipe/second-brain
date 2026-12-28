import json
import socket
import time
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest
import yaml
from fakes import scripted, search_call
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from sqlalchemy import text

from second_brain.domain.budget import Usage
from second_brain.domain.entry import STUCK_AFTER
from second_brain.infrastructure.ai.prices import load_prices
from second_brain.infrastructure.persistence.repositories.entries import SqlEntryRepository
from second_brain.infrastructure.queues import SqsQueue
from second_brain.presentation.http.middleware import FlushMiddleware
from second_brain.shared.telemetry import log_event, step

CANARY = "canario-7f3a-texto-secreto"
MUSE = "vertex_meta:muse-ember-1.1"


@pytest.fixture
def run_scenario(make_client, make_services, queue, embedder, add_entry, monkeypatch):
    def broken_insert(repository, value, entry_date):
        # A mensagem deste erro do Postgres traz a linha inteira, com o texto.
        statement = "INSERT INTO entries (text, entry_date, kind) VALUES (:text, :date, 'x')"
        repository._session.execute(text(statement), {"text": value, "date": entry_date})

    def run(scenario, canary):
        body = {"text": canary, "entry_date": "2026-03-12"}
        question = {"question": canary}
        model = scripted(search_call(canary), f"Você anotou {canary} [#1].")
        if scenario == "save":
            assert make_client(queue).post("/api/entries", json=body).status_code == 201
        elif scenario == "process":
            make_services().processor.process(add_entry(canary).id)
            embedder.failing = True
            make_services().processor.process(add_entry(canary).id)
        elif scenario == "ask":
            make_services().processor.process(add_entry(canary).id)
            client = make_client(queue, chat_model=model)
            assert canary in client.post("/api/ask", json=question).text
        elif scenario == "provider_error":
            client = make_client(queue, chat_model=scripted(RuntimeError(canary)))
            assert "provider_error" in client.post("/api/ask", json=question).text
        elif scenario == "database_error":
            monkeypatch.setattr(SqlEntryRepository, "add", broken_insert)
            response = make_client(queue).post("/api/entries", json=body)
            assert response.status_code == 500
            assert canary not in response.text
        else:
            body["entry_date"] = canary
            response = make_client(queue).post("/api/entries", json=body)
            assert response.status_code == 422
            log_event("request_failed", ValueError(canary), operation="teste")

    return run


@pytest.mark.parametrize(
    "scenario",
    ["save", "process", "ask", "provider_error", "database_error", "validation_error"],
)
def test_diary_text_never_reaches_telemetry(scenario, run_scenario, exported, capsys):
    run_scenario(scenario, CANARY)
    captured = capsys.readouterr()
    assert exported.spans or exported.logs
    assert CANARY not in exported.as_json() + captured.out + captured.err


def test_unknown_attribute_is_rejected():
    with pytest.raises(ValueError, match="question"), step("ask", question="texto"):
        pass


def test_unknown_attribute_is_dropped_in_production(monkeypatch, exported):
    monkeypatch.setattr("second_brain.shared.telemetry.strict", False)
    log_event("request_failed", question=CANARY)
    assert exported.logs and CANARY not in exported.as_json()


def test_question_steps_share_one_trace(make_client, queue, exported, session_factory):
    client = make_client(queue, chat_model=scripted(search_call("pgvector"), "Sim [#1]."))
    client.post("/api/ask", json={"question": "pgvector"})
    names = [span.name for span in exported.spans]
    assert names.count("model_call") == 2
    assert set(names) == {"ask", "model_call", "embed_query", "vector_search", "text_search"}
    assert len({span.context.trace_id for span in exported.spans}) == 1
    trace_id = f"{exported.spans[0].context.trace_id:032x}"
    with session_factory() as session:
        saved = session.scalars(text("SELECT DISTINCT trace_id FROM llm_usage")).all()
        saved += session.scalars(text("SELECT trace_id FROM messages WHERE role = 'assistant'"))
    assert saved == [trace_id, trace_id]


def test_trace_continues_through_queue(make_client, embedder, exported):
    sent = []

    class Client:
        def send_message(self, **message):
            sent.append({"messageId": "1", "body": message["MessageBody"]})

    queue = SqsQueue("https://fila", client=Client())
    body = {"text": "pgvector", "entry_date": "2026-03-12"}
    make_client(queue).post("/api/entries", json=body)
    worker = make_client(queue, chat_model=None, embedder=embedder, login=False)
    assert worker.post("/events", json={"Records": sent}).json() == {"batchItemFailures": []}
    spans = {span.name: span for span in exported.spans}
    assert {"process_entry", "embed_documents", "save_chunks"} <= spans.keys()
    assert spans["process_entry"].parent.span_id == spans["enqueue_entry"].context.span_id


def test_unreachable_grafana_does_not_delay_response():
    with socket.create_server(("127.0.0.1", 0)) as silent:
        endpoint = f"http://127.0.0.1:{silent.getsockname()[1]}/v1/traces"
        provider = TracerProvider(shutdown_on_exit=False)
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, timeout=3))
        )
        app = FastAPI()

        @app.get("/")
        def index():
            provider.get_tracer("teste").start_span("passo").end()
            return "ok"

        app.add_middleware(FlushMiddleware, flush=provider.force_flush)
        client = TestClient(app)
        for _ in range(2):
            started = time.monotonic()
            assert client.get("/").json() == "ok"
            assert time.monotonic() - started < 1


def test_traces_are_flushed_before_the_last_chunk():
    order = []
    app = FastAPI()
    app.add_middleware(FlushMiddleware, flush=lambda: order.append("flush"))
    app.get("/")(lambda: "ok")
    TestClient(app).get("/")
    assert order == ["flush"]


def test_budget_threshold_logged_once_per_crossing(services, exported):
    # Limite de 10 dólares; cada chamada custa 4.
    price = load_prices().known(MUSE)
    tokens = int(4 * 1_000_000 / price.input)
    for _ in range(4):
        services.meter.record("answer", MUSE, Usage(tokens, 0), 1, "ok", 0)
    crossed = [
        log.log_record.attributes["threshold"]
        for log in exported.logs
        if log.log_record.body == "budget_threshold"
    ]
    assert crossed == [80, 100]


def test_final_failure_is_logged(make_services, embedder, add_entry, exported):
    embedder.failing = True
    entry = add_entry()
    for _ in range(3):
        make_services().processor.process(entry.id)
    failed = [log for log in exported.logs if log.log_record.body == "entry_failed"]
    assert [log.log_record.attributes["entry_id"] for log in failed] == [entry.id]


def test_interrupted_final_attempt_is_logged(services, queue, add_entry, exported, session_factory):
    entry = add_entry()
    with session_factory.begin() as session:
        session.execute(
            text(
                "UPDATE entries SET status = 'processando', attempts = 3,"
                " processing_started_at = now() - :age"
            ),
            {"age": STUCK_AFTER + timedelta(minutes=1)},
        )
    services.sweeper.sweep()
    failed = [log for log in exported.logs if log.log_record.body == "entry_failed"]
    assert [log.log_record.attributes["entry_id"] for log in failed] == [entry.id]


def test_reporting_views_have_no_text_columns(session):
    columns = session.execute(
        text(
            "SELECT table_name, column_name FROM information_schema.columns"
            " WHERE table_schema = 'reporting'"
        )
    ).all()
    assert {name for name, _ in columns} == {
        "llm_usage",
        "entry_status",
        "answers",
        "database_size",
    }
    private = {"text", "embedding", "search", "ip_hash", "visitor_hash"}
    assert not private & {column for _, column in columns}


def test_grafana_reader_cannot_read_entries(database_url):
    script = Path("../observability/grafana_reader.sql").read_text(encoding="utf-8")
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(script)
        connection.execute(script)
        connection.execute("SET ROLE grafana_reader")
        connection.execute("SELECT * FROM reporting.llm_usage, reporting.database_size")
        for table in ("entries", "chunks", "messages", "llm_usage"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute(f"SELECT * FROM {table}")  # noqa: S608


def test_dashboards_and_alerts_are_valid():
    dashboards = sorted(Path("../observability/dashboards").glob("*.json"))
    assert [path.stem for path in dashboards] == ["health", "performance", "spending"]
    for path in dashboards:
        # Atualizar sozinho manteria o banco acordado e gastaria a cota gratuita.
        content = path.read_text(encoding="utf-8")
        assert json.loads(content)["refresh"] == ""
        # Na AWS, o nome do serviço inclui o ambiente.
        assert 'second-brain\\"' not in content


def test_cloud_alerts_match_the_local_ones():
    def rules(path):
        content = Path("../observability", path).read_text(encoding="utf-8")
        return yaml.safe_load(content)["groups"][0]["rules"]

    local = {}
    for rule in rules("alerts.yaml"):
        query, threshold = (step["model"] for step in rule["data"])
        limit = threshold["conditions"][0]["evaluator"]["params"][0]
        local[rule["title"]] = (query["expr"], limit, rule["annotations"])
    cloud = {}
    for rule in rules("cloud/alerts.yaml"):
        expression, limit = rule["expr"].rsplit(" > ", 1)
        if " and " in expression:
            expression = expression.removeprefix("(").removesuffix(")")
        cloud[rule["alert"]] = (expression, float(limit), rule["annotations"])
    assert cloud == local
    assert all('service_name=~"second-brain.*"' in expression for expression, *_ in local.values())
