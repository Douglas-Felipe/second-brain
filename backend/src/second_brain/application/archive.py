"""Formato do arquivo exportado: um JSON para importar e um Markdown por anotação."""

import zipfile
from collections.abc import Iterable
from datetime import date
from typing import Annotated, BinaryIO, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
)

from second_brain.domain.entry import Entry, validate_entry_text

MAX_ID = 2**53


class ImportRefused(Exception):
    """A mensagem é mostrada ao usuário e nunca contém texto do diário."""


class ArchivedEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(gt=0, lt=MAX_ID)
    text: Annotated[str, AfterValidator(validate_entry_text)]
    entry_date: date
    created_at: AwareDatetime
    updated_at: AwareDatetime


class ArchivedDiary(BaseModel):
    version: Literal[1] = 1
    entries: list[ArchivedEntry]


def write_archive(entries: Iterable[Entry], target: BinaryIO) -> int:
    diary = ArchivedDiary(entries=[ArchivedEntry.model_validate(entry) for entry in entries])
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("entries.json", diary.model_dump_json(indent=2))
        for entry in diary.entries:
            archive.writestr(
                f"entries/{entry.entry_date}-{entry.id}.md",
                f"---\ndata: {entry.entry_date}\n---\n\n{entry.text}\n",
            )
    return len(diary.entries)


def read_archive(source: BinaryIO) -> list[ArchivedEntry]:
    try:
        with zipfile.ZipFile(source) as archive:
            diary = ArchivedDiary.model_validate_json(archive.read("entries.json"))
    except (zipfile.BadZipFile, KeyError):
        raise ImportRefused("Este arquivo não é uma exportação do diário.") from None
    except ValidationError as error:
        where = ".".join(str(part) for part in error.errors()[0]["loc"])
        raise ImportRefused(f"A exportação tem um valor inválido em {where}.") from None
    if len({entry.id for entry in diary.entries}) != len(diary.entries):
        raise ImportRefused("A exportação tem entradas com identificador repetido.")
    return diary.entries
