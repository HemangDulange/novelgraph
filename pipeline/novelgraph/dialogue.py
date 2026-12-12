"""Dialogue attribution: who speaks each utterance, and to whom.

An *utterance* is all the quoted speech in one paragraph (one dialogue turn). Speakers come
from, in order of trust:

1. **speech-verb tags** in the paragraph's narration: "said Mrs. Bennet", "Elizabeth
   replied", "returned she" (pronouns and nominals resolved by coreference), "said I"
   (the narrator);
2. **action beats**: exactly one character is named in the narration before the first
   quote ("Elizabeth smiled. “…”");
3. **turn-taking**: in an unbroken run of utterances, speakers alternate — an unknown turn
   takes the speaker from two turns back (or ahead) when the neighbouring turns differ.

The addressee is a vocative name inside the quote ("My dear Mr. Bennet, …") or else the
previous (then the next) speaker in the same exchange.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Sequence

from pydantic import BaseModel

from novelgraph.coref import ResolvedMention
from novelgraph.models import Book
from novelgraph.quotes import find_quotes

SPEECH_VERBS = (
    "said|says|say|cried|cries|replied|replies|returned|answered|asked|asks|exclaimed|added|continued|"
    "observed|rejoined|whispered|repeated|began|begun|interrupted|resumed|remarked|called|shouted|"
    "muttered|murmured|declared|enquired|inquired|protested|pursued|retorted|responded|explained|"
    "persisted|urged|demanded|sighed|laughed|groaned|sobbed|screamed|stammered|faltered|went on|"
    "broke in|put in|thought|wrote|spoke|told|insisted|suggested|admitted|agreed|corrected|"
    "grumbled|advised|sang|scolded|commanded|ordered|warned|begged|pleaded|giggled|chuckled|"
    "snapped|growled|gasped|panted|moaned|wailed|whimpered|lamented|mused|reasoned|announced|"
    "proposed|objected|called out|cried out|returned|confessed|ventured|hinted|teased|sneered"
)
VERB_RE = re.compile(rf"(?<![\w’'])(?:{SPEECH_VERBS})(?![\w’'])", re.I)
VOCATIVE_BEFORE = re.compile(r"(?:,\s*|(?:dear|my|oh|ah|o)\s+)$", re.I)
VOCATIVE_START = re.compile(r"[“\"]\s*$")


PRONOUN_TAG = re.compile(
    rf"(?:(?<![\w’'])(?:{SPEECH_VERBS})\s+(he|she|I)(?![\w’']))|(?:(?<![\w’'])(he|she|I)\s+(?:\w+ly\s+)?(?:{SPEECH_VERBS})(?![\w’']))"
)


def pronoun_tag(text: str, quotes: list[tuple[int, int]], offset: int) -> str | None:
    """Gender of a bare pronoun speech tag in the narration ("returned she" -> female)."""
    for m in PRONOUN_TAG.finditer(text):
        if _in_any(offset + m.start(), quotes):
            continue
        p = (m.group(1) or m.group(2)).lower()
        return {"he": "male", "she": "female"}.get(p)
    return None


class Utterance(BaseModel):
    chapter: int
    paragraph: int
    sentence: int
    start: int
    end: int
    text: str
    speaker: str | None = None
    addressee: str | None = None
    method: str | None = None  # verb | lead-in | beat | gender | reply | turn | None
    vocative: str | None = None
    tag_gender: str | None = None


class _Mentions:
    """Resolved mentions sorted by start, with fast range queries."""

    def __init__(self, mentions: Sequence[ResolvedMention]):
        self.items = sorted(mentions, key=lambda m: m.start)
        self.starts = [m.start for m in self.items]

    def between(self, a: int, b: int) -> list[ResolvedMention]:
        i = bisect.bisect_left(self.starts, a)
        out = []
        while i < len(self.items) and self.items[i].start < b:
            if self.items[i].end <= b:
                out.append(self.items[i])
            i += 1
        return out


def _in_any(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(a <= pos < b for a, b in spans)


POSSESSIVE = {"his", "her", "my", "their", "its", "your", "our"}
# "his wife" -> Mrs. <surname of the possessor>; "her father" -> Mr. <surname>.
RELATIONS = {
    "wife": "Mrs.",
    "lady": "Mrs.",
    "mother": "Mrs.",
    "mamma": "Mrs.",
    "mama": "Mrs.",
    "husband": "Mr.",
    "father": "Mr.",
    "papa": "Mr.",
}
RELATION_RE = re.compile(r"(his|her|their|my)\s+(" + "|".join(RELATIONS) + r")\b", re.I)


class Relations:
    """Resolve "his wife" / "her mother" through family surnames."""

    def __init__(self, characters=()):
        self.by_alias: dict[str, str] = {}
        self.surname: dict[str, str] = {}
        self.gender: dict[str, str] = {c.id: c.gender for c in characters}
        for c in characters:
            for a in c.aliases:
                self.by_alias.setdefault(a, c.id)
            sur = self._surname(c)
            if sur:
                self.surname[c.id] = sur

    @staticmethod
    def _surname(c) -> str | None:
        from collections import Counter

        from novelgraph.names import parse_name

        votes: Counter[str] = Counter()
        for a in [c.name, *c.aliases]:
            p = parse_name(a)
            if p.given:
                votes[p.surname] += 2
            elif p.titles and p.titles[-1] in (
                "Mr",
                "Mrs",
                "Dr",
                "Sir",
                "Lord",
                "Lady",
                "Colonel",
                "Captain",
            ):
                votes[p.surname] += 1
        return votes.most_common(1)[0][0] if votes else None

    def resolve(self, possessor: str | None, relation: str) -> str | None:
        if not possessor or possessor not in self.surname:
            return None
        return self.by_alias.get(f"{RELATIONS[relation.lower()]} {self.surname[possessor]}")


def _subject_at(
    mentions: list[ResolvedMention], source: str, relations: Relations | None = None, recent=None
) -> ResolvedMention | None:
    """Longest mention among those starting at the same position; resolve "his wife"-style
    relations through the possessor's surname; skip bare possessive determiners."""
    if not mentions:
        return None
    first = mentions[0].start
    same = [m for m in mentions if m.start == first]
    rel = RELATION_RE.match(source, first)
    if rel and relations is not None:
        possessor = next((m.character for m in same if m.end == first + len(rel.group(1))), None)
        if possessor is None and recent is not None:
            possessor = recent(first, rel.group(1).lower())
        who = relations.resolve(possessor, rel.group(2))
        if who:
            return ResolvedMention(
                sentence=same[0].sentence,
                start=first,
                end=rel.end(),
                character=who,
                kind="nominal",
                in_quote=False,
            )
    best = max(same, key=lambda m: m.end - m.start)
    word = source[best.start : best.end].lower()
    if word in POSSESSIVE and re.match(r"\s+[a-z]", source[best.end : best.end + 3]):
        return None  # "said her mother" with "her mother" unresolved
    return best


def attribute_by_verb(
    text: str,
    offset: int,
    quotes: list[tuple[int, int]],
    mentions: _Mentions,
    source: str = "",
    exclude: set[str] = frozenset(),
    window: int = 30,
    relations: Relations | None = None,
) -> str | None:
    """Speaker from a speech-verb tag in the narration of one paragraph.

    ``exclude`` holds characters that cannot be the speaker (named inside the quotes or
    addressed by a vocative); pronoun/nominal subjects resolving to them are rejected.
    """
    source = source or (" " * offset + text)
    best: tuple[int, str] | None = None
    genders = relations.gender if relations is not None else {}

    def recent(pos: int, pronoun: str) -> str | None:
        """Nearest preceding named character whose gender fits a possessive ("her" -> female)."""
        want = {"his": "male", "her": "female"}.get(pronoun)
        for m in reversed(mentions.between(max(0, pos - 1500), pos)):
            if m.kind == "name" and (want is None or genders.get(m.character) == want):
                return m.character
        return None

    def consider(dist: int, men: ResolvedMention) -> None:
        nonlocal best
        if men.kind in ("pronoun", "nominal") and men.character in exclude:
            return
        if men.kind == "name" and men.character in exclude and men.character not in _named_outside:
            return
        cand = (dist, men.character)
        if best is None or cand < best:
            best = cand

    _named_outside = {
        m.character
        for m in mentions.between(offset, offset + len(text))
        if m.kind == "name" and not _in_any(m.start, quotes)
    }
    for m in VERB_RE.finditer(text):
        vs, ve = offset + m.start(), offset + m.end()
        if _in_any(vs, quotes):
            continue
        # Inverted tag: "said Mrs. Bennet", "returned she", "said his wife".
        after = [x for x in mentions.between(ve, ve + window) if not _in_any(x.start, quotes)]
        if after and not any(ve <= a < after[0].start for a, _ in quotes):
            gap = source[ve : after[0].start]
            if re.fullmatch(r"[\s,]*(?:(?:the|poor|old|young|little)\s+)*", gap, re.I):
                men = _subject_at(after, source, relations, recent)
                if men:
                    consider(men.start - ve, men)
        # Normal tag: "Mrs. Bennet said", "she replied", "he continued".
        before = [x for x in mentions.between(vs - window, vs) if not _in_any(x.start, quotes)]
        if before:
            men = before[-1]
            longer = [x for x in before if x.start == men.start]
            men = max(longer, key=lambda x: x.end - x.start)
            gap = source[men.end : vs]
            if re.fullmatch(r"\s*(?:\w+ly\s+|only\s+|then\s+|at last\s+|again\s+|also\s+)?", gap, re.I):
                consider(vs - men.end, men)
    return best[1] if best else None


def attribute_by_beat(
    text: str,
    offset: int,
    quotes: list[tuple[int, int]],
    mentions: _Mentions,
    exclude: set[str] = frozenset(),
) -> str | None:
    """Exactly one character mentioned in the narration before the first quote."""
    first_q = quotes[0][0] if quotes else offset + len(text)
    chars = {
        m.character
        for m in mentions.between(offset, first_q)
        if m.kind in ("name", "pronoun", "narrator") and m.character not in exclude
    }
    return chars.pop() if len(chars) == 1 else None


def attribute_by_lead_in(prev_text: str, prev_offset: int, mentions: _Mentions, source: str) -> str | None:
    """A narration paragraph ending in ':' introduces the next speech ("he suddenly addressed
    her with:"): the speaker is the first non-possessive mention of its last sentence."""
    if not re.search(r":\s*(?:--|—)?\s*$", prev_text):
        return None
    tail = max(prev_text.rfind(". "), prev_text.rfind("! "), prev_text.rfind("? "))
    start = prev_offset + (tail + 2 if tail >= 0 else 0)
    for m in mentions.between(start, prev_offset + len(prev_text)):
        if source[m.start : m.end].lower() in POSSESSIVE and re.match(r"\s+[a-z]", source[m.end : m.end + 3]):
            continue
        if m.kind in ("name", "pronoun", "narrator"):
            return m.character
    return None


def vocative(
    quotes: list[tuple[int, int]], source: str, mentions: _Mentions, speaker: str | None
) -> str | None:
    """A name addressed directly inside the quote: "My dear Mr. Bennet, …", "…, Lizzy."."""
    for a, b in quotes:
        for m in mentions.between(a, b):
            if m.kind != "name" or m.character == speaker:
                continue
            after = source[m.end : m.end + 1]
            before = source[max(a, m.start - 8) : m.start]
            if after and after in ',!?.”"' and VOCATIVE_BEFORE.search(before):
                return m.character
            if after == "," and VOCATIVE_START.search(before):  # “Kitty, …” but not “Bingley.”
                return m.character
    return None


def _blocks(utts: list[Utterance], book: Book) -> list[list[int]]:
    """Runs of utterances in consecutive paragraphs of one chapter (allowing one short narration
    paragraph in between)."""
    blocks: list[list[int]] = []
    for i, u in enumerate(utts):
        if blocks:
            prev = utts[blocks[-1][-1]]
            if prev.chapter == u.chapter and u.paragraph - prev.paragraph <= 2:
                blocks[-1].append(i)
                continue
        blocks.append([i])
    return blocks


def turn_taking(utts: list[Utterance], blocks: list[list[int]]) -> None:
    changed = True
    while changed:
        changed = False
        for block in blocks:
            for k, i in enumerate(block):
                if utts[i].speaker:
                    continue
                prev2 = utts[block[k - 2]].speaker if k >= 2 else None
                prev1 = utts[block[k - 1]].speaker if k >= 1 else None
                next1 = utts[block[k + 1]].speaker if k + 1 < len(block) else None
                next2 = utts[block[k + 2]].speaker if k + 2 < len(block) else None
                guess = None
                if prev2 and prev1 and prev2 != prev1:
                    guess = prev2
                elif next2 and next1 and next2 != next1:
                    guess = next2
                elif prev1 and next1 and prev1 == next1:
                    known = {utts[j].speaker for j in block if utts[j].speaker}
                    others = known - {prev1}
                    if len(others) == 1:
                        guess = others.pop()
                if guess and guess != utts[i].vocative:
                    utts[i].speaker = guess
                    utts[i].method = "turn"
                    changed = True


def resolve_by_context(utts: list[Utterance], blocks: list[list[int]], genders: dict[str, str]) -> None:
    """Rules that need the whole exchange, applied before plain alternation:

    - *reply*: a turn right after one that addressed X by name ("…, Lizzy?") is spoken by X;
    - *gender*: a bare "she said" tag goes to the only participant of that gender in the exchange.
    """
    for block in blocks:
        for k, i in enumerate(block):
            u = utts[i]
            if u.speaker or k == 0:
                continue
            prev = utts[block[k - 1]]
            if prev.vocative and prev.vocative != prev.speaker and prev.paragraph == u.paragraph - 1:
                u.speaker, u.method = prev.vocative, "reply"
        participants = {utts[j].speaker for j in block if utts[j].speaker} | {
            utts[j].vocative for j in block if utts[j].vocative
        }
        for i in block:
            u = utts[i]
            if u.speaker or not u.tag_gender:
                continue
            same = [c for c in participants if genders.get(c) == u.tag_gender and c != u.vocative]
            if len(same) == 1:
                u.speaker, u.method = same[0], "gender"


def attribute(
    book: Book, source: str, mentions: Sequence[ResolvedMention], characters: Sequence = ()
) -> list[Utterance]:
    index = _Mentions(mentions)
    relations = Relations(characters)
    utts: list[Utterance] = []
    quote_spans: list[list[tuple[int, int]]] = []
    for ch in book.chapters:
        prev = None
        for p in ch.paragraphs:
            text = source[p.start : p.end]
            quotes = find_quotes(text, p.start)
            if not quotes:
                prev = p
                continue
            u = Utterance(
                chapter=ch.index,
                paragraph=p.index,
                sentence=_sentence_at(p, quotes[0][0]),
                start=quotes[0][0],
                end=quotes[-1][1],
                text=" ".join(" ".join(source[a:b].strip('“”" \n').split()) for a, b in quotes),
            )
            in_quotes = {m.character for a, b in quotes for m in index.between(a, b) if m.kind == "name"}
            voc = vocative(quotes, source, index, None)
            exclude = in_quotes | ({voc} if voc else set())
            sp = attribute_by_verb(text, p.start, quotes, index, source, exclude, relations=relations)
            method = "verb"
            if not sp and prev is not None and prev.index == p.index - 1:
                sp = attribute_by_lead_in(source[prev.start : prev.end], prev.start, index, source)
                method = "lead-in"
            if not sp:
                sp = attribute_by_beat(text, p.start, quotes, index, exclude)
                method = "beat"
            if sp:
                u.speaker, u.method = sp, method
            else:
                u.tag_gender = pronoun_tag(text, quotes, p.start)
            u.vocative = vocative(quotes, source, index, sp)
            utts.append(u)
            quote_spans.append(quotes)
            prev = None
    blocks = _blocks(utts, book)
    genders = {c.id: c.gender for c in characters}
    resolve_by_context(utts, blocks, genders)
    turn_taking(utts, blocks)
    for block in blocks:
        for k, i in enumerate(block):
            u = utts[i]
            if not u.speaker:
                continue
            voc = vocative(quote_spans[i], source, index, u.speaker)
            if voc:
                u.addressee = voc
                continue
            for j in (k - 1, k + 1):
                if 0 <= j < len(block):
                    other = utts[block[j]].speaker
                    if other and other != u.speaker:
                        u.addressee = other
                        break
    return utts


def _sentence_at(paragraph, pos: int) -> int:
    for s in paragraph.sentences:
        if s.start <= pos < s.end:
            return s.index
    return paragraph.sentences[0].index if paragraph.sentences else 0
