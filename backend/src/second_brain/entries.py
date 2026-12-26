from datetime import date
from typing import Annotated, Any

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError
from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.orm import Session

from second_brain.models import Chunk, Entry, Message

MAX_ENTRY_CHARS = 100_000


def _storable(text: str) -> str:
    """Recusa o que o Postgres não consegue guardar."""
    try:
        text.encode()
    except UnicodeEncodeError:
        text = "\0"
    if "\0" in text:
        raise PydanticCustomError("text", "O texto tem um caractere que não pode ser guardado.")
    return text


def _entry_text(text: str) -> str:
    if not text.strip():
        raise PydanticCustomError("text", "Escreva algo antes de guardar.")
    if len(text) > MAX_ENTRY_CHARS:
        raise PydanticCustomError("text", "A anotação passa do limite de 100.000 caracteres.")
    return text


StorableText = Annotated[str, AfterValidator(_storable)]
EntryText = Annotated[StorableText, AfterValidator(_entry_text)]


class EntryNotFound(Exception):
    pass


class EntryChanged(Exception):
    pass


def get_entry(session: Session, entry_id: int, *, lock: bool = False) -> Entry:
    entry = session.get(Entry, entry_id, with_for_update=lock)
    if entry is None:
        raise EntryNotFound
    return entry


def create_entry(session: Session, text: str, entry_date: date) -> Entry:
    entry = Entry(text=text, entry_date=entry_date)
    session.add(entry)
    session.commit()
    return entry


def in_period[S: Select[Any]](query: S, start: date | None, end: date | None) -> S:
    """As duas pontas entram no período."""
    if start is not None:
        query = query.where(Entry.entry_date >= start)
    if end is not None:
        query = query.where(Entry.entry_date <= end)
    return query


def list_entries(
    session: Session, start: date | None, end: date | None, limit: int, offset: int
) -> tuple[list[Entry], int]:
    query = in_period(select(Entry), start, end)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = query.order_by(Entry.entry_date.desc(), Entry.id.desc()).limit(limit).offset(offset)
    return list(session.scalars(page)), total


def _forget_answers(session: Session, entry_id: int) -> None:
    """As respostas antigas podem repetir o texto que a pessoa apagou."""
    session.execute(
        update(Message)
        .where(Message.source_entry_ids.contains([entry_id]))
        .values(text="(Resposta apagada: uma anotação citada mudou ou foi excluída.)")
    )


def update_entry(
    session: Session, entry_id: int, text: str, entry_date: date, version: int
) -> Entry:
    """`version` é a que a pessoa estava vendo quando começou a editar."""
    entry = get_entry(session, entry_id, lock=True)
    if entry.version != version:
        raise EntryChanged
    entry.entry_date = entry_date
    entry.updated_at = func.now()
    if text != entry.text:
        entry.text = text
        entry.version += 1
        entry.status = "pendente"
        entry.attempts = 0
        # O texto antigo some da busca já, sem esperar a nova indexação.
        session.execute(delete(Chunk).where(Chunk.entry_id == entry_id))
        _forget_answers(session, entry_id)
    session.flush()
    session.refresh(entry)
    session.commit()
    return entry


def retry_entry(session: Session, entry_id: int) -> Entry:
    entry = get_entry(session, entry_id, lock=True)
    if entry.status == "falhou":
        entry.status = "pendente"
        entry.attempts = 0
    session.commit()
    return entry


def delete_entry(session: Session, entry_id: int) -> None:
    _forget_answers(session, entry_id)
    deleted = session.scalar(delete(Entry).where(Entry.id == entry_id).returning(Entry.id))
    if deleted is None:
        raise EntryNotFound
    session.commit()
