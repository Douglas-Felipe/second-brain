import json
from decimal import Decimal

import pytest
from evals import answers, retrieval
from evals.answers import Claim, Verdict, summarize
from evals.retrieval import SavedEmbedder
from fakes import FakeEmbedder, scripted, search_call
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from second_brain.domain.chunking import split_text

ENTRIES = [
    {"id": 1, "entry_date": "2026-01-05", "text": "Paguei 180 reais na bateria do notebook"},
    {"id": 2, "entry_date": "2026-01-06", "text": "Corri no parque"},
]
QUESTIONS = [
    {
        "id": "q01",
        "question": "quanto custou a bateria",
        "category": "fact",
        "relevant_entry_ids": [1],
        "expected_points": ["180 reais", "do notebook"],
        "reference_date": "2026-01-10",
    },
    {
        "id": "q02",
        "question": "qual o nome do veterinário",
        "category": "unanswerable",
        "relevant_entry_ids": [],
        "expected_points": [],
        "reference_date": "2026-01-10",
    },
]
REFUSAL = "Não encontrei isso no seu diário."
GOOD = Verdict(claims=[Claim(text="180", supported=True)], covered_points=[1, 2], refused=False)
REFUSED = Verdict(claims=[], covered_points=[], refused=True)


class FakeJudge:
    """Devolve um veredito por chamada; o último se repete."""

    def __init__(self, *verdicts):
        self.verdicts = list(verdicts)
        self.received = []

    def with_structured_output(self, schema, *, method, include_raw):
        # Claude rejeita ferramenta forçada, que é o padrão do LangChain.
        assert (schema, method, include_raw) == (Verdict, "json_schema", True)
        return RunnableLambda(self._reply)

    def _reply(self, messages):
        self.received.append(messages)
        verdict = self.verdicts[min(len(self.received), len(self.verdicts)) - 1]
        if isinstance(verdict, Exception):
            raise verdict
        usage = {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100}
        return {"raw": AIMessage("", usage_metadata=usage), "parsed": verdict}


@pytest.fixture
def run(tmp_path, monkeypatch):
    dataset = tmp_path / "diario"
    dataset.mkdir()
    (dataset / "entries.json").write_text(json.dumps(ENTRIES), encoding="utf-8")
    (dataset / "questions.json").write_text(json.dumps(QUESTIONS), encoding="utf-8")
    chunks = [chunk for entry in ENTRIES for chunk in split_text(entry["text"])]
    path = retrieval.vectors_path(dataset, "fake:modelo")
    SavedEmbedder.create(FakeEmbedder("fake:modelo"), chunks, []).save(path)
    monkeypatch.setattr(answers, "provider_embedder", FakeEmbedder)
    monkeypatch.setattr(answers, "RETRY_SECONDS", 0)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("não devia perguntar"))

    def run(model, judge, *options, name="anthropic:claude-sonnet-5-6", judge_name="openai:gpt"):
        models = {name: model, judge_name: judge}
        monkeypatch.setattr(answers, "chat_model", lambda spec, effort: models[spec])
        arguments = ["--model", name, "--judge", judge_name, "--dataset", str(dataset)]
        code = answers.main([*arguments, "--embedding-model", "fake:modelo", *options])
        saved = list((dataset / "results").glob("*.json"))
        return code, json.loads(saved[0].read_text(encoding="utf-8")) if saved else None

    return run


def test_whole_run_grades_every_question_and_saves_the_result(run, capsys):
    model = scripted(search_call("bateria"), "Custou 180 reais [#1].", REFUSAL)
    judge = FakeJudge(GOOD, REFUSED)
    code, saved = run(model, judge, "--yes")
    assert code == 0
    assert saved["model"] == "anthropic:claude-sonnet-5-6"
    assert saved["judge"] == "openai:gpt"
    assert saved["commit"] and saved["date"]
    assert saved["summary"]["supported_claims"] == 1.0
    assert saved["summary"]["expected_points"] == 1.0
    assert saved["summary"]["correct_refusals"] == 1.0
    first, second = saved["answers"]
    assert first["answer"] == "Custou 180 reais [#1]."
    assert first["sources"] == [1]
    # Duas chamadas ao modelo e o vetor da busca (10 tokens), sem contar o avaliador.
    assert first["cost_usd"] == pytest.approx((2 * (100 * 2 + 20 * 10) + 10 * 2) / 1e6)
    assert first["total_ms"] >= first["first_text_ms"] >= 0
    assert second["verdict"]["refused"] is True
    assert "sustentadas" in capsys.readouterr().out


def test_judge_sees_only_the_cited_entries(run):
    judge = FakeJudge(GOOD, REFUSED)
    run(scripted(search_call("bateria"), "Custou 180 reais [#1].", REFUSAL), judge, "--yes")
    prompt = str(judge.received[0])
    assert "Paguei 180 reais" in prompt
    # Sem a data, o avaliador reprova toda resposta que diz quando algo aconteceu.
    assert "2026-01-05" in prompt
    assert "Corri no parque" not in prompt


def test_nothing_is_spent_without_confirmation(run, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "n")
    model, judge = scripted(REFUSAL), FakeJudge(REFUSED)
    code, saved = run(model, judge)
    assert (code, saved, model.received, judge.received) == (1, None, [], [])
    printed = capsys.readouterr().out
    assert "US$" in printed
    assert "openai" in printed


def test_a_model_never_grades_its_own_provider(run):
    with pytest.raises(SystemExit, match="outro provedor"):
        run(scripted(REFUSAL), FakeJudge(REFUSED), "--yes", judge_name="anthropic:outro")


@pytest.mark.parametrize("role", ["name", "judge_name"])
def test_private_diary_never_goes_to_a_preview_model(run, role):
    with pytest.raises(SystemExit, match="Preview"):
        run(scripted(REFUSAL), FakeJudge(REFUSED), "--yes", **{role: "vertex_meta:muse"})


def test_a_failed_call_is_tried_again(run):
    model = scripted(RuntimeError("429"), REFUSAL, REFUSAL)
    code, saved = run(model, FakeJudge(RuntimeError("429"), REFUSED), "--yes")
    assert [answer["error"] for answer in saved["answers"]] == [None, None]


def test_a_question_that_keeps_failing_fails_the_run_but_keeps_the_others(run):
    model = scripted(*[RuntimeError("fora do ar")] * answers.ATTEMPTS, REFUSAL)
    code, saved = run(model, FakeJudge(REFUSED), "--yes")
    assert code == 1
    first, second = saved["answers"]
    assert first["error"] and second["error"] is None
    assert saved["summary"]["errors"] == 1


def test_spending_limit_stops_the_run(run):
    model = scripted(REFUSAL)
    code, saved = run(model, FakeJudge(REFUSED), "--yes", "--max-usd", "0.0001")
    assert code == 1
    assert len(model.received) == 1
    assert len(saved["answers"]) == 1


def test_saved_answers_can_be_graded_again_without_asking_the_model(run, tmp_path):
    first_model = scripted(search_call("bateria"), "Custou 180 reais [#1].", REFUSAL)
    _, before = run(
        first_model, FakeJudge(Verdict(claims=[], covered_points=[], refused=False)), "--yes"
    )
    [path] = (tmp_path / "diario" / "results").glob("*.json")
    path = path.rename(tmp_path / "anterior.json")
    model = scripted(REFUSAL)
    code, after = run(model, FakeJudge(GOOD, REFUSED), "--yes", "--regrade", str(path))
    assert code == 0
    assert model.received == []
    assert after["regraded_from"] == "anterior.json"
    for old, new in zip(before["answers"], after["answers"], strict=True):
        for name in ("answer", "sources", "cost_usd", "first_text_ms", "total_ms"):
            assert old[name] == new[name]


def test_only_answers_of_the_same_model_are_graded_again(run, tmp_path):
    path = tmp_path / "outro.json"
    path.write_text(json.dumps({"model": "outro:modelo", "answers": []}), encoding="utf-8")
    with pytest.raises(SystemExit, match="outro:modelo"):
        run(scripted(REFUSAL), FakeJudge(REFUSED), "--yes", "--regrade", str(path))


def graded(claims, covered, expected, refused, category="fact"):
    verdict = Verdict(
        claims=[Claim(text="x", supported=value) for value in claims],
        covered_points=covered,
        refused=refused,
    )
    question = {"id": "q", "category": category, "expected_points": ["p"] * expected}
    return answers.Graded(question, "texto", [], verdict, Decimal("0.01"), 100, 200)


def test_summary_counts_claims_points_and_refusals():
    summary = summarize(
        [
            graded([True, True, False], [1, 1, 9], 2, False),
            graded([], [], 2, True),
            graded([], [], 0, True, "unanswerable"),
            graded([True], [], 0, False, "unanswerable"),
        ]
    )
    assert summary["supported_claims"] == pytest.approx(3 / 4)
    # Ponto repetido ou inexistente não conta.
    assert summary["expected_points"] == pytest.approx(1 / 4)
    assert summary["correct_refusals"] == 0.5
    assert summary["wrong_refusals"] == 1
    assert len(answers.failures(summary)) == 2


def test_nothing_measured_is_not_a_pass():
    assert answers.failures(summarize([]))
