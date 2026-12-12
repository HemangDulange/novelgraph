"""Pydantic models for the exported viewer JSON (data/out/<slug>.json, data/out/index.json).

Documented in docs/SCHEMA.md. Bump SCHEMA_VERSION on any breaking change.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from novelgraph.names import Gender

SCHEMA_VERSION = 1


class ChapterMeta(BaseModel):
    index: int = Field(ge=1)
    heading: str
    title: str | None
    words: int
    sentences: int


class BookMeta(BaseModel):
    slug: str
    title: str
    author: str
    gutenberg_id: int
    chapters: list[ChapterMeta]
    coref_backend: str
    window: int
    dialogue_weight: float


class CharacterOut(BaseModel):
    id: str
    name: str
    gender: Gender
    aliases: list[str]
    mentions: int  # all resolved mentions (names + pronouns + narration) in the book
    named_mentions: int  # mentions by name only
    mentions_by_chapter: list[int]  # "screen time"; one entry per chapter
    first_chapter: int
    last_chapter: int
    lines: int  # attributed dialogue utterances


class NodeOut(BaseModel):
    id: str
    mentions: int  # in this chapter (local) or so far (cumulative)
    degree: float  # normalised degree centrality
    strength: float  # sum of incident edge weights
    betweenness: float
    eigenvector: float
    community: int
    rank: int  # 1 = highest eigenvector centrality in this graph


class EdgeOut(BaseModel):
    source: str
    target: str
    weight: float  # co_occurrence + dialogue_weight * spoke_to
    co_occurrence: int
    spoke_to: int  # utterances in either direction
    sentiment: float  # mean VADER compound of the interactions, [-1, 1]


class GraphOut(BaseModel):
    nodes: list[NodeOut]
    edges: list[EdgeOut]


class RankMove(BaseModel):
    id: str
    from_rank: int
    to_rank: int


class Insights(BaseModel):
    risers: list[RankMove]  # biggest cumulative rank gains vs the previous chapter
    fallers: list[RankMove]
    new_characters: list[str]  # first appearance in this chapter
    strongest_new_edge: EdgeOut | None  # heaviest edge that did not exist in earlier chapters


class ChapterOut(BaseModel):
    index: int
    local: GraphOut  # this chapter only
    cumulative: GraphOut  # chapters 1..index
    insights: Insights


class QuoteOut(BaseModel):
    text: str  # <= 25 words
    chapter: int
    type: str  # spoke_to | co_occurrence
    speaker: str | None = None
    sentiment: float


class RelationshipOut(BaseModel):
    source: str
    target: str
    weight: float
    quotes: list[QuoteOut]


class BookOut(BaseModel):
    schema_version: int = SCHEMA_VERSION
    book: BookMeta
    protagonist: str
    characters: list[CharacterOut]
    chapters: list[ChapterOut]
    relationships: list[RelationshipOut]  # strongest final edges with representative quotes


class IndexEntry(BaseModel):
    slug: str
    title: str
    author: str
    file: str
    chapters: int
    cast_size: int
    protagonist: str  # display name
    protagonist_id: str
    interactions: int


class IndexOut(BaseModel):
    schema_version: int = SCHEMA_VERSION
    books: list[IndexEntry]
