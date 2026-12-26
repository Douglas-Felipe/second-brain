import json
import threading
import time
from datetime import date
from decimal import Decimal
from uuid import UUID

import httpx
import pytest
import uvicorn
from fakes import scripted, search_call
from sqlalchemy import func, select

from second_brain.application.asking.assistant import Assistant
from second_brain.application.asking.chat import MeteredChat
from second_brain.infrastructure.persistence.records import (
    EntryRecord,
    LlmUsageRecord,
    MessageRecord,
)


@pytest.fixture
def entry(services, add_entry):
    entry = add_entry("Configurei o pgvector no banco")
    services.processor.process(entry.id)
    return entry


@pytest.fixture
def make_assistant(services, unit_of_work):
    def make(*steps):
        return Assistant(
            unit_of_work,
            services.search,
            MeteredChat(scripted(*steps), "vertex_meta:muse-ember-1.1", services.meter),
            timezone="America/Sao_Paulo",
            today=lambda: date(2026, 12, 26),
        )

    return make


@pytest.fixture
def answers(session_factory):
    def answers():
        with session_factory() as session:
            query = (
                select(LlmUsageRecord)
                .where(LlmUsageRecord.operation == "answer")
                .order_by(LlmUsageRecord.id)
            )
            return list(session.scalars(query))

    return answers


def ask(assistant, question="o que estudei?", conversation_id=None):
    return [(event.name, event.data) for event in assistant.answer(question, conversation_id)]


def visible_text(events):
    text = ""
    for name, data in events:
        text = "" if name == "reset" else text + data.get("delta", "")
    return text


def test_answer_with_verified_sources(make_assistant, entry, answers):
    assistant = make_assistant(search_call(), ["Você configurou ", f"o pgvector [#{entry.id}]."])
    events = ask(assistant)
    assert visible_text(events) == f"Você configurou o pgvector [#{entry.id}]."
    name, done = events[-1]
    assert name == "done"
    assert done["sources"] == [{"entry_id": entry.id, "entry_date": "2026-03-12"}]
    assert (done["grounded"], done["partial"]) == (True, False)
    assert [(usage.outcome, usage.input_tokens) for usage in answers()] == [("ok", 100)] * 2
    assert set(assistant.chat.model.tools) == {"search_diary", "list_entries_by_period"}


def test_tool_text_is_reset_before_answer(make_assistant, entry):
    events = ask(make_assistant(search_call(text="Vou procurar..."), "Achei."))
    assert [name for name, _ in events] == ["text", "reset", "text", "done"]
    assert visible_text(events) == "Achei."


def test_only_retrieved_entries_can_be_cited(make_assistant, entry):
    events = ask(make_assistant(search_call(), f"A [#{entry.id}] e B [#999]."))
    assert "999" not in visible_text(events)
    assert [source["entry_id"] for source in events[-1][1]["sources"]] == [entry.id]


def test_answer_without_sources_is_not_grounded(make_assistant):
    events = ask(make_assistant("Paris é a capital da França [#1]."))
    assert visible_text(events) == "Paris é a capital da França ."
    assert events[-1][1]["grounded"] is False


def test_sixth_tool_call_is_refused(make_assistant, entry, embedder):
    calls_before = embedder.calls
    assistant = make_assistant(*[search_call()] * 6, "Pronto.")
    events = ask(assistant)
    assert visible_text(events) == "Pronto."
    assert embedder.calls - calls_before == 5
    assert "limite de buscas atingido" in assistant.chat.model.received[-1][-1].content


def test_searches_of_the_same_round_run_together(make_assistant, entry, embedder):
    # Cada busca só termina depois que a outra começou.
    embedder.before_return = threading.Barrier(2, timeout=5).wait
    searches = [("search_diary", {"query": query}) for query in ("pgvector", "banco")]
    assistant = make_assistant(("", searches), f"Achei [#{entry.id}].")
    events = ask(assistant)
    assert visible_text(events) == f"Achei [#{entry.id}]."
    results = assistant.chat.model.received[-1][-2:]
    assert [result.tool_call_id for result in results] == ["call-0", "call-1"]


def test_limit_also_applies_inside_one_round(make_assistant, entry, embedder):
    calls_before = embedder.calls
    assistant = make_assistant(("", search_call()[1] * 6), "Pronto.")
    ask(assistant)
    assert embedder.calls - calls_before == 5
    assert "limite de buscas atingido" in assistant.chat.model.received[-1][-1].content


def test_model_that_never_stops_searching_ends_with_error(make_assistant, entry):
    assistant = make_assistant(search_call())
    events = ask(assistant)
    assert events[-1][0] == "error"
    assert len(assistant.chat.model.received) == 7


def test_only_the_shortened_entry_is_marked(make_assistant, add_entry):
    add_entry("curta")
    add_entry("x" * 1500)
    period = {"start_date": "2026-03-01", "end_date": "2026-03-31"}
    assistant = make_assistant(("", [("list_entries_by_period", period)]), "Ok.")
    ask(assistant)
    result = assistant.chat.model.received[-1][-1].content
    assert 'total="2" mostradas="2"' in result
    assert result.count("[texto cortado]") == 1
    assert "x[texto cortado]" in result
    # O modelo já repetiu este nome para o usuário.
    assert "truncated" not in result + assistant.chat.model.received[0][0].content


def test_period_tool_reports_total_and_shortens_entries(make_assistant, add_entry):
    for number in range(31):
        add_entry(f"nota {number} " + "x" * 1500)
    period = {"start_date": "2026-03-01", "end_date": "2026-03-31"}
    assistant = make_assistant(("", [("list_entries_by_period", period)]), "Ok.")
    ask(assistant)
    result = assistant.chat.model.received[-1][-1].content
    assert 'total="31" mostradas="30"' in result
    assert result.count("<anotacao ") == 30
    assert "x" * 1001 not in result


@pytest.mark.parametrize(
    "args", [{"start_date": "ontem", "end_date": "hoje"}, {"end_date": "2026-01-01"}]
)
def test_invalid_tool_arguments_go_back_to_the_model(make_assistant, args):
    assistant = make_assistant(("", [("list_entries_by_period", args)]), "Ok.")
    assert visible_text(ask(assistant)) == "Ok."
    assert "inválid" in assistant.chat.model.received[-1][-1].content


def test_unknown_tool_goes_back_to_the_model(make_assistant):
    assistant = make_assistant(("", [("delete_entry", {"id": 1})]), "Ok.")
    assert visible_text(ask(assistant)) == "Ok."


def test_follow_up_receives_previous_messages(make_assistant, entry):
    first = make_assistant("Você estudou RAG.")
    conversation = ask(first, "o que estudei?")[-1][1]["conversation_id"]
    second = make_assistant("Em março.")
    ask(second, "quando?", conversation)
    contents = [message.content for message in second.chat.model.received[0][1:]]
    assert contents == ["o que estudei?", "Você estudou RAG.", "quando?"]


def test_system_prompt_has_today_and_timezone(make_assistant):
    assistant = make_assistant("Oi.")
    ask(assistant)
    prompt = assistant.chat.model.received[0][0].content
    assert "2026-12-26" in prompt and "sábado" in prompt and "America/Sao_Paulo" in prompt


def test_budget_is_checked_before_every_model_call(make_assistant, entry, embedder, services):
    assistant = make_assistant(search_call(), "Nunca chega aqui.")
    embedder.before_return = lambda: services.meter.record(
        "answer", "novo:modelo", None, 1, "ok", 100_000_000
    )
    events = ask(assistant)
    assert events[-1][0] == "error"
    assert events[-1][1]["code"] == "budget_exceeded"
    assert len(assistant.chat.model.received) == 1


@pytest.mark.parametrize("script", [[RuntimeError("texto-secreto")], [""]])
def test_provider_error_becomes_error_event(make_assistant, script, answers, session_factory):
    events = ask(make_assistant(*script))
    assert events[-1][0] == "error"
    assert events[-1][1]["code"] == "provider_error"
    assert "texto-secreto" not in json.dumps(events)
    assert len(answers()) == 1
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(MessageRecord)) == 0


def test_closing_stream_records_usage(make_assistant, answers):
    stream = make_assistant(["Você ", "estudou."]).answer("o que estudei?")
    next(stream)
    stream.close()
    assert answers()[-1].outcome == "cancelled"
    assert answers()[-1].budget_usd > 0


def test_interrupted_answer_counts_the_text_already_written(make_assistant, answers):
    stream = make_assistant(["x" * 4_000_000, "fim"]).answer("o que estudei?")
    next(stream)
    stream.close()
    # Um milhão de tokens de saída, a 0,35 dólar.
    assert answers()[-1].budget_usd >= Decimal("0.35")
    assert answers()[-1].cost_usd is None


def test_follow_up_keeps_citations_from_the_conversation(make_assistant, entry, session_factory):
    first = ask(make_assistant(search_call(), f"Pgvector [#{entry.id}]."), "o quê?")
    conversation_id = UUID(first[-1][1]["conversation_id"])
    events = list(make_assistant(f"Resumo [#{entry.id}].").answer("resuma isso", conversation_id))
    assert [source["entry_id"] for source in events[-1].data["sources"]] == [entry.id]
    with session_factory.begin() as session:
        session.delete(session.get(EntryRecord, entry.id))
    events = list(make_assistant(f"Resumo [#{entry.id}].").answer("de novo", conversation_id))
    assert events[-1].data["sources"] == []


def test_messages_are_saved_with_sources_and_times(make_assistant, entry, session_factory):
    ask(make_assistant(search_call(), f"Pgvector [#{entry.id}]."), "o quê?")
    with session_factory() as session:
        question, reply = session.scalars(select(MessageRecord).order_by(MessageRecord.id))
    assert (question.role, question.text) == ("user", "o quê?")
    assert (reply.role, reply.source_entry_ids) == ("assistant", [entry.id])
    assert 0 <= reply.first_token_ms <= reply.total_ms


def test_partial_search_is_reported(make_assistant, entry, embedder):
    embedder.failing = True
    assert ask(make_assistant(search_call(), "Achei."))[-1][1]["partial"] is True


def test_ask_route_streams_events(make_client, queue):
    client = make_client(queue, chat_model=scripted(["Olá ", "mundo"]))
    response = client.post("/api/ask", json={"question": "oi"})
    assert response.headers["content-type"].startswith("text/event-stream")
    blocks = response.text.strip().split("\n\n")
    assert blocks[0] == 'event: text\ndata: {"delta": "Olá "}'
    assert blocks[-1].startswith("event: done\n")


@pytest.mark.parametrize("question", ["", "  ", "a" * 2001])
def test_invalid_questions_are_rejected(client, question):
    assert client.post("/api/ask", json={"question": question}).status_code == 422


def test_unknown_conversation_is_404(client):
    body = {"question": "oi", "conversation_id": "00000000-0000-0000-0000-000000000000"}
    assert client.post("/api/ask", json=body).status_code == 404


def test_browser_closing_the_page_records_usage(make_client, queue, answers):
    client = make_client(queue, chat_model=scripted(["pedaço "] * 100_000))
    app = client.app
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.05)
        port = server.servers[0].sockets[0].getsockname()[1]
        with httpx.stream(
            "POST",
            f"http://127.0.0.1:{port}/api/ask",
            json={"question": "oi"},
            headers={"cookie": f"session={client.cookies['session']}"},
        ) as response:
            next(response.iter_text())
        deadline = time.monotonic() + 10
        while not answers() and time.monotonic() < deadline:
            time.sleep(0.05)
    finally:
        server.should_exit = True
        thread.join(10)
    assert [usage.outcome for usage in answers()] == ["cancelled"]
