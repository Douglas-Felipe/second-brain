from second_brain.domain.chunking import split_text


def words(count):
    return " ".join(f"palavra{index}" for index in range(count))


def test_short_text_is_one_chunk():
    assert split_text("Estudei RAG.") == ["Estudei RAG."]


def test_chunks_respect_limit_and_keep_every_word():
    text = words(800)
    chunks = split_text(text, max_chars=1200, overlap_chars=150)
    assert len(chunks) > 1
    assert all(len(chunk) <= 1200 for chunk in chunks)
    assert {word for chunk in chunks for word in chunk.split()} == set(text.split())


def test_prefers_paragraph_then_sentence():
    first, second = "a " * 40, "b " * 40
    assert split_text(f"{first.strip()}\n\n{second.strip()}", 120, 0)[0] == first.strip()
    sentences = f"{'x' * 60}. {'y' * 30} {'z' * 60}"
    assert split_text(sentences, 100, 0)[0] == "x" * 60 + "."


def test_word_longer_than_limit_is_cut_without_loss():
    text = "".join(chr(97 + index % 26) for index in range(3000))
    chunks = split_text(text, max_chars=1000, overlap_chars=0)
    assert "".join(chunks) == text
    assert all(len(chunk) <= 1000 for chunk in chunks)


def test_long_word_with_overlap_terminates():
    chunks = split_text("a" * 5000, max_chars=1200, overlap_chars=150)
    assert 5 <= len(chunks) <= 6


def test_overlap_repeats_the_end_of_the_previous_chunk():
    first, second = split_text(words(150), max_chars=1200, overlap_chars=150)[:2]
    assert second.split()[0] in first.split()
