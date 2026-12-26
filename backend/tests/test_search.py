from datetime import date

import pytest
from sqlalchemy import select

from second_brain.models import LlmUsage
from second_brain.processing import process_entry
from second_brain.search import search


@pytest.fixture
def index(deps, add_entry):
    def index(text, entry_date=date(2026, 3, 12)):
        entry = add_entry(text, entry_date)
        process_entry(entry.id, deps)
        return entry.id

    return index


@pytest.fixture
def run(deps):
    def run(query, **options):
        with deps.session_factory() as session:
            return search(session, deps.embedder, deps.meter, query, **options)

    return run


def ids(result):
    return [hit.entry_id for hit in result.hits]


@pytest.mark.parametrize("query", ["memória", "memoria", "MEMÓRIA"])
def test_text_search_ignores_accents_and_case(index, run, query):
    memory = index("Li sobre memória de longo prazo")
    index("Corri no parque")
    assert ids(run(query, mode="text")) == [memory]


def test_question_matches_without_all_words(index, run):
    entry = index("Configurei o pgvector no banco")
    assert ids(run("o que eu anotei sobre pgvector ontem?", mode="text")) == [entry]


def test_embedding_failure_returns_partial_text_results(index, run, embedder):
    entry = index("Configurei o pgvector")
    embedder.failing = True
    result = run("pgvector")
    assert result.partial is True
    assert ids(result) == [entry]


def test_vector_search_finds_what_text_search_misses(index, run, embedder):
    entry = index("felino dorme")
    index("reunião de orçamento")
    original = embedder.vector
    embedder.vector = lambda text: original(text.replace("gato", "felino"))
    assert ids(run("gato", mode="text")) == []
    result = run("gato")
    assert ids(result)[0] == entry
    assert result.partial is False


def test_result_in_both_lists_ranks_first(index, run, embedder):
    text_only = index("postgres postgres postgres")
    both = index("postgres índice")
    vector_only = index("índice outro")
    original = embedder.vector
    embedder.vector = lambda text: original("índice" if text == "postgres" else text)
    result = run("postgres", min_similarity=0.1)
    assert ids(result)[0] == both
    assert set(ids(result)) == {text_only, both, vector_only}


def test_other_embedding_model_is_never_compared(index, run, embedder):
    embedder.model = "fake:old"
    index("felino dorme")
    embedder.model = "fake:hash"
    result = run("felino", mode="vector")
    assert ids(result) == []
    assert result.partial is True


def test_period_filter_includes_both_ends(index, run):
    entries = {day: index("postgres", date(2026, 3, day)) for day in (9, 10, 15, 16)}
    result = run("postgres", start=date(2026, 3, 10), end=date(2026, 3, 15))
    assert sorted(ids(result)) == [entries[10], entries[15]]


def test_low_similarity_is_dropped(index, run):
    index("reunião de orçamento")
    assert ids(run("gato", mode="vector", min_similarity=0.1)) == []


@pytest.mark.parametrize(
    "query", ["o que é de para", "?!", "'; DROP TABLE entries; --", "a & | ! b"]
)
def test_odd_queries_do_not_fail(index, run, query):
    index("postgres")
    run(query)


def test_limit_and_hit_contents(index, run):
    for number in range(10):
        index(f"postgres anotação {number}")
    result = run("postgres")
    assert len(result.hits) == 8
    hit = result.hits[0]
    assert hit.entry_date == date(2026, 3, 12)
    assert hit.text.startswith("postgres anotação")
    assert hit.score > 0


def test_query_cost_is_recorded(run, session_factory):
    run("postgres")
    with session_factory() as session:
        usage = session.scalars(select(LlmUsage)).one()
        assert (usage.operation, usage.outcome) == ("embed_query", "ok")


def test_entry_not_indexed_yet_makes_the_search_partial(run, index, add_entry):
    index("pgvector pronto")
    assert not run("pgvector").partial
    add_entry("pgvector pendente", date(2026, 5, 1))
    assert run("pgvector").partial
    assert run("pgvector", mode="text").partial
    assert not run("pgvector", end=date(2026, 4, 30)).partial


def test_no_transaction_is_open_while_the_provider_answers(index, deps, embedder):
    index("pgvector")
    open_transactions = []
    with deps.session_factory() as session:
        embedder.before_return = lambda: open_transactions.append(session.in_transaction())
        search(session, deps.embedder, deps.meter, "pgvector")
    assert open_transactions == [False]
