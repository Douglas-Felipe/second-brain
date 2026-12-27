import json
import math

import httpx
import pytest

from second_brain.application.ports import EmbeddingError
from second_brain.infrastructure.ai.embeddings import HttpEmbedder

QWEN = "deepinfra:Qwen/Qwen3-Embedding-8B"


def make(spec, handler):
    return HttpEmbedder(spec, "chave", transport=httpx.MockTransport(handler))


def reply(vectors, tokens=5):
    data = [{"index": index, "embedding": vector} for index, vector in enumerate(vectors)]
    return httpx.Response(200, json={"data": data, "usage": {"total_tokens": tokens}})


@pytest.fixture
def sent():
    return []


@pytest.fixture
def recorder(sent):
    def handler(request):
        body = json.loads(request.content)
        sent.append({"url": str(request.url), **body})
        return reply([[1.0] * 1024 for _ in body["input"]])

    return handler


def test_vectors_are_truncated_and_normalized():
    qwen = make(QWEN, lambda request: reply([[0.5] * 1024 + [9.0] * 3072]))
    vector = qwen.embed_documents(["a"]).vectors[0]
    assert len(vector) == 1024
    assert math.isclose(sum(x * x for x in vector), 1.0, abs_tol=1e-6)


def test_only_query_receives_instruction(recorder, sent):
    qwen = make(QWEN, recorder)
    qwen.embed_query("o que é RRF?")
    qwen.embed_documents(["RRF junta listas"])
    assert sent[0]["input"][0].startswith("Instruct: ")
    assert sent[0]["input"][0].endswith("\nQuery:o que é RRF?")
    assert sent[1]["input"] == ["RRF junta listas"]
    assert sent[0]["model"] == "Qwen/Qwen3-Embedding-8B"
    assert sent[0]["url"] == "https://api.deepinfra.com/v1/openai/embeddings"


def test_query_waits_less_than_documents():
    limits = []

    def handler(request):
        limits.append(request.extensions["timeout"]["read"])
        return reply([[1.0] * 1024])

    qwen = make(QWEN, handler)
    qwen.embed_query("pergunta")
    qwen.embed_documents(["texto"])
    assert limits == [5, 20]


def test_slow_query_becomes_embedding_error():
    def handler(request):
        raise httpx.ReadTimeout("texto-secreto")

    with pytest.raises(EmbeddingError) as error:
        make(QWEN, handler).embed_query("pergunta")
    assert "texto-secreto" not in str(error.value)


def test_voyage_sends_input_type(recorder, sent):
    voyage = make("voyage:voyage-4", recorder)
    voyage.embed_query("pergunta")
    voyage.embed_documents(["texto"])
    assert [(item["input"], item["input_type"]) for item in sent] == [
        (["pergunta"], "query"),
        (["texto"], "document"),
    ]


def test_results_follow_input_order():
    first, second = [1.0] + [0.0] * 1023, [0.0, 1.0] + [0.0] * 1022

    def handler(request):
        data = [{"index": 1, "embedding": second}, {"index": 0, "embedding": first}]
        return httpx.Response(200, json={"data": data, "usage": {"total_tokens": 2}})

    assert make(QWEN, handler).embed_documents(["a", "b"]).vectors == [first, second]


def test_large_input_is_sent_in_batches_and_tokens_are_added(recorder, sent):
    result = make(QWEN, recorder).embed_documents(["a"] * 70)
    assert [len(item["input"]) for item in sent] == [32, 32, 6]
    assert len(result.vectors) == 70
    assert result.input_tokens == 15


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="texto-secreto"),
        httpx.Response(200, json={"data": []}),
        httpx.Response(200, text="não é json"),
        httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [1.0]}], "usage": {"total_tokens": 1}},
        ),
    ],
)
def test_failures_become_embedding_error_without_content(response):
    with pytest.raises(EmbeddingError) as error:
        make(QWEN, lambda request: response).embed_documents(["texto-secreto"])
    assert "texto-secreto" not in str(error.value)
