import pytest

from novelgraph import add as add_mod
from novelgraph.ingest import load_configs

SAMPLE = """The Project Gutenberg eBook of The Tiny Tale

Title: The Tiny Tale

Author: Ann Writer

*** START OF THE PROJECT GUTENBERG EBOOK THE TINY TALE ***

CONTENTS

CHAPTER I.
CHAPTER II.
CHAPTER III.


CHAPTER I.

Mary walked in. "Hello," said Mary.

CHAPTER II.

Tom answered her.

CHAPTER III.

They left.

*** END OF THE PROJECT GUTENBERG EBOOK THE TINY TALE ***
license text
"""


def test_header_fields_and_slug():
    assert add_mod.header_field(SAMPLE, "Title") == "The Tiny Tale"
    assert add_mod.header_field(SAMPLE, "Author") == "Ann Writer"
    assert add_mod.slugify("The Tiny Tale") == "the-tiny-tale"
    assert add_mod.slugify("The Adventures of Sherlock Holmes") == "adventures-of-sherlock-holmes"
    assert add_mod.slugify("Frankenstein; or, The Modern Prometheus") == "frankenstein"


def test_detect_ignores_table_of_contents():
    d = add_mod.detect(SAMPLE)
    assert d.chapters == 3 and d.title_from == "none"
    assert d.slug == "the-tiny-tale"


def test_detect_fails_without_headings():
    text = (
        "*** START OF THE PROJECT GUTENBERG EBOOK X ***\nno chapters here\n"
        "*** END OF THE PROJECT GUTENBERG EBOOK X ***"
    )
    with pytest.raises(ValueError):
        add_mod.detect_heading(text)


@pytest.mark.parametrize(
    "slug,expected",
    [
        ("dracula", 27),
        ("pride-and-prejudice", 61),
        ("great-expectations", 59),
        ("little-women", 47),
        ("sherlock-holmes", 12),
    ],
)
def test_detect_recovers_known_books(sources, slug, expected):
    assert add_mod.detect(sources[slug]).chapters == expected


def test_add_book_writes_raw_and_config(tmp_path):
    books = tmp_path / "books.yaml"
    books.write_text("existing:\n  title: X\n  author: Y\n  gutenberg_id: 1\n  heading: '^CHAPTER$'\n")
    seen = []

    def opener(url):
        seen.append(url)
        return SAMPLE.encode("utf-8")

    add_mod.add_book(99, opener=opener, raw_dir=tmp_path / "raw", books_yaml=books)
    assert seen == ["https://www.gutenberg.org/cache/epub/99/pg99.txt"]
    assert (tmp_path / "raw" / "the-tiny-tale.txt").read_text().startswith("The Project Gutenberg")
    cfg = load_configs(books)["the-tiny-tale"]
    assert cfg.title == "The Tiny Tale" and cfg.gutenberg_id == 99 and cfg.title_from == "none"
    with pytest.raises(ValueError, match="already"):
        add_mod.add_book(99, opener=opener, raw_dir=tmp_path / "raw", books_yaml=books)
