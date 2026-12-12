import { edgeKey, sentimentBaseline, sentimentLabel } from "../lib/state";
import type { Book, Character } from "../lib/types";
import type { EdgeHover } from "./ForceGraph";

interface Props {
  hover: EdgeHover;
  book: Book;
  chapter: number;
  characters: Map<string, Character>;
}

export function EdgeTooltip({ hover, book, chapter, characters }: Props) {
  const { edge } = hover;
  const rel = book.relationships.find((r) => edgeKey(r.source, r.target) === edgeKey(edge.source, edge.target));
  const quote = rel?.quotes.filter((q) => q.chapter <= chapter).at(-1);
  const name = (id: string) => characters.get(id)?.name ?? id;
  const left = Math.min(hover.x + 14, window.innerWidth - 290);
  const top = Math.min(hover.y + 14, window.innerHeight - 160);
  return (
    <div className="tooltip" style={{ left, top }} role="tooltip">
      <strong>
        {name(edge.source)} and {name(edge.target)}
      </strong>
      <div>
        {edge.spoke_to} exchanges, {edge.co_occurrence} shared scenes
      </div>
      <div>
        {sentimentLabel(edge.sentiment - sentimentBaseline(book))} for this book (VADER {edge.sentiment >= 0 ? "+" : ""}
        {edge.sentiment.toFixed(2)})
      </div>
      {quote && <blockquote>“{quote.text}”</blockquote>}
    </div>
  );
}
