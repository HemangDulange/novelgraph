# NovelGraph — Specification

NovelGraph reads a novel, finds its characters, works out who "he", "she" and
nicknames refer to, and builds a character relationship graph chapter by
chapter. A static web viewer animates how the network evolves as you scrub
through the book. The live demo is served from GitHub Pages at
<https://hemangdulange.github.io/novelgraph/>.

## Goals

- **End-to-end and reproducible.** `make pipeline` turns `data/raw/*.txt` into
  `data/out/*.json` with no network, no GPU and no API keys.
- **Measured.** Every NLP stage that can be wrong is evaluated against
  hand-made gold data and the numbers are published in `bench/`.
- **Explainable.** The viewer shows *why* two characters are linked (quote
  snippets, interaction counts, sentiment), not just that they are.
- **Cheap.** Runs on 2 CPU cores with < 4 GB RAM. Every expensive step is
  cached in `data/cache/` (gitignored); final outputs are committed.

## Non-goals

- No backend server; the viewer is a static site reading precomputed JSON.
- No paid services or hosted models.
- Not a general literary-analysis toolkit: one task (character networks), done well.

## Books

| slug | Gutenberg id | chapter unit |
|---|---|---|
| dracula | 345 | chapter (27) |
| pride-and-prejudice | 1342 | chapter (61) |
| sherlock-holmes | 1661 | story (12) — each story is a "chapter" |
| great-expectations | 1400 | chapter (59) |
| little-women | 514 | chapter (47; Parts 1 and 2 numbered continuously) |

Raw texts live in `data/raw/<slug>.txt`, downloaded once in Phase 1 and never
re-downloaded. New books can be added with `novelgraph add <gutenberg-id>`.

## Repository layout

```
pipeline/novelgraph/   Python package (CLI: `novelgraph`)
pipeline/tests/        pytest + hypothesis tests
data/raw/              Gutenberg plain texts (committed)
data/gold/             hand-made gold annotations (committed)
data/cache/            expensive intermediate results (gitignored)
data/out/              final JSON consumed by the viewer (committed)
web/                   Vite + React + TypeScript + D3 viewer
bench/                 evaluation scripts and reports
docs/                  schema, screenshots, write-ups
```

## Stack

- Python 3.11+, spaCy (`en_core_web_sm`), fastcoref (`FCoref`, CPU),
  networkx, vaderSentiment, pydantic v2, typer, pytest, hypothesis, ruff.
- Vite + React + TypeScript + D3 (force layout), hand-written CSS, Vitest.
- GitHub Actions: lint + tests on every push; build + deploy to Pages on `main`.

## Pipeline

### 1. Ingest (`novelgraph.ingest`)

- Decode UTF-8, drop the BOM, convert CRLF/CR to LF. This *normalized source*
  is the coordinate system for every character offset in the project.
- Keep only the text between the Gutenberg `*** START OF ...` and
  `*** END OF ...` markers.
- Split chapters with per-book rules in `pipeline/novelgraph/books.yaml`:
  a heading regex, where the chapter title comes from (`heading`,
  `next_line`, `none`), an optional `end` regex that cuts back matter
  (publisher ads, printer's colophon; searched only after the last heading),
  and `drop_paragraphs` regexes for non-story lines (section numerals,
  part markers).
- Paragraphs are blank-line separated blocks; `[Illustration ...]` blocks are
  removed with bracket matching (they can span paragraphs and nest).
- Sentences are split with spaCy's statistical sentence recognizer
  (`senter`), which is much faster than the parser on CPU.
- Output: a pydantic `Book` → `Chapter` → `Paragraph` → `Sentence`, each with
  `start`/`end` offsets such that `source[start:end] == sentence.text`.
  Cached to `data/cache/books/<slug>.json`, keyed by the source SHA-1.

### 2. Characters and alias resolution (`novelgraph.characters`, `novelgraph.aliases`)

- Run spaCy NER over sentences; keep `PERSON` spans.
- Clean spans: strip possessives (`'s`, `’s`), surrounding punctuation,
  leading articles; drop honorific-only spans ("Mr.", "Sir"), all-caps
  headers, spans with digits, and a small stoplist of frequent false
  positives (e.g. "God", interjections).
- Keep names mentioned at least `min_mentions` times (default from config).
- Alias resolution merges surface forms into characters using:
  1. title stripping (Mr., Mrs., Miss, Dr., Lord, Lady, Sir, Colonel, Captain,
     Professor, Madame, Uncle, Aunt, …) with the title kept as a gender cue;
  2. first-name / surname linking ("Elizabeth Bennet" ⊇ "Elizabeth");
  3. a nickname table `pipeline/novelgraph/nicknames.yaml`
     (Lizzy/Eliza → Elizabeth, Jo → Josephine, Pip → Philip, …);
  4. gender agreement from titles and pronoun statistics, so
     "Mr. Bennet" and "Mrs. Bennet" stay separate;
  5. ambiguous bare surnames ("Bennet") attach to the most frequent
     compatible character or stay unresolved;
  6. per-book overrides `pipeline/novelgraph/overrides/<slug>.yaml` for the
     hard cases (forced merges, forced splits, ignored names, canonical names).
- Gold sets in `data/gold/<slug>.yaml`: canonical name, aliases that occur
  verbatim in the text, gender; 15–40 characters per book.
- `bench/eval_characters.py` reports character precision/recall/F1 and
  pairwise alias-merge precision/recall per book → `bench/CHARACTERS.md`.
  Target: mean character F1 ≥ 0.85.

### 3. Coreference, interactions, dialogue (`novelgraph.coref`, `novelgraph.interactions`, `novelgraph.dialogue`)

- fastcoref `FCoref` on CPU, chapter by chapter in paragraph-aligned chunks
  that fit memory; cached in `data/cache/coref/<slug>/<chapter>.json`.
- A coref cluster is mapped to the character that its named mentions vote for.
- Heuristic fallback (config flag `coref.backend: heuristic`, also used
  automatically if fastcoref cannot be imported or fails): a pronoun refers to
  the nearest preceding gender-matching character in the same paragraph.
- Interactions:
  - `co_occurrence`: resolved characters within a sliding window of
    `window` sentences (default 3), with chapter, sentence index and the VADER
    compound sentiment of the window text.
  - `spoke_to`: from dialogue attribution.
- Dialogue attribution: detect quotes; speaker from speech-verb patterns
  ("said X", "X replied", "cried Mrs. Bennet"), coref-resolved pronouns, and
  turn-taking alternation in back-and-forth exchanges; addressee = previous
  speaker in an alternating exchange (or a vocative name in the quote).
- Gold: 60 hand-labelled quotes from Pride and Prejudice ch. 1–3
  (`data/gold/dialogue_pp.yaml`); accuracy in `bench/DIALOGUE.md`.
  Runtimes in `bench/RUNTIME.md`.

### 4. Graphs and analytics (`novelgraph.graph`, `novelgraph.export`)

- networkx graph per chapter and cumulative up to each chapter.
- Edge weight = co-occurrences + 2 × dialogue interactions; edges carry mean
  sentiment and counts by interaction type.
- Per chapter: degree, betweenness and eigenvector centrality, Louvain
  communities, rank risers/fallers, first/last appearance, mentions per
  chapter ("screen time"). Protagonist = highest cumulative eigenvector
  centrality at the final chapter.
- Export `data/out/<slug>.json` (schema in `docs/SCHEMA.md`, validated by
  pydantic) and `data/out/index.json`. Quote snippets ≤ 25 words.
- `bench/REPORT.md` combines all evaluation numbers, sanity checks and a
  "where it fails" section.

### 5. Web viewer (`web/`)

- Library screen of book cards (cast size, chapters, protagonist).
- D3 force-directed graph: node size = centrality, colour = community,
  edge width = weight, edge colour = sentiment (red → grey → green),
  animated transitions between chapters.
- Chapter scrubber with play button; "this chapter" vs "cumulative" toggle.
- Character panel: aliases, first appearance, centrality sparkline, top 5
  relationships with quote snippets. Search to highlight; edge tooltips.
- Insights strip: biggest riser, new characters, strongest new relationship.
- Literary look (paper background, ink text, serif headings), responsive to
  phone widths. Vite base path `/novelgraph/`.

### 6. Deploy and polish

- GitHub Pages workflow (`upload-pages-artifact` + `deploy-pages`).
- Playwright screenshots and a scrubber GIF in `docs/screenshots/`.
- README with demo, numbers, pipeline diagram, evaluation and failure cases.
- `novelgraph add <gutenberg-id>` to add any Gutenberg book.

## Make targets

| target | does |
|---|---|
| `make install` | install the Python package (dev + coref extras), spaCy model, web deps |
| `make test` | pytest (+ Vitest once `web/` exists) |
| `make lint` | ruff check + ruff format --check (+ tsc once `web/` exists) |
| `make pipeline` | run the whole pipeline for all books from `data/raw` |
| `make web` | build the static viewer |
| `make dev` | run the viewer dev server |

## Quality bar

- Tests for every module; `make test` passes before every push; tests are
  never deleted or skipped to make them pass.
- Decisions are recorded in `DECISIONS.md` with a one-line reason.
- Progress is tracked in `PROGRESS.md`.
