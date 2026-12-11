"""Check that every gold alias occurs verbatim in the book text.

Usage: python bench/verify_gold.py [--fix]
With --fix, aliases that do not occur are removed from the YAML files.
"""

from __future__ import annotations

import sys

import yaml

from novelgraph.gold import alias_occurs, gold_path, load_gold
from novelgraph.ingest import get_config, ingest, load_configs, load_source


def story_text(slug: str) -> str:
    src = load_source(slug)
    book = ingest(slug)
    return "\n".join(src[c.start : c.end] for c in book.chapters)


def main(fix: bool) -> int:
    bad_total = 0
    for slug in load_configs():
        get_config(slug)
        text = story_text(slug)
        gold = load_gold(slug)
        seen: dict[str, str] = {}
        changed = False
        for c in gold.characters:
            keep = []
            for a in c.aliases:
                if a in seen:
                    print(f"{slug}: duplicate alias {a!r} ({seen[a]} / {c.name})")
                    bad_total += 1
                    changed = True
                    continue
                if not alias_occurs(a, text):
                    print(f"{slug}: {c.name}: alias {a!r} not in text")
                    bad_total += 1
                    changed = True
                    continue
                seen[a] = c.name
                keep.append(a)
            c.aliases = keep
        if fix and changed:
            data = {"book": gold.book, "characters": []}
            for c in gold.characters:
                if not c.aliases:
                    print(f"{slug}: dropping {c.name} (no alias occurs)")
                    continue
                data["characters"].append({"name": c.name, "gender": c.gender, "aliases": c.aliases})
            gold_path(slug).write_text(
                yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=200), encoding="utf-8"
            )
        print(f"{slug}: {len(gold.characters)} characters")
    return 1 if bad_total and not fix else 0


if __name__ == "__main__":
    sys.exit(main("--fix" in sys.argv))
