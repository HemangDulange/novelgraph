// Mirrors pipeline/novelgraph/schema.py (schema_version 1). See docs/SCHEMA.md.

export const SCHEMA_VERSION = 1;

export type Gender = "male" | "female" | "unknown";

export interface ChapterMeta {
  index: number;
  heading: string;
  title: string | null;
  words: number;
  sentences: number;
}

export interface BookMeta {
  slug: string;
  title: string;
  author: string;
  gutenberg_id: number;
  chapters: ChapterMeta[];
  coref_backend: string;
  window: number;
  dialogue_weight: number;
}

export interface Character {
  id: string;
  name: string;
  gender: Gender;
  aliases: string[];
  mentions: number;
  named_mentions: number;
  mentions_by_chapter: number[];
  first_chapter: number;
  last_chapter: number;
  lines: number;
}

export interface GraphNode {
  id: string;
  mentions: number;
  degree: number;
  strength: number;
  betweenness: number;
  eigenvector: number;
  community: number;
  rank: number;
}

export interface GraphEdge {
  source: string;
  target: string;
  weight: number;
  co_occurrence: number;
  spoke_to: number;
  sentiment: number;
}

export interface Graph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface RankMove {
  id: string;
  from_rank: number;
  to_rank: number;
}

export interface Insights {
  risers: RankMove[];
  fallers: RankMove[];
  new_characters: string[];
  strongest_new_edge: GraphEdge | null;
}

export interface Chapter {
  index: number;
  local: Graph;
  cumulative: Graph;
  insights: Insights;
}

export interface Quote {
  text: string;
  chapter: number;
  type: "spoke_to" | "co_occurrence";
  speaker: string | null;
  sentiment: number;
}

export interface Relationship {
  source: string;
  target: string;
  weight: number;
  quotes: Quote[];
}

export interface Book {
  schema_version: number;
  book: BookMeta;
  protagonist: string;
  characters: Character[];
  chapters: Chapter[];
  relationships: Relationship[];
}

export interface IndexEntry {
  slug: string;
  title: string;
  author: string;
  file: string;
  chapters: number;
  cast_size: number;
  protagonist: string;
  protagonist_id: string;
  interactions: number;
}

export interface Index {
  schema_version: number;
  books: IndexEntry[];
}

export type Mode = "local" | "cumulative";
