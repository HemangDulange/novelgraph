import { useEffect, useMemo, useState } from "react";
import { loadBook } from "../lib/data";
import {
  characterMap,
  clampChapter,
  COMMUNITY_COLOURS,
  graphAt,
  nextChapter,
  searchCharacters,
  sentimentBaseline,
  visibleEdges,
  type ViewState,
} from "../lib/state";
import type { Book } from "../lib/types";
import { CharacterPanel } from "./CharacterPanel";
import { EdgeTooltip } from "./EdgeTooltip";
import { ForceGraph, type EdgeHover } from "./ForceGraph";
import { InsightsStrip } from "./InsightsStrip";
import { Scrubber } from "./Scrubber";

const PLAY_MS = 1400;

interface Props {
  view: ViewState;
  onChange: (v: ViewState) => void;
}

export function BookView({ view, onChange }: Props) {
  const [book, setBook] = useState<Book | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [query, setQuery] = useState("");
  const [hover, setHover] = useState<EdgeHover | null>(null);

  useEffect(() => {
    loadBook(view.slug!)
      .then(setBook)
      .catch((e: Error) => setError(e.message));
  }, [view.slug]);

  const chapter = book ? clampChapter(book, view.chapter) : 1;
  const set = (patch: Partial<ViewState>) => onChange({ ...view, chapter, ...patch });

  useEffect(() => {
    if (!playing || !book) return;
    const t = window.setTimeout(() => {
      const nx = nextChapter(book, chapter);
      if (nx === null) setPlaying(false);
      else onChange({ ...view, chapter: nx });
    }, PLAY_MS);
    return () => window.clearTimeout(t);
  }, [playing, book, chapter, view, onChange]);

  const characters = useMemo(() => (book ? characterMap(book) : new Map()), [book]);
  const graph = useMemo(() => (book ? graphAt(book, chapter, view.mode) : null), [book, chapter, view.mode]);
  const edges = useMemo(() => (graph ? visibleEdges(graph) : []), [graph]);
  const baseline = useMemo(() => (book ? sentimentBaseline(book) : 0), [book]);
  const highlighted = useMemo(() => new Set(book ? searchCharacters(book, query) : []), [book, query]);

  if (error) return <p className="error">{error}</p>;
  if (!book || !graph) return <p className="loading">Reading…</p>;

  const selected = view.selected && characters.has(view.selected) ? characters.get(view.selected)! : null;
  const communities = [...new Set(graph.nodes.map((n) => n.community))].filter((c) => c >= 0).sort((a, b) => a - b);

  return (
    <section className="book-view">
      <div className="book-head">
        <div>
          <h1>{book.book.title}</h1>
          <p className="byline">
            {book.book.author}. {book.characters.length} characters across {book.chapters.length}{" "}
            {book.book.slug === "sherlock-holmes" ? "stories" : "chapters"}.
          </p>
        </div>
        <label className="search">
          <span className="sr-only">Find a character</span>
          <input
            type="search"
            placeholder="Find a character…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && highlighted.size) set({ selected: [...highlighted][0] });
            }}
          />
          {query && <span className="search-count">{highlighted.size} found</span>}
        </label>
      </div>

      <Scrubber
        book={book}
        chapter={chapter}
        mode={view.mode}
        playing={playing}
        onChapter={(c) => {
          setPlaying(false);
          set({ chapter: c });
        }}
        onMode={(m) => set({ mode: m })}
        onPlay={() => {
          if (!playing && chapter === book.chapters.length) set({ chapter: 1 });
          setPlaying(!playing);
        }}
      />
      <InsightsStrip book={book} chapter={chapter} characters={characters} onSelect={(id) => set({ selected: id })} />

      <div className={`stage ${selected ? "with-panel" : ""}`}>
        <div className="graph-wrap">
          <ForceGraph
            graph={graph}
            edges={edges}
            baseline={baseline}
            characters={characters}
            selected={selected?.id ?? null}
            highlighted={highlighted}
            onSelect={(id) => set({ selected: id })}
            onEdgeHover={setHover}
          />
          {graph.nodes.length === 0 && <p className="empty">No named characters in this chapter.</p>}
          <div className="legend" aria-hidden="true">
            <span>
              <i className="leg-node" /> Size shows centrality
            </span>
            <span>
              {communities.slice(0, 6).map((c) => (
                <i key={c} className="leg-dot" style={{ background: COMMUNITY_COLOURS[c % COMMUNITY_COLOURS.length] }} />
              ))}{" "}
              Colour shows community
            </span>
            <span>
              <i className="leg-edge neg" />
              <i className="leg-edge neu" />
              <i className="leg-edge pos" /> Line colour shows tone, colder or warmer than usual for this book
            </span>
          </div>
        </div>
        {selected && (
          <CharacterPanel
            book={book}
            character={selected}
            chapter={chapter}
            mode={view.mode}
            characters={characters}
            onSelect={(id) => set({ selected: id })}
          />
        )}
      </div>
      {hover && <EdgeTooltip hover={hover} book={book} chapter={chapter} characters={characters} />}
    </section>
  );
}
