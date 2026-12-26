import io
import json
import zipfile
from datetime import date

import pytest
from sqlalchemy import text

from second_brain.application.archive import ImportRefused
from second_brain.application.transfer import BackupService, DiaryTransfer
from second_brain.infrastructure.backup_storage import build_backup_storage

TEXTS = ["Linha 1\n\n  recuo 🧠\r\nfim ", "---\ndata: falsa\n---", "Estudei pgvector"]
ROWS = text("SELECT id, text, entry_date, created_at, updated_at FROM entries ORDER BY id")


@pytest.fixture
def transfer(unit_of_work):
    return DiaryTransfer(unit_of_work)


@pytest.fixture
def exported_zip(transfer, add_entry):
    for index, content in enumerate(TEXTS):
        add_entry(content, date(2026, 3, index + 1))
    target = io.BytesIO()
    assert transfer.export_to(target) == 3
    return target


@pytest.fixture
def empty(session, exported_zip):
    """Um diário vazio, depois de exportar."""
    before = session.execute(ROWS).all()
    session.execute(text("TRUNCATE entries RESTART IDENTITY CASCADE"))
    session.commit()
    return before


def make_zip(entries, version=1):
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("entries.json", json.dumps({"version": version, "entries": entries}))
    return target


def entry(**changes):
    moment = "2026-03-01T10:00:00Z"
    base = {"id": 1, "text": "oi", "entry_date": "2026-03-01"}
    return base | {"created_at": moment, "updated_at": moment} | changes


def test_round_trip_preserves_everything(session, transfer, exported_zip, empty):
    assert transfer.import_from(exported_zip) == 3
    assert session.execute(ROWS).all() == empty


def test_markdown_opens_in_obsidian(exported_zip):
    with zipfile.ZipFile(exported_zip) as archive:
        note = archive.read("entries/2026-03-03-3.md").decode()
    assert note == "---\ndata: 2026-03-03\n---\n\nEstudei pgvector\n"


def test_import_refuses_non_empty_database(session, transfer, exported_zip):
    with pytest.raises(ImportRefused, match="vazio"):
        transfer.import_from(exported_zip)
    assert session.scalar(text("SELECT count(*) FROM entries")) == 3


@pytest.mark.parametrize(
    "source",
    [
        io.BytesIO(b"isto nao e um zip"),
        make_zip([entry()], version=2),
        make_zip([entry(), entry()]),
        make_zip([entry(), entry(id=2, text="canario", entry_date="ontem")]),
        make_zip([entry(), entry(id=2, text="canario\0")]),
        make_zip([entry(), entry(id=2, created_at="2026-03-01T10:00:00")]),
    ],
    ids=["zip", "version", "duplicate", "date", "nul", "timezone"],
)
def test_invalid_file_changes_nothing(session, transfer, source):
    with pytest.raises(ImportRefused) as error:
        transfer.import_from(source)
    assert "canario" not in str(error.value)
    assert session.scalar(text("SELECT count(*) FROM entries")) == 0


def test_new_entry_after_import_gets_free_id(transfer, add_entry, exported_zip, empty):
    transfer.import_from(exported_zip)
    assert add_entry("nova", date(2026, 4, 1)).id == 4


def test_imported_entries_become_pending(session, transfer, exported_zip, empty):
    transfer.import_from(exported_zip)
    assert session.scalars(text("SELECT DISTINCT status FROM entries")).all() == ["pendente"]


def test_empty_diary_round_trip(transfer):
    target = io.BytesIO()
    assert transfer.export_to(target) == 0
    assert transfer.import_from(target) == 0


def test_backup_to_folder(transfer, add_entry, tmp_path):
    add_entry()
    path = BackupService(transfer, build_backup_storage(str(tmp_path / "copias"))).run()
    with zipfile.ZipFile(path) as archive:
        assert len(json.loads(archive.read("entries.json"))["entries"]) == 1


def test_backup_to_s3(transfer, monkeypatch):
    sent = []

    class Client:
        def put_object(self, **request):
            sent.append(request)

    monkeypatch.setattr("boto3.client", lambda name: Client())
    location = BackupService(transfer, build_backup_storage("s3://meu-bucket/copias")).run()
    assert location == f"s3://meu-bucket/{sent[0]['Key']}"
    assert sent[0]["Bucket"] == "meu-bucket" and sent[0]["Key"].startswith("copias/")


def test_backup_event(make_client, queue, settings, tmp_path):
    changed = settings.model_copy(update={"backup_destination": str(tmp_path)})
    worker = make_client(queue, settings=changed, chat_model=None, login=False)
    assert worker.post("/events", json={"task": "backup"}).status_code == 200
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("destination", [None, "arquivo"])
def test_failed_backup_is_reported(make_client, queue, settings, tmp_path, exported, destination):
    if destination:
        (tmp_path / destination).write_text("não é pasta")
        destination = str(tmp_path / destination)
    changed = settings.model_copy(update={"backup_destination": destination})
    worker = make_client(queue, settings=changed, chat_model=None, login=False)
    assert worker.post("/events", json={"task": "backup"}).status_code == 500
    assert [log.log_record.body for log in exported.logs] == ["request_failed"]
