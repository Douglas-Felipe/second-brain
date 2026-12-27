from typing import Any

from sqlalchemy import (
    ColumnElement,
    Text,
    cast,
    delete,
    exists,
    func,
    literal_column,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.orm import Session

from second_brain.domain.entry import EntryStatus, Period
from second_brain.domain.search import Passage
from second_brain.infrastructure.persistence.records import ChunkRecord, EntryRecord
from second_brain.infrastructure.persistence.repositories.entries import in_period


class SqlChunkRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def replace(
        self, entry_id: int, texts: list[str], vectors: list[list[float]], model: str
    ) -> None:
        self.remove(entry_id)
        self._session.add_all(
            ChunkRecord(
                entry_id=entry_id,
                ordinal=ordinal,
                text=text,
                embedding=vector,
                embedding_model=model,
            )
            for ordinal, (text, vector) in enumerate(zip(texts, vectors, strict=True))
        )

    def remove(self, entry_id: int) -> None:
        self._session.execute(delete(ChunkRecord).where(ChunkRecord.entry_id == entry_id))

    def closest(
        self,
        vector: list[float],
        model: str,
        min_similarity: float,
        period: Period,
        limit: int,
        per_entry: int,
    ) -> list[int]:
        distance = ChunkRecord.embedding.cosine_distance(vector)
        matches = (ChunkRecord.embedding_model == model) & (distance <= 1 - min_similarity)
        return self._best(-distance, matches, period, limit, per_entry)

    def matching(self, query: str, period: Period, limit: int, per_entry: int) -> list[int]:
        # Aceita qualquer palavra da pergunta; exigir todas eliminaria quase tudo.
        config: ColumnElement[Any] = literal_column("'portuguese_unaccent'::regconfig")
        all_words = cast(func.plainto_tsquery(config, query), Text)
        any_word = cast(func.replace(all_words, "&", "|"), TSQUERY)
        search: ColumnElement[Any] = literal_column("chunks.search")
        rank = func.ts_rank_cd(search, any_word)
        return self._best(rank, search.op("@@")(any_word), period, limit, per_entry)

    def passages(self, chunk_ids: list[int]) -> list[Passage]:
        rows = self._session.execute(
            select(ChunkRecord.id, ChunkRecord.entry_id, EntryRecord.entry_date, ChunkRecord.text)
            .join(EntryRecord, EntryRecord.id == ChunkRecord.entry_id)
            .where(ChunkRecord.id.in_(chunk_ids))
        )
        return [Passage(row.id, row.entry_id, row.entry_date, row.text) for row in rows]

    def has_gaps(self, period: Period, model: str | None) -> bool:
        not_ready = select(EntryRecord.id).where(EntryRecord.status != EntryStatus.READY)
        gaps = [in_period(not_ready, period).exists()]
        if model is not None:
            gaps.append(exists().where(ChunkRecord.embedding_model != model))
        return bool(self._session.scalar(select(or_(*gaps))))

    def entry_ids_from_other_models(self, model: str) -> list[int]:
        outdated = select(ChunkRecord.entry_id).where(ChunkRecord.embedding_model != model)
        return sorted(self._session.scalars(outdated.distinct()))

    def _best(
        self,
        score: ColumnElement[Any],
        matches: ColumnElement[bool],
        period: Period,
        limit: int,
        per_entry: int,
    ) -> list[int]:
        """Os trechos com maior nota, com no máximo `per_entry` da mesma anotação."""
        newest_first = (score.desc(), ChunkRecord.id.desc())
        place = func.row_number().over(partition_by=ChunkRecord.entry_id, order_by=newest_first)
        scored = select(ChunkRecord.id, score.label("score"), place.label("place"))
        found = in_period(scored.join(EntryRecord).where(matches), period).subquery()
        ranking = (
            select(found.c.id)
            .where(found.c.place <= per_entry)
            .order_by(found.c.score.desc(), found.c.id.desc())
            .limit(limit)
        )
        return list(self._session.scalars(ranking))
