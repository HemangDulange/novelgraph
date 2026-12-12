import { useEffect, useState } from "react";
import { loadIndex } from "../lib/data";
import type { IndexEntry } from "../lib/types";

export function Library({ onOpen }: { onOpen: (slug: string) => void }) {
  const [books, setBooks] = useState<IndexEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadIndex()
      .then((idx) => setBooks(idx.books))
      .catch((e: Error) => setError(e.message));
  }, []);

  return (
    <section className="library">
      <div className="library-intro">
        <h1>Who talks to whom, and when</h1>
        <p>
          Five public-domain novels, read by a pipeline that finds every character, works out who “he”, “she” and
          “Lizzy” refer to, attributes the dialogue, and builds the network of relationships one chapter at a time.
          Open a book and press play.
        </p>
      </div>
      {error && <p className="error">{error}</p>}
      {!books && !error && <p className="loading">Opening the library…</p>}
      <ul className="shelf">
        {books?.map((b) => (
          <li key={b.slug}>
            <button className="book-card" onClick={() => onOpen(b.slug)}>
              <span className="spine" aria-hidden="true" />
              <span className="card-title">{b.title}</span>
              <span className="card-author">{b.author}</span>
              <dl className="card-stats">
                <div>
                  <dt>Cast</dt>
                  <dd>{b.cast_size}</dd>
                </div>
                <div>
                  <dt>Chapters</dt>
                  <dd>{b.chapters}</dd>
                </div>
                <div>
                  <dt>Interactions</dt>
                  <dd>{b.interactions.toLocaleString()}</dd>
                </div>
              </dl>
              <span className="card-protagonist">
                At the centre: {b.protagonist}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
