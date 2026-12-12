# Viewer data schema (`data/out/`)

The web viewer reads static JSON produced by `novelgraph export` (`make pipeline`). The
Python source of truth is `pipeline/novelgraph/schema.py` (pydantic v2); the test suite
validates every committed file against it. Current `schema_version`: **1**.

## `index.json`

```jsonc
{
  "schema_version": 1,
  "books": [
    {
      "slug": "pride-and-prejudice",
      "title": "Pride and Prejudice",
      "author": "Jane Austen",
      "file": "pride-and-prejudice.json",   // relative to index.json
      "chapters": 61,
      "cast_size": 31,                       // characters in the book file
      "protagonist": "Elizabeth Bennet",     // display name
      "protagonist_id": "elizabeth-bennet",
      "interactions": 5148                   // co-occurrence episodes + dialogue turns
    }
  ]
}
```

## `<slug>.json`

```jsonc
{
  "schema_version": 1,
  "book": {
    "slug": "…", "title": "…", "author": "…", "gutenberg_id": 1342,
    "chapters": [ { "index": 1, "heading": "Chapter I.", "title": null, "words": 852, "sentences": 37 } ],
    "coref_backend": "fastcoref",   // or "heuristic"
    "window": 3,                    // co-occurrence window in sentences
    "dialogue_weight": 2.0          // weight of one spoke_to interaction
  },
  "protagonist": "elizabeth-bennet",  // highest eigenvector centrality in the final cumulative graph
  "characters": [
    {
      "id": "elizabeth-bennet",       // stable slug, used everywhere else
      "name": "Elizabeth Bennet",
      "gender": "female",             // male | female | unknown
      "aliases": ["Elizabeth", "Lizzy", "Miss Eliza", "…"],   // most frequent first
      "mentions": 4171,               // names + resolved pronouns + first-person narration
      "named_mentions": 805,
      "mentions_by_chapter": [12, 3, …],   // "screen time"; length = number of chapters
      "first_chapter": 1,
      "last_chapter": 61,
      "lines": 291                    // dialogue utterances attributed to this character
    }
  ],
  "chapters": [
    {
      "index": 1,
      "local":      { "nodes": [Node], "edges": [Edge] },   // this chapter only
      "cumulative": { "nodes": [Node], "edges": [Edge] },   // chapters 1..index
      "insights": {
        "risers":  [ { "id": "…", "from_rank": 7, "to_rank": 3 } ],   // cumulative rank vs previous chapter, max 3
        "fallers": [ { "id": "…", "from_rank": 2, "to_rank": 5 } ],
        "new_characters": ["…"],                                      // first appearance, most mentioned first
        "strongest_new_edge": Edge | null                             // heaviest pair not seen in earlier chapters
      }
    }
  ],
  "relationships": [                  // strongest 60 final edges, heaviest first
    {
      "source": "…", "target": "…", "weight": 426.0,
      "quotes": [                      // up to 3, chronological, each <= 25 words
        { "text": "…", "chapter": 34, "type": "spoke_to", "speaker": "fitzwilliam-darcy", "sentiment": 0.93 }
      ]
    }
  ]
}
```

### Node

| field | meaning |
|---|---|
| `id` | character id |
| `mentions` | mentions in this chapter (`local`) or chapters 1..k (`cumulative`) |
| `degree` | networkx degree centrality (unweighted, normalised by n-1) |
| `strength` | sum of incident edge weights |
| `betweenness` | normalised betweenness with distance = 1 / weight |
| `eigenvector` | weighted eigenvector centrality (unit length) |
| `community` | Louvain community (seed 42); labels are matched to the previous chapter's so colours stay stable while scrubbing |
| `rank` | 1 = highest eigenvector centrality in this graph; nodes are sorted by rank |

Nodes include every character mentioned in the chapter (local) or so far (cumulative), even
with no edges.

### Edge

| field | meaning |
|---|---|
| `source`, `target` | character ids, `source < target` (undirected) |
| `weight` | `co_occurrence + dialogue_weight × spoke_to` |
| `co_occurrence` | co-occurrence episodes (both mentioned within a `window`-sentence span) |
| `spoke_to` | dialogue turns between the two, either direction |
| `sentiment` | mean VADER compound score of the windows / utterances, in [-1, 1] |

Edges are sorted by weight, heaviest first.
