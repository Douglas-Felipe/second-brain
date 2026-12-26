import math
from collections.abc import Mapping
from dataclasses import dataclass, field

import httpx

from second_brain.application.ports import EmbeddingError, EmbeddingResult
from second_brain.domain.search import EMBEDDING_DIMENSIONS
from second_brain.shared.config import EMBEDDING_PROVIDERS, Settings

BATCH_SIZE = 32
TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class EmbeddingApi:
    """O que muda de um provedor para outro."""

    url: str
    document_options: Mapping[str, object] = field(default_factory=dict)
    query_options: Mapping[str, object] = field(default_factory=dict)
    query_instruction: str = ""


APIS = {
    "deepinfra": EmbeddingApi(
        url="https://api.deepinfra.com/v1/openai/embeddings",
        document_options={"encoding_format": "float"},
        query_options={"encoding_format": "float"},
        query_instruction=(
            "Instruct: Given a question about a personal diary, retrieve the diary passages"
            " that answer it\nQuery:"
        ),
    ),
    "voyage": EmbeddingApi(
        url="https://api.voyageai.com/v1/embeddings",
        document_options={"input_type": "document", "output_dimension": EMBEDDING_DIMENSIONS},
        query_options={"input_type": "query", "output_dimension": EMBEDDING_DIMENSIONS},
    ),
}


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
        provider, _, self._name = spec.partition(":")
        self._api = APIS[provider]
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=TIMEOUT_SECONDS,
            transport=transport,
        )

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        return self._embed(texts, self._api.document_options)

    def embed_query(self, text: str) -> EmbeddingResult:
        return self._embed([self._api.query_instruction + text], self._api.query_options)

    def _embed(self, texts: list[str], options: Mapping[str, object]) -> EmbeddingResult:
        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), BATCH_SIZE):
            batch = self._request(texts[start : start + BATCH_SIZE], options)
            vectors += batch.vectors
            tokens += batch.input_tokens
        return EmbeddingResult(vectors, tokens)

    def _request(self, texts: list[str], options: Mapping[str, object]) -> EmbeddingResult:
        body = {"model": self._name, "input": texts, **options}
        try:
            response = self._client.post(self._api.url, json=body)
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


def build_embedder(spec: str, settings: Settings) -> HttpEmbedder:
    key = getattr(settings, EMBEDDING_PROVIDERS[spec.partition(":")[0]])
    return HttpEmbedder(spec, key.get_secret_value())
