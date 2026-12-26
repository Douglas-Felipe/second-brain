"""Mede as respostas do assistente, com outro modelo como avaliador. Gasta dinheiro.

Na raiz do repositório, com o Postgres do Docker Compose no ar:

    uv run --project backend --env-file .env python -m evals.answers \\
        --model vertex_meta:muse-ember-1.1 --judge anthropic:claude-sonnet-5-6

O custo estimado aparece antes, e nada é chamado sem confirmação.
"""

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import redirect_stdout
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any
from zoneinfo import ZoneInfo

from evals.retrieval import (
    DATASET,
    DEFAULT_MODEL,
    ROOT,
    Question,
    SavedEmbedder,
    load_diary,
    provider_embedder,
    read_dataset,
    temporary_diary,
    vectors_path,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from second_brain.application.asking.assistant import Assistant
from second_brain.application.asking.chat import MeteredChat
from second_brain.application.metering import Meter, MeteredEmbedder
from second_brain.application.ports import Embedder, EmbeddingResult, UnitOfWorkFactory
from second_brain.application.search import DiarySearch
from second_brain.domain.budget import BudgetExceeded, PriceTable, Usage
from second_brain.infrastructure.ai.chat_models import build_chat_model
from second_brain.infrastructure.ai.prices import load_prices
from second_brain.shared.config import ConfigError, load_settings

JUDGE_PROMPT = (ROOT / "judge_prompt.md").read_text(encoding="utf-8")
TIMEZONE = "America/Sao_Paulo"
# Os termos do Google para modelos em Preview não permitem dados pessoais (decisão 0001).
PREVIEW_PROVIDERS = {"vertex_meta"}
SUPPORTED_GOAL = 0.9
REFUSAL_GOAL = 5 / 6
ATTEMPTS = 3
LIMIT_REACHED = "limite de gasto atingido"
# O Vertex recusa chamadas perto de 30 por minuto.
RETRY_SECONDS = 20
# Por pergunta, somando as chamadas ao modelo. Arredondado da medição de 26/12/2026.
ANSWER_USAGE = Usage(6000, 600)
JUDGE_USAGE = Usage(1500, 400)


type Entry = dict[str, Any]


class Claim(BaseModel):
    text: str
    supported: bool


class Verdict(BaseModel):
    claims: list[Claim]
    covered_points: list[int]
    refused: bool


@dataclass(frozen=True)
class Answer:
    text: str
    sources: list[int]
    cost_usd: Decimal
    first_text_ms: int
    total_ms: int


@dataclass(frozen=True)
class Graded:
    question: Question
    answer: str = ""
    sources: list[int] | None = None
    verdict: Verdict | None = None
    cost_usd: Decimal | None = None
    first_text_ms: int | None = None
    total_ms: int | None = None
    error: str | None = None

    def as_json(self) -> dict[str, Any]:
        return {
            "id": self.question["id"],
            "category": self.question["category"],
            "question": self.question["question"],
            "answer": self.answer,
            "sources": self.sources,
            "verdict": self.verdict.model_dump() if self.verdict else None,
            "cost_usd": None if self.cost_usd is None else float(self.cost_usd),
            "first_text_ms": self.first_text_ms,
            "total_ms": self.total_ms,
            "error": self.error,
        }


@dataclass(frozen=True)
class LiveQueries:
    """Documentos já têm vetores salvos; as buscas o modelo inventa na hora."""

    saved: SavedEmbedder
    provider: Embedder

    @property
    def model(self) -> str:
        return self.saved.model

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        return self.saved.embed_documents(texts)

    def embed_query(self, text: str) -> EmbeddingResult:
        return self.provider.embed_query(text)


@dataclass(frozen=True)
class Judge:
    model: BaseChatModel
    name: str
    meter: Meter

    def grade(self, question: Question, answer: Answer, entries: dict[int, Entry]) -> Verdict:
        self.meter.ensure_budget()
        points = [f"{n}. {point}" for n, point in enumerate(question["expected_points"], 1)]
        notes = [
            f"<anotacao id={i} data={entries[i]['entry_date']}>\n{entries[i]['text']}\n</anotacao>"
            for i in answer.sources
        ]
        prompt = "\n\n".join(
            [
                f"Data da pergunta: {question['reference_date']}",
                f"<pergunta>\n{question['question']}\n</pergunta>",
                "Pontos esperados:\n" + ("\n".join(points) or "nenhum"),
                f"<resposta>\n{answer.text}\n</resposta>",
                "Anotações citadas:\n" + ("\n".join(notes) or "nenhuma"),
            ]
        )
        # O padrão do LangChain força uma ferramenta, o que o Claude atual rejeita.
        structured = self.model.with_structured_output(
            Verdict, method="json_schema", include_raw=True
        )
        started = time.monotonic()
        usage = None
        try:
            reply: Any = structured.invoke([SystemMessage(JUDGE_PROMPT), HumanMessage(prompt)])
            if reported := reply["raw"].usage_metadata:
                usage = Usage(reported["input_tokens"], reported["output_tokens"])
        finally:
            self.meter.record(
                "judge",
                self.name,
                usage,
                round((time.monotonic() - started) * 1000),
                "ok" if usage else "error",
                len(JUDGE_PROMPT) + len(prompt),
            )
        if not isinstance(reply["parsed"], Verdict):
            raise ValueError("o avaliador não seguiu o formato")
        return reply["parsed"]


def chat_model(spec: str, effort: str) -> BaseChatModel:
    # Só os campos do modelo importam aqui; o banco é sempre o temporário.
    settings = load_settings(
        app_role="worker",
        database_url="postgresql://nao-usado",
        monthly_ai_limit_usd=1,
        llm_model=spec,
        llm_effort=effort,
    )
    return build_chat_model(spec, settings)


def ask(assistant: Assistant, question: str, meter: Meter) -> Answer:
    spent_before = meter.month_status().spent_usd
    started = time.monotonic()
    text = ""
    first_text_ms = None
    for event in assistant.answer(question):
        now_ms = round((time.monotonic() - started) * 1000)
        if event.name == "error":
            if event.data["code"] == "budget_exceeded":
                raise BudgetExceeded
            raise RuntimeError("o modelo não respondeu")
        if event.name == "reset":
            text, first_text_ms = "", None
        elif event.name == "text":
            text += event.data["delta"]
            first_text_ms = now_ms if first_text_ms is None else first_text_ms
        elif event.name == "done":
            if event.data["partial"]:
                raise RuntimeError("a busca por significado falhou")
            return Answer(
                text,
                [source["entry_id"] for source in event.data["sources"]],
                meter.month_status().spent_usd - spent_before,
                first_text_ms or now_ms,
                now_ms,
            )
    raise RuntimeError("a resposta terminou sem aviso")


def _retry[T](call: Callable[[], T]) -> T:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return call()
        except BudgetExceeded:
            raise
        except Exception:
            if attempt == ATTEMPTS:
                raise
            time.sleep(RETRY_SECONDS)
    raise AssertionError


def evaluate(
    question: Question,
    unit_of_work: UnitOfWorkFactory,
    search: DiarySearch,
    chat: MeteredChat,
    judge: Judge,
    entries: dict[int, Entry],
    saved: Answer | None = None,
) -> Graded:
    today = date.fromisoformat(question["reference_date"])
    assistant = Assistant(unit_of_work, search, chat, TIMEZONE, lambda: today)
    try:
        answer = saved or _retry(lambda: ask(assistant, question["question"], judge.meter))
    except Exception as problem:
        return Graded(question, error=_reason(problem))
    graded = Graded(
        question,
        answer.text,
        answer.sources,
        cost_usd=answer.cost_usd,
        first_text_ms=answer.first_text_ms,
        total_ms=answer.total_ms,
    )
    try:
        return replace(graded, verdict=_retry(lambda: judge.grade(question, answer, entries)))
    except Exception as problem:
        return replace(graded, error=_reason(problem))


def _reason(problem: Exception) -> str:
    # Só o tipo: a mensagem do provedor pode repetir o texto do diário.
    return LIMIT_REACHED if isinstance(problem, BudgetExceeded) else type(problem).__name__


def _saved_answers(path: Path, model: str) -> dict[str, Answer]:
    result = json.loads(path.read_text(encoding="utf-8"))
    if result["model"] != model:
        sys.exit(f"Essas respostas são de {result['model']}.")
    return {
        item["id"]: Answer(
            item["answer"],
            item["sources"],
            Decimal(str(item["cost_usd"])),
            item["first_text_ms"],
            item["total_ms"],
        )
        for item in result["answers"]
        if item["sources"] is not None
    }


def _ratio(part: int, total: int) -> float | None:
    return part / total if total else None


def summarize(graded: list[Graded]) -> dict[str, Any]:
    done = [(item, item.verdict) for item in graded if item.verdict]
    claims = [claim.supported for _, verdict in done for claim in verdict.claims]
    answerable = [pair for pair in done if pair[0].question["category"] != "unanswerable"]
    unanswerable = [pair for pair in done if pair[0].question["category"] == "unanswerable"]
    expected = covered = 0
    for item, verdict in answerable:
        points = range(1, len(item.question["expected_points"]) + 1)
        expected += len(points)
        covered += len(set(points).intersection(verdict.covered_points))
    costs = [float(item.cost_usd) for item in graded if item.cost_usd is not None]
    times = [item.total_ms for item in graded if item.total_ms is not None]
    first_texts = [item.first_text_ms for item in graded if item.first_text_ms is not None]
    return {
        "supported_claims": _ratio(sum(claims), len(claims)),
        "expected_points": _ratio(covered, expected),
        "correct_refusals": _ratio(sum(v.refused for _, v in unanswerable), len(unanswerable)),
        "wrong_refusals": sum(v.refused for _, v in answerable),
        "errors": sum(item.error is not None for item in graded),
        "average_cost_usd": sum(costs) / len(costs) if costs else None,
        "median_first_text_ms": median(first_texts) if first_texts else None,
        "median_total_ms": median(times) if times else None,
        "slowest_total_ms": max(times) if times else None,
    }


def failures(summary: dict[str, Any]) -> list[str]:
    problems = []
    for name, label, goal in (
        ("supported_claims", "afirmações sustentadas", SUPPORTED_GOAL),
        ("correct_refusals", "recusas corretas", REFUSAL_GOAL),
    ):
        value = summary[name]
        if value is None:
            problems.append(f"{label}: nada foi medido")
        elif value < goal:
            problems.append(f"{label} em {value:.1%}, abaixo da meta de {goal:.0%}")
    if summary["errors"]:
        problems.append(f"{summary['errors']} pergunta(s) terminaram com erro")
    return problems


def _estimate(prices: PriceTable, model: str, judge: str, to_ask: int, to_grade: int) -> Decimal:
    answer = ANSWER_USAGE.cost(prices.known_or_worst(model))
    return to_ask * answer + to_grade * JUDGE_USAGE.cost(prices.known_or_worst(judge))


def _confirmed(options: argparse.Namespace, questions: int, to_ask: int) -> bool:
    prices = load_prices()
    estimate = _estimate(prices, options.model, options.judge, to_ask, questions)
    print(f"{questions} perguntas para {options.model}, avaliadas por {options.judge}.")
    print(f"Os dois provedores recebem trechos de {options.dataset};")
    print(f"{options.embedding_model} recebe as buscas feitas pelo modelo.")
    print(f"Custo estimado: US$ {estimate:.2f}. A medição para em US$ {options.max_usd}.")
    for model in (options.model, options.judge):
        if prices.known(model) is None:
            print(f"{model} não tem preço cadastrado; uso o maior preço da tabela.")
    if options.yes:
        return True
    try:
        return input("Continuar? [s/N] ").strip().lower() == "s"
    except EOFError:
        return False


def _check(options: argparse.Namespace, private: bool) -> None:
    providers = [spec.partition(":")[0] for spec in (options.model, options.judge)]
    if providers[0] == providers[1]:
        sys.exit("O avaliador precisa ser de outro provedor.")
    if private and PREVIEW_PROVIDERS.intersection(providers):
        sys.exit("Um diário privado não pode ir para um modelo em Preview (decisão 0001).")


def _commit() -> str:
    def git(*arguments: str) -> str:
        return subprocess.run(  # noqa: S603
            ["git", *arguments],  # noqa: S607
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    changed = "+alterado" if git("status", "--porcelain") else ""
    return git("rev-parse", "--short", "HEAD") + changed


def _report(summary: dict[str, Any]) -> None:
    def percent(name: str) -> str:
        return "sem dados" if summary[name] is None else f"{summary[name]:.1%}"

    print(f"afirmações sustentadas: {percent('supported_claims')}")
    print(f"pontos esperados na resposta: {percent('expected_points')}")
    print(f"recusas corretas: {percent('correct_refusals')}")
    print(f"recusas indevidas: {summary['wrong_refusals']}")
    if summary["average_cost_usd"] is not None:
        print(f"custo médio por pergunta: US$ {summary['average_cost_usd']:.5f}")
        print(
            f"tempo mediano: {summary['median_first_text_ms'] / 1000:.1f} s até o primeiro texto,"
            f" {summary['median_total_ms'] / 1000:.1f} s no total"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.answers")
    parser.add_argument("--model", required=True, help="provedor:modelo que responde")
    parser.add_argument("--judge", required=True, help="provedor:modelo que avalia")
    parser.add_argument("--effort", default="minimal", help="só para o Muse Ember")
    parser.add_argument("--embedding-model", default=DEFAULT_MODEL)
    parser.add_argument("--dataset", type=Path, default=DATASET, help="ex.: evals/private/vault")
    parser.add_argument("--max-usd", type=Decimal, default=Decimal(2), help="limite de gasto")
    parser.add_argument("--regrade", type=Path, help="só avalia de novo as respostas salvas")
    parser.add_argument("--yes", action="store_true", help="não pede confirmação")
    options = parser.parse_args(argv)
    dataset = options.dataset.resolve()
    private = dataset != DATASET.resolve()
    _check(options, private)
    saved = _saved_answers(options.regrade, options.model) if options.regrade else {}
    entries = read_dataset("entries.json", dataset)
    questions = read_dataset("questions.json", dataset)
    try:
        model, judge_model = (
            chat_model(spec, options.effort) for spec in (options.model, options.judge)
        )
    except ConfigError as error:
        sys.exit(str(error))
    embedder = LiveQueries(
        SavedEmbedder.load(vectors_path(dataset, options.embedding_model)),
        provider_embedder(options.embedding_model),
    )
    if not _confirmed(options, len(questions), len(questions) - len(saved)):
        print("Nada foi chamado.")
        return 1

    now = datetime.now(UTC)
    entries_by_id = {entry["id"]: entry for entry in entries}
    # As respostas repetem o diário: as de um dataset privado ficam junto dele, fora do Git.
    results = dataset / "results" if private else ROOT / "results"
    results.mkdir(exist_ok=True)
    path = results / f"{now:%Y%m%d-%H%M%S}-{options.model.replace(':', '_').replace('/', '_')}.json"
    header = {
        "date": now.isoformat(timespec="seconds"),
        "commit": _commit(),
        "model": options.model,
        "effort": options.effort if options.model.startswith("vertex_meta:") else None,
        "judge": options.judge,
        "embedding_model": options.embedding_model,
    }
    if options.regrade:
        header["regraded_from"] = options.regrade.name
    graded: list[Graded] = []
    stopped = False
    # Os registros de cada chamada vão para a saída de erro, longe do resultado.
    with temporary_diary() as unit_of_work, redirect_stdout(sys.stderr):
        load_diary(unit_of_work, entries, embedder)
        meter = Meter(unit_of_work, load_prices(), options.max_usd, ZoneInfo(TIMEZONE))
        judge = Judge(judge_model, options.judge, meter)
        search = DiarySearch(unit_of_work, MeteredEmbedder(embedder, meter))
        chat = MeteredChat(model, options.model, meter)
        for question in questions:
            graded.append(
                evaluate(
                    question,
                    unit_of_work,
                    search,
                    chat,
                    judge,
                    entries_by_id,
                    saved.get(question["id"]),
                )
            )
            stopped = graded[-1].error == LIMIT_REACHED
            # Salva a cada pergunta, para uma interrupção não perder o que já foi pago.
            summary = summarize(graded)
            summary["total_cost_usd"] = float(meter.month_status().spent_usd)
            content = {**header, "summary": summary, "answers": [item.as_json() for item in graded]}
            path.write_text(
                json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            if stopped:
                break
    _report(summary)
    print(f"gasto total, com o avaliador: US$ {summary['total_cost_usd']:.4f}")
    print(f"Detalhes em {path}")
    problems = failures(summary)
    if stopped:
        problems.append(f"parou na pergunta {len(graded)} de {len(questions)}")
    for problem in problems:
        print(f"Reprovado: {problem}.")
    return 1 if problems else 0


if __name__ == "__main__":
    # O terminal do Windows nem sempre usa UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main())
