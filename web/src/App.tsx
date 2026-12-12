import { useCallback, useEffect, useState } from "react";
import { BookView } from "./components/BookView";
import { Library } from "./components/Library";
import { parseHash, toHash, type ViewState } from "./lib/state";

export function App() {
  const [view, setView] = useState<ViewState>(() => parseHash(window.location.hash));

  useEffect(() => {
    const onHash = () => setView(parseHash(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const navigate = useCallback((next: ViewState, replace = false) => {
    const hash = toHash(next);
    if (hash !== window.location.hash) {
      if (replace) window.history.replaceState(null, "", hash);
      else window.history.pushState(null, "", hash);
    }
    setView(next);
  }, []);

  return (
    <div className="app">
      <header className="masthead">
        <a className="brand" href="#/" onClick={() => navigate({ slug: null, chapter: 1, mode: "cumulative", selected: null })}>
          <span className="brand-mark" aria-hidden="true">❦</span> NovelGraph
        </a>
        <span className="tagline">Character networks, chapter by chapter</span>
      </header>
      <main>
        {view.slug ? (
          <BookView key={view.slug} view={view} onChange={(v) => navigate(v, true)} />
        ) : (
          <Library onOpen={(slug) => navigate({ slug, chapter: 1, mode: "cumulative", selected: null })} />
        )}
      </main>
      <footer className="colophon">
        Texts from <a href="https://www.gutenberg.org/">Project Gutenberg</a>. Characters found with spaCy, pronouns
        resolved with fastcoref, dialogue attributed by rule.{" "}
        <a href="https://github.com/HemangDulange/novelgraph">Source code and evaluation</a>.
      </footer>
    </div>
  );
}
