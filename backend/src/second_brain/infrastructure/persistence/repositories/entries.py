from collections.abc import Sequence
from dataclasses import fields
from datetime import date
from typing import Any

from sqlalchemy import Select, delete, func, insert, select, text, update
from sqlalchemy.orm import Session

from second_brain.application.archive import ArchivedEntry
from second_brain.domain.entry import (
    MAX_ATTEMPTS,
    STUCK_AFTER,
    Entry,
    EntryNotFound,
    EntryStatus,
    Period,
)
from second_brain.infrastructure.persistence.records import ConversationRecord, EntryRecord

ENTRY_FIELDS = [field.name for field in fields(Entry)]


def _to_entry(record: EntryRecord) -> Entry:
    return Entry(**{name: getattr(record, name) for name in ENTRY_FIELDS})


def in_period[S: Select[*tuple[Any, ...]]](query: S, period: Period) -> S:
    if period.start is not None:
        query = query.where(EntryRecord.entry_date >= period.start)
    if period.end is not None:
        query = query.where(EntryRecord.entry_date <= period.end)
    return query


class SqlEntryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, text: str, entry_date: date) -> Entry:
        record = EntryRecord(text=text, entry_date=entry_date)
        self._session.add(record)
        self._session.flush()
        return _to_entry(record)

    def get(self, entry_id: int) -> Entry:
        record = self._session.get(EntryRecord, entry_id)
        if record is None:
            raise EntryNotFound
        return _to_entry(record)

    def find_for_update(self, entry_id: int) -> Entry | None:
        record = self._session.get(EntryRecord, entry_id, with_for_update=True)
        return _to_entry(record) if record else None

    def get_for_update(self, entry_id: int) -> Entry:
        entry = self.find_for_update(entry_id)
        if entry is None:
            raise EntryNotFound
        return entry

    def page(self, period: Period, limit: int, offset: int) -> tuple[list[Entry], int]:
        query = in_period(select(EntryRecord), period)
        total = self._session.scalar(select(func.count()).select_from(query.subquery())) or 0
        newest_first = query.order_by(EntryRecord.entry_date.desc(), EntryRecord.id.desc())
        records = self._session.scalars(newest_first.limit(limit).offset(offset))
        return [_to_entry(record) for record in records], total

    def dates(self, entry_ids: set[int]) -> dict[int, date]:
        query = select(EntryRecord.id, EntryRecord.entry_date).where(EntryRecord.id.in_(entry_ids))
        return {row.id: row.entry_date for row in self._session.execute(query)}

    def save(self, entry: Entry) -> None:
        record = self._session.get_one(EntryRecord, entry.id)
        for name in ENTRY_FIELDS:
            setattr(record, name, getattr(entry, name))

    def delete(self, entry_id: int) -> None:
        statement = delete(EntryRecord).where(EntryRecord.id == entry_id)
        if self._session.scalar(statement.returning(EntryRecord.id)) is None:
            raise EntryNotFound


class SqlBacklogRepository:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._stuck = (
            EntryRecord.status == EntryStatus.PROCESSING,
            EntryRecord.processing_started_at < func.now() - STUCK_AFTER,
        )

    def fail_exhausted(self) -> list[int]:
        exhausted = update(EntryRecord).where(*self._stuck, EntryRecord.attempts >= MAX_ATTEMPTS)
        failed = exhausted.values(status=EntryStatus.FAILED).returning(EntryRecord.id)
        return list(self._session.scalars(failed))

    def release_stuck(self) -> None:
        self._session.execute(
            update(EntryRecord).where(*self._stuck).values(status=EntryStatus.PENDING)
        )

    def pending_ids(self) -> list[int]:
        pending = select(EntryRecord.id).where(EntryRecord.status == EntryStatus.PENDING)
        return list(self._session.scalars(pending.order_by(EntryRecord.id)))

    def reopen(self, entry_ids: list[int]) -> None:
        self._session.execute(
            update(EntryRecord)
            .where(EntryRecord.id.in_(entry_ids))
            .values(status=EntryStatus.PENDING, attempts=0)
        )


class SqlArchiveRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def all_entries(self) -> list[Entry]:
        records = self._session.scalars(select(EntryRecord).order_by(EntryRecord.id))
        return [_to_entry(record) for record in records]

    def lock_and_count(self) -> int:
        self._session.execute(text("LOCK TABLE entries IN EXCLUSIVE MODE"))
        return self._session.scalar(select(func.count()).select_from(EntryRecord)) or 0

    def clear(self) -> None:
        """Apaga as anotações e as conversas que as citavam."""
        self._session.execute(delete(ConversationRecord))
        self._session.execute(delete(EntryRecord))

    def restore(self, entries: Sequence[ArchivedEntry]) -> None:
        self._session.execute(insert(EntryRecord), [entry.model_dump() for entry in entries])
        # Sem isto, a próxima entrada tentaria usar um identificador já importado.
        sequence = func.pg_get_serial_sequence("entries", "id")
        self._session.execute(select(func.setval(sequence, max(entry.id for entry in entries))))
