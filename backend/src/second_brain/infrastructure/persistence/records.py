from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, DateTime, FetchedValue, ForeignKey, Numeric, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from second_brain.domain.entry import EntryStatus
from second_brain.domain.search import EMBEDDING_DIMENSIONS


class Base(DeclarativeBase):
    """O esquema é definido nas migrações; aqui ficam só as colunas usadas pelo código."""

    type_annotation_map = {
        int: BigInteger,
        str: Text,
        datetime: DateTime(timezone=True),
        Decimal: Numeric(14, 8),
    }


class EntryRecord(Base):
    __tablename__ = "entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str]
    entry_date: Mapped[date]
    status: Mapped[str] = mapped_column(default=EntryStatus.PENDING)
    attempts: Mapped[int] = mapped_column(default=0)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    processing_started_at: Mapped[datetime | None]


class ChunkRecord(Base):
    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("entries.id"))
    ordinal: Mapped[int]
    text: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    embedding_model: Mapped[str]


class ConversationRecord(Base):
    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=FetchedValue())


class MessageRecord(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(ForeignKey("conversations.id"))
    role: Mapped[str]
    text: Mapped[str]
    source_entry_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), default=list)
    first_token_ms: Mapped[int | None]
    total_ms: Mapped[int | None]
    trace_id: Mapped[str | None]


class LlmUsageRecord(Base):
    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    operation: Mapped[str]
    model: Mapped[str]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    cached_tokens: Mapped[int | None]
    cost_usd: Mapped[Decimal | None]
    budget_usd: Mapped[Decimal]
    duration_ms: Mapped[int]
    outcome: Mapped[str]
    trace_id: Mapped[str | None]


class LoginAttemptRecord(Base):
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    ip_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())


class DemoQuestionRecord(Base):
    __tablename__ = "demo_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    visitor_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
