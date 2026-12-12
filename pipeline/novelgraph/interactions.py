"""Interactions between characters: windowed co-occurrence and dialogue (spoke_to)."""

from __future__ import annotations

import gzip
import json
import re
from collections import defaultdict
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from novelgraph import config as config_mod
from novelgraph.coref import ResolvedMention, resolve_mentions
from novelgraph.dialogue import Utterance, attribute
from novelgraph.ingest import ingest, load_source
from novelgraph.models import Book
from novelgraph.paths import DATA_DIR

InteractionType = Literal["co_occurrence", "spoke_to"]
INTERIM_DIR = DATA_DIR / "interim"
SNIPPET_WORDS = 25


class Interaction(BaseModel):
    type: InteractionType
    source: str  # character id (speaker for spoke_to; lexicographically smaller id for co_occurrence)
    target: str
    chapter: int
    sentence: int
    sentiment: float  # VADER compound in [-1, 1]
    snippet: str  # <= 25 words


@lru_cache(maxsize=1)
def _vader():
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

    return SentimentIntensityAnalyzer()


def sentiment(text: str) -> float:
    return round(_vader().polarity_scores(text)["compound"], 4)


def snippet(text: str, words: int = SNIPPET_WORDS) -> str:
    """First ``words`` words, whitespace-normalised, Gutenberg _italic_ markers removed."""
    text = re.sub(r"_([^_]+)_", r"\1", text).replace("_", "")
    toks = " ".join(text.split()).split(" ")
    return " ".join(toks[:words]) + (" …" if len(toks) > words else "")


def co_occurrences(book: Book, mentions: Sequence[ResolvedMention], window: int = 3) -> list[Interaction]:
    """One interaction per co-occurrence *episode*.

    A pair (A, B) interacts at sentence i if one of them is mentioned in sentence i and the other
    within the window of ``window`` sentences ending at i, and the pair has not already been
    recorded in the previous ``window - 1`` sentences (so one exchange is not counted 3 times).
    """
    by_sent: dict[int, set[str]] = defaultdict(set)
    for m in mentions:
        by_sent[m.sentence].add(m.character)
    out: list[Interaction] = []
    for ch in book.chapters:
        sents = ch.sentences
        last: dict[tuple[str, str], int] = {}
        for k, s in enumerate(sents):
            here = by_sent.get(s.index, set())
            if not here:
                continue
            lo = max(0, k - window + 1)
            in_window = set().union(*(by_sent.get(sents[j].index, set()) for j in range(lo, k + 1)))
            pairs = {tuple(sorted((a, b))) for a in here for b in in_window if a != b}
            if not pairs:
                continue
            text = " ".join(sents[j].text for j in range(lo, k + 1))
            score = None
            for a, b in sorted(pairs):
                if k - last.get((a, b), -(10**9)) < window:
                    last[(a, b)] = k
                    continue
                last[(a, b)] = k
                if score is None:
                    score = sentiment(text)
                out.append(
                    Interaction(
                        type="co_occurrence",
                        source=a,
                        target=b,
                        chapter=ch.index,
                        sentence=s.index,
                        sentiment=score,
                        snippet=snippet(s.text),
                    )
                )
    return out


def dialogue_interactions(utterances: Sequence[Utterance]) -> list[Interaction]:
    out = []
    for u in utterances:
        if u.speaker and u.addressee and u.speaker != u.addressee:
            out.append(
                Interaction(
                    type="spoke_to",
                    source=u.speaker,
                    target=u.addressee,
                    chapter=u.chapter,
                    sentence=u.sentence,
                    sentiment=sentiment(u.text),
                    snippet=snippet(u.text),
                )
            )
    return out


class BookInteractions(BaseModel):
    slug: str
    coref_backend: str
    window: int
    mentions: list[ResolvedMention]
    utterances: list[Utterance]
    interactions: list[Interaction]


def build_interactions(
    slug: str, cast, overrides: dict[str, Any] | None = None, progress=None
) -> BookInteractions:
    cfg = config_mod.load(overrides)
    book = ingest(slug)
    source = load_source(slug)
    mentions, backend = resolve_mentions(slug, cast, overrides, progress)
    window = cfg["interactions"]["window"]
    utts = attribute(book, source, mentions, cast.characters)
    inter = co_occurrences(book, mentions, window) + dialogue_interactions(utts)
    inter.sort(key=lambda x: (x.chapter, x.sentence, x.type, x.source, x.target))
    return BookInteractions(
        slug=slug,
        coref_backend=backend,
        window=window,
        mentions=mentions,
        utterances=utts,
        interactions=inter,
    )


# --------------------------------------------------------------------------- persistence
def interim_path(slug: str) -> Path:
    return INTERIM_DIR / f"{slug}.json.gz"


def save(bi: BookInteractions, path: Path | None = None) -> Path:
    """Compact, committed, cache-independent record (gzip JSON with column arrays)."""
    path = path or interim_path(bi.slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    m_fields = ["sentence", "start", "end", "character", "kind", "in_quote"]
    i_fields = ["type", "source", "target", "chapter", "sentence", "sentiment", "snippet"]
    u_fields = list(Utterance.model_fields)
    doc = {
        "slug": bi.slug,
        "coref_backend": bi.coref_backend,
        "window": bi.window,
        "mentions": {"fields": m_fields, "rows": [[getattr(m, f) for f in m_fields] for m in bi.mentions]},
        "utterances": {
            "fields": u_fields,
            "rows": [[getattr(u, f) for f in u_fields] for u in bi.utterances],
        },
        "interactions": {
            "fields": i_fields,
            "rows": [[getattr(x, f) for f in i_fields] for x in bi.interactions],
        },
    }
    raw = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    with open(path, "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", compresslevel=9, mtime=0) as gz:
        gz.write(raw)  # mtime=0: byte-identical output for identical data
    return path


def load(slug: str, path: Path | None = None) -> BookInteractions:
    with gzip.open(path or interim_path(slug), "rt", encoding="utf-8") as fh:
        doc = json.load(fh)

    def rows(key, model):
        f = doc[key]["fields"]
        return [model(**dict(zip(f, r, strict=True))) for r in doc[key]["rows"]]

    return BookInteractions(
        slug=doc["slug"],
        coref_backend=doc["coref_backend"],
        window=doc["window"],
        mentions=rows("mentions", ResolvedMention),
        utterances=rows("utterances", Utterance),
        interactions=rows("interactions", Interaction),
    )
