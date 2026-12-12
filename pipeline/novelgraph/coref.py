"""Coreference: fastcoref clusters (cached) or a heuristic fallback, mapped to characters.

Output is a list of :class:`ResolvedMention` — every reference to a character the pipeline
knows about: named mentions from the cast, pronouns/nominals resolved by coreference, and
first-person narration resolved to the narrator.
"""

from __future__ import annotations

import bisect
import json
import logging
import re
import time
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from novelgraph import config as config_mod
from novelgraph.cast import Cast
from novelgraph.ingest import BookConfig, get_config, ingest, load_source
from novelgraph.models import Book, Chapter
from novelgraph.names import parse_name
from novelgraph.paths import CACHE_DIR
from novelgraph.quotes import find_quotes

log = logging.getLogger(__name__)

MALE = {"he", "him", "his", "himself"}
FEMALE = {"she", "her", "hers", "herself"}
FIRST = {"i", "me", "my", "myself", "mine"}
THIRD = MALE | FEMALE
SKIP = {"you", "your", "yours", "yourself", "we", "us", "our", "ours", "they", "them", "their", "it", "its"}
PRONOUN_RE = re.compile(r"(?<![\w’'])(he|him|his|himself|she|her|hers|herself)(?![\w’'])", re.I)
FIRST_RE = re.compile(r"(?<![\w’'])(I|me|my|myself|mine)(?![\w’'])")

Kind = Literal["name", "pronoun", "nominal", "narrator"]


class Cluster(BaseModel):
    spans: list[tuple[int, int]]  # absolute offsets


class ChapterCoref(BaseModel):
    chapter: int
    backend: str
    seconds: float
    words: int
    clusters: list[Cluster]


class ResolvedMention(BaseModel):
    sentence: int
    start: int
    end: int
    character: str
    kind: Kind
    in_quote: bool


# --------------------------------------------------------------------------- fastcoref
@lru_cache(maxsize=1)
def _fcoref(device: str = "cpu"):
    from fastcoref import FCoref  # optional dependency

    logging.getLogger("fastcoref").setLevel(logging.WARNING)
    return FCoref(device=device, enable_progress_bar=False)


def chunk_paragraphs(chapter: Chapter, max_words: int) -> list[tuple[int, int]]:
    """Paragraph-aligned (start, end) chunks of at most ``max_words`` words.

    A single paragraph longer than ``max_words`` becomes its own chunk."""
    chunks, start, end, words = [], None, None, 0
    for p in chapter.paragraphs:
        w = sum(len(s.text.split()) for s in p.sentences)
        if start is not None and words + w > max_words:
            chunks.append((start, end))
            start, words = None, 0
        if start is None:
            start = p.start
        end, words = p.end, words + w
    if start is not None:
        chunks.append((start, end))
    return chunks


def fastcoref_chapter(chapter: Chapter, source: str, max_words: int, device: str = "cpu") -> ChapterCoref:
    model = _fcoref(device)
    chunks = chunk_paragraphs(chapter, max_words)
    texts = [source[a:b] for a, b in chunks]
    t0 = time.perf_counter()
    preds = model.predict(texts=texts) if texts else []
    clusters = []
    for (a, _), pred in zip(chunks, preds, strict=True):
        for cl in pred.get_clusters(as_strings=False):
            clusters.append(Cluster(spans=[(a + s, a + e) for s, e in cl]))
    return ChapterCoref(
        chapter=chapter.index,
        backend="fastcoref",
        seconds=time.perf_counter() - t0,
        words=sum(len(t.split()) for t in texts),
        clusters=clusters,
    )


def coref_cache_path(slug: str, chapter: int) -> Path:
    return CACHE_DIR / "coref" / slug / f"{chapter:03d}.json"


def run_fastcoref(
    book: Book,
    source: str,
    max_words: int,
    device: str = "cpu",
    progress: Callable[[str], None] | None = None,
) -> list[ChapterCoref]:
    """fastcoref per chapter, cached in data/cache/coref/<slug>/<chapter>.json."""
    out = []
    for ch in book.chapters:
        path = coref_cache_path(book.slug, ch.index)
        key = {"sha1": book.source_sha1, "max_words": max_words}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("key") == key:
                out.append(ChapterCoref.model_validate(data["result"]))
                continue
        res = fastcoref_chapter(ch, source, max_words, device)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"key": key, "result": res.model_dump()}), encoding="utf-8")
        if progress:
            progress(f"{book.slug} ch{ch.index}: {res.words} words in {res.seconds:.1f}s")
        out.append(res)
    return out


def fastcoref_available() -> bool:
    try:
        import fastcoref  # noqa: F401
    except Exception:  # pragma: no cover - depends on environment
        return False
    return True


# --------------------------------------------------------------------------- helpers
class _SentenceIndex:
    def __init__(self, book: Book):
        sents = book.sentences
        self.starts = [s.start for s in sents]
        self.index = [s.index for s in sents]

    def __call__(self, pos: int) -> int:
        i = bisect.bisect_right(self.starts, pos) - 1
        return self.index[max(i, 0)]


def _quote_spans(book: Book, source: str) -> list[tuple[int, int]]:
    spans = []
    for c in book.chapters:
        for p in c.paragraphs:
            spans.extend(find_quotes(source[p.start : p.end], p.start))
    return spans


class _SpanSet:
    def __init__(self, spans: list[tuple[int, int]]):
        self.spans = sorted(spans)
        self.starts = [a for a, _ in self.spans]

    def contains(self, pos: int) -> bool:
        i = bisect.bisect_right(self.starts, pos) - 1
        return i >= 0 and self.spans[i][0] <= pos < self.spans[i][1]


def resolve_name(name: str, cast: Cast) -> str | None:
    """Character id for a surface/name ("Dr. Seward", "Miss Mina Murray", "JONATHAN HARKER")."""
    alias_owner = {a.lower(): c.id for c in cast.characters for a in c.aliases}
    for c in cast.characters:
        alias_owner.setdefault(c.name.lower(), c.id)
    cleaned = " ".join(name.split())
    candidates = [cleaned, " ".join([*parse_name(cleaned).given, parse_name(cleaned).surname])]
    p = parse_name(cleaned.title())
    candidates += [p.surname, p.first or ""]
    for cand in candidates:
        if cand and cand.lower() in alias_owner:
            return alias_owner[cand.lower()]
    # Surname of a titled alias ("Dr. Seward" for a header that says "SEWARD").
    by_surname: dict[str, set[str]] = {}
    for c in cast.characters:
        for a in c.aliases:
            by_surname.setdefault(parse_name(a).surname.lower(), set()).add(c.id)
    for cand in candidates:
        ids = by_surname.get(cand.lower(), set()) if cand else set()
        if len(ids) == 1:
            return next(iter(ids))
    return None


def paragraph_narrators(book: Book, cfg: BookConfig, cast: Cast) -> dict[tuple[int, int], str]:
    """(chapter, paragraph) -> narrator character id, for first-person books."""
    out: dict[tuple[int, int], str] = {}
    fixed = resolve_name(cfg.narrator, cast) if cfg.narrator else None
    headers = [re.compile(r) for r in cfg.narrator_headers]
    for ch in book.chapters:
        current = fixed
        if headers and ch.title:
            for rx in headers:
                m = rx.match(ch.title.title())
                if m:
                    current = resolve_name(m.group("name"), cast) or current
                    break
        for p in ch.paragraphs:
            first = p.sentences[0].text.replace("\n", " ") if p.sentences else ""
            if headers and len(first) < 120:
                for rx in headers:
                    m = rx.match(first)
                    if m:
                        current = resolve_name(m.group("name"), cast) or current
                        break
            if current:
                out[(ch.index, p.index)] = current
    return out


# --------------------------------------------------------------------------- mapping
def map_clusters(
    clusters: list[Cluster],
    cast: Cast,
    source: str,
    quotes: _SpanSet | None = None,
) -> list[tuple[tuple[int, int], str]]:
    """Assign the unnamed mentions of each cluster to characters.

    fastcoref sometimes merges two characters into one cluster, so instead of one label per
    cluster every unnamed mention takes the character of the *nearest* named mention in its
    cluster whose gender agrees (preceding first, then following). Names inside quotes are
    weaker evidence ("for Mrs. Long has just been here" is said *by* Mrs. Bennet) and are only
    used when the cluster has no named mention in narration.
    """
    named = sorted((m.start, m.end, m.character) for m in cast.mentions)
    starts = [n[0] for n in named]
    genders = {c.id: c.gender for c in cast.characters}

    def first_name_in(a: int, b: int) -> str | None:
        i = bisect.bisect_left(starts, a)
        while i < len(named) and named[i][0] < b:
            if named[i][1] <= b:
                return named[i][2]
            i += 1
        return None

    def agrees(char: str, text: str) -> bool:
        g = genders.get(char, "unknown")
        t = text.lower()
        if t in MALE:
            return g != "female"
        if t in FEMALE:
            return g != "male"
        return True

    out = []
    for cl in clusters:
        anchors: list[tuple[int, str, bool]] = []  # (start, character, in_quote)
        unnamed = []
        for a, b in sorted(cl.spans):
            char = first_name_in(a, b)
            if char:
                anchors.append((a, char, bool(quotes and quotes.contains(a))))
            else:
                unnamed.append((a, b))
        if not anchors or not unnamed:
            continue
        narr = [x for x in anchors if not x[2]]
        quote_only = not narr
        anchors = narr or anchors
        for a, b in unnamed:
            text = source[a:b]
            low = text.lower()
            if low in SKIP or len(text.split()) > 6:
                continue
            if quote_only and quotes and not quotes.contains(a):
                continue  # only evidence is a name inside someone's speech
            before = [x for x in anchors if x[0] < a and agrees(x[1], text)]
            after = [x for x in anchors if x[0] > a and agrees(x[1], text)]
            pick = before[-1] if before else (after[0] if after else None)
            if pick:
                out.append(((a, b), pick[1]))
    return out


def heuristic_pronouns(book: Book, cast: Cast, source: str) -> list[tuple[tuple[int, int], str]]:
    """Fallback: a third-person pronoun refers to the nearest preceding named character of the
    same gender in the same paragraph."""
    genders = {c.id: c.gender for c in cast.characters}
    named = sorted((m.start, m.end, m.character) for m in cast.mentions)
    starts = [n[0] for n in named]
    out = []
    for ch in book.chapters:
        for p in ch.paragraphs:
            text = source[p.start : p.end]
            for m in PRONOUN_RE.finditer(text):
                pos = p.start + m.start()
                g = "male" if m.group(1).lower() in MALE else "female"
                i = bisect.bisect_left(starts, pos) - 1
                while i >= 0 and named[i][0] >= p.start:
                    if genders.get(named[i][2]) == g:
                        out.append(((pos, p.start + m.end()), named[i][2]))
                        break
                    i -= 1
    return out


def narrator_mentions(
    book: Book, source: str, narrators: dict[tuple[int, int], str], quotes: _SpanSet
) -> list[tuple[tuple[int, int], str]]:
    out = []
    for ch in book.chapters:
        for p in ch.paragraphs:
            who = narrators.get((ch.index, p.index))
            if not who:
                continue
            for m in FIRST_RE.finditer(source[p.start : p.end]):
                pos = p.start + m.start()
                if not quotes.contains(pos):
                    out.append(((pos, p.start + m.end()), who))
    return out


def _kind(text: str) -> Kind:
    t = text.lower()
    return "pronoun" if t in THIRD or t in FIRST else "nominal"


def resolve_mentions(
    slug: str,
    cast: Cast,
    overrides: dict[str, Any] | None = None,
    progress: Callable[[str], None] | None = None,
) -> tuple[list[ResolvedMention], str]:
    """All character references in a book. Returns (mentions, backend actually used)."""
    cfg = config_mod.load(overrides)["coref"]
    book = ingest(slug)
    source = load_source(slug)
    quotes = _SpanSet(_quote_spans(book, source))
    sent_of = _SentenceIndex(book)

    backend = cfg["backend"]
    resolved: list[tuple[tuple[int, int], str]] = []
    if backend == "fastcoref" and not fastcoref_available():
        log.warning("fastcoref is not installed; falling back to the heuristic resolver")
        backend = "heuristic"
    if backend == "fastcoref":
        try:
            chapters = run_fastcoref(book, source, cfg["chunk_words"], cfg.get("device", "cpu"), progress)
            resolved = map_clusters([c for ch in chapters for c in ch.clusters], cast, source, quotes)
        except Exception as exc:  # pragma: no cover - model/runtime failure
            log.warning("fastcoref failed (%s); falling back to the heuristic resolver", exc)
            backend = "heuristic"
    if backend == "heuristic":
        resolved = heuristic_pronouns(book, cast, source)

    narrators = paragraph_narrators(book, get_config(slug), cast)
    taken = {(m.start, m.end) for m in cast.mentions}
    out = [
        ResolvedMention(
            sentence=m.sentence,
            start=m.start,
            end=m.end,
            character=m.character,
            kind="name",
            in_quote=quotes.contains(m.start),
        )
        for m in cast.mentions
    ]
    for (a, b), char in resolved:
        if (a, b) in taken:
            continue
        taken.add((a, b))
        out.append(
            ResolvedMention(
                sentence=sent_of(a),
                start=a,
                end=b,
                character=char,
                kind=_kind(source[a:b]),
                in_quote=quotes.contains(a),
            )
        )
    for (a, b), char in narrator_mentions(book, source, narrators, quotes):
        if (a, b) in taken:
            continue
        taken.add((a, b))
        out.append(
            ResolvedMention(
                sentence=sent_of(a), start=a, end=b, character=char, kind="narrator", in_quote=False
            )
        )
    out.sort(key=lambda m: (m.start, m.end))
    return out, backend


def coref_runtime(slug: str) -> tuple[float, int, int]:
    """(seconds, words, chapters) recorded in the fastcoref cache for a book."""
    secs, words, n = 0.0, 0, 0
    for path in sorted((CACHE_DIR / "coref" / slug).glob("*.json")):
        res = json.loads(path.read_text(encoding="utf-8"))["result"]
        secs += res["seconds"]
        words += res["words"]
        n += 1
    return secs, words, n
