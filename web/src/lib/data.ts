import { SCHEMA_VERSION, type Book, type Index } from "./types";

export class DataError extends Error {}

type Fetcher = (url: string) => Promise<{ ok: boolean; status: number; json(): Promise<unknown> }>;

/** URL of a data file under the deployed base path ("/novelgraph/data/index.json"). */
export function dataUrl(file: string, base: string = import.meta.env.BASE_URL): string {
  const b = base.endsWith("/") ? base : `${base}/`;
  return `${b}data/${file.replace(/^\/+/, "")}`;
}

async function getJson(url: string, fetcher: Fetcher): Promise<unknown> {
  const res = await fetcher(url);
  if (!res.ok) throw new DataError(`Could not load ${url} (HTTP ${res.status})`);
  return res.json();
}

function checkVersion(data: unknown, what: string): void {
  const v = (data as { schema_version?: unknown })?.schema_version;
  if (v !== SCHEMA_VERSION) {
    throw new DataError(`${what}: expected schema_version ${SCHEMA_VERSION}, got ${String(v)}`);
  }
}

export function parseIndex(data: unknown): Index {
  checkVersion(data, "index.json");
  const idx = data as Index;
  if (!Array.isArray(idx.books)) throw new DataError("index.json: books must be an array");
  return idx;
}

export function parseBook(data: unknown, slug?: string): Book {
  checkVersion(data, slug ?? "book");
  const b = data as Book;
  if (!b.book || !Array.isArray(b.chapters) || !Array.isArray(b.characters)) {
    throw new DataError(`${slug ?? "book"}: missing book, chapters or characters`);
  }
  if (b.chapters.length !== b.book.chapters.length) {
    throw new DataError(`${b.book.slug}: chapter metadata and graphs disagree`);
  }
  if (slug && b.book.slug !== slug) throw new DataError(`expected ${slug}, got ${b.book.slug}`);
  return b;
}

const bookCache = new Map<string, Promise<Book>>();

export function loadIndex(fetcher: Fetcher = fetch, base?: string): Promise<Index> {
  return getJson(dataUrl("index.json", base), fetcher).then(parseIndex);
}

export function loadBook(slug: string, fetcher: Fetcher = fetch, base?: string): Promise<Book> {
  const key = `${base ?? ""}|${slug}`;
  let p = bookCache.get(key);
  if (!p) {
    p = getJson(dataUrl(`${slug}.json`, base), fetcher).then((d) => parseBook(d, slug));
    p.catch(() => bookCache.delete(key));
    bookCache.set(key, p);
  }
  return p;
}

export function clearCache(): void {
  bookCache.clear();
}
