from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

EMBEDDING_DIMENSIONS = 1024
RRF_K = 60
# Sem isto, uma anotação longa ocupa quase todo o resultado.
MAX_PER_ENTRY = 2

type Mode = Literal["hybrid", "vector", "text"]


@dataclass(frozen=True)
class Passage:
    chunk_id: int
    entry_id: int
    entry_date: date
    text: str


@dataclass(frozen=True)
class Hit(Passage):
    score: float


@dataclass(frozen=True)
class SearchResult:
    hits: list[Hit]
    # Verdadeiro quando a busca não cobriu todas as entradas do período.
    partial: bool


def fuse_rankings(rankings: Iterable[list[int]]) -> dict[int, float]:
    """Junta listas ordenadas pela posição (RRF). Devolve do melhor para o pior."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (RRF_K + position)
    return dict(sorted(scores.items(), key=lambda item: (-item[1], -item[0])))


def at_most_per_entry(hits: Iterable[Hit], limit: int = MAX_PER_ENTRY) -> list[Hit]:
    seen: Counter[int] = Counter()
    kept = []
    for hit in hits:
        seen[hit.entry_id] += 1
        if seen[hit.entry_id] <= limit:
            kept.append(hit)
    return kept
