from novelgraph.aliases import Character
from novelgraph.coref import ResolvedMention
from novelgraph.dialogue import (
    Relations,
    Utterance,
    _Mentions,
    attribute,
    attribute_by_verb,
    pronoun_tag,
    turn_taking,
    vocative,
)
from novelgraph.quotes import find_quotes

from .test_coref import _book


def _mentions(text, spans):
    """spans: list of (substring, occurrence, character, kind)."""
    out = []
    for sub, occ, char, kind in spans:
        pos = -1
        for _ in range(occ + 1):
            pos = text.index(sub, pos + 1)
        out.append(
            ResolvedMention(
                sentence=0, start=pos, end=pos + len(sub), character=char, kind=kind, in_quote=False
            )
        )
    return out


def test_inverted_and_normal_tags():
    text = "“Hello,” said Mrs. Bennet. “Yes.”"
    ms = _Mentions(_mentions(text, [("Mrs. Bennet", 0, "mrs", "name")]))
    assert attribute_by_verb(text, 0, find_quotes(text), ms, text) == "mrs"
    text2 = "“Hello,” she replied."
    ms2 = _Mentions(_mentions(text2, [("she", 0, "jane", "pronoun")]))
    assert attribute_by_verb(text2, 0, find_quotes(text2), ms2, text2) == "jane"


def test_tag_subject_named_inside_quote_is_rejected():
    text = "“Mrs. Long told me,” returned she."
    ms = _Mentions(_mentions(text, [("Mrs. Long", 0, "long", "name"), ("she", 0, "long", "pronoun")]))
    assert attribute_by_verb(text, 0, find_quotes(text), ms, text, exclude={"long"}) is None
    assert pronoun_tag(text, find_quotes(text), 0) == "female"


def test_relation_his_wife():
    chars = [
        Character(id="mr", name="Mr. Bennet", gender="male", aliases=["Mr. Bennet"], mentions=10),
        Character(id="mrs", name="Mrs. Bennet", gender="female", aliases=["Mrs. Bennet"], mentions=10),
    ]
    text = "“Do you?” cried his wife."
    ms = _Mentions(_mentions(text, [("his", 0, "mr", "pronoun")]))
    got = attribute_by_verb(text, 0, find_quotes(text), ms, text, relations=Relations(chars))
    assert got == "mrs"


def test_possessive_without_relation_is_not_speaker():
    text = "“Do you?” said her sister."
    ms = _Mentions(_mentions(text, [("her", 0, "jane", "pronoun")]))
    assert attribute_by_verb(text, 0, find_quotes(text), ms, text) is None


def test_vocative():
    text = "“My dear Mr. Bennet, have you heard?” “Bingley.”"
    ms = _Mentions(_mentions(text, [("Mr. Bennet", 0, "mr", "name"), ("Bingley", 0, "bing", "name")]))
    qs = find_quotes(text)
    assert vocative(qs[:1], text, ms, None) == "mr"
    assert vocative(qs[1:], text, ms, None) is None  # a bare answer is not an address


def _u(p, speaker=None, **kw):
    return Utterance(chapter=1, paragraph=p, sentence=p, start=p, end=p + 1, text="x", speaker=speaker, **kw)


def test_turn_taking_alternates():
    utts = [_u(0, "a"), _u(1, "b"), _u(2), _u(3), _u(4, "b")]
    turn_taking(utts, [[0, 1, 2, 3, 4]])
    assert [u.speaker for u in utts] == ["a", "b", "a", "b", "b"]
    assert utts[2].method == "turn"


def test_turn_taking_respects_vocative():
    utts = [_u(0, "a"), _u(1, "b"), _u(2, vocative="a")]
    turn_taking(utts, [[0, 1, 2]])
    assert utts[2].speaker is None


def test_attribute_end_to_end_with_reply_and_addressee():
    text = "“When is the ball, Lizzy?” asked Kitty.\n\n“To-morrow fortnight.”\n\n“Ay,” said Kitty."
    book = _book(text)
    ms = _mentions(
        text,
        [("Lizzy", 0, "eliza", "name"), ("Kitty", 0, "kitty", "name"), ("Kitty", 1, "kitty", "name")],
    )
    chars = [
        Character(id="eliza", name="Elizabeth", gender="female", aliases=["Lizzy"], mentions=1),
        Character(id="kitty", name="Kitty", gender="female", aliases=["Kitty"], mentions=2),
    ]
    utts = attribute(book, text, ms, chars)
    assert [(u.speaker, u.method) for u in utts] == [("kitty", "verb"), ("eliza", "reply"), ("kitty", "verb")]
    assert utts[0].addressee == "eliza" and utts[1].addressee == "kitty"
