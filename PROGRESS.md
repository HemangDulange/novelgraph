# Progress

## Phase 1 — Setup + ingest
- [x] Folder layout, SPEC.md, PROGRESS.md, DECISIONS.md
- [x] Makefile (install, test, lint, pipeline, web, dev), pyproject.toml, .gitignore
- [x] GitHub Actions CI (ruff + pytest)
- [x] Download 5 Gutenberg books into `data/raw/`
- [x] Gutenberg header/footer stripping
- [x] Per-book chapter rules in `pipeline/novelgraph/books.yaml`
- [x] Paragraph + sentence splitting (spaCy senter) with offsets
- [x] Pydantic `Book` model with chapters → paragraphs → sentences
- [x] CLI: `novelgraph ingest <slug>`, `novelgraph stats <slug>`
- [x] Tests: no license text, chapter counts, offset round-trip, helpers

## Phase 2 — Characters + alias resolution + gold sets
- [x] Gold character files `data/gold/<slug>.yaml` (aliases verified against text)
- [x] spaCy PERSON detection with cleaning and frequency threshold
- [x] Alias resolution: titles, first/surname linking, nickname table, gender, overrides
- [x] `bench/eval_characters.py` → `bench/CHARACTERS.md`
- [x] Mean character F1 ≥ 0.85 (0.943 full pipeline; 0.844 rules only)
- [x] Tests for each resolution rule

## Phase 3 — Coreference + interactions + dialogue
- [ ] fastcoref per chapter, cached; clusters mapped to characters
- [ ] Heuristic coref fallback behind a config flag
- [ ] Coref on all books; `bench/RUNTIME.md`
- [ ] Sliding-window co-occurrence with VADER sentiment
- [ ] Dialogue attribution (speaker + addressee), `spoke_to` interactions
- [ ] `data/gold/dialogue_pp.yaml` (60 quotes) → `bench/DIALOGUE.md`
- [ ] Tests

## Phase 4 — Graphs + analytics + evaluation report
- [ ] Per-chapter and cumulative networkx graphs
- [ ] Centralities, Louvain communities, protagonist, risers/fallers, appearances, screen time
- [ ] `data/out/<slug>.json`, `data/out/index.json`, `docs/SCHEMA.md`
- [ ] `make pipeline` end to end
- [ ] `bench/REPORT.md`
- [ ] Schema + analytics tests

## Phase 5 — Web viewer
- [ ] Vite + React + TS + D3 app, literary styling
- [ ] Library screen
- [ ] Force graph with animated transitions
- [ ] Chapter scrubber + play + cumulative toggle
- [ ] Character panel, search, edge tooltips
- [ ] Insights strip
- [ ] Responsive; base path `/novelgraph/`
- [ ] Vitest tests

## Phase 6 — Pages deploy + README + polish
- [ ] Pages deploy workflow
- [ ] Playwright screenshots + scrubber GIF
- [ ] README
- [ ] `novelgraph add <gutenberg-id>`
- [ ] `docs/RESUME.md`
- [ ] CI green, project complete

## Notes for next session
- Phases 1–2 complete. Character F1 (full pipeline): Dracula 0.867, P&P 0.954, Sherlock 0.909,
  Great Expectations 1.000, Little Women 0.985 — mean 0.943. Rules only: 0.844.
- Known misses: low-frequency characters (< 6 mentions, e.g. Sister Agatha, Mrs. Younge) and
  Sherlock names NER never tags (Breckinridge, Toller). Sherlock is resolved as one cast across
  all 12 stories, so reused first names (James, John, Alice) are ambiguous.
- `novelgraph characters <slug>` prints the cast; `make pipeline` runs ingest + characters + eval.
