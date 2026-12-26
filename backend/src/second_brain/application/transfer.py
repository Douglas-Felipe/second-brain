"""Exportar, importar e copiar as entradas do diário."""

from datetime import UTC, datetime
from io import BytesIO
from typing import BinaryIO

from second_brain.application.archive import ImportRefused, read_archive, write_archive
from second_brain.application.ports import BackupStorage, UnitOfWorkFactory


class BackupNotConfigured(Exception):
    pass


class DiaryTransfer:
    def __init__(self, unit_of_work: UnitOfWorkFactory) -> None:
        self._unit_of_work = unit_of_work

    def export_to(self, target: BinaryIO) -> int:
        with self._unit_of_work() as work:
            entries = work.archive.all_entries()
        return write_archive(entries, target)

    def import_from(self, source: BinaryIO) -> int:
        """Carrega tudo ou nada. Só funciona em um diário vazio."""
        entries = read_archive(source)
        with self._unit_of_work() as work:
            if work.archive.lock_and_count():
                raise ImportRefused("A importação só funciona em um diário vazio.")
            if entries:
                work.archive.restore(entries)
        return len(entries)


class BackupService:
    def __init__(self, transfer: DiaryTransfer, storage: BackupStorage | None) -> None:
        self._transfer = transfer
        self._storage = storage

    def run(self) -> str:
        if self._storage is None:
            raise BackupNotConfigured
        content = BytesIO()
        self._transfer.export_to(content)
        name = f"second-brain-{datetime.now(UTC):%Y-%m-%dT%H%M%S}.zip"
        return self._storage.save(name, content.getvalue())
