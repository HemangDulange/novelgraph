import { insightsAt } from "../lib/state";
import type { Book, Character } from "../lib/types";

interface Props {
  book: Book;
  chapter: number;
  characters: Map<string, Character>;
  onSelect: (id: string) => void;
}

export function InsightsStrip({ book, chapter, characters, onSelect }: Props) {
  const ins = insightsAt(book, chapter);
  const name = (id: string) => characters.get(id)?.name ?? id;
  const shown = ins.newCharacters.slice(0, 4);
  const more = ins.newCharacters.length - shown.length;
  return (
    <div className="insights" aria-live="polite">
      <div className="insight">
        <span className="insight-k">Biggest riser</span>
        {ins.riser ? (
          <span>
            <button className="link" onClick={() => onSelect(ins.riser!.id)}>
              {name(ins.riser.id)}
            </button>{" "}
            <span className="muted">
              from #{ins.riser.from} to #{ins.riser.to}
            </span>
          </span>
        ) : (
          <span className="muted">—</span>
        )}
      </div>
      <div className="insight">
        <span className="insight-k">New faces</span>
        {shown.length ? (
          <span>
            {shown.map((id, i) => (
              <span key={id}>
                {i > 0 && ", "}
                <button className="link" onClick={() => onSelect(id)}>
                  {name(id)}
                </button>
              </span>
            ))}
            {more > 0 && <span className="muted"> +{more}</span>}
          </span>
        ) : (
          <span className="muted">none</span>
        )}
      </div>
      <div className="insight">
        <span className="insight-k">Strongest new tie</span>
        {ins.strongestNew ? (
          <span>
            <button className="link" onClick={() => onSelect(ins.strongestNew!.source)}>
              {name(ins.strongestNew.source)}
            </button>{" "}
            and{" "}
            <button className="link" onClick={() => onSelect(ins.strongestNew!.target)}>
              {name(ins.strongestNew.target)}
            </button>
          </span>
        ) : (
          <span className="muted">—</span>
        )}
      </div>
    </div>
  );
}
