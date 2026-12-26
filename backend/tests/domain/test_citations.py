import pytest

from second_brain.domain.citations import CitationFilter


def test_citation_split_between_chunks_is_checked():
    f = CitationFilter({7})
    out = f.feed("Estudei RAG [#") + f.feed("7] e SQL [#9") + f.feed("9].") + f.finish()
    assert out == "Estudei RAG [#7] e SQL ."
    assert f.cited == {7}


def test_unfinished_bracket_is_not_lost():
    f = CitationFilter(set())
    assert f.feed("lista [a") + f.finish() == "lista [a"


def test_every_split_gives_the_same_result():
    text = "A [#7], B [#99] [x] C [#7, #8] D [#7"
    for size in range(1, len(text)):
        f = CitationFilter({7, 8})
        pieces = [text[start : start + size] for start in range(0, len(text), size)]
        out = "".join(f.feed(piece) for piece in pieces) + f.finish()
        assert out == "A [#7], B  [x] C [#7][#8] D "


@pytest.mark.parametrize("text", ["[" * 500, "[#" + "1" * 500])
def test_odd_brackets_do_not_hold_text_forever(text):
    f = CitationFilter(set())
    assert len(f.feed(text)) > 300


def test_plain_text_is_sent_immediately():
    assert CitationFilter(set()).feed("olá mundo") == "olá mundo"
