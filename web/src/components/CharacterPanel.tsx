import {
  centralitySeries,
  communityColour,
  graphAt,
  sentimentBaseline,
  sentimentColour,
  sentimentLabel,
  topRelationships,
} from "../lib/state";
import type { Book, Character, Mode } from "../lib/types";
import { chapterLabel } from "./Scrubber";
import { Sparkline } from "./Sparkline";

interface Props {
  book: Book;
  character: Character;
  chapter: number;
  mode: Mode;
  characters: Map<string, Character>;
  onSelect: (id: string | null) => void;
}

export function CharacterPanel({ book, character, chapter, mode, characters, onSelect }: Props) {
  const node = graphAt(book, chapter, mode).nodes.find((n) => n.id === character.id);
  const series = centralitySeries(book, character.id);
  const rels = topRelationships(book, character.id, chapter, mode, 5);
  const others = character.aliases.filter((a) => a !== character.name);
  const notYet = chapter < character.first_chapter;
  const baseline = sentimentBaseline(book);

  return (
    <aside className="panel" aria-label={`About ${character.name}`}>
      <button className="panel-close" onClick={() => onSelect(null)} aria-label="Close">
        ×
      </button>
      <h2>
        <span className="swatch" style={{ background: communityColour(node?.community ?? -1) }} />
        {character.name}
      </h2>
      {others.length > 0 && <p className="aliases">Also {others.slice(0, 8).join(", ")}</p>}
      <dl className="facts">
        <div>
          <dt>First appears</dt>
          <dd>{chapterLabel(book, character.first_chapter)}</dd>
        </div>
        <div>
          <dt>Mentions</dt>
          <dd>{character.mentions.toLocaleString()}</dd>
        </div>
        <div>
          <dt>Lines spoken</dt>
          <dd>{character.lines.toLocaleString()}</dd>
        </div>
        <div>
          <dt>Rank now</dt>
          <dd>{node ? `#${node.rank}` : "—"}</dd>
        </div>
      </dl>
      <h3>Centrality over the book</h3>
      <Sparkline values={series} current={chapter} />
      <h3>Closest ties {mode === "local" ? "this chapter" : "so far"}</h3>
      {notYet && <p className="muted">Not yet introduced at this point in the book.</p>}
      {!notYet && rels.length === 0 && <p className="muted">No interactions in this view.</p>}
      <ol className="ties">
        {rels.map((r) => {
          const other = characters.get(r.other);
          const q = r.quotes[r.quotes.length - 1];
          return (
            <li key={r.other}>
              <button className="tie-name" onClick={() => onSelect(r.other)}>
                {other?.name ?? r.other}
              </button>
              <span className="tie-meta">
                <span className="sent-dot" style={{ background: sentimentColour(r.edge.sentiment, baseline) }} />
                {sentimentLabel(r.edge.sentiment - baseline)} for this book, {r.edge.spoke_to} exchanges, {r.edge.co_occurrence} shared scenes
              </span>
              {q && (
                <blockquote>
                  “{q.text}”
                  <cite>
                    {q.speaker ? `${characters.get(q.speaker)?.name ?? q.speaker}, ` : ""}ch. {q.chapter}
                  </cite>
                </blockquote>
              )}
            </li>
          );
        })}
      </ol>
    </aside>
  );
}
