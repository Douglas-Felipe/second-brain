import json

import pytest
from fastapi.testclient import TestClient

from second_brain.api import create_app
from second_brain.queue import SqsQueue


@pytest.fixture
def worker(settings, session_factory, queue, embedder):
    worker_settings = settings.model_copy(update={"app_role": "worker"})
    return TestClient(
        create_app(
            worker_settings,
            session_factory=session_factory,
            queue=queue,
            embedder=embedder,
            chat_model=None,
        )
    )


def record(message_id, body):
    return {"messageId": message_id, "body": body}


def test_only_retry_is_reported_in_batch_item_failures(worker, add_entry, embedder):
    good, bad = add_entry("boa"), add_entry("ruim")
    original = embedder.embed_documents

    def embed(texts):
        embedder.failing = texts == ["ruim"]
        return original(texts)

    embedder.embed_documents = embed
    event = {
        "Records": [
            record("m-good", json.dumps({"entry_id": good.id})),
            record("m-bad", json.dumps({"entry_id": bad.id})),
            record("m-broken", "não é json"),
        ]
    }
    response = worker.post("/events", json=event)
    assert response.json() == {
        "batchItemFailures": [{"itemIdentifier": "m-bad"}, {"itemIdentifier": "m-broken"}]
    }


def test_sweep_event(worker, queue, add_entry):
    entry = add_entry()
    assert worker.post("/events", json={"task": "sweep"}).json() == {"resent": 1}
    assert queue.sent == [entry.id]


def test_unknown_event_fails(worker):
    assert worker.post("/events", json={"task": "outra"}).status_code == 400


def test_events_route_absent_in_api_role(client):
    assert client.post("/events", json={"task": "sweep"}).status_code in (404, 405)


def test_worker_does_not_serve_the_diary(worker):
    assert worker.get("/api/entries").status_code == 404


def test_sqs_queue_sends_only_the_id():
    sent = []

    class Client:
        def send_message(self, **message):
            sent.append(message)

    SqsQueue("https://fila", client=Client()).send(7)
    assert sent == [{"QueueUrl": "https://fila", "MessageBody": '{"entry_id": 7}'}]
