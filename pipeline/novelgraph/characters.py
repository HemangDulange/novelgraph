"""Character detection: NER + titled-name candidates, cleaning, gazetteer recount.

The output is a list of :class:`Mention` (every occurrence of every candidate
surface form) plus per-surface statistics that alias resolution uses.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

from novelgraph.ingest import ingest
from novelgraph.models import Book
from novelgraph.names import PLACE_WORDS, PRECEDING_TITLE_RE, TITLED_NAME_RE, clean_span, load_nicknames
from novelgraph.paths import CACHE_DIR

POSSESSIVE_PLACE = re.compile(r"[’']s[ \t\n]+(?:" + "|".join(sorted(PLACE_WORDS)) + r")\b")

LOCATIVE = {
    "at",
    "in",
    "to",
    "from",
    "near",
    "into",
    "towards",
    "toward",
    "through",
    "round",
    "via",
    "up",
    "down",
    "along",
    "across",
    "beyond",
    "past",
    "over",
}
MALE_PRON = re.compile(r"\b(?:he|him|his|himself)\b", re.I)
FEMALE_PRON = re.compile(r"\b(?:she|her|hers|herself)\b", re.I)
WORD_BEFORE = re.compile(r"([A-Za-z]+)[\s,]*(?:(?:the|The)\s+)?$")


class Entity(BaseModel):
    sentence: int
    start: int
    end: int
    label: str


class Mention(BaseModel):
    sentence: int
    start: int
    end: int
    surface: str


@lru_cache(maxsize=1)
def ner_nlp():
    import spacy

    nlp = spacy.load("en_core_web_sm", exclude=["lemmatizer", "parser"])
    return nlp


def ner_cache_path(slug: str) -> Path:
    return CACHE_DIR / "ner" / f"{slug}.json"


def run_ner(book: Book, use_cache: bool = True) -> list[Entity]:
    """spaCy NER over every sentence; cached by source hash."""
    path = ner_cache_path(book.slug)
    if use_cache and path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("sha1") == book.source_sha1:
            return [Entity(**e) for e in data["entities"]]
    sents = book.sentences
    texts = [s.text.replace("\n", " ") for s in sents]  # same length -> same offsets
    ents: list[Entity] = []
    for s, doc in zip(sents, ner_nlp().pipe(texts, batch_size=256), strict=True):
        for e in doc.ents:
            ents.append(
                Entity(
                    sentence=s.index, start=s.start + e.start_char, end=s.start + e.end_char, label=e.label_
                )
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"sha1": book.source_sha1, "entities": [e.model_dump() for e in ents]}), encoding="utf-8"
    )
    return ents


def extend_with_title(text: str, start: int) -> int:
    """Move ``start`` left over a title directly preceding the span ("Mrs." + "Bennet")."""
    m = PRECEDING_TITLE_RE.search(text, max(0, start - 16), start)
    return m.start(1) if m else start


@dataclass
class Candidates:
    """Raw evidence for surface forms before the recount."""

    ner_hits: Counter[str] = field(default_factory=Counter)
    title_hits: Counter[str] = field(default_factory=Counter)
    other_hits: Counter[str] = field(default_factory=Counter)  # same text, non-PERSON label

    def person_share(self, surface: str) -> float:
        p, o = self.ner_hits[surface], self.other_hits[surface]
        return p / (p + o) if p + o else 1.0

    def seeds(self, min_seed: int) -> set[str]:
        total = self.ner_hits + self.title_hits
        return {s for s, n in total.items() if n >= min_seed}


def collect_candidates(book: Book, source: str, entities: list[Entity]) -> Candidates:
    cand = Candidates()
    for e in entities:
        if e.label != "PERSON":
            if e.label in ("ORG", "GPE", "LOC", "FAC", "NORP", "PRODUCT", "WORK_OF_ART", "EVENT"):
                name = clean_span(source[e.start : e.end])
                if name:
                    cand.other_hits[name] += 1
            continue
        start = extend_with_title(source, e.start)
        name = clean_span(source[start : e.end])
        if name:
            cand.ner_hits[name] += 1
    for s in book.sentences:
        for m in TITLED_NAME_RE.finditer(s.text):
            name = clean_span(m.group(0))
            if name:
                cand.title_hits[name] += 1
    return cand


def surface_regex(surfaces: list[str]) -> re.Pattern[str]:
    """Alternation of surfaces, longest first, whitespace-tolerant, word-bounded."""
    alts = []
    for s in sorted(surfaces, key=lambda x: (-len(x), x)):
        alts.append(r"[ \t\n]+".join(re.escape(t) for t in s.split()))
    return re.compile(r"(?<![\w’'])(?:" + "|".join(alts) + r")(?![\w])")


def _sentence_initial(text: str, pos: int) -> bool:
    prefix = text[:pos].rstrip(" \t\n“\"‘'_(—-")
    return prefix == ""


def common_words(surfaces: set[str], story: str) -> set[str]:
    """Single-token surfaces that are also ordinary words ("Long", "Hope", "Count")."""
    out = set()
    for s in surfaces:
        if " " in s:
            continue
        lower = len(re.findall(rf"(?<![\w’']){re.escape(s.lower())}(?![\w])", story))
        upper = len(re.findall(rf"(?<![\w’']){re.escape(s)}(?![\w])", story))
        if lower >= 3 and lower >= 0.2 * upper:
            out.add(s)
    return out


def find_mentions(book: Book, surfaces: set[str], common: set[str] = frozenset()) -> list[Mention]:
    """Every occurrence of every surface form (longest match wins, no overlaps)."""
    if not surfaces:
        return []
    rx = surface_regex(sorted(surfaces))
    norm = {re.sub(r"\s+", " ", s): s for s in surfaces}
    out = []
    for s in book.sentences:
        for m in rx.finditer(s.text):
            surface = norm[re.sub(r"\s+", " ", m.group(0))]
            if surface in common and _sentence_initial(s.text, m.start()):
                continue
            if POSSESSIVE_PLACE.match(s.text, m.end()):
                continue  # "Barnard's Inn", "Hill's Lane"
            out.append(
                Mention(sentence=s.index, start=s.start + m.start(), end=s.start + m.end(), surface=surface)
            )
    return out


def locative_ratio(book: Book, mentions: list[Mention]) -> dict[str, float]:
    """Share of each surface's mentions preceded by a locative preposition."""
    sent_by_index = {s.index: s for s in book.sentences}
    hits: Counter[str] = Counter()
    total: Counter[str] = Counter()
    for m in mentions:
        s = sent_by_index[m.sentence]
        if s.text[m.end - s.start : m.end - s.start + 2] in ("’s", "'s"):
            continue  # "at Trabb's" is a shop, not a place named Trabb
        prev = WORD_BEFORE.search(s.text[: m.start - s.start])
        total[m.surface] += 1
        if prev and prev.group(1).lower() in LOCATIVE:
            hits[m.surface] += 1
    return {k: hits[k] / total[k] for k in total}


def pronoun_stats(book: Book, mentions: list[Mention]) -> dict[str, tuple[int, int]]:
    """(male, female) pronoun counts in sentences where a surface is the only name mentioned."""
    by_sent: dict[int, list[Mention]] = defaultdict(list)
    for m in mentions:
        by_sent[m.sentence].append(m)
    sent_by_index = {s.index: s for s in book.sentences}
    stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for idx, ms in by_sent.items():
        if len({m.surface for m in ms}) != 1:
            continue
        text = sent_by_index[idx].text
        st = stats[ms[0].surface]
        st[0] += len(MALE_PRON.findall(text))
        st[1] += len(FEMALE_PRON.findall(text))
    return {k: (v[0], v[1]) for k, v in stats.items()}


def derived_surfaces(seeds: set[str]) -> set[str]:
    """Bare surname and first name of every seeded full name ("James Ryder" -> "Ryder", "James")."""
    from novelgraph.names import STOPWORDS, parse_name

    out = set()
    for s in seeds:
        p = parse_name(s)
        if p.single:
            continue
        for token in (p.surname, p.first):
            if token and len(token) > 2 and not token.endswith(".") and token not in STOPWORDS:
                out.add(token)
    return out


def plural_forms(surfaces: set[str]) -> set[str]:
    """Family plurals ("Miss Bennets", "Collinses") whose singular is also a surface."""
    lasts = {o.split()[-1] for o in surfaces}
    out = set()
    for s in surfaces:
        last = s.split()[-1]
        for suffix in ("es", "s"):
            if last.endswith(suffix) and last[: -len(suffix)] in lasts:
                out.add(s)
                break
    return out


@dataclass
class Detection:
    """Result of character detection for one book, input to alias resolution."""

    book: Book
    mentions: list[Mention]
    counts: Counter[str]
    pronouns: dict[str, tuple[int, int]]
    dropped_places: dict[str, float]
    candidates: Candidates


def story_text(book: Book, source: str) -> str:
    return "\n".join(source[c.start : c.end] for c in book.chapters)


def detect(
    slug: str,
    min_seed: int = 2,
    place_ratio: float = 0.35,
    extra: tuple[str, ...] = (),
    ignore: tuple[str, ...] = (),
    use_cache: bool = True,
) -> Detection:
    from novelgraph.ingest import load_source

    book = ingest(slug)
    source = load_source(slug)
    entities = run_ner(book, use_cache=use_cache)
    cand = collect_candidates(book, source, entities)
    seeds = cand.seeds(min_seed)
    story = story_text(book, source)
    nick = load_nicknames()

    def non_places(surfaces: set[str]) -> tuple[set[str], dict[str, float], list[Mention], set[str]]:
        common = common_words(surfaces, story) - set(extra)
        mentions = find_mentions(book, surfaces, common)
        ratios = locative_ratio(book, mentions)
        # Single untitled tokens that NER mostly labels as something other than a person
        # and that are not known first names ("Danube", "Alpha") are not characters.
        places = {
            s: -1.0
            for s in surfaces
            if " " not in s
            and s not in extra
            and cand.person_share(s) < 0.25
            and nick.gender_of(s) == "unknown"
        }
        places.update(
            {
                s: r
                for s, r in ratios.items()
                if r >= place_ratio
                and not TITLED_NAME_RE.fullmatch(s)
                and s not in extra
                and nick.gender_of(s.split()[0]) == "unknown"
            }
        )
        return surfaces - set(places), places, mentions, common

    # Pass 1: seeds. Pass 2: add surnames/first names derived from surviving full names.
    kept, places, _, _ = non_places((seeds | set(extra)) - set(ignore))
    kept2, places2, _, _ = non_places((kept | derived_surfaces(kept)) - set(ignore))
    places.update(places2)
    surfaces = kept2 - plural_forms(kept2)
    common = common_words(surfaces, story) - set(extra)
    mentions = find_mentions(book, surfaces, common)
    counts = Counter(m.surface for m in mentions)
    return Detection(
        book=book,
        mentions=mentions,
        counts=counts,
        pronouns=pronoun_stats(book, mentions),
        dropped_places=places,
        candidates=cand,
    )
