import type { Book, Graph } from "./types";

const g = (nodes: [string, number, number][], edges: [string, string, number, number][]): Graph => ({
  nodes: nodes.map(([id, ev, rank], i) => ({
    id,
    mentions: 10 - i,
    degree: 0.5,
    strength: 3,
    betweenness: 0,
    eigenvector: ev,
    community: i % 2,
    rank,
  })),
  edges: edges.map(([source, target, weight, sentiment]) => ({
    source,
    target,
    weight,
    co_occurrence: weight,
    spoke_to: 0,
    sentiment,
  })),
});

/** A three-chapter toy book: Ann and Bob meet, Cat arrives, Cat and Ann fall out. */
export function fixtureBook(): Book {
  return {
    schema_version: 1,
    book: {
      slug: "toy",
      title: "Toy",
      author: "Anon",
      gutenberg_id: 1,
      coref_backend: "heuristic",
      window: 3,
      dialogue_weight: 2,
      chapters: [1, 2, 3].map((i) => ({ index: i, heading: `Chapter ${i}`, title: i === 2 ? "THE ARRIVAL" : null, words: 100, sentences: 10 })),
    },
    protagonist: "ann",
    characters: [
      { id: "ann", name: "Ann Smith", gender: "female", aliases: ["Ann", "Annie", "Miss Smith"], mentions: 30, named_mentions: 20, mentions_by_chapter: [10, 10, 10], first_chapter: 1, last_chapter: 3, lines: 5 },
      { id: "bob", name: "Bob", gender: "male", aliases: ["Bob"], mentions: 12, named_mentions: 12, mentions_by_chapter: [6, 6, 0], first_chapter: 1, last_chapter: 2, lines: 2 },
      { id: "cat", name: "Cat", gender: "female", aliases: ["Cat", "Catherine"], mentions: 9, named_mentions: 9, mentions_by_chapter: [0, 4, 5], first_chapter: 2, last_chapter: 3, lines: 1 },
    ],
    chapters: [
      {
        index: 1,
        local: g([["ann", 0.7, 1], ["bob", 0.7, 2]], [["ann", "bob", 4, 0.3]]),
        cumulative: g([["ann", 0.7, 1], ["bob", 0.7, 2]], [["ann", "bob", 4, 0.3]]),
        insights: { risers: [], fallers: [], new_characters: ["ann", "bob"], strongest_new_edge: null },
      },
      {
        index: 2,
        local: g([["cat", 0.8, 1], ["bob", 0.5, 2], ["ann", 0.3, 3]], [["bob", "cat", 6, 0.1]]),
        cumulative: g([["ann", 0.6, 1], ["bob", 0.6, 2], ["cat", 0.5, 3]], [["ann", "bob", 4, 0.3], ["bob", "cat", 6, 0.1]]),
        insights: { risers: [{ id: "cat", from_rank: 9, to_rank: 3 }], fallers: [], new_characters: ["cat"], strongest_new_edge: null },
      },
      {
        index: 3,
        local: g([["ann", 0.7, 1], ["cat", 0.7, 2]], [["ann", "cat", 8, -0.6]]),
        cumulative: g(
          [["ann", 0.62, 1], ["cat", 0.6, 2], ["bob", 0.5, 3]],
          [["ann", "cat", 8, -0.6], ["bob", "cat", 6, 0.1], ["ann", "bob", 4, 0.3]],
        ),
        insights: {
          risers: [{ id: "cat", from_rank: 3, to_rank: 2 }],
          fallers: [{ id: "bob", from_rank: 2, to_rank: 3 }],
          new_characters: [],
          strongest_new_edge: { source: "ann", target: "cat", weight: 8, co_occurrence: 8, spoke_to: 0, sentiment: -0.6 },
        },
      },
    ],
    relationships: [
      {
        source: "ann",
        target: "cat",
        weight: 8,
        quotes: [
          { text: "I never liked you", chapter: 3, type: "spoke_to", speaker: "ann", sentiment: -0.4 },
        ],
      },
      {
        source: "ann",
        target: "bob",
        weight: 4,
        quotes: [
          { text: "Good morning, Bob", chapter: 1, type: "spoke_to", speaker: "ann", sentiment: 0.4 },
          { text: "Farewell then", chapter: 2, type: "spoke_to", speaker: "bob", sentiment: 0.1 },
        ],
      },
    ],
  };
}
