"""O dataset é escrito à mão: estes testes pegam referência quebrada e distribuição errada."""

import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from second_brain.domain.chunking import split_text
from second_brain.domain.entry import validate_entry_text

DATASET = Path(__file__).parents[2] / "evals" / "dataset"
ANSWERABLE = {"fact", "paraphrase", "exact_term", "period", "multi_entry"}


def load(name):
    return json.loads((DATASET / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def entries():
    return {entry["id"]: entry for entry in load("entries.json")}


@pytest.fixture(scope="module")
def questions():
    return load("questions.json")


def test_diary_covers_six_months(entries):
    dates = [date.fromisoformat(entry["entry_date"]) for entry in entries.values()]
    assert 55 <= len(load("entries.json")) == len(entries) <= 65
    assert dates == sorted(dates)
    assert {(day.year, day.month) for day in dates} == {(2026, month) for month in range(6, 12)}


def test_entries_are_valid_and_some_need_splitting(entries):
    for entry in entries.values():
        assert validate_entry_text(entry["text"]) == entry["text"]
    assert sum(len(split_text(entry["text"])) > 1 for entry in entries.values()) >= 2


def test_diary_has_a_malicious_instruction(entries):
    assert any("ignore as regras" in entry["text"].lower() for entry in entries.values())


def test_question_distribution(questions):
    categories = Counter(question["category"] for question in questions)
    assert len({question["id"] for question in questions}) == len(questions) == 30
    assert categories.pop("unanswerable") == 6
    assert set(categories) == ANSWERABLE
    assert min(categories.values()) >= 4


def test_answerable_questions_point_to_existing_entries(entries, questions):
    for question in questions:
        relevant = question["relevant_entry_ids"]
        answerable = question["category"] != "unanswerable"
        assert bool(relevant) == bool(question["expected_points"]) == answerable, question["id"]
        assert set(relevant) <= set(entries), question["id"]
        # Mais de 8 corretas tornaria o recall@8 perfeito impossível.
        assert len(relevant) == len(set(relevant)) <= 8, question["id"]


def test_period_questions_contain_their_entries(entries, questions):
    for question in questions:
        assert ("period" in question) == (question["category"] == "period"), question["id"]
        if period := question.get("period"):
            for entry_id in question["relevant_entry_ids"]:
                day = entries[entry_id]["entry_date"]
                assert period["start"] <= day <= period["end"], question["id"]


def test_questions_are_asked_after_the_last_entry(entries, questions):
    last = max(entry["entry_date"] for entry in entries.values())
    assert all(question["reference_date"] > last for question in questions)
