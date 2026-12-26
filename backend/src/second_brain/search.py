from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, Text, cast, exists, func, literal_column, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from second_brain.llm.embeddings import Embedder, EmbeddingError, metered_embed
from second_brain.llm.usage import Meter
from second_brain.models import Chunk, Entry
from second_brain.telemetry import annotate, step

CANDIDATES = 20
RRF_K = 60
MIN_SIMILARITY = 0.0

type Mode = Literal["hybrid", "vector", "text"]


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    entry_id: int
    entry_date: date
    text: str
    score: float


@dataclass(frozen=True)
class SearchResult:
    hits: list[Hit]
    # Verdadeiro quando a busca não cobriu todas as entradas do período.
    partial: bool


def _in_period(query: Select[int], start: date | None, end: date | None) -> Select[int]:
    if start is not None:
        query = query.where(Entry.entry_date >= start)
    if end is not None:
        query = query.where(Entry.entry_date <= end)
    return query


def _by_text(query: str) -> Select[int]:
    # Aceita qualquer palavra da pergunta; exigir todas eliminaria quase tudo.
    config: ColumnElement[Any] = literal_column("'portuguese_unaccent'::regconfig")
    all_words = cast(func.plainto_tsquery(config, query), Text)
    any_word = cast(func.replace(all_words, "&", "|"), TSQUERY)
    search: ColumnElement[Any] = literal_column("chunks.search")
    return (
        select(Chunk.id)
        .where(search.op("@@")(any_word))
        .order_by(func.ts_rank_cd(search, any_word).desc(), Chunk.id.desc())
    )


def _by_meaning(vector: list[float], model: str, min_similarity: float) -> Select[int]:
    distance = Chunk.embedding.cosine_distance(vector)
    return (
        select(Chunk.id)
        .where(Chunk.embedding_model == model, distance <= 1 - min_similarity)
        .order_by(distance, Chunk.id.desc())
    )


def search(
    session: Session,
    embedder: Embedder,
    meter: Meter,
    query: str,
    start: date | None = None,
    end: date | None = None,
    limit: int = 8,
    mode: Mode = "hybrid",
    min_similarity: float = MIN_SIMILARITY,
) -> SearchResult:
    rankings: list[tuple[str, Select[int]]] = []
    not_indexed = _in_period(select(Entry.id).where(Entry.status != "pronta"), start, end)
    partial = session.scalar(not_indexed.limit(1)) is not None
    if mode != "text":
        try:
            vector = metered_embed("embed_query", embedder, meter, [query]).vectors[0]
            rankings.append(("vector_search", _by_meaning(vector, embedder.model, min_similarity)))
            outdated = exists().where(Chunk.embedding_model != embedder.model)
            partial |= bool(session.scalar(select(outdated)))
        except EmbeddingError:
            partial = True
    if mode != "vector":
        rankings.append(("text_search", _by_text(query)))

    scores: dict[int, float] = {}
    for name, ranking in rankings:
        with step(name):
            found = session.scalars(
                _in_period(ranking.join(Entry), start, end).limit(CANDIDATES)
            ).all()
            annotate(result_count=len(found))
        for position, chunk_id in enumerate(found, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (RRF_K + position)
    best = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], -chunk_id))[:limit]

    rows = session.execute(
        select(Chunk.id, Chunk.entry_id, Entry.entry_date, Chunk.text)
        .join(Entry, Entry.id == Chunk.entry_id)
        .where(Chunk.id.in_(best))
    )
    hits = {
        row.id: Hit(row.id, row.entry_id, row.entry_date, row.text, scores[row.id]) for row in rows
    }
    return SearchResult([hits[chunk_id] for chunk_id in best if chunk_id in hits], partial)
