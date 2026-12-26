"""Compara as notas do avaliador com as de uma pessoa, que não vê as dele.

Na primeira vez, cria a planilha; depois de preenchida, o mesmo comando compara:

    uv run --project backend python -m evals.review evals/results/<arquivo>.json planilha.csv
"""

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from typing import Any

from evals.retrieval import DATASET, read_dataset

SAMPLE = 20
GOAL = 0.8
SUPPORTED = "tudo está nas anotações? (s/n)"
COMPLETE = "respondeu o esperado? (s/n)"

type Row = dict[str, Any]


def grades(answer: Row, expected_points: list[str]) -> tuple[bool, bool]:
    """As notas do avaliador reduzidas às duas perguntas da planilha."""
    verdict = answer["verdict"]
    supported = all(claim["supported"] for claim in verdict["claims"])
    if answer["category"] == "unanswerable":
        return supported, verdict["refused"]
    points = set(range(1, len(expected_points) + 1))
    return supported, points <= set(verdict["covered_points"])


def _choose(answers: list[Row], points: dict[str, list[str]]) -> list[Row]:
    """Inclui as que o avaliador reprovou: concordar só nos acertos não prova nada."""
    order = random.Random(0).sample(answers, len(answers))  # noqa: S311
    order.sort(key=lambda item: all(grades(item, points[item["id"]])))
    return sorted(order[:SAMPLE], key=lambda item: item["id"])


def write_sheet(
    path: Path, answers: list[Row], points: dict[str, list[str]], entries: dict[int, Row]
) -> None:
    rows = [
        {
            "id": item["id"],
            "pergunta": item["question"],
            "esperado": "; ".join(points[item["id"]]) or "dizer que não encontrou",
            "resposta": item["answer"],
            "anotações citadas": "\n\n".join(
                f"[#{i}] {entries[i]['entry_date']}: {entries[i]['text']}" for i in item["sources"]
            ),
            SUPPORTED: "",
            COMPLETE: "",
            "comentário": "",
        }
        for item in _choose(answers, points)
    ]
    # O Excel em português espera ponto e vírgula e a marca de UTF-8.
    with path.open("x", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, rows[0], delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def _read_sheet(path: Path) -> list[Row]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows: list[Row] = list(csv.DictReader(file, delimiter=";"))
    for row in rows:
        for column in (SUPPORTED, COMPLETE):
            row[column] = row[column].strip().lower()
            if row[column] not in ("s", "n"):
                sys.exit(f"Falta responder s ou n em {row['id']}: {column}")
    return rows


def compare(rows: list[Row], answers: dict[str, Row], points: dict[str, list[str]]) -> float:
    same = 0
    for row in rows:
        judged = grades(answers[row["id"]], points[row["id"]])
        for column, judge in zip((SUPPORTED, COMPLETE), judged, strict=True):
            if (row[column] == "s") == judge:
                same += 1
            else:
                print(
                    f"{row['id']}: {column} você {row[column]}, avaliador {'s' if judge else 'n'}"
                )
    return same / (2 * len(rows))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.review")
    parser.add_argument("result", type=Path)
    parser.add_argument("sheet", type=Path)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    options = parser.parse_args(argv)
    result = json.loads(options.result.read_text(encoding="utf-8"))
    answers = [item for item in result["answers"] if item["verdict"]]
    points = {
        item["id"]: item["expected_points"]
        for item in read_dataset("questions.json", options.dataset)
    }
    if not options.sheet.exists():
        entries = {item["id"]: item for item in read_dataset("entries.json", options.dataset)}
        write_sheet(options.sheet, answers, points, entries)
        print(f"Planilha criada em {options.sheet}.")
        return 0
    agreement = compare(_read_sheet(options.sheet), {item["id"]: item for item in answers}, points)
    print(f"concordância: {agreement:.1%} (meta: {GOAL:.0%})")
    return 0 if agreement >= GOAL else 1


if __name__ == "__main__":
    # O terminal do Windows nem sempre usa UTF-8.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main())
