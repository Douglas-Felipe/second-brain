from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from pydantic import ValidationError

from second_brain.application.ports import UnitOfWorkFactory
from second_brain.application.search import DiarySearch
from second_brain.domain.entry import Period

MAX_TOOL_CALLS = 5
PERIOD_ENTRIES = 30
PERIOD_CHARS = 1000


@dataclass
class Evidence:
    """O que o modelo já viu: resultados das ferramentas e fontes da conversa."""

    entry_dates: dict[int, date] = field(default_factory=dict)
    partial: bool = False


def _format(entry_id: int, entry_date: date, text: str) -> str:
    return f'<anotacao cite="[#{entry_id}]" data="{entry_date}">\n{text}\n</anotacao>'


def _shorten(text: str) -> str:
    return text if len(text) <= PERIOD_CHARS else f"{text[:PERIOD_CHARS]}[texto cortado]"


class DiaryTools:
    """As ferramentas que o modelo pode chamar. Todas apenas leem."""

    def __init__(
        self, search: DiarySearch, unit_of_work: UnitOfWorkFactory, evidence: Evidence
    ) -> None:
        self._search = search
        self._unit_of_work = unit_of_work
        self._evidence = evidence
        self._calls = 0
        self._tools = {item.name: item for item in self._build()}

    @property
    def definitions(self) -> list[BaseTool]:
        return list(self._tools.values())

    def respond_to(self, reply: AIMessage) -> list[BaseMessage]:
        """Consulta tudo ao mesmo tempo: quase toda a espera é pelo provedor de vetores."""
        allowed = MAX_TOOL_CALLS - self._calls
        self._calls += len(reply.tool_calls)
        with ThreadPoolExecutor(MAX_TOOL_CALLS) as pool:
            # O contexto leva o rastro da pergunta para a outra thread.
            running = [
                pool.submit(copy_context().run, self._run, call["name"], call["args"])
                for call in reply.tool_calls[: max(allowed, 0)]
            ]
            results = [future.result() for future in running]
        refused = len(reply.tool_calls) - len(results)
        results += ["limite de buscas atingido; responda com o que já encontrou"] * refused
        return [
            *(
                ToolMessage(result, tool_call_id=call["id"])
                for call, result in zip(reply.tool_calls, results, strict=True)
            ),
            *(
                ToolMessage("Argumentos inválidos.", tool_call_id=invalid["id"])
                for invalid in reply.invalid_tool_calls
            ),
        ]

    def _run(self, name: str, args: Any) -> str:
        if name not in self._tools:
            return "Ferramenta inexistente."
        try:
            return str(self._tools[name].invoke(args))
        except ValidationError:
            return "Argumentos inválidos. Datas usam o formato AAAA-MM-DD."

    def _build(self) -> tuple[BaseTool, ...]:
        # As descrições abaixo são lidas pelo modelo.
        @tool
        def search_diary(
            query: str, start_date: date | None = None, end_date: date | None = None
        ) -> str:
            """Busca trechos do diário por assunto, com datas opcionais (AAAA-MM-DD, inclusivas)."""
            return self._search_passages(query, Period(start_date, end_date))

        @tool
        def list_entries_by_period(start_date: date, end_date: date) -> str:
            """Lista as anotações entre duas datas (AAAA-MM-DD, inclusivas), da mais nova à antiga."""  # noqa: E501
            return self._list_entries(Period(start_date, end_date))

        return search_diary, list_entries_by_period

    def _search_passages(self, query: str, period: Period) -> str:
        result = self._search.search(query, period)
        # Só liga, nunca desliga: outra busca pode estar escrevendo ao mesmo tempo.
        if result.partial:
            self._evidence.partial = True
        self._evidence.entry_dates.update({hit.entry_id: hit.entry_date for hit in result.hits})
        if not result.hits:
            return "Nenhum trecho encontrado."
        return "\n".join(_format(hit.entry_id, hit.entry_date, hit.text) for hit in result.hits)

    def _list_entries(self, period: Period) -> str:
        with self._unit_of_work() as work:
            found, total = work.entries.page(period, PERIOD_ENTRIES, 0)
        self._evidence.entry_dates.update({entry.id: entry.entry_date for entry in found})
        header = f'<resultado total="{total}" mostradas="{len(found)}"/>'
        entries = (_format(entry.id, entry.entry_date, _shorten(entry.text)) for entry in found)
        return "\n".join([header, *entries])
