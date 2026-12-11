# Decisions

One line per decision, with the reason. Newest at the bottom of each phase.

## Phase 1 — Setup and ingest

- **Offsets are into the normalized source** (UTF-8, BOM removed, CRLF→LF) — the Gutenberg files use CRLF; LF offsets are stable across platforms and `normalize()` is trivial to reproduce.
- **Python package lives in `pipeline/` with `pyproject.toml` at the repo root** — matches the required layout while keeping one `pip install -e .` and one ruff/pytest config.
- **Sentence splitting uses spaCy's `senter` instead of the dependency parser** — ~10× faster on CPU (all 5 books ingest in ~25 s) and accurate enough on narrative prose.
- **Paragraphs are blank-line blocks; `[Illustration …]` blocks are removed by bracket matching** — Pride and Prejudice has 162 illustration captions, some spanning several paragraphs and containing nested `[_Copyright…_]`.
- **Ingest output is cached in `data/cache/books/<slug>.json` keyed by the source SHA-1** — re-running is free; editing a raw text invalidates the cache automatically.
- **Per-book `end` regex is searched only after the last chapter heading** — Pride and Prejudice prints "CHISWICK PRESS" in both the front matter and the colophon.
- **Pride and Prejudice heading regex accepts `Chapter I.]` and `CHAPTER XIII` (no period)** — chapter I's heading sits inside an illustration caption and chapter XIII lacks the period; with both, the count is the expected 61.
- **Dracula ends at its "THE END" line** — the Gutenberg file includes Grosset & Dunlap advertisements after the novel.
- **Little Women is one 47-chapter sequence; the "PART 1"/"PART 2" markers are dropped** — Gutenberg #514 contains both parts with continuous chapter numbering (1–23, 24–47), so the expected count of 47 holds without special handling.
- **Sherlock Holmes: each of the 12 stories is a chapter; the in-story section numerals (I., II., …) are dropped as paragraphs** — required by the spec; the numerals carry no text.
- **Great Expectations: the "THIS IS THE END OF THE … STAGE" lines are dropped** — they are editorial stage markers, not narrative.
- **Chapter titles come from the heading (Sherlock), the next line (Dracula, Little Women) or nowhere (P&P, Great Expectations)** — this is how each edition prints them.
- **All five chapter counts match the expected values, so no two-part exceptions were needed.**
