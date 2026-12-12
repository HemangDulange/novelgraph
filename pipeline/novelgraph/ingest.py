"""Ingest: Gutenberg stripping, chapter splitting, paragraph and sentence splitting."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from novelgraph.models import Book, BookStats, Chapter, Paragraph, Sentence
from novelgraph.paths import CACHE_DIR, RAW_DIR

BOOKS_YAML = Path(__file__).with_name("books.yaml")

START_RE = re.compile(r"^\*\*\* ?START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*$", re.M)
END_RE = re.compile(r"^\*\*\* ?END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK.*$", re.M)
PARA_RE = re.compile(r"\n[ \t]*\n")
WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)*")


@dataclass(frozen=True)
class BookConfig:
    slug: str
    title: str
    author: str
    gutenberg_id: int
    heading: str
    title_from: str = "none"
    end: str | None = None
    drop_paragraphs: tuple[str, ...] = ()
    narrator: str | None = None  # surface form of a fixed first-person narrator
    narrator_headers: tuple[str, ...] = ()  # regexes with a (?P<name>...) group


def load_configs(path: Path = BOOKS_YAML) -> dict[str, BookConfig]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = {}
    for slug, cfg in raw.items():
        cfg = dict(cfg)
        cfg["drop_paragraphs"] = tuple(cfg.get("drop_paragraphs") or ())
        cfg["narrator_headers"] = tuple(cfg.get("narrator_headers") or ())
        out[slug] = BookConfig(slug=slug, **cfg)
    return out


def get_config(slug: str) -> BookConfig:
    configs = load_configs()
    if slug not in configs:
        raise KeyError(f"Unknown book '{slug}'. Known: {', '.join(sorted(configs))}")
    return configs[slug]


def normalize(text: str) -> str:
    """Canonical source text: no BOM, LF newlines. Offsets refer to this."""
    return text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")


def load_source(slug: str, raw_dir: Path = RAW_DIR) -> str:
    return normalize((raw_dir / f"{slug}.txt").read_text(encoding="utf-8"))


def gutenberg_body(text: str) -> tuple[int, int]:
    """Return (start, end) of the text between the Gutenberg START and END markers."""
    s = START_RE.search(text)
    e = END_RE.search(text)
    start = s.end() if s else 0
    end = e.start() if e else len(text)
    if end < start:
        raise ValueError("Gutenberg END marker precedes START marker")
    return start, end


def illustration_spans(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Spans of ``[Illustration ...]`` blocks, bracket-balanced, possibly multi-paragraph."""
    spans = []
    i = text.find("[Illustration", start, end)
    while i != -1:
        depth = 0
        j = i
        while j < end:
            if text[j] == "[":
                depth += 1
            elif text[j] == "]":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        spans.append((i, min(j + 1, end)))
        i = text.find("[Illustration", j + 1, end)
    return spans


def _overlaps(a: int, b: int, spans: list[tuple[int, int]]) -> bool:
    return any(a < e and s < b for s, e in spans)


def _strip_span(text: str, a: int, b: int) -> tuple[int, int]:
    while a < b and text[a].isspace():
        a += 1
    while b > a and text[b - 1].isspace():
        b -= 1
    return a, b


def paragraph_spans(
    text: str, start: int, end: int, drop: Iterable[re.Pattern[str]] = (), skip=()
) -> list[tuple[int, int]]:
    """Blank-line separated paragraphs in ``text[start:end]`` as stripped spans."""
    out = []
    pos = start
    bounds = [(m.start(), m.end()) for m in PARA_RE.finditer(text, start, end)]
    bounds.append((end, end))
    for bs, be in bounds:
        a, b = _strip_span(text, pos, bs)
        pos = be
        if a >= b or _overlaps(a, b, skip):
            continue
        chunk = text[a:b]
        if any(p.search(chunk) for p in drop):
            continue
        out.append((a, b))
    return out


@dataclass
class RawChapter:
    heading: str
    title: str | None
    start: int  # start of chapter content (after heading/title)
    end: int
    heading_start: int


def split_chapters(text: str, cfg: BookConfig) -> list[RawChapter]:
    body_start, body_end = gutenberg_body(text)
    heads = list(re.compile(cfg.heading, re.M).finditer(text, body_start, body_end))
    # Drop table-of-contents runs: headings a single newline away from a neighbouring heading.
    heads = [
        m
        for i, m in enumerate(heads)
        if not (
            (i + 1 < len(heads) and heads[i + 1].start() - m.end() < 3)
            or (i > 0 and m.start() - heads[i - 1].end() < 3)
        )
    ]
    if cfg.end and heads:
        # The end marker is searched for only after the last heading, so a
        # colophon also printed in the front matter cannot truncate the book.
        m = re.compile(cfg.end, re.M).search(text, heads[-1].end(), body_end)
        if m:
            body_end = m.start()
    chapters = []
    for k, m in enumerate(heads):
        content_start = m.end()
        heading = m.group(0).strip().rstrip("]").strip()
        title = None
        if cfg.title_from == "heading":
            title = re.sub(r"^[IVXLC]+\.\s*", "", heading).strip().title() or None
        elif cfg.title_from == "next_line":
            nl = re.compile(r"\S[^\n]*").search(text, content_start, body_end)
            if nl:
                title = nl.group(0).strip()
                content_start = nl.end()
        end = heads[k + 1].start() if k + 1 < len(heads) else body_end
        chapters.append(RawChapter(heading, title, content_start, end, m.start()))
    return chapters


@lru_cache(maxsize=1)
def sentence_nlp():
    """Lightweight spaCy pipeline: statistical sentence recognizer only."""
    import spacy

    nlp = spacy.load("en_core_web_sm", exclude=["ner", "lemmatizer", "attribute_ruler", "tagger", "parser"])
    if "senter" not in nlp.pipe_names:
        nlp.enable_pipe("senter")
    nlp.max_length = 2_000_000
    return nlp


def split_sentences(texts: list[str]) -> list[list[tuple[int, int]]]:
    """Sentence spans (relative offsets, whitespace-stripped) for each text."""
    nlp = sentence_nlp()
    out = []
    for doc in nlp.pipe(texts, batch_size=64):
        spans = []
        for s in doc.sents:
            a, b = _strip_span(doc.text, s.start_char, s.end_char)
            if a < b:
                spans.append((a, b))
        out.append(spans)
    return out


def ingest_text(text: str, cfg: BookConfig) -> Book:
    drop = [re.compile(p) for p in cfg.drop_paragraphs]
    raw_chapters = split_chapters(text, cfg)
    if not raw_chapters:
        raise ValueError(f"No chapters found for {cfg.slug} with heading {cfg.heading!r}")
    b0, b1 = gutenberg_body(text)
    skip = illustration_spans(text, b0, b1)

    para_spans = [paragraph_spans(text, c.start, c.end, drop, skip) for c in raw_chapters]
    flat = [text[a:b] for spans in para_spans for a, b in spans]
    sent_spans = iter(split_sentences(flat))

    chapters = []
    sid = 0
    for ci, (rc, spans) in enumerate(zip(raw_chapters, para_spans, strict=True), start=1):
        paragraphs = []
        for pi, (a, b) in enumerate(spans):
            sents = []
            for sa, sb in next(sent_spans):
                sents.append(Sentence(index=sid, start=a + sa, end=a + sb, text=text[a + sa : a + sb]))
                sid += 1
            paragraphs.append(Paragraph(index=pi, start=a, end=b, sentences=sents))
        chapters.append(
            Chapter(
                index=ci,
                heading=rc.heading,
                title=rc.title,
                start=rc.start,
                end=rc.end,
                paragraphs=paragraphs,
            )
        )
    return Book(
        slug=cfg.slug,
        title=cfg.title,
        author=cfg.author,
        gutenberg_id=cfg.gutenberg_id,
        source_sha1=hashlib.sha1(text.encode("utf-8")).hexdigest(),
        chapters=chapters,
    )


def book_cache_path(slug: str) -> Path:
    return CACHE_DIR / "books" / f"{slug}.json"


def ingest(slug: str, use_cache: bool = True) -> Book:
    """Ingest a book from data/raw, caching the result in data/cache/books."""
    cfg = get_config(slug)
    text = load_source(slug)
    sha = hashlib.sha1(text.encode("utf-8")).hexdigest()
    path = book_cache_path(slug)
    if use_cache and path.exists():
        book = Book.model_validate_json(path.read_text(encoding="utf-8"))
        if book.source_sha1 == sha:
            return book
    book = ingest_text(text, cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(book.model_dump_json(), encoding="utf-8")
    return book


def count_words(text: str) -> int:
    return len(WORD_RE.findall(text))


def stats(book: Book) -> BookStats:
    sents = book.sentences
    return BookStats(
        slug=book.slug,
        chapters=len(book.chapters),
        paragraphs=sum(len(c.paragraphs) for c in book.chapters),
        sentences=len(sents),
        words=sum(count_words(s.text) for s in sents),
    )
