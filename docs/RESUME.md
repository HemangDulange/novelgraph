# NovelGraph — resume material

Numbers are from `bench/REPORT.md` (five Project Gutenberg novels, 762k words).

## Resume bullets

- Built **NovelGraph**, an end-to-end NLP pipeline (Python, spaCy, fastcoref, networkx) that turns a raw novel into chapter-by-chapter character networks. It detects characters at **0.943 mean F1** (0.844 rules-only) and merges aliases at **0.985 pairwise F1**, evaluated against 160 hand-built gold characters across 5 books.
- Designed a rule-based dialogue attributor (speech tags, family-surname relations, vocatives, turn-taking) on top of CPU coreference. It reaches **96.7% speaker accuracy** on 61 hand-labelled utterances and **87.1%** on a held-out set, and processes **757k words in about 11 minutes on 2 CPU cores** with per-chapter caching and a heuristic fallback.
- Shipped a static **React + TypeScript + D3** viewer on GitHub Pages that animates network growth with centrality, Louvain communities and sentiment-coloured ties. It recovers the protagonist in **4/4** reference novels and is backed by **173 automated tests** (pytest, hypothesis, Vitest) in GitHub Actions CI.

## LinkedIn description

NovelGraph reads a novel, finds its characters, resolves who "he", "she" and "Lizzy" refer to, and builds the network of who talks to whom chapter by chapter, with an interactive viewer that animates how it evolves. It is evaluated against hand-made gold data (0.943 character F1, 96.7% dialogue attribution) and runs end to end on a laptop CPU.

Live demo: https://hemangdulange.github.io/novelgraph/ · Code: https://github.com/HemangDulange/novelgraph
