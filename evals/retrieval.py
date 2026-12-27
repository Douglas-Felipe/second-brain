"""Mede se a busca encontra as anotações certas, com vetores salvos e sem custo.

Na raiz do repositório, com o Postgres do Docker Compose no ar:

    uv run --project backend python -m evals.retrieval

Para gerar os vetores, que chama o provedor e gasta dinheiro:

    uv run --project backend --env-file .env python -m evals.retrieval --refresh-vectors
"""

import argparse
import gzip
import json
import os
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, Self

import psycopg
from alembic import command
from alembic.config import Config

from second_brain.application.ports import Embedder, EmbeddingResult, UnitOfWorkFactory
from second_brain.application.search import DiarySearch
from second_brain.domain.chunking import split_text
from second_brain.domain.entry import Period
from second_brain.domain.search import Mode
from second_brain.infrastructure.ai.embeddings import QUERY_TIMEOUT_SECONDS, HttpEmbedder
from second_brain.infrastructure.persistence.engine import create_db_engine, create_session_factory
from second_brain.infrastructure.persistence.unit_of_work import SqlUnitOfWorkFactory
from second_brain.shared.config import EMBEDDING_PROVIDERS

ROOT = Path(__file__).parent
DATASET = ROOT / "dataset"
VECTORS = ROOT / "vectors"
ADMIN_URL = os.getenv("EVAL_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres")
DEFAULT_MODEL = "deepinfra:Qwen/Qwen3-Embedding-8B"
K = 8
GOAL = 0.85
PARALLEL_CALLS = 4
MODES: dict[Mode, str] = {"hybrid": "híbrida", "vector": "vetorial", "text": "textual"}
MAIN: Mode = "vector"

type Question = dict[str, Any]
type Recalls = dict[str, float]


class MissingVectors(Exception):
    """O dataset ou a divisão em trechos mudou depois que os vetores foram gerados."""


class SavedEmbedder:
    """Devolve vetores já gerados. Pergunta e documento têm vetores diferentes."""

    def __init__(
        self, model: str, documents: dict[str, list[float]], queries: dict[str, list[float]]
    ) -> None:
        self.model = model
        self._documents = documents
        self._queries = queries

    @classmethod
    def create(cls, embedder: Embedder, documents: list[str], queries: list[str]) -> Self:
        document_vectors = embedder.embed_documents(documents).vectors
        with ThreadPoolExecutor(PARALLEL_CALLS) as pool:
            query_vectors = [found.vectors[0] for found in pool.map(embedder.embed_query, queries)]
        return cls(
            embedder.model,
            dict(zip(documents, document_vectors, strict=True)),
            dict(zip(queries, query_vectors, strict=True)),
        )

    @classmethod
    def load(cls, path: Path) -> Self:
        with gzip.open(path, "rt", encoding="utf-8") as file:
            return cls(**json.load(file))

    def save(self, path: Path) -> None:
        path.parent.mkdir(exist_ok=True)
        # Seis casas não mudam a ordem dos resultados e reduzem o arquivo.
        content = {
            "model": self.model,
            "documents": _rounded(self._documents),
            "queries": _rounded(self._queries),
        }
        with gzip.open(path, "wt", encoding="utf-8") as file:
            json.dump(content, file, ensure_ascii=False)

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        return _saved(self._documents, texts)

    def embed_query(self, text: str) -> EmbeddingResult:
        return _saved(self._queries, [text])


def _rounded(vectors: dict[str, list[float]]) -> dict[str, list[float]]:
    return {text: [round(value, 6) for value in vector] for text, vector in vectors.items()}


def _saved(vectors: dict[str, list[float]], texts: list[str]) -> EmbeddingResult:
    if missing := [text for text in texts if text not in vectors]:
        raise MissingVectors(f"{len(missing)} texto(s) sem vetor. Rode com --refresh-vectors.")
    return EmbeddingResult([vectors[text] for text in texts], 0)


def recall_at_k(retrieved_entry_ids: list[int], relevant: set[int], k: int = K) -> float:
    return len(relevant.intersection(retrieved_entry_ids[:k])) / len(relevant)


def failures(overall: Recalls, questions: int) -> list[str]:
    """A busca principal pode ficar atrás por uma pergunta: com tão poucas, isso é acaso."""
    main_search, best = overall[MAIN], max(overall.values())
    problems = []
    if main_search < GOAL:
        problems.append(f"a {MODES[MAIN]} ficou em {main_search:.1%}, abaixo da meta de {GOAL:.0%}")
    if best - main_search > 1 / questions:
        problems.append(f"a {MODES[MAIN]} ({main_search:.1%}) perdeu para outra busca ({best:.1%})")
    return problems


def provider_embedder(spec: str, query_timeout: float = QUERY_TIMEOUT_SECONDS) -> Embedder:
    name = EMBEDDING_PROVIDERS[spec.partition(":")[0]].upper()
    key = os.getenv(name)
    if not key:
        sys.exit(f"Preencha {name} no .env.")
    return HttpEmbedder(spec, key, query_timeout=query_timeout)


def vectors_path(dataset: Path, model: str) -> Path:
    # Os vetores guardam o texto: os de um dataset privado ficam junto dele, fora do Git.
    folder = VECTORS if dataset == DATASET.resolve() else dataset / "vectors"
    return folder / f"{model.replace(':', '_').replace('/', '_')}.json.gz"


def read_dataset(name: str, dataset: Path = DATASET) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = json.loads((dataset / name).read_text(encoding="utf-8"))
    return content


@contextmanager
def temporary_diary() -> Iterator[UnitOfWorkFactory]:
    """Um banco só para esta execução, para nunca tocar no diário de verdade."""
    name = f"eval_{os.getpid()}"
    url = f"{ADMIN_URL.rsplit('/', 1)[0]}/{name}"
    with psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=5) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
        previous = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = url
        engine = create_db_engine(url)
        try:
            command.upgrade(Config(ROOT.parent / "backend" / "alembic.ini"), "head")
            yield SqlUnitOfWorkFactory(create_session_factory(engine))
        finally:
            if previous is None:
                del os.environ["DATABASE_URL"]
            else:
                os.environ["DATABASE_URL"] = previous
            engine.dispose()
            admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')


def load_diary(
    unit_of_work: UnitOfWorkFactory, entries: list[dict[str, Any]], embedder: Embedder
) -> None:
    with unit_of_work() as work:
        for item in entries:
            entry = work.entries.add(item["text"], date.fromisoformat(item["entry_date"]))
            if entry.id != item["id"]:
                raise ValueError("os identificadores do dataset devem ser 1, 2, 3...")
            texts = split_text(entry.text)
            vectors = embedder.embed_documents(texts).vectors
            work.chunks.replace(entry.id, texts, vectors, embedder.model)
            entry.finish_processing()
            work.entries.save(entry)


def measure(search: DiarySearch, question: Question, mode: Mode) -> tuple[float, set[int]]:
    """O recall e as anotações corretas que não apareceram."""
    dates = {name: date.fromisoformat(day) for name, day in question.get("period", {}).items()}
    result = search.search(question["question"], Period(**dates), limit=K, mode=mode)
    if result.partial:
        raise RuntimeError(f"busca incompleta em {question['id']}")
    retrieved = [hit.entry_id for hit in result.hits]
    relevant = set(question["relevant_entry_ids"])
    return recall_at_k(retrieved, relevant), relevant.difference(retrieved)


def _average(values: list[float]) -> float:
    return sum(values) / len(values)


def evaluate(search: DiarySearch, questions: list[Question], modes: list[Mode]) -> Recalls:
    overall: Recalls = {}
    for mode in modes:
        measured = [(question, *measure(search, question, mode)) for question in questions]
        overall[mode] = _average([recall for _, recall, _ in measured])
        # Com as datas dadas, as perguntas de período são fáceis e puxam a média para cima.
        no_period = [recall for question, recall, _ in measured if "period" not in question]
        complete = sum(not missed for _, _, missed in measured)
        print(
            f"{MODES[mode]}: recall@{K} {overall[mode]:.1%}, sem período"
            f" {_average(no_period):.1%}, completas {complete} de {len(measured)}"
        )
        for question, _, missed in measured:
            if missed:
                print(f"  {question['id']} ({question['category']}) faltou {sorted(missed)}")
    return overall


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.retrieval")
    parser.add_argument("--embedding-model", default=DEFAULT_MODEL)
    parser.add_argument("--refresh-vectors", action="store_true", help="chama o provedor")
    parser.add_argument("--dataset", type=Path, default=DATASET, help="ex.: evals/private/vault")
    options = parser.parse_args(argv)
    dataset = options.dataset.resolve()
    entries, questions = (
        read_dataset("entries.json", dataset),
        read_dataset("questions.json", dataset),
    )
    chunks = [chunk for entry in entries for chunk in split_text(entry["text"])]
    path = vectors_path(dataset, options.embedding_model)
    if options.refresh_vectors:
        # Aqui ninguém espera a resposta, e um vetor atrasado perderia a geração inteira.
        embedder = provider_embedder(options.embedding_model, query_timeout=20)
        SavedEmbedder.create(embedder, chunks, [item["question"] for item in questions]).save(path)
    has_vectors = path.exists()
    if has_vectors:
        saved = SavedEmbedder.load(path)
        modes = list(MODES)
    else:
        # A busca textual não usa vetores; estes só preenchem a tabela.
        unused = [1.0] + [0.0] * 1023
        saved = SavedEmbedder("sem-vetores", dict.fromkeys(chunks, unused), {})
        modes = ["text"]
    answerable = [item for item in questions if item["relevant_entry_ids"]]
    with temporary_diary() as unit_of_work:
        load_diary(unit_of_work, entries, saved)
        overall = evaluate(DiarySearch(unit_of_work, saved), answerable, modes)
    problems = (
        failures(overall, len(answerable))
        if has_vectors
        else ["faltam os vetores deste modelo; gere com --refresh-vectors"]
    )
    for problem in problems:
        print(f"Reprovado: {problem}.")
    return 1 if problems else 0


if __name__ == "__main__":
    # O terminal do Windows nem sempre usa UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main())
