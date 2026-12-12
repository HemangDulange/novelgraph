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
- [x] fastcoref per chapter, cached; clusters mapped to characters
- [x] Heuristic coref fallback behind a config flag
- [x] Coref on all books; `bench/RUNTIME.md` (757k words in 636 s model time)
- [x] Sliding-window co-occurrence with VADER sentiment
- [x] Dialogue attribution (speaker + addressee), `spoke_to` interactions
- [x] `data/gold/dialogue_pp.yaml` (61 utterances) → `bench/DIALOGUE.md` (+ 31-utterance held-out set)
- [x] Tests

## Phase 4 — Graphs + analytics + evaluation report
- [x] Per-chapter and cumulative networkx graphs
- [x] Centralities, Louvain communities, protagonist, risers/fallers, appearances, screen time
- [x] `data/out/<slug>.json`, `data/out/index.json`, `docs/SCHEMA.md`
- [x] `make pipeline` end to end (~1 min with the coref cache)
- [x] `bench/REPORT.md`
- [x] Schema + analytics tests

## Phase 5 — Web viewer
- [x] Vite + React + TS + D3 app, literary styling
- [x] Library screen
- [x] Force graph with animated transitions
- [x] Chapter scrubber + play + cumulative toggle
- [x] Character panel, search, edge tooltips
- [x] Insights strip
- [x] Responsive; base path `/novelgraph/`
- [x] Vitest tests (19: chapter state, encodings, URL state, data loading incl. real data/out files)

## Phase 6 — Pages deploy + README + polish
- [ ] Pages deploy workflow
- [ ] Playwright screenshots + scrubber GIF
- [ ] README
- [ ] `novelgraph add <gutenberg-id>`
- [ ] `docs/RESUME.md`
- [ ] CI green, project complete

## Notes for next session
- Phases 1–5 complete. `cd web && npm run dev` (or `make dev`) serves the viewer at
  http://localhost:5173/novelgraph/. `make test` runs pytest + Vitest; `make lint` runs ruff + tsc.
- `scripts/look.py` screenshots the built site with the system Chrome (`/usr/bin/google-chrome`),
  because Playwright's browser download is blocked in this workspace; Phase 6 should reuse that
  approach for docs/screenshots.
- Next: Phase 6 — Pages deploy workflow, screenshots + GIF, README, `novelgraph add`, RESUME.md.
