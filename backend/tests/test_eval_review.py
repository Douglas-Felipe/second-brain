import csv
import json

import pytest
from evals import review


def answer(number, supported=True, covered=(1,), refused=False, category="fact"):
    verdict = {
        "claims": [{"text": "NOTA-DO-AVALIADOR", "supported": supported}],
        "covered_points": list(covered),
        "refused": refused,
    }
    return {
        "id": f"q{number:02}",
        "category": category,
        "question": f"pergunta {number}",
        "answer": f"resposta {number} [#1]",
        "sources": [1],
        "verdict": verdict,
        "error": None,
    }


@pytest.fixture
def files(tmp_path):
    answers = [answer(number) for number in range(1, 29)]
    answers += [answer(29, supported=False), answer(30, covered=())]
    answers[29]["category"] = "unanswerable"
    questions = [{"id": item["id"], "expected_points": ["ponto"]} for item in answers]
    questions[29]["expected_points"] = []
    entries = [{"id": 1, "entry_date": "2026-01-05", "text": "texto da anotação"}]
    result = tmp_path / "resultado.json"
    result.write_text(json.dumps({"answers": answers}), encoding="utf-8")
    (tmp_path / "questions.json").write_text(json.dumps(questions), encoding="utf-8")
    (tmp_path / "entries.json").write_text(json.dumps(entries), encoding="utf-8")
    return result, tmp_path / "planilha.csv", tmp_path


def run(files):
    result, sheet, dataset = files
    return review.main([str(result), str(sheet), "--dataset", str(dataset)])


def fill(sheet, change=lambda row: None):
    with sheet.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    for row in rows:
        row[review.SUPPORTED] = "n" if row["id"] == "q29" else "s"
        row[review.COMPLETE] = "n" if row["id"] == "q30" else "S"
        change(row)
    with sheet.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, rows[0], delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def test_sheet_has_twenty_answers_with_the_doubtful_ones_and_no_grades(files):
    assert run(files) == 0
    text = files[1].read_text(encoding="utf-8-sig")
    assert "NOTA-DO-AVALIADOR" not in text
    assert "2026-01-05" in text
    assert "texto da anotação" in text
    rows = list(csv.DictReader(text.splitlines(), delimiter=";"))
    ids = [row["id"] for row in rows]
    assert len(set(ids)) == 20
    assert ids == sorted(ids)
    assert {"q29", "q30"} <= set(ids)


def test_filled_sheet_is_compared_and_never_overwritten(files, capsys):
    run(files)
    fill(files[1])
    filled = files[1].read_bytes()
    assert run(files) == 0
    assert "100.0%" in capsys.readouterr().out
    assert files[1].read_bytes() == filled


def test_low_agreement_fails_and_lists_the_differences(files, capsys):
    run(files)
    fill(files[1], lambda row: row.update({review.COMPLETE: "n"}))
    assert run(files) == 1
    assert "q29" in capsys.readouterr().out


def test_unfinished_sheet_is_not_scored(files):
    run(files)
    fill(files[1], lambda row: row.update({review.COMPLETE: ""}))
    with pytest.raises(SystemExit, match="Falta"):
        run(files)
