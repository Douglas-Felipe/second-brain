from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from second_brain.chunking import split_text
from second_brain.entries import delete_entry, update_entry
from second_brain.models import Chunk, Entry, LlmUsage
from second_brain.processing import Outcome, process_entry, reindex, sweep
from second_brain.queue import LocalQueue


@pytest.fixture
def entry(add_entry):
    return add_entry()


@pytest.fixture
def reload(session_factory):
    def reload(entry):
        with session_factory() as session:
            return session.get(Entry, entry.id)

    return reload


@pytest.fixture
def chunks(session_factory):
    def chunks(entry_id):
        with session_factory() as session:
            query = select(Chunk).where(Chunk.entry_id == entry_id).order_by(Chunk.ordinal)
            return list(session.scalars(query))

    return chunks


def change(session_factory, entry, **values):
    with session_factory.begin() as session:
        for name, value in values.items():
            setattr(session.get(Entry, entry.id), name, value)


def test_processing_indexes_the_entry_and_records_cost(
    deps, add_entry, reload, chunks, session_factory
):
    entry = add_entry("palavra " * 400)
    assert process_entry(entry.id, deps) is Outcome.DONE
    assert reload(entry).status == "pronta"
    saved = chunks(entry.id)
    assert [chunk.text for chunk in saved] == split_text(entry.text)
    assert {chunk.embedding_model for chunk in saved} == {"fake:hash"}
    with session_factory() as session:
        usage = session.scalars(select(LlmUsage)).one()
        assert (usage.operation, usage.outcome) == ("embed_documents", "ok")


def test_processing_twice_does_not_duplicate_chunks(deps, entry, chunks, embedder):
    process_entry(entry.id, deps)
    process_entry(entry.id, deps)
    assert len(chunks(entry.id)) == len(split_text(entry.text))
    assert embedder.calls == 1


def test_edit_during_processing_discards_old_result(
    deps, entry, embedder, session_factory, chunks, reload
):
    def edit():
        with session_factory() as session:
            update_entry(session, entry.id, "texto novo", entry.entry_date, entry.version)

    embedder.before_return = edit
    assert process_entry(entry.id, deps) is Outcome.STALE
    assert chunks(entry.id) == []
    assert reload(entry).status == "pendente"


def test_delete_during_processing_is_harmless(deps, entry, embedder, session_factory, chunks):
    def delete():
        with session_factory() as session:
            delete_entry(session, entry.id)

    embedder.before_return = delete
    assert process_entry(entry.id, deps) is Outcome.STALE
    assert chunks(entry.id) == []


def test_date_change_during_processing_keeps_the_result(
    deps, entry, embedder, session_factory, reload
):
    def move():
        with session_factory() as session:
            update_entry(session, entry.id, entry.text, date(2026, 1, 1), entry.version)

    embedder.before_return = move
    assert process_entry(entry.id, deps) is Outcome.DONE
    assert (reload(entry).status, reload(entry).entry_date) == ("pronta", date(2026, 1, 1))


def test_duplicate_message_does_not_pay_twice(deps, entry, embedder):
    outcomes = []
    embedder.before_return = lambda: outcomes.append(process_entry(entry.id, deps))
    assert process_entry(entry.id, deps) is Outcome.DONE
    assert outcomes == [Outcome.STALE]
    assert embedder.calls == 1


def test_budget_exhausted_keeps_entry_pending_without_using_attempts(
    deps_over_budget, entry, reload, embedder
):
    assert process_entry(entry.id, deps_over_budget) is Outcome.WAITING_BUDGET
    assert (reload(entry).status, reload(entry).attempts) == ("pendente", 0)
    assert embedder.calls == 0


def test_third_temporary_failure_marks_failed(deps, entry, embedder, reload):
    embedder.failing = True
    outcomes = [process_entry(entry.id, deps) for _ in range(3)]
    assert outcomes == [Outcome.RETRY, Outcome.RETRY, Outcome.FAILED]
    assert reload(entry).status == "falhou"


def test_missing_entry_is_stale(deps):
    assert process_entry(999, deps) is Outcome.STALE


def test_retry_button_resets_attempts(client, queue, entry, session_factory, reload):
    change(session_factory, entry, status="falhou", attempts=3)
    response = client.post(f"/api/entries/{entry.id}/retry")
    assert response.json()["status"] == "pendente"
    assert reload(entry).attempts == 0
    assert queue.sent == [entry.id]


def test_retry_ignores_entries_that_did_not_fail(client, queue, entry, session_factory):
    change(session_factory, entry, status="pronta")
    assert client.post(f"/api/entries/{entry.id}/retry").json()["status"] == "pronta"
    assert queue.sent == []


def test_sweep_resends_pending_and_stuck_entries(deps, queue, add_entry, session_factory, reload):
    pending, stuck, recent, ready, hopeless = (add_entry(str(number)) for number in range(5))
    long_ago = datetime.now(UTC) - timedelta(minutes=6)
    change(session_factory, stuck, status="processando", attempts=1, processing_started_at=long_ago)
    change(session_factory, recent, status="processando", processing_started_at=datetime.now(UTC))
    change(session_factory, ready, status="pronta")
    change(
        session_factory, hopeless, status="processando", attempts=3, processing_started_at=long_ago
    )
    assert sweep(deps, queue) == 2
    assert queue.sent == [pending.id, stuck.id]
    assert reload(stuck).status == "pendente"
    assert reload(hopeless).status == "falhou"


def test_sweep_does_nothing_over_budget(deps_over_budget, queue, entry):
    assert sweep(deps_over_budget, queue) == 0
    assert queue.sent == []


def test_opening_the_app_sweeps_at_most_once_in_ten_minutes(client, queue, entry):
    client.get("/api/entries")
    client.get("/api/entries")
    assert queue.sent == [entry.id]


def test_reindex_only_touches_other_models(deps, add_entry, embedder, chunks):
    old, current = add_entry("antiga"), add_entry("atual")
    embedder.model = "fake:old"
    process_entry(old.id, deps)
    embedder.model = "fake:hash"
    process_entry(current.id, deps)
    embedder.calls = 0
    assert reindex(deps) == {Outcome.DONE: 1}
    assert embedder.calls == 1
    assert {chunk.embedding_model for chunk in chunks(old.id)} == {"fake:hash"}


def test_local_queue_retries_until_done():
    outcomes = iter([Outcome.RETRY, Outcome.RETRY, Outcome.DONE])
    seen = []

    def process(entry_id):
        seen.append(entry_id)
        return next(outcomes)

    queue = LocalQueue(process, delays=(0, 0))
    queue.send(7)
    queue.close()
    assert seen == [7, 7, 7]


def test_local_queue_survives_a_crash():
    seen = []

    def process(entry_id):
        seen.append(entry_id)
        if entry_id == 1:
            raise ConnectionError
        return Outcome.DONE

    queue = LocalQueue(process, delays=(0, 0))
    queue.send(1)
    queue.send(2)
    queue.close()
    assert sorted(seen) == [1, 2]
