from second_brain.domain.processing import Outcome
from second_brain.infrastructure.queues import LocalQueue, SqsQueue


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


def test_sqs_queue_sends_only_the_id():
    sent = []

    class Client:
        def send_message(self, **message):
            sent.append(message)

    SqsQueue("https://fila", client=Client()).send(7)
    assert sent == [{"QueueUrl": "https://fila", "MessageBody": '{"entry_id": 7}'}]


def test_sqs_queue_sends_many_in_batches_and_reports_failures(exported):
    batches = []

    class Client:
        def send_message_batch(self, **batch):
            batches.append(batch)
            return {"Failed": [{"Id": "10"}]} if len(batches) == 1 else {}

    SqsQueue("https://fila", client=Client()).send_many(list(range(1, 13)))
    assert [len(batch["Entries"]) for batch in batches] == [10, 2]
    assert batches[1]["Entries"][0] == {"Id": "11", "MessageBody": '{"entry_id": 11}'}
    assert [log.log_record.attributes["entry_id"] for log in exported.logs] == [10]
