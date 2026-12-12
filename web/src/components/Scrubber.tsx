import type { Book, Mode } from "../lib/types";

interface Props {
  book: Book;
  chapter: number;
  mode: Mode;
  playing: boolean;
  onChapter: (c: number) => void;
  onMode: (m: Mode) => void;
  onPlay: () => void;
}

export function chapterLabel(book: Book, chapter: number): string {
  const meta = book.book.chapters[chapter - 1];
  const unit = book.book.slug === "sherlock-holmes" ? "Story" : "Chapter";
  return meta?.title ? `${unit} ${chapter}: ${titleCase(meta.title)}` : `${unit} ${chapter}`;
}

function titleCase(s: string): string {
  return s.toLowerCase().replace(/(^|[\s(“"'-])(\p{L})/gu, (_, a: string, b: string) => a + b.toUpperCase());
}

export function Scrubber({ book, chapter, mode, playing, onChapter, onMode, onPlay }: Props) {
  const n = book.chapters.length;
  return (
    <div className="scrubber">
      <button className="play" onClick={onPlay} aria-label={playing ? "Pause" : "Play"} title={playing ? "Pause" : "Play"}>
        {playing ? "❚❚" : "▶"}
      </button>
      <div className="scrub-track">
        <input
          type="range"
          min={1}
          max={n}
          step={1}
          value={chapter}
          aria-label="Chapter"
          onChange={(e) => onChapter(Number(e.target.value))}
        />
        <div className="scrub-label">
          <strong>{chapterLabel(book, chapter)}</strong>
          <span className="muted">
            {" "}
            of {n}
          </span>
        </div>
      </div>
      <div className="mode-toggle" role="radiogroup" aria-label="Graph scope">
        <button role="radio" aria-checked={mode === "local"} className={mode === "local" ? "on" : ""} onClick={() => onMode("local")}>
          This chapter
        </button>
        <button
          role="radio"
          aria-checked={mode === "cumulative"}
          className={mode === "cumulative" ? "on" : ""}
          onClick={() => onMode("cumulative")}
        >
          So far
        </button>
      </div>
    </div>
  );
}
