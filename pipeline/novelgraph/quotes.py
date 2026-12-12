"""Quote detection inside paragraphs."""

from __future__ import annotations

import re

from pydantic import BaseModel

from novelgraph.models import Book

# A quote opens with “ (or ") and closes with ” (or "); an unclosed quote runs to the end of
# the paragraph (the next paragraph then usually reopens it).
QUOTE_RE = re.compile(r"“[^“”]*(?:”|$)|\"[^\"]*(?:\"|$)", re.S)


class Quote(BaseModel):
    chapter: int
    paragraph: int  # index within chapter
    start: int
    end: int
    text: str  # without the quotation marks

    def contains(self, pos: int) -> bool:
        return self.start <= pos < self.end


def find_quotes(text: str, offset: int = 0) -> list[tuple[int, int]]:
    """Absolute (start, end) spans of quotes in ``text`` (marks included)."""
    out = []
    for m in QUOTE_RE.finditer(text):
        body = m.group(0).strip('“”" \n')
        if len(body) >= 1 and any(c.isalpha() for c in body):
            out.append((offset + m.start(), offset + m.end()))
    return out


def book_quotes(book: Book, source: str) -> list[Quote]:
    out = []
    for c in book.chapters:
        for p in c.paragraphs:
            for a, b in find_quotes(source[p.start : p.end], p.start):
                out.append(
                    Quote(
                        chapter=c.index, paragraph=p.index, start=a, end=b, text=source[a:b].strip('“”" \n')
                    )
                )
    return out


def narration_segments(text: str, offset: int = 0) -> list[tuple[int, int]]:
    """Spans of ``text`` outside quotes."""
    spans, pos = [], offset
    for a, b in find_quotes(text, offset):
        if a > pos:
            spans.append((pos, a))
        pos = b
    if pos < offset + len(text):
        spans.append((pos, offset + len(text)))
    return spans
