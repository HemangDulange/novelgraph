"""Pydantic models for an ingested book.

All ``start``/``end`` offsets are character offsets into the *normalized source
text* returned by :func:`novelgraph.ingest.load_source` (the raw Gutenberg file
decoded as UTF-8, BOM removed, CRLF/CR converted to LF). ``end`` is exclusive.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Span(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(ge=0)


class Sentence(Span):
    index: int = Field(ge=0, description="Sentence index within the whole book")
    text: str


class Paragraph(Span):
    index: int = Field(ge=0, description="Paragraph index within its chapter")
    sentences: list[Sentence]


class Chapter(Span):
    index: int = Field(ge=1, description="1-based position in the book")
    heading: str
    title: str | None = None
    paragraphs: list[Paragraph]

    @property
    def sentences(self) -> list[Sentence]:
        return [s for p in self.paragraphs for s in p.sentences]


class Book(BaseModel):
    slug: str
    title: str
    author: str
    gutenberg_id: int
    source_sha1: str
    chapters: list[Chapter]

    @property
    def sentences(self) -> list[Sentence]:
        return [s for c in self.chapters for s in c.sentences]


class BookStats(BaseModel):
    slug: str
    chapters: int
    paragraphs: int
    sentences: int
    words: int
