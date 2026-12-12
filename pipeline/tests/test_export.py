import json

import pytest

from novelgraph.export import representative_quotes
from novelgraph.interactions import Interaction
from novelgraph.paths import OUT_DIR
from novelgraph.schema import BookOut, IndexOut

from .conftest import SLUGS

EXPECTED_PROTAGONIST = {
    "pride-and-prejudice": "Elizabeth Bennet",
    "great-expectations": "Pip",
    "little-women": "Jo March",
    "sherlock-holmes": "Sherlock Holmes",
}


@pytest.fixture(scope="module")
def outputs():
    return {s: BookOut.model_validate(json.loads((OUT_DIR / f"{s}.json").read_text())) for s in SLUGS}


def test_index_valid_and_complete():
    idx = IndexOut.model_validate(json.loads((OUT_DIR / "index.json").read_text()))
    # The five evaluated books come first; books added with `novelgraph add` may follow.
    assert [b.slug for b in idx.books][: len(SLUGS)] == SLUGS
    for b in idx.books:
        assert (OUT_DIR / b.file).exists()


@pytest.mark.parametrize("slug", SLUGS)
def test_book_json_consistency(outputs, books, slug):
    out = outputs[slug]
    n = len(books[slug].chapters)
    assert len(out.book.chapters) == n == len(out.chapters)
    ids = {c.id for c in out.characters}
    assert out.protagonist in ids
    for c in out.characters:
        assert len(c.mentions_by_chapter) == n
        assert sum(c.mentions_by_chapter) == c.mentions
        assert 1 <= c.first_chapter <= c.last_chapter <= n
        assert c.mentions_by_chapter[c.first_chapter - 1] > 0
    prev_nodes: set[str] = set()
    for ch in out.chapters:
        for graph in (ch.local, ch.cumulative):
            node_ids = {x.id for x in graph.nodes}
            assert node_ids <= ids
            assert [x.rank for x in graph.nodes] == list(range(1, len(graph.nodes) + 1))
            for e in graph.edges:
                assert e.source < e.target and {e.source, e.target} <= node_ids
                assert e.weight == pytest.approx(e.co_occurrence + out.book.dialogue_weight * e.spoke_to)
                assert -1 <= e.sentiment <= 1
        cum = {x.id for x in ch.cumulative.nodes}
        assert prev_nodes <= cum  # cumulative graphs only grow
        prev_nodes = cum
        assert set(ch.insights.new_characters) <= {x.id for x in ch.local.nodes}
    for r in out.relationships:
        assert len(r.quotes) <= 3
        for q in r.quotes:
            assert len(q.text.replace(" …", "").split()) <= 25


@pytest.mark.parametrize("slug", list(EXPECTED_PROTAGONIST))
def test_protagonist(outputs, slug):
    out = outputs[slug]
    names = {c.id: c.name for c in out.characters}
    assert names[out.protagonist] == EXPECTED_PROTAGONIST[slug]


def test_new_characters_appear_once(outputs):
    out = outputs["pride-and-prejudice"]
    seen = [c for ch in out.chapters for c in ch.insights.new_characters]
    assert len(seen) == len(set(seen)) == len(out.characters)


def test_representative_quotes_prefer_dialogue_and_spread():
    def i(t, ch, s, text):
        return Interaction(type=t, source="a", target="b", chapter=ch, sentence=ch, sentiment=s, snippet=text)

    items = [
        i("co_occurrence", 1, 0.9, "a very happy co-occurrence sentence"),
        i("spoke_to", 2, 0.1, "I said something to you here"),
        i("spoke_to", 2, -0.8, "I said something angry to you"),
        i("spoke_to", 5, 0.0, "ok"),  # too short
    ]
    qs = representative_quotes(items, k=2)
    # Strongest dialogue first, one quote per chapter while possible, returned chronologically.
    assert [(q.chapter, q.type) for q in qs] == [(1, "co_occurrence"), (2, "spoke_to")]
    assert qs[1].text == "I said something angry to you" and qs[1].speaker == "a"
