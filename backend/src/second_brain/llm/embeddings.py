import math
import time
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import httpx

from second_brain.config import EMBEDDING_PROVIDERS, Settings
from second_brain.llm.usage import Meter, Usage
from second_brain.models import EMBEDDING_DIMENSIONS
from second_brain.telemetry import step

URLS = {
    "deepinfra": "https://api.deepinfra.com/v1/openai/embeddings",
    "voyage": "https://api.voyageai.com/v1/embeddings",
}
BATCH_SIZE = 32
TIMEOUT_SECONDS = 20
QUERY_INSTRUCTION = (
    "Instruct: Given a question about a personal diary, retrieve the diary passages"
    " that answer it\nQuery:"
)


class EmbeddingError(Exception):
    """Falha do provedor. A mensagem nunca contém o texto enviado."""


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    input_tokens: int


class Embedder(Protocol):
    model: str

    def embed_documents(self, texts: list[str]) -> EmbeddingResult: ...

    def embed_query(self, text: str) -> EmbeddingResult: ...


def _fit(vector: list[float]) -> list[float]:
    """Corta e normaliza. O Qwen3 foi treinado para permitir esse corte."""
    if len(vector) < EMBEDDING_DIMENSIONS:
        raise ValueError
    cut = vector[:EMBEDDING_DIMENSIONS]
    norm = math.sqrt(sum(value * value for value in cut))
    return [value / norm for value in cut]


class HttpEmbedder:
    """Chama o provedor direto porque o LangChain não devolve os tokens usados."""

    def __init__(
        self, spec: str, api_key: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        self.model = spec
        self._provider, _, self._name = spec.partition(":")
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=TIMEOUT_SECONDS,
            transport=transport,
        )

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        return self._embed(texts, "document")

    def embed_query(self, text: str) -> EmbeddingResult:
        if self._provider == "deepinfra":
            text = QUERY_INSTRUCTION + text
        return self._embed([text], "query")

    def _embed(self, texts: list[str], input_type: str) -> EmbeddingResult:
        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), BATCH_SIZE):
            batch = self._request(texts[start : start + BATCH_SIZE], input_type)
            vectors += batch.vectors
            tokens += batch.input_tokens
        return EmbeddingResult(vectors, tokens)

    def _request(self, texts: list[str], input_type: str) -> EmbeddingResult:
        body: dict[str, Any] = {"model": self._name, "input": texts}
        if self._provider == "voyage":
            body |= {"input_type": input_type, "output_dimension": EMBEDDING_DIMENSIONS}
        else:
            body["encoding_format"] = "float"
        try:
            response = self._client.post(URLS[self._provider], json=body)
            response.raise_for_status()
            payload = response.json()
            items = sorted(payload["data"], key=lambda item: item["index"])
            vectors = [_fit(item["embedding"]) for item in items]
            tokens = int(payload["usage"]["total_tokens"])
        except (httpx.HTTPError, KeyError, TypeError, ValueError, ZeroDivisionError) as error:
            raise EmbeddingError(type(error).__name__) from None
        if len(vectors) != len(texts):
            raise EmbeddingError("quantidade de vetores diferente da pedida")
        return EmbeddingResult(vectors, tokens)


def metered_embed(
    operation: Literal["embed_documents", "embed_query"],
    embedder: Embedder,
    meter: Meter,
    texts: list[str],
) -> EmbeddingResult:
    """Chama o provedor e registra o gasto, inclusive quando falha."""
    with step(operation, model=embedder.model):
        started = time.monotonic()
        result = None
        try:
            if operation == "embed_query":
                result = embedder.embed_query(texts[0])
            else:
                result = embedder.embed_documents(texts)
            return result
        finally:
            meter.record(
                operation,
                embedder.model,
                Usage(result.input_tokens, 0) if result else None,
                round((time.monotonic() - started) * 1000),
                "ok" if result else "error",
                sum(map(len, texts)),
            )


def build_embedder(spec: str, settings: Settings) -> Embedder:
    key = getattr(settings, EMBEDDING_PROVIDERS[spec.partition(":")[0]])
    return HttpEmbedder(spec, key.get_secret_value())
