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
- [x] Pages deploy workflow (`.github/workflows/pages.yml`)
- [x] Playwright screenshots + scrubber GIF (`scripts/capture.py`, `make screenshots`)
- [x] README
- [x] `novelgraph add <gutenberg-id>` (tested end to end on Frankenstein, #84)
- [x] `docs/RESUME.md`
- [x] CI green, project complete

## Status: complete ✅

All six phases are done. Live demo: https://hemangdulange.github.io/novelgraph/

- Character F1 0.943 (rules only 0.844), alias pair F1 0.985.
- Dialogue speaker accuracy 0.967 (dev) / 0.871 (held-out), addressee 0.883.
- Protagonists 4/4; Dracula → Van Helsing, explained in bench/REPORT.md.
- 154 pytest + 19 Vitest tests; ruff + tsc clean; CI and Pages deploy on push to main.

## Known issues
- Sherlock Holmes is resolved as one cast across 12 stories, so reused first names collide.
- Turn-taking assumes two speakers; untagged multi-party dialogue is misattributed.
- VADER misreads period irony and politeness (edge colours are relative to each book's median).
- Characters with < 6 mentions are dropped; books added via `novelgraph add` get no narrator
  config or overrides unless added by hand.

## Future ideas
- Per-story casts for anthologies (Sherlock) with a cross-story "recurring characters" layer.
- A small fine-tuned speaker-attribution model trained on the rule output plus gold corrections.
- Replace VADER with a sentence-level sentiment model calibrated on 19th-century prose.
- Directed dialogue edges (who addresses whom more) and a "conversation share" view.
- Character arcs: plot centrality and sentiment per character as small multiples.
- Automatic narrator detection for first-person books added via `novelgraph add`.
- Compare two books side by side; search across the library.
- Shrink per-book JSON (delta-encode cumulative graphs) for faster mobile loads.
