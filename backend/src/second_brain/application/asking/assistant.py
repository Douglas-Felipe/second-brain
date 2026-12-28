import time
from collections.abc import Callable, Generator
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date
from importlib.resources import files
from uuid import UUID

from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)

from second_brain.application.asking.chat import MeteredChat
from second_brain.application.asking.events import Event, error_event
from second_brain.application.asking.tools import DiaryTools, Evidence
from second_brain.application.ports import UnitOfWorkFactory
from second_brain.application.search import DiarySearch
from second_brain.domain.budget import BudgetExceeded
from second_brain.domain.citations import CitationFilter
from second_brain.domain.conversation import Message
from second_brain.shared.telemetry import annotate, current_trace_id, log_event, traced

MAX_MODEL_CALLS = 7
HISTORY_MESSAGES = 10
WEEKDAYS = [
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
]
PROMPT = files("second_brain.application.asking").joinpath("prompt.md").read_text(encoding="utf-8")
PERSONAL = {
    "role": "Você ajuda uma pessoa a relembrar o que ela mesma anotou no diário pessoal dela.",
    "subject": "a vida, os estudos ou o trabalho da pessoa",
    "not_found": "Não encontrei isso no seu diário.",
}
DEMO = {
    "role": (
        "Você apresenta o projeto Segundo cérebro a um visitante. As anotações do diário descrevem"
        ' o projeto e não foram escritas pelo visitante. Diga "o projeto usa" ou "as anotações do'
        ' projeto", e nunca "você escolheu", "você anotou" ou "seu diário".'
    ),
    "subject": "o projeto",
    "not_found": "Não encontrei isso nas anotações do projeto.",
}


class NoAnswer(Exception):
    pass


def _elapsed_ms(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


@dataclass
class Draft:
    """O texto de uma chamada ao modelo, já sem citações inventadas."""

    started: float
    citations: CitationFilter
    text: str = ""
    first_text_ms: int | None = None

    def add(self, delta: str) -> Generator[Event]:
        if not delta:
            return
        if self.first_text_ms is None:
            self.first_text_ms = _elapsed_ms(self.started)
        self.text += delta
        yield Event("text", {"delta": delta})


@dataclass(frozen=True)
class Conversation:
    """`id` é nulo até a primeira resposta ser salva."""

    id: UUID | None = None
    history: list[BaseMessage] = field(default_factory=list)
    evidence: Evidence = field(default_factory=Evidence)


@dataclass(frozen=True)
class Assistant:
    """Responde perguntas consultando o diário e citando as anotações usadas."""

    unit_of_work: UnitOfWorkFactory
    search: DiarySearch
    chat: MeteredChat
    timezone: str
    today: Callable[[], date]
    demo: bool = False

    def answer(self, question: str, conversation_id: UUID | None = None) -> Generator[Event]:
        """Confere a conversa já; o restante acontece enquanto os eventos são lidos."""
        conversation = self._resume(conversation_id) if conversation_id else Conversation()
        return traced("ask", _report_errors(self._answer(question, conversation)))

    def _answer(self, question: str, conversation: Conversation) -> Generator[Event]:
        started = time.monotonic()
        evidence = conversation.evidence
        messages = [self._system_prompt(), *conversation.history, HumanMessage(question)]
        draft = yield from self._write(messages, evidence, started)
        sources = sorted(
            draft.citations.cited, key=lambda entry_id: (evidence.entry_dates[entry_id], entry_id)
        )
        reply = Message(
            role="assistant",
            text=draft.text,
            source_entry_ids=sources,
            first_token_ms=draft.first_text_ms,
            total_ms=_elapsed_ms(started),
            trace_id=current_trace_id(),
        )
        saved_id = self._save(conversation.id, question, reply)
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

    def _write(
        self, messages: list[BaseMessage], evidence: Evidence, started: float
    ) -> Generator[Event, None, Draft]:
        """Chama o modelo e as ferramentas até ele responder sem pedir outra busca."""
        tools = DiaryTools(self.search, self.unit_of_work, evidence)
        for _ in range(MAX_MODEL_CALLS):
            draft = Draft(started, CitationFilter(set(evidence.entry_dates)))
            reply = yield from self._call_model(messages, tools, draft)
            if not reply.tool_calls and not reply.invalid_tool_calls:
                yield from draft.add(draft.citations.finish())
                if not draft.text.strip():
                    raise NoAnswer
                return draft
            if draft.text:
                yield Event("reset")
            messages += [reply, *tools.respond_to(reply)]
        raise NoAnswer

    def _call_model(
        self, messages: list[BaseMessage], tools: DiaryTools, draft: Draft
    ) -> Generator[Event, None, AIMessageChunk]:
        reply: AIMessageChunk | None = None
        with closing(self.chat.stream(messages, tools.definitions)) as chunks:
            for chunk, received in chunks:
                reply = received
                yield from draft.add(draft.citations.feed(chunk.text))
        if reply is None:
            raise NoAnswer
        return reply

    def _system_prompt(self) -> SystemMessage:
        today = self.today()
        return SystemMessage(
            PROMPT.format(
                today=today.isoformat(),
                weekday=WEEKDAYS[today.weekday()],
                timezone=self.timezone,
                **(DEMO if self.demo else PERSONAL),
            )
        )

    def _resume(self, conversation_id: UUID) -> Conversation:
        """As últimas mensagens e as datas das anotações que elas citaram e ainda existem."""
        with self.unit_of_work() as work:
            latest = work.conversations.latest(conversation_id, HISTORY_MESSAGES)
            cited = {entry_id for message in latest for entry_id in message.source_entry_ids}
            dates = work.entries.dates(cited)
        history: list[BaseMessage] = [
            HumanMessage(message.text) if message.role == "user" else AIMessage(message.text)
            for message in latest
        ]
        return Conversation(conversation_id, history, Evidence(dates))

    def _save(self, conversation_id: UUID | None, question: str, reply: Message) -> UUID:
        with self.unit_of_work() as work:
            saved_id = conversation_id or work.conversations.start()
            work.conversations.add(saved_id, [Message("user", question), reply])
        return saved_id


def _report_errors(events: Generator[Event]) -> Generator[Event]:
    try:
        yield from events
    except BudgetExceeded:
        annotate(outcome="budget_exceeded")
        yield error_event(
            "budget_exceeded",
            "O limite mensal de gastos com IA foi atingido. Você ainda pode guardar.",
        )
    except Exception as error:
        annotate(outcome="error")
        log_event("request_failed", error, operation="ask")
        yield error_event(
            "provider_error", "Não consegui responder agora. Tente de novo em instantes."
        )
