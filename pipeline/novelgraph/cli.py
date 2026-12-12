"""NovelGraph command-line interface."""

from __future__ import annotations

import typer

from novelgraph import ingest as ingest_mod

app = typer.Typer(help="NovelGraph: character relationship graphs from novels.", no_args_is_help=True)


def _slugs(slug: str) -> list[str]:
    configs = ingest_mod.load_configs()
    if slug == "all":
        return list(configs)
    if slug not in configs:
        raise typer.BadParameter(f"unknown book '{slug}'; known: {', '.join(configs)}")
    return [slug]


@app.command()
def ingest(
    slug: str = typer.Argument(..., help="Book slug from books.yaml, or 'all'"),
    no_cache: bool = typer.Option(False, "--no-cache", help="Ignore cached ingest output"),
) -> None:
    """Strip Gutenberg boilerplate and split a book into chapters, paragraphs and sentences."""
    for s in _slugs(slug):
        book = ingest_mod.ingest(s, use_cache=not no_cache)
        st = ingest_mod.stats(book)
        out = ingest_mod.book_cache_path(s)
        typer.echo(f"{s}: {st.chapters} chapters, {st.sentences} sentences -> {out}")


@app.command()
def stats(slug: str = typer.Argument(..., help="Book slug from books.yaml, or 'all'")) -> None:
    """Print chapter, paragraph, sentence and word counts."""
    typer.echo(f"{'book':<22}{'chapters':>9}{'paragraphs':>11}{'sentences':>10}{'words':>9}")
    for s in _slugs(slug):
        st = ingest_mod.stats(ingest_mod.ingest(s))
        typer.echo(f"{s:<22}{st.chapters:>9}{st.paragraphs:>11}{st.sentences:>10}{st.words:>9}")


@app.command()
def characters(
    slug: str = typer.Argument(..., help="Book slug from books.yaml, or 'all'"),
    top: int = typer.Option(25, help="How many characters to print"),
) -> None:
    """Detect characters and resolve aliases; print the cast."""
    from novelgraph.cast import build_cast

    for s in _slugs(slug):
        cast = build_cast(s)
        typer.echo(f"{s}: {len(cast.characters)} characters, {len(cast.mentions)} mentions")
        for c in cast.characters[:top]:
            aliases = ", ".join(a for a in c.aliases if a != c.name)
            typer.echo(f"  {c.mentions:>5}  {c.name} ({c.gender})  {aliases}")


@app.command()
def interactions(
    slug: str = typer.Argument(..., help="Book slug from books.yaml, or 'all'"),
    backend: str = typer.Option(None, help="Coreference backend: fastcoref | heuristic (default: config)"),
    force: bool = typer.Option(False, "--force", help="Overwrite fastcoref results with heuristic ones"),
) -> None:
    """Coreference, dialogue attribution and interactions; saves data/interim/<slug>.json.gz."""
    import time
    from collections import Counter

    from novelgraph import config as config_mod
    from novelgraph import interactions as inter
    from novelgraph.cast import build_cast
    from novelgraph.coref import fastcoref_available

    wanted = backend or config_mod.load()["coref"]["backend"]
    for s in _slugs(slug):
        path = inter.interim_path(s)
        keep = wanted == "fastcoref" and not force and path.exists() and not fastcoref_available()
        if keep and inter.load(s).coref_backend == "fastcoref":
            typer.echo(f"{s}: fastcoref not installed; keeping committed fastcoref results in {path}")
            continue
        t0 = time.perf_counter()
        cast = build_cast(s)
        bi = inter.build_interactions(
            s,
            cast,
            {"coref.backend": backend} if backend else None,
            progress=lambda msg: typer.echo("  " + msg),
        )
        path = inter.save(bi)
        kinds = Counter(i.type for i in bi.interactions)
        said = sum(1 for u in bi.utterances if u.speaker)
        typer.echo(
            f"{s}: coref={bi.coref_backend} mentions={len(bi.mentions)} utterances={len(bi.utterances)} "
            f"(attributed {said}) interactions={dict(kinds)} in {time.perf_counter() - t0:.0f}s -> {path}"
        )


@app.command()
def export(slug: str = typer.Argument("all", help="Book slug from books.yaml, or 'all'")) -> None:
    """Build graphs + analytics from data/interim and write data/out/<slug>.json and index.json."""
    from novelgraph import export as ex

    slugs = _slugs(slug)
    books = []
    for s in slugs:
        out = ex.export_book(s)
        names = {c.id: c.name for c in out.characters}
        final = out.chapters[-1].cumulative
        typer.echo(
            f"{s}: {len(out.characters)} characters, {len(final.edges)} edges, "
            f"protagonist {names.get(out.protagonist, out.protagonist)}"
        )
        books.append(out)
    if slug == "all":
        ex.write_index(books)
    else:
        import json

        from novelgraph.paths import OUT_DIR
        from novelgraph.schema import BookOut, IndexOut

        idx_path = OUT_DIR / "index.json"
        existing = (
            IndexOut.model_validate_json(idx_path.read_text()) if idx_path.exists() else IndexOut(books=[])
        )
        others = [
            BookOut.model_validate(json.loads((OUT_DIR / e.file).read_text()))
            for e in existing.books
            if e.slug not in slugs and (OUT_DIR / e.file).exists()
        ]
        ex.write_index(others + books)


@app.command()
def add(
    gutenberg_id: int = typer.Argument(..., help="Project Gutenberg ebook number, e.g. 84 for Frankenstein"),
    slug: str = typer.Option(None, help="Short name for the book (default: from its title)"),
    run: bool = typer.Option(True, "--run/--no-run", help="Run the pipeline for the book after adding it"),
) -> None:
    """Download any Gutenberg book, detect its chapters, register it and run the pipeline."""
    from novelgraph import add as add_mod

    d = add_mod.add_book(gutenberg_id, slug)
    typer.echo(f"added {d.slug}: “{d.title}” by {d.author}, {d.chapters} chapters (heading {d.heading!r})")
    typer.echo("  check pipeline/novelgraph/books.yaml if the chapter count looks wrong")
    if run:
        ingest(d.slug, no_cache=True)
        characters(d.slug, top=15)
        interactions(d.slug, backend=None, force=False)
        export("all")


if __name__ == "__main__":
    app()
