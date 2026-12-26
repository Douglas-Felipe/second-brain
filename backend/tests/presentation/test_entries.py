from datetime import date

import pytest
from conftest import BrokenQueue
from sqlalchemy import func, select

from second_brain.infrastructure.persistence.records import (
    ChunkRecord,
    ConversationRecord,
    EntryRecord,
    MessageRecord,
)


def save(client, text="Estudei RAG", entry_date="2026-03-12"):
    return client.post("/api/entries", json={"text": text, "entry_date": entry_date})


def add_chunk(session_factory, entry_id):
    with session_factory.begin() as session:
        session.add(
            ChunkRecord(
                entry_id=entry_id,
                ordinal=0,
                text="antigo",
                embedding=[0.1] * 1024,
                embedding_model="fake",
            )
        )


def chunk_count(session):
    return session.scalar(select(func.count()).select_from(ChunkRecord))


def test_text_is_saved_literally(client, queue):
    text = "  Estudei RAG.\n\n\tÇa va? 🧠  "
    created = save(client, text)
    assert created.status_code == 201
    assert created.json()["text"] == text
    assert created.json()["status"] == "pendente"
    assert client.get(f"/api/entries/{created.json()['id']}").json()["text"] == text
    assert queue.sent == [created.json()["id"]]


@pytest.mark.parametrize("text", ["", "   \n\t"])
def test_blank_entry_is_rejected(client, text):
    response = save(client, text)
    assert response.status_code == 422
    assert response.json()["message"] == "Escreva algo antes de guardar."


def test_entry_over_100000_characters_is_rejected(client):
    assert save(client, "a" * 100_000).status_code == 201
    response = save(client, "a" * 100_001)
    assert response.status_code == 422
    assert "100.000" in response.json()["message"]


@pytest.mark.parametrize("text", ["\\u0000", "\\ud800"])
def test_characters_the_database_cannot_store_are_rejected(client, text):
    body = f'{{"text": "oi {text}", "entry_date": "2026-03-12"}}'
    response = client.post(
        "/api/entries", content=body, headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert "caractere" in response.json()["message"]


def test_validation_error_does_not_echo_text(client):
    response = save(client, "texto-secreto", entry_date="ontem")
    assert response.status_code == 422
    assert "texto-secreto" not in response.text


def test_queue_failure_does_not_lose_entry(make_client):
    client = make_client(BrokenQueue())
    assert save(client).status_code == 201
    assert client.get("/api/entries").json()["total"] == 1


def test_filter_includes_both_period_ends(client):
    for day in ("2026-03-09", "2026-03-10", "2026-03-15", "2026-03-16"):
        save(client, day, day)
    page = client.get("/api/entries", params={"start": "2026-03-10", "end": "2026-03-15"}).json()
    assert [item["entry_date"] for item in page["items"]] == ["2026-03-15", "2026-03-10"]
    assert page["total"] == 2


def test_list_is_paginated_newest_first(client):
    for day in ("2026-03-01", "2026-03-02", "2026-03-03"):
        save(client, day, day)
    page = client.get("/api/entries", params={"limit": 1, "offset": 1}).json()
    assert [item["text"] for item in page["items"]] == ["2026-03-02"]
    assert page["total"] == 3


def test_update_increments_version_and_resets_status(client, queue, session_factory):
    entry_id = save(client).json()["id"]
    add_chunk(session_factory, entry_id)
    with session_factory.begin() as session:
        entry = session.get(EntryRecord, entry_id)
        entry.status, entry.attempts = "falhou", 3
    response = client.put(
        f"/api/entries/{entry_id}",
        json={"text": "novo", "entry_date": "2026-03-13", "version": 1},
    )
    assert response.status_code == 200
    with session_factory() as session:
        entry = session.get(EntryRecord, entry_id)
        assert (entry.text, entry.version, entry.status, entry.attempts) == (
            "novo",
            2,
            "pendente",
            0,
        )
        assert chunk_count(session) == 0
    assert queue.sent == [entry_id, entry_id]


def test_changing_only_the_date_keeps_the_index(client, queue, session_factory):
    entry_id = save(client).json()["id"]
    add_chunk(session_factory, entry_id)
    with session_factory.begin() as session:
        session.get(EntryRecord, entry_id).status = "pronta"
    body = {"text": "Estudei RAG", "entry_date": "2026-01-02", "version": 1}
    assert client.put(f"/api/entries/{entry_id}", json=body).status_code == 200
    with session_factory() as session:
        entry = session.get(EntryRecord, entry_id)
        assert (entry.entry_date, entry.status) == (date(2026, 1, 2), "pronta")
        assert chunk_count(session) == 1
    assert queue.sent == [entry_id]


def test_delete_removes_chunks(client, session_factory):
    entry_id = save(client).json()["id"]
    add_chunk(session_factory, entry_id)
    assert client.delete(f"/api/entries/{entry_id}").status_code == 204
    with session_factory() as session:
        assert chunk_count(session) == 0
    assert client.get(f"/api/entries/{entry_id}").status_code == 404


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
def test_missing_entry_is_404(client, method):
    body = {"text": "oi", "entry_date": "2026-03-12", "version": 1} if method == "PUT" else None
    response = client.request(method, "/api/entries/999", json=body)
    assert response.status_code == 404
    assert response.json()["message"] == "Anotação não encontrada."


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_edit_from_an_old_version_is_refused(client, add_entry):
    entry = add_entry("original")
    path = f"/api/entries/{entry.id}"
    body = {"entry_date": "2026-03-12", "version": entry.version}
    assert client.put(path, json=body | {"text": "do celular"}).json()["version"] == 2
    response = client.put(path, json=body | {"text": "do computador"})
    assert response.status_code == 409
    assert client.get(path).json()["text"] == "do celular"


@pytest.mark.parametrize("change", ["edit", "delete"])
def test_changed_entry_leaves_past_answers(client, add_entry, session_factory, change):
    cited, other = add_entry("segredo"), add_entry("outra")
    with session_factory.begin() as session:
        conversation = ConversationRecord()
        session.add(conversation)
        session.flush()
        for entry in (cited, other):
            reply = MessageRecord(role="assistant", text=entry.text, source_entry_ids=[entry.id])
            reply.conversation_id = conversation.id
            session.add(reply)
    path = f"/api/entries/{cited.id}"
    if change == "edit":
        client.put(path, json={"text": "novo", "entry_date": "2026-03-12", "version": 1})
    else:
        client.delete(path)
    with session_factory() as session:
        texts = session.scalars(select(MessageRecord.text).order_by(MessageRecord.id)).all()
    assert "segredo" not in texts[0] and texts[1] == "outra"
