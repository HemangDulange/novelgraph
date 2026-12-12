from novelgraph.aliases import Character
from novelgraph.cast import Cast, CharacterMention
from novelgraph.coref import (
    Cluster,
    _SpanSet,
    chunk_paragraphs,
    heuristic_pronouns,
    map_clusters,
    resolve_name,
)
from novelgraph.models import Book, Chapter, Paragraph, Sentence


def _book(text: str) -> Book:
    paras, pos = [], 0
    for i, chunk in enumerate(text.split("\n\n")):
        start = text.index(chunk, pos)
        end = start + len(chunk)
        pos = end
        sents = [Sentence(index=i, start=start, end=end, text=chunk)]
        paras.append(Paragraph(index=i, start=start, end=end, sentences=sents))
    ch = Chapter(index=1, heading="I", start=0, end=len(text), paragraphs=paras)
    return Book(slug="t", title="T", author="A", gutenberg_id=1, source_sha1="x", chapters=[ch])


def _cast(text: str, names: dict[str, tuple[str, str]]) -> Cast:
    """names: surface -> (character id, gender)."""
    chars = {}
    mentions = []
    for surface, (cid, g) in names.items():
        chars.setdefault(cid, Character(id=cid, name=surface, gender=g, aliases=[surface], mentions=0))
        start = 0
        while (i := text.find(surface, start)) != -1:
            mentions.append(
                CharacterMention(sentence=0, start=i, end=i + len(surface), surface=surface, character=cid)
            )
            start = i + 1
    return Cast(
        slug="t", characters=list(chars.values()), mentions=mentions, unresolved=[], dropped_places=[]
    )


TEXT = "Elizabeth met Mr. Darcy. She smiled and he frowned at her."


def test_heuristic_nearest_preceding_same_gender():
    book = _book(TEXT)
    cast = _cast(TEXT, {"Elizabeth": ("eliza", "female"), "Mr. Darcy": ("darcy", "male")})
    res = {TEXT[a:b] + f"@{a}": c for (a, b), c in heuristic_pronouns(book, cast, TEXT)}
    assert res == {"She@25": "eliza", "he@40": "darcy", "her@54": "eliza"}


def test_heuristic_stays_within_paragraph():
    text = "Elizabeth sat.\n\nShe left."
    book = _book(text)
    cast = _cast(text, {"Elizabeth": ("eliza", "female")})
    assert heuristic_pronouns(book, cast, text) == []


def test_map_clusters_nearest_named_and_gender():
    cast = _cast(TEXT, {"Elizabeth": ("eliza", "female"), "Mr. Darcy": ("darcy", "male")})
    # One merged cluster with both names: each pronoun takes the nearest gender-compatible name.
    cl = Cluster(spans=[(0, 9), (14, 23), (25, 28), (40, 42), (54, 57)])
    res = dict(map_clusters([cl], cast, TEXT))
    assert res[(25, 28)] == "eliza"  # "She": nearest preceding female
    assert res[(40, 42)] == "darcy"
    assert res[(54, 57)] == "eliza"


def test_map_clusters_ignores_quote_only_anchor_for_narration():
    text = "“Mrs. Long told me,” said his lady."
    cast = _cast(text, {"Mrs. Long": ("long", "female")})
    quotes = _SpanSet([(0, 20)])
    cl = Cluster(spans=[(1, 10), (26, 34)])  # "Mrs. Long" (in quote), "his lady" (narration)
    assert map_clusters([cl], cast, text, quotes) == []


def test_chunk_paragraphs_respects_word_limit():
    text = "\n\n".join(["one two three"] * 5)
    book = _book(text)
    chunks = chunk_paragraphs(book.chapters[0], max_words=6)
    assert len(chunks) == 3
    assert chunks[0][0] == 0 and chunks[-1][1] == len(text)


def test_resolve_name_variants():
    cast = _cast("Dr. Seward Mina", {"Dr. Seward": ("seward", "male"), "Mina": ("mina", "female")})
    assert resolve_name("Dr. Seward", cast) == "seward"
    assert resolve_name("SEWARD", cast) == "seward"  # all-caps header, surname only
    assert resolve_name("Miss Mina Murray", cast) == "mina"  # first name fallback
    assert resolve_name("Quincey", cast) is None
