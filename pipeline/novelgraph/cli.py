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
) -> None:
    """Coreference, dialogue attribution and interactions; saves data/interim/<slug>.json.gz."""
    import time
    from collections import Counter

    from novelgraph import interactions as inter
    from novelgraph.cast import build_cast

    for s in _slugs(slug):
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


if __name__ == "__main__":
    app()
