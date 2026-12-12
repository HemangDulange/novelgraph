"""Export viewer JSON: data/out/<slug>.json and data/out/index.json."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from novelgraph import config as config_mod
from novelgraph import graph as G
from novelgraph import interactions as inter
from novelgraph.cast import Cast, build_cast
from novelgraph.ingest import count_words, ingest, load_configs
from novelgraph.paths import OUT_DIR
from novelgraph.schema import (
    BookMeta,
    BookOut,
    ChapterMeta,
    ChapterOut,
    CharacterOut,
    IndexEntry,
    IndexOut,
    Insights,
    QuoteOut,
    RelationshipOut,
)

TOP_RELATIONSHIPS = 60
QUOTES_PER_EDGE = 3


def representative_quotes(items: list[inter.Interaction], k: int = QUOTES_PER_EDGE) -> list[QuoteOut]:
    """Prefer dialogue between the pair, then the most emotionally charged co-occurrences;
    spread over the book (at most one per chapter while possible)."""
    ranked = sorted(items, key=lambda i: (i.type != "spoke_to", -abs(i.sentiment), i.chapter, i.sentence))
    out: list[QuoteOut] = []
    seen_ch: set[int] = set()
    seen_text: set[str] = set()
    for pass_ in (0, 1):
        for i in ranked:
            if len(out) >= k:
                break
            if i.snippet in seen_text or (pass_ == 0 and i.chapter in seen_ch):
                continue
            if len(i.snippet.split()) < 4:
                continue
            seen_ch.add(i.chapter)
            seen_text.add(i.snippet)
            out.append(
                QuoteOut(
                    text=i.snippet,
                    chapter=i.chapter,
                    type=i.type,
                    speaker=i.source if i.type == "spoke_to" else None,
                    sentiment=i.sentiment,
                )
            )
    return sorted(out, key=lambda q: q.chapter)


def build_book(slug: str, cast: Cast | None = None, bi: inter.BookInteractions | None = None) -> BookOut:
    cfg = config_mod.load()
    dw = cfg["graph"]["dialogue_weight"]
    book = ingest(slug)
    cast = cast or build_cast(slug)
    bi = bi or inter.load(slug)
    n_ch = len(book.chapters)
    ids = {c.id for c in cast.characters}

    # Screen time: every resolved mention, by chapter.
    sent_ch = {s.index: c.index for c in book.chapters for s in c.sentences}
    per_ch: dict[str, list[int]] = {c.id: [0] * n_ch for c in cast.characters}
    named: Counter[str] = Counter()
    for m in bi.mentions:
        if m.character in per_ch:
            per_ch[m.character][sent_ch[m.sentence] - 1] += 1
            named[m.character] += m.kind == "name"
    lines = Counter(u.speaker for u in bi.utterances if u.speaker)
    interactions = [i for i in bi.interactions if i.source in ids and i.target in ids]
    by_ch: dict[int, list[inter.Interaction]] = defaultdict(list)
    for i in interactions:
        by_ch[i.chapter].append(i)

    chapters: list[ChapterOut] = []
    cum_interactions: list[inter.Interaction] = []
    labels_local: dict[str, int] = {}
    labels_cum: dict[str, int] = {}
    next_local = next_cum = 0
    prev_ranks: dict[str, int] = {}
    seen_chars: set[str] = set()
    seen_edges: set[tuple[str, str]] = set()
    cum_mentions: Counter[str] = Counter()
    for ch in book.chapters:
        k = ch.index
        present = [c for c in per_ch if per_ch[c][k - 1] > 0]
        local_mentions = {c: per_ch[c][k - 1] for c in present}
        cum_mentions.update(local_mentions)
        cum_interactions.extend(by_ch.get(k, []))

        g_local = G.build_graph(by_ch.get(k, []), dw, present)
        comm_local, next_local = G.stable_labels(G.louvain(g_local), labels_local, next_local)
        labels_local = comm_local or labels_local
        g_cum = G.build_graph(cum_interactions, dw, [c for c in cum_mentions if cum_mentions[c] > 0])
        comm_cum, next_cum = G.stable_labels(G.louvain(g_cum), labels_cum, next_cum)
        labels_cum = comm_cum

        local = G.analyse(g_local, local_mentions, comm_local)
        cumulative = G.analyse(g_cum, dict(cum_mentions), comm_cum)
        cur_ranks = {n.id: n.rank for n in cumulative.nodes}
        risers, fallers = G.rank_moves(prev_ranks, cur_ranks) if prev_ranks else ([], [])
        new_chars = sorted((c for c in present if c not in seen_chars), key=lambda c: -local_mentions[c])
        seen_chars.update(present)
        new_edges = [e for e in local.edges if (e.source, e.target) not in seen_edges]
        seen_edges.update((e.source, e.target) for e in local.edges)
        chapters.append(
            ChapterOut(
                index=k,
                local=local,
                cumulative=cumulative,
                insights=Insights(
                    risers=risers,
                    fallers=fallers,
                    new_characters=new_chars,
                    strongest_new_edge=new_edges[0] if new_edges else None,
                ),
            )
        )
        prev_ranks = cur_ranks

    final = chapters[-1].cumulative
    protagonist = final.nodes[0].id if final.nodes else cast.characters[0].id

    by_pair: dict[tuple[str, str], list[inter.Interaction]] = defaultdict(list)
    for i in interactions:
        by_pair[tuple(sorted((i.source, i.target)))].append(i)
    relationships = [
        RelationshipOut(
            source=e.source,
            target=e.target,
            weight=e.weight,
            quotes=representative_quotes(by_pair[(e.source, e.target)]),
        )
        for e in final.edges[:TOP_RELATIONSHIPS]
    ]

    characters = []
    for c in cast.characters:
        counts = per_ch[c.id]
        appears = [i + 1 for i, n in enumerate(counts) if n]
        if not appears:
            continue
        characters.append(
            CharacterOut(
                id=c.id,
                name=c.name,
                gender=c.gender,
                aliases=c.aliases,
                mentions=sum(counts),
                named_mentions=named[c.id],
                mentions_by_chapter=counts,
                first_chapter=appears[0],
                last_chapter=appears[-1],
                lines=lines[c.id],
            )
        )
    characters.sort(key=lambda c: -c.mentions)

    meta = BookMeta(
        slug=book.slug,
        title=book.title,
        author=book.author,
        gutenberg_id=book.gutenberg_id,
        chapters=[
            ChapterMeta(
                index=c.index,
                heading=c.heading,
                title=c.title,
                words=sum(count_words(s.text) for s in c.sentences),
                sentences=len(c.sentences),
            )
            for c in book.chapters
        ],
        coref_backend=bi.coref_backend,
        window=bi.window,
        dialogue_weight=dw,
    )
    return BookOut(
        book=meta,
        protagonist=protagonist,
        characters=characters,
        chapters=chapters,
        relationships=relationships,
    )


def _dump(model, path: Path) -> None:
    data: Any = model.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def export_book(slug: str, out_dir: Path = OUT_DIR) -> BookOut:
    out = build_book(slug)
    _dump(out, out_dir / f"{slug}.json")
    return out


def write_index(books: list[BookOut], out_dir: Path = OUT_DIR) -> IndexOut:
    entries = []
    for b in books:
        names = {c.id: c.name for c in b.characters}
        entries.append(
            IndexEntry(
                slug=b.book.slug,
                title=b.book.title,
                author=b.book.author,
                file=f"{b.book.slug}.json",
                chapters=len(b.book.chapters),
                cast_size=len(b.characters),
                protagonist=names.get(b.protagonist, b.protagonist),
                protagonist_id=b.protagonist,
                interactions=sum(e.co_occurrence + e.spoke_to for e in b.chapters[-1].cumulative.edges),
            )
        )
    idx = IndexOut(books=entries)
    _dump(idx, out_dir / "index.json")
    return idx


def export_all(slugs: list[str] | None = None, out_dir: Path = OUT_DIR) -> IndexOut:
    slugs = slugs or list(load_configs())
    books = [export_book(s, out_dir) for s in slugs]
    return write_index(books, out_dir)
