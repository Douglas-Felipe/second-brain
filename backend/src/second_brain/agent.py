import time
from collections.abc import Callable, Generator
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date
from importlib.resources import files
from typing import Any
from uuid import UUID

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool, tool
from pydantic import ValidationError
from sqlalchemy import select

from second_brain.citations import CitationFilter
from second_brain.entries import list_entries
from second_brain.llm.usage import BudgetExceeded, Usage
from second_brain.models import Conversation, Entry, Message
from second_brain.processing import Deps
from second_brain.search import search
from second_brain.telemetry import annotate, current_trace_id, log_event, traced

MAX_TOOL_CALLS = 5
MAX_MODEL_CALLS = 7
HISTORY_MESSAGES = 10
PERIOD_ENTRIES = 30
PERIOD_CHARS = 1000
WEEKDAYS = [
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
]
PROMPT = files("second_brain").joinpath("prompts/answer.md").read_text(encoding="utf-8")


class ConversationNotFound(Exception):
    pass


class NoAnswer(Exception):
    pass


@dataclass(frozen=True)
class AgentDeps(Deps):
    chat_model: BaseChatModel
    chat_model_name: str
    timezone: str
    today: Callable[[], date]


@dataclass(frozen=True)
class Event:
    name: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Evidence:
    """O que o modelo já viu: resultados das ferramentas e fontes da conversa."""

    entry_dates: dict[int, date] = field(default_factory=dict)
    partial: bool = False
    tool_calls: int = 0


def _format(entry_id: int, entry_date: date, text: str) -> str:
    return f'<anotacao cite="[#{entry_id}]" data="{entry_date}">\n{text}\n</anotacao>'


def _build_tools(deps: AgentDeps, evidence: Evidence) -> dict[str, BaseTool]:
    @tool
    def search_diary(
        query: str, start_date: date | None = None, end_date: date | None = None
    ) -> str:
        """Busca trechos do diário por assunto, com datas opcionais (AAAA-MM-DD, inclusivas)."""
        with deps.session_factory() as session:
            result = search(session, deps.embedder, deps.meter, query, start_date, end_date)
        evidence.partial |= result.partial
        evidence.entry_dates.update({hit.entry_id: hit.entry_date for hit in result.hits})
        if not result.hits:
            return "Nenhum trecho encontrado."
        return "\n".join(_format(hit.entry_id, hit.entry_date, hit.text) for hit in result.hits)

    @tool
    def list_entries_by_period(start_date: date, end_date: date) -> str:
        """Lista as anotações entre duas datas (AAAA-MM-DD, inclusivas), da mais nova à antiga."""
        with deps.session_factory() as session:
            found, total = list_entries(session, start_date, end_date, PERIOD_ENTRIES, 0)
        evidence.entry_dates.update({entry.id: entry.entry_date for entry in found})
        truncated = total > len(found) or any(len(entry.text) > PERIOD_CHARS for entry in found)
        header = (
            f'<resultado total="{total}" mostradas="{len(found)}"'
            f' truncated="{"sim" if truncated else "não"}"/>'
        )
        return "\n".join(
            [header, *(_format(e.id, e.entry_date, e.text[:PERIOD_CHARS]) for e in found)]
        )

    return {item.name: item for item in (search_diary, list_entries_by_period)}


def _run_tool(tools: dict[str, BaseTool], name: str, args: Any, evidence: Evidence) -> str:
    if evidence.tool_calls >= MAX_TOOL_CALLS:
        return "limite de buscas atingido; responda com o que já encontrou"
    evidence.tool_calls += 1
    if name not in tools:
        return "Ferramenta inexistente."
    try:
        return str(tools[name].invoke(args))
    except ValidationError:
        return "Argumentos inválidos. Datas usam o formato AAAA-MM-DD."


def _usage(message: AIMessageChunk | None) -> Usage | None:
    metadata = message.usage_metadata if message else None
    if metadata is None:
        return None
    details = metadata.get("input_token_details") or {}
    return Usage(
        metadata["input_tokens"], metadata["output_tokens"], details.get("cache_read") or 0
    )


def _call_model(
    deps: AgentDeps, model: Any, messages: list[BaseMessage]
) -> Generator[tuple[AIMessageChunk, AIMessageChunk]]:
    """Repassa cada pedaço com a resposta até ali e registra o gasto, mesmo se for interrompida."""
    started = time.monotonic()
    received: AIMessageChunk | None = None
    outcome = "cancelled"
    try:
        for chunk in model.stream(messages):
            received = chunk if received is None else received + chunk
            yield chunk, received
        outcome = "ok"
    except Exception:
        outcome = "error"
        raise
    finally:
        deps.meter.record(
            "answer",
            deps.chat_model_name,
            _usage(received),
            round((time.monotonic() - started) * 1000),
            outcome,
            sum(len(str(message.content)) for message in messages),
            len(str(received.content)) if received else 0,
        )


def _load_history(
    deps: AgentDeps, conversation_id: UUID
) -> tuple[list[BaseMessage], dict[int, date]]:
    """As últimas mensagens e as datas das anotações que elas citaram e ainda existem."""
    with deps.session_factory() as session:
        if session.get(Conversation, conversation_id) is None:
            raise ConversationNotFound
        latest = session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id.desc())
            .limit(HISTORY_MESSAGES)
        ).all()
        cited = {entry_id for message in latest for entry_id in message.source_entry_ids}
        dates = session.execute(select(Entry.id, Entry.entry_date).where(Entry.id.in_(cited)))
        history: list[BaseMessage] = [
            HumanMessage(message.text) if message.role == "user" else AIMessage(message.text)
            for message in reversed(latest)
        ]
        return history, {row.id: row.entry_date for row in dates}


def _save_messages(
    deps: AgentDeps, conversation_id: UUID | None, question: str, reply: Message
) -> UUID:
    with deps.session_factory.begin() as session:
        if conversation_id is None:
            conversation = Conversation()
            session.add(conversation)
            session.flush()
            conversation_id = conversation.id
        reply.conversation_id = conversation_id
        session.add(Message(conversation_id=conversation_id, role="user", text=question))
        session.flush()
        session.add(reply)
    return conversation_id


def answer(question: str, conversation_id: UUID | None, deps: AgentDeps) -> Generator[Event]:
    history: list[BaseMessage] = []
    evidence = Evidence()
    if conversation_id:
        history, evidence.entry_dates = _load_history(deps, conversation_id)
    events = _answer(question, conversation_id, history, evidence, deps)
    return traced("ask", _handle_errors(events))


def _handle_errors(events: Generator[Event]) -> Generator[Event]:
    try:
        yield from events
    except BudgetExceeded:
        annotate(outcome="budget_exceeded")
        message = "O limite mensal de gastos com IA foi atingido. Você ainda pode guardar."
        yield Event("error", {"code": "budget_exceeded", "message": message})
    except Exception as error:
        annotate(outcome="error")
        log_event("request_failed", error, operation="ask")
        message = "Não consegui responder agora. Tente de novo em instantes."
        yield Event("error", {"code": "provider_error", "message": message})


def _answer(
    question: str,
    conversation_id: UUID | None,
    history: list[BaseMessage],
    evidence: Evidence,
    deps: AgentDeps,
) -> Generator[Event]:
    started = time.monotonic()
    tools = _build_tools(deps, evidence)
    model = deps.chat_model.bind_tools(list(tools.values()))
    today = deps.today()
    prompt = PROMPT.format(
        today=today.isoformat(), weekday=WEEKDAYS[today.weekday()], timezone=deps.timezone
    )
    messages = [SystemMessage(prompt), *history, HumanMessage(question)]

    for _ in range(MAX_MODEL_CALLS):
        deps.meter.ensure_budget()
        citations = CitationFilter(set(evidence.entry_dates))
        reply: AIMessageChunk | None = None
        text = ""
        first_text_ms = None
        with closing(
            traced("model_call", _call_model(deps, model, messages), model=deps.chat_model_name)
        ) as chunks:
            for chunk, received in chunks:
                reply = received
                if delta := citations.feed(chunk.text):
                    if first_text_ms is None:
                        first_text_ms = round((time.monotonic() - started) * 1000)
                    text += delta
                    yield Event("text", {"delta": delta})
        if reply is None:
            raise NoAnswer
        if not reply.tool_calls and not reply.invalid_tool_calls:
            break
        if text:
            yield Event("reset")
        messages.append(reply)
        for call in reply.tool_calls:
            output = _run_tool(tools, call["name"], call["args"], evidence)
            messages.append(ToolMessage(output, tool_call_id=call["id"]))
        for invalid in reply.invalid_tool_calls:
            messages.append(ToolMessage("Argumentos inválidos.", tool_call_id=invalid["id"]))
    else:
        raise NoAnswer

    if rest := citations.finish():
        text += rest
        yield Event("text", {"delta": rest})
    if not text.strip():
        raise NoAnswer
    sources = sorted(
        citations.cited, key=lambda entry_id: (evidence.entry_dates[entry_id], entry_id)
    )
    saved_id = _save_messages(
        deps,
        conversation_id,
        question,
        Message(
            role="assistant",
            text=text,
            source_entry_ids=sources,
            first_token_ms=first_text_ms,
            total_ms=round((time.monotonic() - started) * 1000),
            trace_id=current_trace_id(),
        ),
    )
    yield Event(
        "done",
        {
            "conversation_id": str(saved_id),
            "sources": [
                {"entry_id": entry_id, "entry_date": evidence.entry_dates[entry_id].isoformat()}
                for entry_id in sources
            ],
            "grounded": bool(sources),
            "partial": evidence.partial,
        },
    )
