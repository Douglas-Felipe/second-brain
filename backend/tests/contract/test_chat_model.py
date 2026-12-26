"""Contrato que todo provedor precisa cumprir. Chama APIs reais e gasta dinheiro.

CONTRACT_MODELS=vertex_meta:muse-ember-1.1 \
  uv run --env-file ../.env pytest -m live tests/contract -v
"""

import os

import pytest
from langchain_core.messages import AIMessageChunk, HumanMessage, ToolMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from second_brain.infrastructure.ai.chat_models import build_chat_model
from second_brain.shared.config import load_settings

pytestmark = pytest.mark.live
MODELS = [name.strip() for name in os.getenv("CONTRACT_MODELS", "").split(",") if name.strip()]


@tool
def search_diary(query: str) -> str:
    """Busca trechos do diário pessoal."""
    return "[#7] Estudei pgvector"


@tool
def count_entries(topic: str) -> str:
    """Conta quantas anotações existem sobre um tema."""
    return "3 anotações"


class Themes(BaseModel):
    themes: list[str]


@pytest.fixture(
    params=MODELS or [pytest.param("", marks=pytest.mark.skip("CONTRACT_MODELS vazia"))]
)
def model(request, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", request.param)
    return build_chat_model(request.param, load_settings())


def collect(model, messages):
    chunks = list(model.stream(messages))
    final = chunks[0]
    for chunk in chunks[1:]:
        final += chunk
    assert isinstance(final, AIMessageChunk)
    return chunks, final


def run_tools(model, prompt, tools):
    """Reenvia o histórico completo a cada rodada, como o agente faz.

    Devolve as ferramentas na ordem em que apareceram, sem repetir: alguns modelos
    pedem várias buscas parecidas de uma vez, e isso é permitido.
    """
    by_name = {item.name: item for item in tools}
    bound = model.bind_tools(tools)
    messages, called = [HumanMessage(prompt)], []
    for _ in range(5):
        _, reply = collect(bound, messages)
        messages.append(reply)
        if not reply.tool_calls:
            return list(dict.fromkeys(called)), reply.text
        for call in reply.tool_calls:
            called.append(call["name"])
            output = by_name[call["name"]].invoke(call["args"])
            messages.append(ToolMessage(output, tool_call_id=call["id"]))
    pytest.fail("o modelo não terminou em 5 rodadas")


def test_streams_text(model):
    chunks, final = collect(model, [HumanMessage("Conte de 1 a 60, separado por vírgulas.")])
    assert sum(bool(chunk.text) for chunk in chunks) > 1
    assert "60" in final.text


def test_reports_usage(model):
    _, final = collect(model, [HumanMessage("Responda apenas: oi")])
    assert final.usage_metadata["input_tokens"] > 0
    assert final.usage_metadata["output_tokens"] > 0


def test_tool_round_trip(model):
    called, text = run_tools(
        model,
        "O que estudei? Use search_diary e cite o identificador, como [#id].",
        [search_diary],
    )
    assert called == ["search_diary"]
    assert "#7" in text


def test_two_sequential_tools(model):
    called, text = run_tools(
        model,
        "Primeiro use search_diary para descobrir o que estudei. Só depois de ler o resultado, "
        "use count_entries com esse tema. Por fim, diga o tema e a contagem.",
        [search_diary, count_entries],
    )
    assert called == ["search_diary", "count_entries"]
    assert "3" in text


def test_structured_output(model):
    result = model.with_structured_output(Themes, method="json_schema").invoke(
        "Extraia os temas: Estudei embeddings e Postgres hoje."
    )
    assert isinstance(result, Themes)
    assert result.themes


def test_portuguese_accents(model):
    _, final = collect(model, [HumanMessage("Repita exatamente: ação e memória")])
    assert "ação" in final.text and "memória" in final.text
