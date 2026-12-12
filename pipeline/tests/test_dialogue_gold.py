import pytest

from novelgraph import interactions as inter
from novelgraph.cast import build_cast
from novelgraph.evaluate import load_dialogue_gold, score_dialogue
from novelgraph.ingest import ingest, load_source
from novelgraph.paths import GOLD_DIR
from novelgraph.quotes import find_quotes

from .conftest import SLUGS

GOLD_FILES = ["dialogue_pp.yaml", "dialogue_lw_heldout.yaml"]


@pytest.mark.parametrize("fname", GOLD_FILES)
def test_dialogue_gold_matches_text(fname):
    gold = load_dialogue_gold(GOLD_DIR / fname)
    book, src = ingest(gold.book), load_source(gold.book)
    names = {c.name for c in build_cast(gold.book).characters}
    for g in gold.utterances:
        p = book.chapters[g.chapter - 1].paragraphs[g.paragraph]
        quotes = find_quotes(src[p.start : p.end], p.start)
        assert quotes, (g.chapter, g.paragraph)
        first = " ".join(src[quotes[0][0] : quotes[0][1]].strip("“”").split())
        assert first.startswith(g.quote), (g.chapter, g.paragraph, g.quote)
        assert g.speaker in names
        assert g.addressee is None or g.addressee in names
    assert len(gold.utterances) >= (60 if fname == "dialogue_pp.yaml" else 25)


def test_heuristic_backend_end_to_end():
    """The fallback must work without fastcoref and still attribute most P&P dialogue."""
    cast = build_cast("pride-and-prejudice")
    bi = inter.build_interactions("pride-and-prejudice", cast, {"coref.backend": "heuristic"})
    assert bi.coref_backend == "heuristic"
    gold = load_dialogue_gold(GOLD_DIR / "dialogue_pp.yaml")
    s = score_dialogue(bi.utterances, gold, cast.characters)
    assert s.accuracy >= 0.75
    assert {i.type for i in bi.interactions} == {"co_occurrence", "spoke_to"}


@pytest.mark.parametrize("slug", SLUGS)
def test_committed_interim_files(slug):
    bi = inter.load(slug)
    ids = {c.id for c in build_cast(slug).characters}
    assert bi.coref_backend == "fastcoref"
    assert bi.interactions and bi.mentions and bi.utterances
    for i in bi.interactions:
        assert i.source in ids and i.target in ids and i.source != i.target
        assert -1 <= i.sentiment <= 1
        assert len(i.snippet.split()) <= 26
    assert all(m.character in ids for m in bi.mentions)
