import { describe, expect, it } from "vitest";
import { fixtureBook } from "./fixture";
import {
  centralitySeries,
  clampChapter,
  communityColour,
  edgeKey,
  edgeWidth,
  graphAt,
  insightsAt,
  nextChapter,
  nodeRadius,
  parseHash,
  searchCharacters,
  sentimentColour,
  sentimentLabel,
  sentimentBaseline,
  toHash,
  topRelationships,
  visibleEdges,
} from "./state";

const book = fixtureBook();

describe("chapter navigation", () => {
  it("clamps chapters into range", () => {
    expect(clampChapter(book, 0)).toBe(1);
    expect(clampChapter(book, 2.4)).toBe(2);
    expect(clampChapter(book, 99)).toBe(3);
    expect(clampChapter(book, Number.NaN)).toBe(1);
  });

  it("advances while playing and stops at the end", () => {
    expect(nextChapter(book, 1)).toBe(2);
    expect(nextChapter(book, 3)).toBeNull();
  });

  it("picks the local or cumulative graph", () => {
    expect(graphAt(book, 2, "local").nodes.map((n) => n.id)).toEqual(["cat", "bob", "ann"]);
    expect(graphAt(book, 2, "cumulative").edges).toHaveLength(2);
    expect(graphAt(book, 50, "cumulative")).toBe(book.chapters[2].cumulative);
  });
});

describe("character views", () => {
  it("builds a centrality series with zeros before a character appears", () => {
    expect(centralitySeries(book, "cat")).toEqual([0, 0.5, 0.6]);
  });

  it("ranks relationships and hides quotes from later chapters", () => {
    const at2 = topRelationships(book, "ann", 2, "cumulative");
    expect(at2.map((r) => r.other)).toEqual(["bob"]);
    expect(at2[0].quotes.map((q) => q.chapter)).toEqual([1, 2]);
    const at3 = topRelationships(book, "ann", 3, "cumulative");
    expect(at3.map((r) => r.other)).toEqual(["cat", "bob"]);
    const local = topRelationships(book, "ann", 3, "local");
    expect(local[0].quotes.every((q) => q.chapter === 3)).toBe(true);
  });

  it("searches names and aliases by word prefix", () => {
    expect(searchCharacters(book, "ann")).toEqual(["ann"]);
    expect(searchCharacters(book, "smith")).toEqual(["ann"]);
    expect(searchCharacters(book, "cath")).toEqual(["cat"]);
    expect(searchCharacters(book, "  ")).toEqual([]);
  });

  it("summarises chapter insights", () => {
    expect(insightsAt(book, 2)).toEqual({ riser: { id: "cat", from: 9, to: 3 }, newCharacters: ["cat"], strongestNew: null });
    expect(insightsAt(book, 3).strongestNew?.target).toBe("cat");
  });
});

describe("visual encodings", () => {
  it("maps sentiment to red / grey / green", () => {
    expect(sentimentColour(0)).toBe("#a39d92");
    expect(sentimentColour(-1)).toBe("#b3402e");
    expect(sentimentColour(0.9)).toBe("#3c7a4a");
    expect(sentimentColour(0.3, 0.3)).toBe("#a39d92"); // at the book's baseline = neutral grey
    expect(sentimentLabel(0.4)).toBe("warm");
    expect(sentimentLabel(-0.4)).toBe("hostile");
  });

  it("scales node and edge sizes monotonically", () => {
    expect(nodeRadius(1, 1)).toBeGreaterThan(nodeRadius(0.2, 1));
    expect(nodeRadius(0, 0)).toBe(5);
    expect(edgeWidth(10, 10)).toBeCloseTo(8);
    expect(edgeWidth(1, 10)).toBeLessThan(edgeWidth(5, 10));
  });

  it("gives every community a colour and unknown a neutral", () => {
    expect(communityColour(0)).not.toBe(communityColour(1));
    expect(communityColour(9)).toBe(communityColour(1));
    expect(communityColour(-1)).toBe("#8c857a");
  });

  it("orders edge keys", () => {
    expect(edgeKey("b", "a")).toBe("a|b");
  });
});

describe("display filtering", () => {
  it("keeps each node's strongest ties and heavy edges", () => {
    const g = book.chapters[2].cumulative;
    expect(visibleEdges(g, 1, 0.9).map((e) => e.weight)).toEqual([8, 6]);
    expect(visibleEdges(g, 5, 0)).toHaveLength(3);
    expect(visibleEdges({ nodes: [], edges: [] })).toEqual([]);
  });

  it("uses the median final sentiment as the colour baseline", () => {
    expect(sentimentBaseline(book)).toBeCloseTo(0.1);
  });
});

describe("URL state", () => {
  it("round-trips through the hash", () => {
    const v = { slug: "pride-and-prejudice", chapter: 12, mode: "local" as const, selected: "elizabeth-bennet" };
    expect(parseHash(toHash(v))).toEqual(v);
    expect(parseHash("")).toEqual({ slug: null, chapter: 1, mode: "cumulative", selected: null });
    expect(parseHash("#/book/dracula?ch=-3").chapter).toBe(1);
    expect(toHash({ slug: null, chapter: 4, mode: "local", selected: null })).toBe("#/");
  });
});
