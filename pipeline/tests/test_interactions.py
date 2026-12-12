from novelgraph.coref import ResolvedMention
from novelgraph.dialogue import Utterance
from novelgraph.interactions import (
    BookInteractions,
    co_occurrences,
    dialogue_interactions,
    load,
    save,
    sentiment,
    snippet,
)
from novelgraph.models import Book, Chapter, Paragraph, Sentence


def _book(n: int) -> Book:
    sents = [Sentence(index=i, start=i * 10, end=i * 10 + 9, text=f"Sentence {i}.") for i in range(n)]
    para = Paragraph(index=0, start=0, end=n * 10, sentences=sents)
    ch = Chapter(index=1, heading="I", start=0, end=n * 10, paragraphs=[para])
    return Book(slug="t", title="T", author="A", gutenberg_id=1, source_sha1="x", chapters=[ch])


def _m(sentence, char):
    return ResolvedMention(
        sentence=sentence,
        start=sentence * 10,
        end=sentence * 10 + 1,
        character=char,
        kind="name",
        in_quote=False,
    )


def test_window_episode_counting():
    book = _book(10)
    # a and b mentioned in sentences 0,1,2 -> one episode; again at 8 -> second episode.
    ms = [_m(0, "a"), _m(1, "b"), _m(2, "a"), _m(2, "b"), _m(8, "a"), _m(8, "b")]
    out = co_occurrences(book, ms, window=3)
    assert [(i.source, i.target, i.sentence) for i in out] == [("a", "b", 1), ("a", "b", 8)]
    assert all(i.type == "co_occurrence" and -1 <= i.sentiment <= 1 for i in out)


def test_window_size_matters():
    book = _book(10)
    ms = [_m(0, "a"), _m(3, "b")]
    assert co_occurrences(book, ms, window=3) == []
    assert len(co_occurrences(book, ms, window=4)) == 1


def test_dialogue_interactions_need_speaker_and_addressee():
    us = [
        Utterance(
            chapter=1, paragraph=0, sentence=0, start=0, end=5, text="I love you", speaker="a", addressee="b"
        ),
        Utterance(chapter=1, paragraph=1, sentence=1, start=6, end=9, text="Hm", speaker="b"),
    ]
    out = dialogue_interactions(us)
    assert len(out) == 1 and out[0].type == "spoke_to" and out[0].sentiment > 0.3


def test_sentiment_and_snippet():
    assert sentiment("I hate this horrible day") < -0.5
    assert snippet(" ".join(["w"] * 30)).endswith("…")
    assert len(snippet(" ".join(["w"] * 30)).split()) == 26
    assert snippet("you do not know _all_. I _will_") == "you do not know all. I will"


def test_save_load_round_trip(tmp_path):
    bi = BookInteractions(
        slug="t",
        coref_backend="heuristic",
        window=3,
        mentions=[_m(0, "a")],
        utterances=[Utterance(chapter=1, paragraph=0, sentence=0, start=0, end=5, text="hi", speaker="a")],
        interactions=co_occurrences(_book(3), [_m(0, "a"), _m(1, "b")]),
    )
    path = save(bi, tmp_path / "t.json.gz")
    assert load("t", path) == bi
