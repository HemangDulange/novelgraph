import { readFileSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { clearCache, DataError, dataUrl, loadBook, loadIndex, parseBook, parseIndex } from "./data";
import { fixtureBook } from "./fixture";

const OUT = join(__dirname, "..", "..", "..", "data", "out");

function fakeFetch(files: Record<string, unknown>) {
  return vi.fn(async (url: string) => {
    const hit = Object.keys(files).find((k) => url.endsWith(k));
    return { ok: hit !== undefined, status: hit ? 200 : 404, json: async () => (hit ? files[hit] : null) };
  });
}

beforeEach(() => clearCache());

describe("dataUrl", () => {
  it("joins the Pages base path", () => {
    expect(dataUrl("index.json", "/novelgraph/")).toBe("/novelgraph/data/index.json");
    expect(dataUrl("/x.json", "/novelgraph")).toBe("/novelgraph/data/x.json");
  });
});

describe("loading", () => {
  it("loads the index and a book, caching books", async () => {
    const book = fixtureBook();
    const fetcher = fakeFetch({ "data/index.json": { schema_version: 1, books: [] }, "data/toy.json": book });
    await expect(loadIndex(fetcher, "/")).resolves.toEqual({ schema_version: 1, books: [] });
    const a = await loadBook("toy", fetcher, "/");
    const b = await loadBook("toy", fetcher, "/");
    expect(a).toBe(b);
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("reports missing files and retries after a failure", async () => {
    const fetcher = fakeFetch({});
    await expect(loadBook("nope", fetcher, "/")).rejects.toThrow(/HTTP 404/);
    await expect(loadBook("nope", fetcher, "/")).rejects.toThrow(DataError);
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("rejects other schema versions and inconsistent books", () => {
    expect(() => parseIndex({ schema_version: 2, books: [] })).toThrow(/schema_version/);
    const bad = fixtureBook();
    bad.chapters.pop();
    expect(() => parseBook(bad)).toThrow(/disagree/);
    expect(() => parseBook(fixtureBook(), "other")).toThrow(/expected other/);
  });
});

describe("real pipeline output", () => {
  it("parses every exported book listed in data/out/index.json", () => {
    const idx = parseIndex(JSON.parse(readFileSync(join(OUT, "index.json"), "utf-8")));
    expect(idx.books.length).toBeGreaterThanOrEqual(5); // more if books were added
    for (const entry of idx.books) {
      const book = parseBook(JSON.parse(readFileSync(join(OUT, entry.file), "utf-8")), entry.slug);
      expect(book.chapters.length).toBe(entry.chapters);
      const ids = new Set(book.characters.map((c) => c.id));
      expect(ids.has(book.protagonist)).toBe(true);
      for (const ch of book.chapters) {
        for (const e of ch.cumulative.edges) {
          expect(ids.has(e.source) && ids.has(e.target)).toBe(true);
        }
      }
    }
  });
});
