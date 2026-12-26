from collections.abc import Sequence
from dataclasses import asdict, fields
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from second_brain.domain.conversation import ConversationNotFound, Message
from second_brain.infrastructure.persistence.records import ConversationRecord, MessageRecord

MESSAGE_FIELDS = [field.name for field in fields(Message)]


class SqlConversationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def latest(self, conversation_id: UUID, limit: int) -> list[Message]:
        if self._session.get(ConversationRecord, conversation_id) is None:
            raise ConversationNotFound
        newest_first = (
            select(MessageRecord)
            .where(MessageRecord.conversation_id == conversation_id)
            .order_by(MessageRecord.id.desc())
            .limit(limit)
        )
        records = reversed(self._session.scalars(newest_first).all())
        return [
            Message(**{name: getattr(record, name) for name in MESSAGE_FIELDS})
            for record in records
        ]

    def start(self) -> UUID:
        record = ConversationRecord()
        self._session.add(record)
        self._session.flush()
        return record.id

    def add(self, conversation_id: UUID, messages: Sequence[Message]) -> None:
        for message in messages:
            self._session.add(MessageRecord(conversation_id=conversation_id, **asdict(message)))
            # Um por vez, para que os identificadores sigam a ordem da conversa.
            self._session.flush()

    def replace_answers_citing(self, entry_id: int, text: str) -> None:
        self._session.execute(
            update(MessageRecord)
            .where(MessageRecord.source_entry_ids.contains([entry_id]))
            .values(text=text)
        )
