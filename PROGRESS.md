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
- Phases 1–3 complete.
- Character F1 0.943 (rules only 0.844). Dialogue speaker accuracy: P&P dev 0.967 (addressee
  0.883), Little Women held-out 0.871 (first measured 0.774). Heuristic coref: 0.836 on dev.
- `data/interim/<slug>.json.gz` holds resolved mentions, utterances and interactions for every
  book (fastcoref). Phase 4 should build graphs from these, so it does not need fastcoref.
  If the cast changes, re-run `novelgraph interactions all` (needs `pip install -e ".[coref]"`,
  ~11 min on CPU first time, seconds with the coref cache).
- Known issues: Sherlock co-occurrence is sparse because most "I" mentions were absorbed into
  coref clusters; multi-party conversations (four March sisters) break turn-taking.
