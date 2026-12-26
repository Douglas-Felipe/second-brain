from collections.abc import Callable
from dataclasses import asdict

from second_brain.application.ports import Embedder, EmbeddingError, UnitOfWorkFactory
from second_brain.domain.entry import Period
from second_brain.domain.search import (
    MAX_PER_ENTRY,
    Hit,
    Mode,
    SearchResult,
    at_most_per_entry,
    fuse_rankings,
)
from second_brain.shared.telemetry import annotate, step

CANDIDATES = 20
MIN_SIMILARITY = 0.0
EVERYTHING = Period()


def _ranked(name: str, find: Callable[[], list[int]]) -> list[int]:
    with step(name):
        found = find()
        annotate(result_count=len(found))
        return found


class DiarySearch:
    """Busca por significado. A busca por palavras é a reserva quando faltam vetores."""

    def __init__(self, unit_of_work: UnitOfWorkFactory, embedder: Embedder) -> None:
        self._unit_of_work = unit_of_work
        self._embedder = embedder

    def search(
        self,
        query: str,
        period: Period = EVERYTHING,
        limit: int = 8,
        mode: Mode = "vector",
        min_similarity: float = MIN_SIMILARITY,
    ) -> SearchResult:
        model = self._embedder.model
        # Antes da transação, para não prender uma conexão durante a chamada ao provedor.
        vector = None if mode == "text" else self._embed(query)
        partial = mode != "text" and vector is None
        rankings = []
        with self._unit_of_work() as work:
            chunks = work.chunks
            partial = partial or chunks.has_gaps(period, None if vector is None else model)
            if vector is not None:
                rankings.append(
                    _ranked(
                        "vector_search",
                        lambda: chunks.closest(
                            vector, model, min_similarity, period, CANDIDATES, MAX_PER_ENTRY
                        ),
                    )
                )
            if mode != "vector" or not any(rankings):
                rankings.append(
                    _ranked(
                        "text_search",
                        lambda: chunks.matching(query, period, CANDIDATES, MAX_PER_ENTRY),
                    )
                )
            scores = fuse_rankings(rankings)
            found = chunks.passages(list(scores))
        hits = [Hit(**asdict(passage), score=scores[passage.chunk_id]) for passage in found]
        hits.sort(key=lambda hit: (-hit.score, -hit.chunk_id))
        return SearchResult(at_most_per_entry(hits)[:limit], partial)

    def _embed(self, query: str) -> list[float] | None:
        try:
            return self._embedder.embed_query(query).vectors[0]
        except EmbeddingError:
            return None
