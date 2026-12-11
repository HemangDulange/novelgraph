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

## Phase 2 — Characters and alias resolution

- **NER runs without the parser (`exclude=[lemmatizer, parser]`) over sentences, cached in `data/cache/ner/`** — ~8 s per book on CPU; the parser adds nothing to NER quality.
- **NER only *seeds* surface forms; every surface is then re-counted with a gazetteer regex (longest match first)** — `en_core_web_sm` tags "Meg" as ORG 656/660 times and "Lydia" as ORG/GPE 143/157, so NER counts alone wildly undercount main characters.
- **A second detector, a title regex ("Mr./Mrs./Miss/Lady/Sir/Dr./Colonel … + Capitalised"), also seeds names; PERSON spans are extended left over a preceding title** — the small model usually leaves "Mrs." outside the span, which would merge Mr. and Mrs. Bennet.
- **Seed threshold 2 hits, keep characters with ≥ 6 mentions** — swept 4/5/6: 6 maximised mean F1 (0.835 / 0.896 / 0.943).
- **Places are filtered by the share of mentions after a locative preposition (≥ 0.35), skipping known first names and possessives ("at Trabb's")** — places score 0.5–0.85, people < 0.15; NER labels are useless for this (Longbourn: ORG 44, PERSON 20).
- **Single untitled tokens with NER PERSON share < 0.25 that are not known first names are dropped** — removes rivers, ships and clubs ("Danube", "Alpha") without touching "Meg".
- **Surnames and first names of seeded full names are added as surfaces ("James Ryder" → "Ryder"), after a first place-filter pass** — raises recall; deriving before the place filter produced "Castle" and "Moran".
- **Common-word surfaces ("Long", "Count", "Hill") are not counted at sentence starts** — "Long ago" is not Mrs. Long.
- **Alias resolution is a fixed sequence of small rules (gender cue → full-name merge → title/surname grouping → first-name/surname/nickname linking → overrides)** — each is unit-tested in isolation and the order makes failures explainable.
- **Female titles only merge with the same title; "Mrs./Lady/Aunt X" never link by surname** — "Mrs. X" is almost always the mother or wife, not "<Firstname> X" (Mrs. Westenra ≠ Lucy, Mrs. Pocket ≠ Sarah Pocket).
- **An ambiguous bare surname goes to the male group** — in these novels women are almost never called by bare surname ("Bingley" = Mr. Bingley).
- **Titles like Mr./Colonel/Dr. block first-name linking unless most of the group's mentions are untitled** — "Colonel Fitzwilliam" must not become Fitzwilliam Darcy, while "Mr. Herbert" should still join Herbert Pocket.
- **When several nickname groups claim one bare first name, it joins the largest** — "Margaret" goes to Meg, not Daisy.
- **Overrides are per-book YAML with `add/ignore/merge/separate/canonical/gender`** — the hard cases are plot facts (Charlotte becomes Mrs. Collins, Provis is Magwitch), not patterns.
- **Gold files carry a `minor` list of real but insignificant people, scored as neutral** — the detector correctly finds e.g. John Horner and Mrs. Oakshott; counting them as false positives would penalise correct detections. Play roles, dolls and pets are *not* minor and stay false positives.
- **Gold aliases must occur verbatim and be unique per book (`bench/verify_gold.py --fix`)** — "Alice" is both Alice Turner and Alice Rucastle in Sherlock, so it was removed from the gold alias list.
- **Report both full-pipeline and rules-only scores** — overrides were tuned on the same gold, so rules-only (0.844) is the honest generalisation estimate; full pipeline is 0.943.
- **Sherlock Holmes characters are resolved over the whole anthology, not per story** — keeps one cast/graph per book as the spec requires; name collisions across stories (two Alices, several Jameses) are the cost and are listed in the report.
