// Pure chapter-state logic used by the viewer (unit-tested in state.test.ts).
import type { Book, Character, Graph, GraphEdge, Mode, Quote } from "./types";

export function clampChapter(book: Book, chapter: number): number {
  const n = book.chapters.length;
  if (!Number.isFinite(chapter)) return 1;
  return Math.min(n, Math.max(1, Math.round(chapter)));
}

/** Chapter after `chapter` while playing, or null at the end. */
export function nextChapter(book: Book, chapter: number): number | null {
  return chapter < book.chapters.length ? chapter + 1 : null;
}

export function graphAt(book: Book, chapter: number, mode: Mode): Graph {
  const ch = book.chapters[clampChapter(book, chapter) - 1];
  return mode === "local" ? ch.local : ch.cumulative;
}

export function characterMap(book: Book): Map<string, Character> {
  return new Map(book.characters.map((c) => [c.id, c]));
}

export function edgeKey(a: string, b: string): string {
  return a < b ? `${a}|${b}` : `${b}|${a}`;
}

/** Eigenvector centrality of a character in the cumulative graph after each chapter (0 if absent). */
export function centralitySeries(book: Book, id: string): number[] {
  return book.chapters.map((ch) => ch.cumulative.nodes.find((n) => n.id === id)?.eigenvector ?? 0);
}

export interface RelationshipView {
  other: string;
  edge: GraphEdge;
  quotes: Quote[];
}

/** Strongest relationships of a character as of `chapter`, with quotes up to that chapter (no spoilers). */
export function topRelationships(book: Book, id: string, chapter: number, mode: Mode, k = 5): RelationshipView[] {
  const g = graphAt(book, chapter, mode);
  const quotes = new Map(book.relationships.map((r) => [edgeKey(r.source, r.target), r.quotes]));
  const limit = clampChapter(book, chapter);
  return g.edges
    .filter((e) => e.source === id || e.target === id)
    .sort((a, b) => b.weight - a.weight)
    .slice(0, k)
    .map((edge) => ({
      other: edge.source === id ? edge.target : edge.source,
      edge,
      quotes: (quotes.get(edgeKey(edge.source, edge.target)) ?? []).filter((q) =>
        mode === "local" ? q.chapter === limit : q.chapter <= limit,
      ),
    }));
}

/** Character ids whose name or any alias matches the query (case-insensitive, word prefix). */
export function searchCharacters(book: Book, query: string): string[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  return book.characters
    .filter((c) => [c.name, ...c.aliases].some((s) => s.toLowerCase().split(/[\s.]+/).some((w) => w.startsWith(q)) || s.toLowerCase().startsWith(q)))
    .map((c) => c.id);
}

export interface ChapterInsights {
  riser: { id: string; from: number; to: number } | null;
  newCharacters: string[];
  strongestNew: GraphEdge | null;
}

export function insightsAt(book: Book, chapter: number): ChapterInsights {
  const ins = book.chapters[clampChapter(book, chapter) - 1].insights;
  const r = ins.risers[0];
  return {
    riser: r ? { id: r.id, from: r.from_rank, to: r.to_rank } : null,
    newCharacters: ins.new_characters,
    strongestNew: ins.strongest_new_edge,
  };
}

// ------------------------------------------------------------------ visual encodings
export const COMMUNITY_COLOURS = [
  "#a8432f", // madder red
  "#3f6f8f", // slate blue
  "#5f7f3f", // moss
  "#b07a28", // ochre
  "#7a4f86", // plum
  "#2f7f7a", // teal
  "#8a5a3c", // umber
  "#99506b", // rose
];

export function communityColour(community: number): string {
  if (community < 0) return "#8c857a";
  return COMMUNITY_COLOURS[community % COMMUNITY_COLOURS.length];
}

function mix(a: string, b: string, t: number): string {
  const pa = [1, 3, 5].map((i) => parseInt(a.slice(i, i + 2), 16));
  const pb = [1, 3, 5].map((i) => parseInt(b.slice(i, i + 2), 16));
  const c = pa.map((v, i) => Math.round(v + (pb[i] - v) * t));
  return `#${c.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}

const RED = "#b3402e";
const GREY = "#a39d92";
const GREEN = "#3c7a4a";

/**
 * Edge colour: red (colder) → grey (typical) → green (warmer). `baseline` is the book's median
 * edge sentiment — VADER reads polite period prose as mildly positive, so absolute scores would
 * paint every tie green. Saturates at ±`span` from the baseline.
 */
export function sentimentColour(sentiment: number, baseline = 0, span = 0.3): string {
  const t = Math.max(-1, Math.min(1, (sentiment - baseline) / span));
  return t < 0 ? mix(GREY, RED, -t) : mix(GREY, GREEN, t);
}

export function nodeRadius(eigenvector: number, maxEigen: number): number {
  const m = maxEigen > 0 ? maxEigen : 1;
  return 5 + 21 * Math.sqrt(Math.max(0, eigenvector) / m);
}

export function edgeWidth(weight: number, maxWeight: number): number {
  const m = maxWeight > 0 ? maxWeight : 1;
  return 0.6 + 7.4 * Math.sqrt(Math.max(0, weight) / m);
}

export function sentimentLabel(s: number): string {
  if (s >= 0.25) return "warm";
  if (s >= 0.05) return "friendly";
  if (s > -0.05) return "neutral";
  if (s > -0.25) return "cool";
  return "hostile";
}

// ------------------------------------------------------------------ URL state
export interface ViewState {
  slug: string | null;
  chapter: number;
  mode: Mode;
  selected: string | null;
}

export function parseHash(hash: string): ViewState {
  const h = hash.replace(/^#\/?/, "");
  const [path, query = ""] = h.split("?");
  const parts = path.split("/").filter(Boolean);
  const params = new URLSearchParams(query);
  const slug = parts[0] === "book" && parts[1] ? decodeURIComponent(parts[1]) : null;
  const chapter = Number(params.get("ch") ?? "1");
  return {
    slug,
    chapter: Number.isFinite(chapter) && chapter >= 1 ? Math.floor(chapter) : 1,
    mode: params.get("mode") === "local" ? "local" : "cumulative",
    selected: params.get("c"),
  };
}

export function toHash(v: ViewState): string {
  if (!v.slug) return "#/";
  const p = new URLSearchParams({ ch: String(v.chapter) });
  if (v.mode === "local") p.set("mode", "local");
  if (v.selected) p.set("c", v.selected);
  return `#/book/${encodeURIComponent(v.slug)}?${p.toString()}`;
}

// ------------------------------------------------------------------ display filtering
/**
 * Edges worth drawing: each character's `perNode` strongest ties, plus any edge carrying at
 * least `frac` of the heaviest edge's weight. Dense cumulative graphs (P&P has ~300 edges)
 * otherwise become a hairball; all edges remain available to the panel and tooltips.
 */
export function visibleEdges(graph: Graph, perNode = 5, frac = 0.06): GraphEdge[] {
  if (graph.edges.length === 0) return [];
  const max = Math.max(...graph.edges.map((e) => e.weight));
  const keep = new Set<GraphEdge>();
  const byNode = new Map<string, GraphEdge[]>();
  for (const e of graph.edges) {
    if (e.weight >= frac * max) keep.add(e);
    for (const id of [e.source, e.target]) byNode.set(id, [...(byNode.get(id) ?? []), e]);
  }
  for (const list of byNode.values()) {
    list.sort((a, b) => b.weight - a.weight);
    for (const e of list.slice(0, perNode)) keep.add(e);
  }
  return graph.edges.filter((e) => keep.has(e));
}

/** Median sentiment of the book's final relationships: the neutral point for edge colour. */
export function sentimentBaseline(book: Book): number {
  const vals = book.chapters[book.chapters.length - 1].cumulative.edges.map((e) => e.sentiment).sort((a, b) => a - b);
  if (!vals.length) return 0;
  const mid = Math.floor(vals.length / 2);
  return vals.length % 2 ? vals[mid] : (vals[mid - 1] + vals[mid]) / 2;
}
