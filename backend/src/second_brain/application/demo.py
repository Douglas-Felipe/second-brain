"""Anotações da demonstração pública, escritas em um arquivo Markdown do repositório."""

import re
from datetime import UTC, date, datetime, time

from second_brain.application.archive import ArchivedEntry, ImportRefused
from second_brain.application.ports import UnitOfWorkFactory

UPDATED_AT = re.compile(r"^Atualizado em: (\d{4}-\d{2}-\d{2})$", re.MULTILINE)


def _loaded_at(day: date) -> datetime:
    """Meia-noite exata, que marca o que veio do arquivo. O diário grava a hora real."""
    return datetime.combine(day, time(), UTC)


def read_notes(content: str) -> list[ArchivedEntry]:
    """Cada título `## ` vira uma anotação. O que vem antes do primeiro é ignorado."""
    updated_at = UPDATED_AT.search(content)
    notes = re.split(r"^## ", content, flags=re.MULTILINE)[1:]
    if updated_at is None or not notes:
        raise ImportRefused("O arquivo precisa de uma linha `Atualizado em:` e de títulos `## `.")
    day = date.fromisoformat(updated_at[1])
    entries = []
    # A lista mostra primeiro o maior identificador, então a primeira anotação fica com ele.
    for entry_id, note in zip(range(len(notes), 0, -1), notes, strict=True):
        title, _, body = note.partition("\n")
        moment = _loaded_at(day)
        entries.append(
            ArchivedEntry(
                id=entry_id,
                text=f"{title.strip()}\n\n{body.strip()}",
                entry_date=day,
                created_at=moment,
                updated_at=moment,
            )
        )
    return entries


class DemoDiary:
    def __init__(self, unit_of_work: UnitOfWorkFactory, demo_mode: bool) -> None:
        self._unit_of_work = unit_of_work
        self._demo_mode = demo_mode

    def load(self, content: str) -> int:
        """Troca as anotações carregadas antes por estas, tudo ou nada."""
        if not self._demo_mode:
            raise ImportRefused("Só funciona com DEMO_MODE=true.")
        entries = read_notes(content)
        with self._unit_of_work() as work:
            work.archive.lock_and_count()
            # Protege o diário real se os dois ambientes usarem o mesmo banco por engano.
            if any(
                entry.created_at != _loaded_at(entry.entry_date)
                for entry in work.archive.all_entries()
            ):
                raise ImportRefused("O banco tem outras anotações, então nada foi alterado.")
            work.archive.clear()
            work.archive.restore(entries)
        return len(entries)
