import json

import pytest
from evals import retrieval
from evals.retrieval import MissingVectors, SavedEmbedder, failures, recall_at_k
from fakes import FakeEmbedder

from second_brain.domain.chunking import split_text


@pytest.mark.parametrize(
    ("retrieved", "relevant", "expected"),
    [
        ([1, 2, 3], {1, 2}, 1.0),
        ([1, 9, 8], {1, 2}, 0.5),
        ([], {1}, 0.0),
        ([1, 1, 1], {1, 2}, 0.5),
    ],
)
def test_recall(retrieved, relevant, expected):
    assert recall_at_k(retrieved, relevant) == expected


def test_recall_ignores_what_comes_after_k():
    assert recall_at_k([9, 8, 1], {1}, k=2) == 0.0


@pytest.mark.parametrize(
    ("vector", "hybrid", "text", "count"),
    [
        (0.85, 0.85, 0.5, 0),
        (0.84, 0.5, 0.5, 1),
        (0.9, 0.94, 0.5, 0),
        (0.9, 0.95, 0.5, 1),
        (0.8, 0.5, 0.9, 2),
    ],
)
def test_main_search_must_reach_the_goal_and_lose_by_one_question_at_most(
    vector, hybrid, text, count
):
    assert len(failures({"hybrid": hybrid, "vector": vector, "text": text}, questions=24)) == count


def test_saved_vectors_survive_the_file_and_reject_unknown_text(tmp_path):
    path = tmp_path / "vectors.json.gz"
    fake = FakeEmbedder("fake:modelo")
    SavedEmbedder.create(fake, ["Estudei pgvector"], ["O que estudei?"]).save(path)
    saved = SavedEmbedder.load(path)
    assert saved.model == "fake:modelo"
    assert saved.embed_query("O que estudei?").vectors == [fake.vector("O que estudei?")]
    # O provedor trata pergunta e documento de formas diferentes.
    with pytest.raises(MissingVectors):
        saved.embed_documents(["O que estudei?"])


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(retrieval, "VECTORS", tmp_path)
    monkeypatch.setattr(retrieval, "provider_embedder", lambda spec, **_: FakeEmbedder(spec))
    return retrieval.main


def test_whole_run_compares_the_three_modes(run, capsys):
    code = run(["--embedding-model", "fake:modelo", "--refresh-vectors"])
    printed = capsys.readouterr().out
    for word in ("híbrida", "vetorial", "textual", "sem período"):
        assert word in printed
    # Contar palavras não basta para a meta: o comando precisa reprovar.
    assert code == 1
    assert "Reprovado" in printed


def test_without_vectors_only_text_is_measured_and_the_run_fails(run, capsys):
    assert run(["--embedding-model", "fake:modelo"]) == 1
    printed = capsys.readouterr().out
    assert "textual" in printed
    assert "vetorial" not in printed
    assert "--refresh-vectors" in printed


@pytest.mark.parametrize("path", sorted(retrieval.VECTORS.glob("*.json.gz")), ids=lambda p: p.name)
def test_every_text_and_question_has_a_saved_vector(path):
    saved = SavedEmbedder.load(path)
    for entry in retrieval.read_dataset("entries.json"):
        saved.embed_documents(split_text(entry["text"]))
    for question in retrieval.read_dataset("questions.json"):
        saved.embed_query(question["question"])


def test_private_dataset_keeps_its_vectors_next_to_it(run, tmp_path):
    """Os vetores guardam o texto das anotações: os privados não podem ir para a pasta pública."""
    dataset = tmp_path / "private"
    dataset.mkdir()
    entry = {"id": 1, "entry_date": "2026-01-05", "text": "Estudei goroutines"}
    question = {"id": "q1", "question": "goroutines", "category": "fact"}
    question |= {"relevant_entry_ids": [1]}
    (dataset / "entries.json").write_text(json.dumps([entry]), encoding="utf-8")
    (dataset / "questions.json").write_text(json.dumps([question]), encoding="utf-8")
    options = ["--dataset", str(dataset), "--embedding-model", "fake:modelo"]
    assert run([*options, "--refresh-vectors"]) == 0
    assert (dataset / "vectors" / "fake_modelo.json.gz").exists()
    assert not list(tmp_path.glob("*.json.gz"))
