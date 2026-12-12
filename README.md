# NovelGraph

**An NLP pipeline that reads a novel, finds its characters, works out who “he”, “she” and “Lizzy” refer to, and builds a character network chapter by chapter, with a web viewer that animates how the network grows as you scrub through the book.**

**Live demo: <https://hemangdulange.github.io/novelgraph/>**

![Pride and Prejudice: the character network growing from chapter 1 to 61](docs/screenshots/scrubber.gif)

## Headline numbers

| | |
|---|---|
| Books | 5 Project Gutenberg novels, 762k words, 206 chapters |
| Character detection F1 | **0.943** mean across 5 books (0.844 with generic rules only) |
| Alias merging, pairwise F1 | **0.985** (*Elizabeth = Lizzy = Eliza = Miss Eliza Bennet*, while *Mr. Bennet ≠ Mrs. Bennet*) |
| Dialogue speaker accuracy | **0.967** on 61 hand-labelled P&P utterances; **0.871** on a held-out Little Women set |
| Protagonist detection | **4 / 4** (Elizabeth Bennet, Pip, Jo March, Sherlock Holmes); Dracula gives Van Helsing, [explained](bench/REPORT.md#sanity-checks) |
| Coreference runtime | 757k words in 636 s on 2 CPU cores (~1,190 words/s), no GPU, 1.7 GB RAM |
| Tests | 154 pytest + 19 Vitest, ruff + tsc clean, CI on every push |

Full numbers and failure analysis: [bench/REPORT.md](bench/REPORT.md).

## How it works

```mermaid
flowchart LR
    A[Gutenberg .txt] --> B[Ingest<br/>strip licence, split chapters,<br/>paragraphs, sentences]
    B --> C[Characters<br/>spaCy PERSON + title regex,<br/>gazetteer recount, place filter]
    C --> D[Alias resolution<br/>titles, names, nicknames,<br/>gender, overrides]
    B --> E[Coreference<br/>fastcoref per chapter,<br/>cached; heuristic fallback]
    D --> E
    E --> F[Dialogue attribution<br/>speech tags, relations,<br/>vocatives, turn-taking]
    E --> G[Co-occurrence<br/>3-sentence windows + VADER]
    F --> H[Graphs per chapter<br/>+ cumulative]
    G --> H
    H --> I[Analytics<br/>centrality, Louvain,<br/>risers, screen time]
    I --> J[data/out/*.json]
    J --> K[React + D3 viewer<br/>on GitHub Pages]
```

Every expensive step is cached in `data/cache/` (gitignored). The coreference output is also committed in compact form (`data/interim/`), so the graphs and the viewer rebuild in about a minute without torch.

### Finding characters and merging aliases

spaCy’s small model is a poor census-taker: it tags *Meg* as an organisation 656 times out of 660 and leaves *Mrs.* outside the PERSON span, which would merge Mr. and Mrs. Bennet. So NER only **seeds** candidate names. A title regex (“Mr./Mrs./Miss/Lady/Dr./Colonel + Name”) adds more seeds, and every surface form is then **re-counted with a gazetteer**, longest match first. Place names are filtered out by how often they follow *at / in / to / from* (places score 0.5–0.85, people under 0.15).

Alias resolution is a fixed sequence of small rules, each unit-tested:

1. **Gender cues** from titles, a first-name/nickname table and pronoun statistics.
2. **Full names** merge when first name (after nickname mapping) and surname agree: *Jo March = Josephine March*.
3. **Surname groups split by role.** *Mr.*, *Mrs.* and *Miss Bennet* stay apart; female titles only merge with the same title. A bare *Bingley* joins the male group, because women in these novels are almost never called by bare surname.
4. **Linking** by first name (*Elizabeth → Elizabeth Bennet*), nickname (*Lizzy → Elizabeth*) and surname (*Mr. Collins → William Collins*), when genders agree and one candidate dominates. *Mrs. X* and *Lady X* never link by surname, since that person is usually the mother or the wife.
5. **Per-book overrides** for plot facts no rule can know: Charlotte becomes *Mrs. Collins*, Provis is Magwitch, Hugh Boone is Neville St. Clair.

### Coreference and dialogue

fastcoref runs chapter by chapter in paragraph-aligned chunks of up to 1,200 words. Its clusters are mapped onto characters **mention by mention**: each pronoun takes the nearest named mention in its cluster whose gender agrees. Names *inside quotes* don't count as anchors for narration. That fixes a real failure: in P&P chapter 1, fastcoref puts “his lady” (Mrs. Bennet) in Mrs. Long’s cluster, because Mrs. Long is only named inside Mrs. Bennet’s speech. First-person narration resolves to the narrator (Pip, Watson, and in Dracula whoever’s diary section it is, read from headers like “_Dr. Seward’s Diary._”). If fastcoref isn’t installed, a heuristic takes over: the nearest preceding same-gender character in the paragraph.

Each paragraph of quoted speech is an *utterance*. Its speaker comes from, in order: a speech-verb tag (“said Mrs. Bennet”, “returned she”), with *his wife* / *her father* resolved through the family surname; a lead-in paragraph ending in “:”; an action beat; a reply to a vocative (“…, Lizzy?”); a lone “she said” matched by gender within the exchange; and A-B-A-B turn-taking. The addressee is a vocative name or the neighbouring speaker. Edge weight = co-occurrence episodes + 2 × dialogue turns.

## Evaluation

Hand-made gold sets in [`data/gold/`](data/gold): 160 characters with every alias verified against the text, plus 92 labelled dialogue utterances.

| Book | Chapters | Cast | Edges | Character F1 | Alias pair F1 | Protagonist |
|---|---|---|---|---|---|---|
| Dracula | 27 | 15 | 61 | 0.867 | 1.000 | Abraham Van Helsing |
| Pride and Prejudice | 61 | 31 | 294 | 0.954 | 1.000 | Elizabeth Bennet |
| The Adventures of Sherlock Holmes | 12 stories | 43 | 143 | 0.909 | 0.964 | Sherlock Holmes |
| Great Expectations | 59 | 38 | 235 | 1.000 | 1.000 | Pip |
| Little Women | 47 | 37 | 282 | 0.985 | 0.959 | Jo March |

| Dialogue gold set | Speaker accuracy | Addressee accuracy |
|---|---|---|
| Pride and Prejudice ch. 1–3, 61 utterances (development) | 0.967 | 0.883 |
| Little Women ch. 1, 31 utterances (held-out) | 0.871 (0.774 at first measurement) | — |
| Same P&P set with the heuristic coref fallback | 0.836 | 0.733 |

The overrides were written while looking at errors on these same gold sets, so treat **0.844, the rules-only character F1**, as the honest figure for an unseen book. Details: [CHARACTERS.md](bench/CHARACTERS.md), [DIALOGUE.md](bench/DIALOGUE.md), [RUNTIME.md](bench/RUNTIME.md).

### Where it fails

- **Sentiment lexicons miss period irony.** Darcy’s icy “You have said quite enough, madam…” after Elizabeth refuses him scores +0.93 with VADER, and the Count’s courteous business letters make Count Dracula – Peter Hawkins the warmest strong tie in *Dracula*. The viewer therefore colours ties relative to each book’s median tone.
- **Presence is not focus.** Count Dracula is mentioned 1,058 times but ranks 8th by centrality: after chapter 4 he is talked *about* rather than present with the hunters, while Van Helsing links every group.
- **Anthologies collide.** Sherlock Holmes is resolved as one cast, so *Alice* (Turner / Rucastle) and *James* (McCarthy / Windibank / Ryder) are ambiguous.
- **Multi-party conversation breaks turn-taking.** The held-out errors are the four March sisters talking without tags.
- **Rare names are missed.** Characters with fewer than 6 mentions, and names the small spaCy model never tags (Breckinridge, Toller).

More examples with numbers: [REPORT.md → Where it fails](bench/REPORT.md#where-it-fails).

## Screenshots

| Library | Character panel |
|---|---|
| ![Library of five books shown as cloth-bound covers](docs/screenshots/library.png) | ![Elizabeth Bennet's panel: aliases, centrality sparkline, closest ties with quotes](docs/screenshots/character-panel.png) |
| **Pride and Prejudice, chapter 1** | **Pride and Prejudice, final chapter** |
| ![The network after chapter 1](docs/screenshots/pride-and-prejudice-chapter-1.png) | ![The network after chapter 61](docs/screenshots/pride-and-prejudice-final.png) |

## Quickstart

```bash
git clone https://github.com/HemangDulange/novelgraph.git
cd novelgraph
make install     # Python package + dev/coref extras, spaCy model, web dependencies
make pipeline    # raw texts -> characters -> coref -> interactions -> graphs -> data/out/*.json + reports
make dev         # viewer at http://localhost:5173/novelgraph/
```

`make test` runs pytest and Vitest; `make lint` runs ruff and `tsc`. Without fastcoref (it pulls in torch), the pipeline keeps the committed coreference results in `data/interim/`. Use `novelgraph interactions all --backend heuristic --force` to rebuild with the fallback.

CLI:

```bash
novelgraph ingest pride-and-prejudice     # chapters, paragraphs, sentences (cached)
novelgraph stats all                      # chapter / sentence / word counts
novelgraph characters little-women        # detected cast with aliases
novelgraph interactions dracula           # coref + dialogue + interactions -> data/interim/
novelgraph export all                     # graphs + analytics -> data/out/
```

### Add any Gutenberg book

```bash
novelgraph add 84          # Frankenstein
```

`add` downloads `https://www.gutenberg.org/cache/epub/<id>/pg<id>.txt` into `data/raw/`, reads the title and author from the header, picks the chapter-heading pattern that yields the most body chapters (skipping the table of contents), appends a rule to `pipeline/novelgraph/books.yaml` and runs the pipeline. The book then appears in the viewer’s library. It recovers the correct chapter count for all five bundled books. For first-person novels, set `narrator:` in `books.yaml`, and add `overrides/<slug>.yaml` for aliases that need plot knowledge.

## Project structure

```
pipeline/novelgraph/   Python package and `novelgraph` CLI
  ingest.py            Gutenberg stripping, chapter rules (books.yaml), sentences with offsets
  characters.py        NER + title seeds, cleaning, gazetteer recount, place filter
  names.py, aliases.py name rules, nickname table, alias resolution, overrides/
  coref.py             fastcoref (cached) + heuristic fallback, narrators
  dialogue.py          quote attribution: speakers and addressees
  interactions.py      windowed co-occurrence, spoke_to, VADER sentiment
  graph.py, export.py  networkx graphs, centralities, Louvain, viewer JSON
  schema.py            pydantic schema of data/out (docs/SCHEMA.md)
  add.py               `novelgraph add <gutenberg-id>`
pipeline/tests/        pytest + hypothesis
data/raw/              the five Gutenberg texts
data/gold/             gold characters and dialogue labels
data/interim/          committed coref/interaction results (gzip)
data/out/              viewer JSON (index.json + one file per book)
bench/                 evaluation scripts and reports (REPORT.md)
web/                   Vite + React + TypeScript + D3 viewer, Vitest
scripts/capture.py     Playwright screenshots + scrubber GIF (ffmpeg)
docs/                  schema, screenshots, resume notes
```

## Tech stack

Python 3.11+, spaCy (`en_core_web_sm`), fastcoref (FCoref, CPU), networkx (Louvain, centralities), vaderSentiment, pydantic v2, typer, pytest + hypothesis, ruff. The front end is Vite, React 19, TypeScript, D3 (force layout, zoom, drag) and hand-written CSS, tested with Vitest. GitHub Actions runs lint and tests on every push and deploys the static viewer to GitHub Pages.

Texts are public domain, from [Project Gutenberg](https://www.gutenberg.org/).
