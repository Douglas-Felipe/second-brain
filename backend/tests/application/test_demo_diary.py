from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import text

from second_brain.application.archive import ImportRefused
from second_brain.application.demo import DemoDiary, read_notes

NOTES = """Atualizado em: 2026-12-27

Comentário que não vira anotação.

## Primeira
Texto um.

## Segunda
Texto dois.
"""
ROWS = text("SELECT id, text, entry_date FROM entries ORDER BY id DESC")


@pytest.fixture
def demo(unit_of_work):
    return DemoDiary(unit_of_work, demo_mode=True)


def test_notes_keep_the_file_order_on_screen(session, demo):
    assert demo.load(NOTES) == 2
    day = date(2026, 12, 27)
    assert session.execute(ROWS).all() == [
        (2, "Primeira\n\nTexto um.", day),
        (1, "Segunda\n\nTexto dois.", day),
    ]


def test_loading_again_replaces_notes_and_conversations(session, demo, unit_of_work):
    demo.load(NOTES)
    with unit_of_work() as work:
        work.conversations.start()
    assert demo.load(NOTES.split("## Segunda")[0]) == 1
    assert [row.text for row in session.execute(ROWS)] == ["Primeira\n\nTexto um."]
    assert session.scalar(text("SELECT count(*) FROM conversations")) == 0


def test_seed_requires_demo_mode(session, unit_of_work):
    with pytest.raises(ImportRefused, match="DEMO_MODE"):
        DemoDiary(unit_of_work, demo_mode=False).load(NOTES)
    assert session.scalar(text("SELECT count(*) FROM entries")) == 0


def test_seed_never_replaces_an_entry_someone_wrote(session, demo, add_entry):
    demo.load(NOTES)
    add_entry("anotação de verdade", date(2026, 12, 27))
    with pytest.raises(ImportRefused, match="outras anotações"):
        demo.load(NOTES)
    assert session.scalar(text("SELECT count(*) FROM entries")) == 3


@pytest.mark.parametrize("content", ["", "## Sem data\nTexto", "Atualizado em: 2026-12-27\n"])
def test_invalid_notes_are_refused(content):
    with pytest.raises(ImportRefused):
        read_notes(content)


def test_published_notes_fit_in_one_chunk():
    path = Path(__file__).parents[3] / "demo" / "projeto.md"
    notes = read_notes(path.read_text(encoding="utf-8"))
    assert len(notes) >= 30
    assert [note.text[:40] for note in notes if len(note.text) > 1200] == []
