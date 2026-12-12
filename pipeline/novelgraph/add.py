"""Add any Project Gutenberg book: download, detect chapter headings, register in books.yaml."""

from __future__ import annotations

import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from novelgraph.ingest import BOOKS_YAML, gutenberg_body, load_configs, normalize
from novelgraph.paths import RAW_DIR

GUTENBERG_URL = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt"
ROMAN = r"[IVXLC]+"
NUMBER_WORDS = (
    r"(?:ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE|TEN|ELEVEN|TWELVE|THIRTEEN|FOURTEEN|FIFTEEN|"
    r"SIXTEEN|SEVENTEEN|EIGHTEEN|NINETEEN|TWENTY|THIRTY|FORTY|FIFTY|SIXTY|SEVENTY|EIGHTY|NINETY)"
    r"(?:[- ](?:ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE))?"
)

# Candidate heading patterns, most specific first. Each must match a whole line.
HEADING_PATTERNS: list[tuple[str, str]] = [
    (rf"^[ \t]*(?:CHAPTER|Chapter) {ROMAN}\.?\]?[ \t]*$", "none"),
    (r"^[ \t]*(?:CHAPTER|Chapter) \d+\.?[ \t]*$", "none"),
    (rf"^CHAPTER {NUMBER_WORDS}\.?\s*$", "next_line"),
    (rf"^CHAPTER {ROMAN}\.?\s+\S.*$", "heading"),
    (rf"^Chapter {ROMAN}\.?\s+\S.*$", "heading"),
    (r"^CHAPTER \d+\.?\s+\S.*$", "heading"),
    (rf"^{ROMAN}\.\s+[A-Z][A-Z’'\- ]+\s*$", "heading"),
    (rf"^{ROMAN}\.?\s*$", "none"),
]


@dataclass
class Detected:
    slug: str
    title: str
    author: str
    heading: str
    title_from: str
    chapters: int


def slugify(title: str) -> str:
    title = re.split(r"[;:]", title)[0]  # "Frankenstein; or, The Modern Prometheus" -> "Frankenstein"
    s = re.sub(r"^(the|a|an)\s+", "", title.strip(), flags=re.I) if len(title.split()) > 3 else title
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:48].strip("-") or "book"


def header_field(text: str, name: str) -> str | None:
    m = re.search(rf"^{name}:[ \t]*(.+(?:\n[ \t]{{2,}}.+)*)$", text[:5000], re.M)
    return " ".join(m.group(1).split()) if m else None


def _isolated(text: str, m: re.Match[str]) -> bool:
    """A heading line in the body is surrounded by blank lines (table-of-contents lines are not)."""
    before = text[max(0, m.start() - 2) : m.start()]
    after = text[m.end() : m.end() + 2]
    return before.endswith("\n\n") or after.startswith("\n\n") or after.startswith("\n")


def _in_toc_run(hits: list[re.Match[str]], i: int) -> bool:
    """Table-of-contents lines sit a single newline away from the previous or next hit."""
    near_next = i + 1 < len(hits) and hits[i + 1].start() - hits[i].end() < 3
    near_prev = i > 0 and hits[i].start() - hits[i - 1].end() < 3
    return near_next or near_prev


def detect_heading(text: str) -> tuple[str, str, int]:
    """Pick the heading pattern that yields the most body chapters (>= 3), ignoring TOC lines.

    Returns (regex, title_from, chapter count). Raises ValueError if nothing plausible matches.
    """
    start, end = gutenberg_body(text)
    best: tuple[int, str, str] | None = None
    for pattern, title_from in HEADING_PATTERNS:
        rx = re.compile(pattern, re.M)
        hits = [m for m in rx.finditer(text, start, end) if _isolated(text, m)]

        body = [m for i, m in enumerate(hits) if not _in_toc_run(hits, i)]
        if len(body) >= 3 and (best is None or len(body) > best[0]):
            best = (len(body), pattern, title_from)
    if best is None:
        raise ValueError("could not find chapter headings; add a rule to books.yaml by hand")
    return best[1], best[2], best[0]


def detect(text: str, slug: str | None = None) -> Detected:
    text = normalize(text)
    title = header_field(text, "Title") or "Untitled"
    author = header_field(text, "Author") or "Unknown"
    heading, title_from, n = detect_heading(text)
    return Detected(slug or slugify(title), title, author, heading, title_from, n)


def download(gutenberg_id: int, opener: Callable[[str], bytes] | None = None) -> str:
    url = GUTENBERG_URL.format(id=gutenberg_id)
    if opener is None:

        def opener(u: str) -> bytes:
            req = urllib.request.Request(
                u, headers={"User-Agent": "novelgraph (https://github.com/HemangDulange/novelgraph)"}
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()

    return opener(url).decode("utf-8-sig")


def yaml_entry(d: Detected, gutenberg_id: int) -> str:
    def q(s: str) -> str:
        return "'" + s.replace("'", "''") + "'"

    return (
        f"{d.slug}:\n"
        f"  title: {q(d.title)}\n"
        f"  author: {q(d.author)}\n"
        f"  gutenberg_id: {gutenberg_id}\n"
        f"  heading: {q(d.heading)}\n"
        f"  title_from: {d.title_from}\n"
    )


def add_book(
    gutenberg_id: int,
    slug: str | None = None,
    opener: Callable[[str], bytes] | None = None,
    raw_dir: Path = RAW_DIR,
    books_yaml: Path = BOOKS_YAML,
) -> Detected:
    """Download a Gutenberg text into data/raw/<slug>.txt and register it in books.yaml."""
    raw = download(gutenberg_id, opener)
    d = detect(raw, slug)
    if d.slug in load_configs(books_yaml):
        raise ValueError(f"'{d.slug}' is already in {books_yaml.name}; pass --slug to choose another name")
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"{d.slug}.txt").write_text(raw, encoding="utf-8")
    with books_yaml.open("a", encoding="utf-8") as fh:
        fh.write("\n" + yaml_entry(d, gutenberg_id))
    return d
