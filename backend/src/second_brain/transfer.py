"""Exportar, importar e copiar as entradas do diário."""

import json
import zipfile
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session

from second_brain.entries import EntryText
from second_brain.models import Entry

MAX_ID = 2**53


class ImportRefused(Exception):
    """A mensagem é mostrada ao usuário e nunca contém texto do diário."""


class ExportedEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(gt=0, lt=MAX_ID)
    text: EntryText
    entry_date: date
    created_at: AwareDatetime
    updated_at: AwareDatetime


class ExportedDiary(BaseModel):
    version: Literal[1] = 1
    entries: list[ExportedEntry]


def export_zip(session: Session, target: BinaryIO) -> int:
    rows = session.scalars(select(Entry).order_by(Entry.id))
    diary = ExportedDiary(entries=[ExportedEntry.model_validate(row) for row in rows])
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        content = json.dumps(diary.model_dump(mode="json"), ensure_ascii=False, indent=2)
        archive.writestr("entries.json", content)
        for entry in diary.entries:
            archive.writestr(
                f"entries/{entry.entry_date}-{entry.id}.md",
                f"---\ndata: {entry.entry_date}\n---\n\n{entry.text}\n",
            )
    return len(diary.entries)


def _read(source: BinaryIO) -> ExportedDiary:
    try:
        with zipfile.ZipFile(source) as archive:
            diary = ExportedDiary.model_validate_json(archive.read("entries.json"))
    except (zipfile.BadZipFile, KeyError):
        raise ImportRefused("Este arquivo não é uma exportação do diário.") from None
    except ValidationError as error:
        where = ".".join(str(part) for part in error.errors()[0]["loc"])
        raise ImportRefused(f"A exportação tem um valor inválido em {where}.") from None
    if len({entry.id for entry in diary.entries}) != len(diary.entries):
        raise ImportRefused("A exportação tem entradas com identificador repetido.")
    return diary


def import_zip(session: Session, source: BinaryIO) -> int:
    """Carrega tudo ou nada. Só funciona em um diário vazio e com uma sessão descartável."""
    diary = _read(source)
    session.execute(text("LOCK TABLE entries IN EXCLUSIVE MODE"))
    if session.scalar(select(func.count()).select_from(Entry)):
        raise ImportRefused("A importação só funciona em um diário vazio.")
    if diary.entries:
        session.execute(insert(Entry), [entry.model_dump() for entry in diary.entries])
        # Sem isto, a próxima entrada tentaria usar um identificador já importado.
        sequence = func.pg_get_serial_sequence("entries", "id")
        session.execute(select(func.setval(sequence, max(e.id for e in diary.entries))))
    session.commit()
    return len(diary.entries)


def backup(session: Session, destination: str) -> str:
    """Salva uma exportação em uma pasta ou em `s3://bucket/prefixo` e devolve onde ficou."""
    content = BytesIO()
    export_zip(session, content)
    name = f"second-brain-{datetime.now(UTC):%Y-%m-%dT%H%M%S}.zip"
    if destination.startswith("s3://"):
        import boto3

        bucket, _, prefix = destination.removeprefix("s3://").partition("/")
        key = f"{prefix.strip('/')}/{name}".lstrip("/")
        boto3.client("s3").put_object(Bucket=bucket, Key=key, Body=content.getvalue())
        return f"s3://{bucket}/{key}"
    folder = Path(destination)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(content.getvalue())
    return str(folder / name)
