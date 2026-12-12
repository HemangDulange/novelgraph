from __future__ import annotations

import re

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from novelgraph import ingest as ing

from .conftest import SLUGS

EXPECTED_CHAPTERS = {
    "pride-and-prejudice": 61,
    "dracula": 27,
    "great-expectations": 59,
    "little-women": 47,
    "sherlock-holmes": 12,
}

LICENSE_MARKERS = [
    "Project Gutenberg",
    "PROJECT GUTENBERG",
    "gutenberg.org",
    "*** START OF",
    "*** END OF",
    "Gutenberg Literary Archive",
    "electronic works",
]


def test_all_books_configured():
    assert set(SLUGS) <= set(ing.load_configs())  # extra books may be added with `novelgraph add`


@pytest.mark.parametrize("slug", SLUGS)
def test_chapter_counts(books, slug):
    assert len(books[slug].chapters) == EXPECTED_CHAPTERS[slug]


@pytest.mark.parametrize("slug", SLUGS)
def test_no_license_text(books, sources, slug):
    book, src = books[slug], sources[slug]
    body_start, body_end = ing.gutenberg_body(src)
    for ch in book.chapters:
        assert body_start <= ch.start <= ch.end <= body_end
        for p in ch.paragraphs:
            for m in LICENSE_MARKERS:
                assert m not in src[p.start : p.end], (slug, ch.index, m)


@pytest.mark.parametrize("slug", SLUGS)
def test_offsets_round_trip(books, sources, slug):
    book, src = books[slug], sources[slug]
    prev_end = -1
    expected_index = 0
    for ch in book.chapters:
        for p in ch.paragraphs:
            assert ch.start <= p.start < p.end <= ch.end
            for s in p.sentences:
                assert src[s.start : s.end] == s.text
                assert p.start <= s.start < s.end <= p.end
                assert s.start >= prev_end
                assert s.index == expected_index
                prev_end = s.end
                expected_index += 1
    assert book.source_sha1


@pytest.mark.parametrize("slug", SLUGS)
def test_no_headings_or_illustrations_in_paragraphs(books, slug):
    cfg = ing.get_config(slug)
    heading = re.compile(cfg.heading, re.M)
    for ch in books[slug].chapters:
        for p in ch.paragraphs:
            text = " ".join(s.text for s in p.sentences)
            assert "[Illustration" not in text
            assert not heading.fullmatch(text)


def test_first_sentences(books):
    pp = books["pride-and-prejudice"].chapters[0].sentences[0].text
    assert pp.startswith("It is a truth universally acknowledged")
    assert books["little-women"].chapters[0].title == "PLAYING PILGRIMS"
    assert books["sherlock-holmes"].chapters[0].title == "A Scandal In Bohemia"
    assert books["dracula"].chapters[-1].sentences[-1].text == "JONATHAN HARKER."
    assert books["great-expectations"].chapters[-1].sentences[-1].text.endswith("from her.")


def test_stats(books):
    st_ = ing.stats(books["pride-and-prejudice"])
    assert st_.chapters == 61
    assert 115_000 < st_.words < 130_000
    assert st_.sentences > 4000


def test_normalize():
    assert ing.normalize("﻿a\r\nb\rc\n") == "a\nb\nc\n"


def test_gutenberg_body():
    text = (
        "head\n*** START OF THE PROJECT GUTENBERG EBOOK X ***\n"
        "body\n*** END OF THE PROJECT GUTENBERG EBOOK X ***\nlic"
    )
    a, b = ing.gutenberg_body(text)
    assert text[a:b].strip() == "body"


def test_gutenberg_body_without_markers():
    assert ing.gutenberg_body("plain") == (0, 5)


def test_illustration_spans_nested_and_multiparagraph():
    text = "A.\n\n[Illustration: x\n\n[_Copyright_]]\n\nB.\n\n[Illustration]\n\nC."
    spans = ing.illustration_spans(text, 0, len(text))
    assert [text[a:b] for a, b in spans] == ["[Illustration: x\n\n[_Copyright_]]", "[Illustration]"]
    paras = ing.paragraph_spans(text, 0, len(text), skip=spans)
    assert [text[a:b] for a, b in paras] == ["A.", "B.", "C."]


def test_drop_paragraphs():
    text = "I.\n\nStory text.\n\nII.\n\nMore."
    paras = ing.paragraph_spans(text, 0, len(text), drop=[re.compile(r"^[IVX]+\.$")])
    assert [text[a:b] for a, b in paras] == ["Story text.", "More."]


def test_split_chapters_title_modes():
    cfg = ing.BookConfig(
        slug="t", title="T", author="A", gutenberg_id=1, heading=r"^CHAPTER [IVX]+$", title_from="next_line"
    )
    text = "front\n\nCHAPTER I\n\nTHE START\n\nHello there.\n\nCHAPTER II\nNEXT\n\nBye."
    chs = ing.split_chapters(text, cfg)
    assert [c.title for c in chs] == ["THE START", "NEXT"]
    assert text[chs[0].start : chs[0].end].strip() == "Hello there."


def test_table_of_contents_headings_are_skipped():
    cfg = ing.BookConfig(slug="t", title="T", author="A", gutenberg_id=1, heading=r"^ ?Chapter \d+$")
    text = "Contents\n\n Chapter 1\n Chapter 2\n\n\nChapter 1\n\nOne.\n\nChapter 2\n\nTwo."
    chs = ing.split_chapters(text, cfg)
    assert [text[c.start : c.end].strip() for c in chs] == ["One.", "Two."]


def test_end_marker_only_after_last_heading():
    cfg = ing.BookConfig(
        slug="t", title="T", author="A", gutenberg_id=1, heading=r"^CHAPTER [IVX]+$", end=r"^PRINTER"
    )
    text = "PRINTER\n\nCHAPTER I\n\nText.\n\nCHAPTER II\n\nEnd text.\n\nPRINTER ads"
    chs = ing.split_chapters(text, cfg)
    assert len(chs) == 2
    assert "PRINTER" not in text[chs[1].start : chs[1].end]


paragraph_text = st.lists(
    st.text(alphabet=st.characters(whitelist_categories=("L", "N", "P")), min_size=1, max_size=30),
    min_size=1,
    max_size=8,
)


@given(paragraph_text, st.sampled_from(["\n\n", "\n  \n", "\n\n\n\n"]))
def test_paragraph_spans_round_trip(paras, sep):
    text = "  " + sep.join(paras) + "\n"
    spans = ing.paragraph_spans(text, 0, len(text))
    assert [text[a:b] for a, b in spans] == [p.strip() for p in paras if p.strip()]


@settings(deadline=None, max_examples=50)
@given(st.text(max_size=200))
def test_split_sentences_spans_are_inside_text(text):
    (spans,) = ing.split_sentences([text])
    last = 0
    for a, b in spans:
        assert last <= a < b <= len(text)
        assert text[a:b] == text[a:b].strip()
        last = b
